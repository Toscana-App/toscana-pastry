import hmac
import logging
import secrets
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from api.v1.auth.cookies import (
    GOOGLE_PREAUTH_COOKIE,
    set_google_preauth_cookie,
    set_session_cookies,
)
from api.v1.auth.dependencies import (
    get_google_nonce_repository,
    get_refresh_token_repository,
    get_user_repository,
)
from api.v1.auth.schemas import (
    GoogleLinkResponse,
    GoogleNonceResponse,
    GoogleSignInRequest,
    GoogleSignInResponse,
)
from api.v1.dependencies import get_current_user
from api.v1.rate_limit import (
    SlidingWindowRateLimiter,
    client_ip_key,
    user_or_ip_key,
)
from core.config import settings as app_settings
from domain.auth.google import (
    GoogleSignInNotConfiguredError,
    InvalidGoogleTokenError,
    google_json_flow_csrf_trusted,
    verify_google_id_token,
)
from domain.auth.sessions import start_session
from domain.models import User
from domain.repositories import (
    GoogleNonceRepository,
    RefreshTokenRepository,
    UserRepository,
)
from domain.use_cases import (
    GoogleLink,
    GoogleLinkAlreadyLinkedError,
    GoogleLinkEmailMismatchError,
    GoogleSignIn,
)

logger = logging.getLogger(__name__)

NOT_CONFIGURED_DETAIL = "Google Sign-In no está configurado"
NO_ACCOUNT_DETAIL = "Revisá tu email de compra para crear tu cuenta."
LINK_PENDING_DETAIL = "Confirmá tu cuenta para enlazar Google."
# One answer for every failed Google check (bad token, nonce, identity); the
# reason, including google-auth's text, only goes to the log (security.md §6).
GOOGLE_SIGNIN_FAILED_DETAIL = (
    "No pudimos verificar tu cuenta de Google. Probá de nuevo."
)
CSRF_ORIGIN_DETAIL = "No pudimos verificar el origen del pedido."

ONE_HOUR_SECONDS = 3600
# Budgets from docs/specs/security.md §11, per client IP.
GOOGLE_NONCE_MAX_PER_HOUR = 60
GOOGLE_SIGNIN_MAX_PER_HOUR = 10
# Linking needs a session, so the budget follows the signed-in user.
GOOGLE_LINK_MAX_PER_HOUR = 10

google_nonce_limiter = SlidingWindowRateLimiter(
    max_requests=GOOGLE_NONCE_MAX_PER_HOUR,
    window_seconds=ONE_HOUR_SECONDS,
    key_func=client_ip_key,
)
google_signin_limiter = SlidingWindowRateLimiter(
    max_requests=GOOGLE_SIGNIN_MAX_PER_HOUR,
    window_seconds=ONE_HOUR_SECONDS,
    key_func=client_ip_key,
)

google_link_limiter = SlidingWindowRateLimiter(
    max_requests=GOOGLE_LINK_MAX_PER_HOUR,
    window_seconds=ONE_HOUR_SECONDS,
    key_func=user_or_ip_key,
)

router = APIRouter(prefix="/auth/google", tags=["auth"])


def _unauthorized_google() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED, detail=GOOGLE_SIGNIN_FAILED_DETAIL
    )


def _conflict(state: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail={"message": message, "state": state},
    )


@router.get(
    "/nonce",
    response_model=GoogleNonceResponse,
    dependencies=[Depends(google_nonce_limiter.dependency())],
)
async def google_nonce(
    response: Response,
    nonce_repo: GoogleNonceRepository = Depends(get_google_nonce_repository),
):
    if not app_settings.GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=NOT_CONFIGURED_DETAIL,
        )
    nonce = secrets.token_urlsafe(32)
    nonce_id = await nonce_repo.issue(nonce, app_settings.GOOGLE_NONCE_TTL_SECONDS)
    set_google_preauth_cookie(response, nonce_id, app_settings.GOOGLE_NONCE_TTL_SECONDS)
    return GoogleNonceResponse(nonce=nonce)


async def _verified_google_payload(
    request: Request, credential: str, nonce_repo: GoogleNonceRepository
) -> Dict[str, Any]:
    if not google_json_flow_csrf_trusted(
        request.headers.get("sec-fetch-site"),
        request.headers.get("origin"),
        app_settings.CORS_ORIGINS,
    ):
        logger.warning(
            "google sign-in: request origin not proven sec_fetch_site=%s origin=%s",
            request.headers.get("sec-fetch-site"),
            request.headers.get("origin"),
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=CSRF_ORIGIN_DETAIL,
        )

    if not app_settings.GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=NOT_CONFIGURED_DETAIL,
        )

    try:
        payload = verify_google_id_token(credential, app_settings.GOOGLE_CLIENT_ID)
    except InvalidGoogleTokenError as exc:
        logger.warning("google: invalid token: %s", exc)
        raise _unauthorized_google() from exc
    except GoogleSignInNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=NOT_CONFIGURED_DETAIL,
        ) from exc

    preauth = request.cookies.get(GOOGLE_PREAUTH_COOKIE)
    expected = await nonce_repo.consume(preauth) if preauth else None
    token_nonce = payload.get("nonce")
    if (
        expected is None
        or not isinstance(token_nonce, str)
        or not hmac.compare_digest(expected, token_nonce)
    ):
        logger.warning("google: nonce missing, expired or replayed")
        raise _unauthorized_google()
    return payload


@router.post(
    "/signin",
    response_model=GoogleSignInResponse,
    dependencies=[Depends(google_signin_limiter.dependency())],
)
async def google_signin(
    request: Request,
    body: GoogleSignInRequest,
    response: Response,
    nonce_repo: GoogleNonceRepository = Depends(get_google_nonce_repository),
    user_repo: UserRepository = Depends(get_user_repository),
    token_repo: RefreshTokenRepository = Depends(get_refresh_token_repository),
):
    payload = await _verified_google_payload(request, body.credential, nonce_repo)
    outcome = await GoogleSignIn(
        user_repo, auto_create=app_settings.google_auto_create
    ).execute(payload)

    if outcome.state == "link_pending":
        existing_id = outcome.user.id if outcome.user is not None else None
        logger.info("google sign-in: link_pending user_id=%s", existing_id)
        raise _conflict("link_pending", LINK_PENDING_DETAIL)
    if outcome.state == "no_account":
        logger.warning("google sign-in: no_account sub=%s", payload["sub"])
        raise _conflict("no_account", NO_ACCOUNT_DETAIL)

    user = outcome.user
    if user is None:
        logger.warning("google sign-in: unexpected identity state=%s", outcome.state)
        raise _unauthorized_google()
    tokens = await start_session(token_repo, str(user.id))
    set_session_cookies(response, tokens.access_token, tokens.refresh_token)
    logger.info("google sign-in success user_id=%s", user.id)
    return GoogleSignInResponse(
        user_id=str(user.id),
        email=user.email,
        role=user.role,
        state="signed_in",
    )


@router.post(
    "/link",
    response_model=GoogleLinkResponse,
    dependencies=[Depends(google_link_limiter.dependency())],
)
async def google_link(
    request: Request,
    body: GoogleSignInRequest,
    current_user: User = Depends(get_current_user),
    nonce_repo: GoogleNonceRepository = Depends(get_google_nonce_repository),
    user_repo: UserRepository = Depends(get_user_repository),
):
    payload = await _verified_google_payload(request, body.credential, nonce_repo)
    try:
        user = await GoogleLink(user_repo).execute(
            current_user, payload["sub"], payload.get("email")
        )
    except GoogleLinkEmailMismatchError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except GoogleLinkAlreadyLinkedError as exc:
        raise _conflict("already_linked", str(exc)) from exc
    logger.info("google link success user_id=%s", user.id)
    if user.google_id is None:
        raise _conflict("google_id_missing", "Google account not linked")
    return GoogleLinkResponse(
        user_id=str(user.id),
        email=user.email,
        role=user.role,
        google_id=user.google_id,
        state="linked",
    )
