import logging
import math

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Cookie,
    Depends,
    HTTPException,
    Request,
    Response,
    status,
)
from sqlalchemy.ext.asyncio import async_sessionmaker

from api.v1.auth.cookies import (
    LOGIN_DEVICE_COOKIE,
    REFRESH_COOKIE,
    clear_session_cookies,
    set_login_device_cookie,
    set_session_cookies,
)
from api.v1.auth.dependencies import (
    get_business_application_repository,
    get_email_sender,
    get_password_recovery_session_factory,
    get_password_reset_email_builder,
    get_password_reset_token_repository,
    get_refresh_token_repository,
    get_user_repository,
)
from api.v1.auth.schemas import (
    AuthResponse,
    LoginRequest,
    PasswordRecoveryRequest,
    PasswordResetRequest,
    PasswordResetResponse,
    RecoveryAcceptedResponse,
    RegisterRequest,
    UserInfo,
)
from api.v1.dependencies import get_current_user
from api.v1.rate_limit import SlidingWindowRateLimiter, client_ip_key
from core.config import settings as app_settings
from data.password_recovery_delivery import deliver_password_recovery
from domain.auth.device_trust import (
    create_device_token,
    device_trust_seconds,
    trusted_device_id,
)
from domain.auth.emails import normalize_email
from domain.auth.lockout import AccountLockout
from domain.auth.passwords import WeakPasswordError
from domain.auth.sessions import (
    InvalidRefreshToken,
    end_session,
    rotate_session,
    start_session,
)
from domain.business_application import BusinessApplicationRepository
from domain.email import EmailSender
from domain.models import User
from domain.repositories import (
    PasswordResetTokenRepository,
    RefreshTokenRepository,
    UserRepository,
)
from domain.use_cases import (
    AuthenticateWithPassword,
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    InvalidResetTokenError,
    RegisterUser,
    ResetPassword,
)
from domain.use_cases.request_password_recovery import EmailBuilder

logger = logging.getLogger(__name__)

ONE_HOUR_SECONDS = 3600
# Per-IP budgets for the anonymous password routes (US-SEC-04, Dec 19 decision).
# Each route has its own bucket; /me, /refresh and /logout have none, because
# they run on every page load and must not spend the sign-in budget.
LOGIN_MAX_PER_HOUR = 30
REGISTER_MAX_PER_HOUR = 10
# Every recovery request can send an email, so it gets the tightest budget.
PASSWORD_RECOVERY_MAX_PER_HOUR = 5
PASSWORD_RESET_MAX_PER_HOUR = 10

login_limiter = SlidingWindowRateLimiter(
    max_requests=LOGIN_MAX_PER_HOUR,
    window_seconds=ONE_HOUR_SECONDS,
    key_func=client_ip_key,
)
register_limiter = SlidingWindowRateLimiter(
    max_requests=REGISTER_MAX_PER_HOUR,
    window_seconds=ONE_HOUR_SECONDS,
    key_func=client_ip_key,
)
password_recovery_limiter = SlidingWindowRateLimiter(
    max_requests=PASSWORD_RECOVERY_MAX_PER_HOUR,
    window_seconds=ONE_HOUR_SECONDS,
    key_func=client_ip_key,
)
password_reset_limiter = SlidingWindowRateLimiter(
    max_requests=PASSWORD_RESET_MAX_PER_HOUR,
    window_seconds=ONE_HOUR_SECONDS,
    key_func=client_ip_key,
)
# Login lockout (RF-P1-20): 10 failures within 1 h → 1 h lock. Replaces the
# 5/300 s email+IP limiter of #170 (RF-P1-18, obsolete). Unknown clients share
# one budget per email, whatever their IP (a multi-IP attack still tests at
# most 10 passwords); a browser with a valid login_device cookie for that
# email has its own budget, so those failures never lock the owner out.
# In-memory per process (RNF-P1-10, debt declared in the ODD), bounded.
account_lockout = AccountLockout(
    max_failures=app_settings.LOGIN_MAX_FAILURES,
    lockout_seconds=app_settings.LOGIN_LOCKOUT_SECONDS,
    max_entries=app_settings.LOGIN_LOCKOUT_MAX_ENTRIES,
)
LOCKOUT_429_DETAIL = (
    "Demasiados intentos fallidos. Tu cuenta quedó bloqueada temporalmente."
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _lockout_429(wait_seconds: float) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=LOCKOUT_429_DETAIL,
        headers={"Retry-After": str(max(1, math.ceil(wait_seconds)))},
    )


def _log_lockout(
    message: str, email: str, request: Request, device: str | None, wait: float
) -> None:
    logger.warning(
        "%s: email=%s ip=%s trusted_device=%s retry_after=%ss",
        message,
        normalize_email(email),
        _client_ip(request),
        device is not None,
        max(1, math.ceil(wait)),
    )


def _trust_device(response: Response, email: str, password_hash: str) -> None:
    """Mark this browser as one where the owner proved the password."""
    set_login_device_cookie(
        response, create_device_token(email, password_hash), device_trust_seconds()
    )


@router.post(
    "/login",
    response_model=AuthResponse,
    dependencies=[Depends(login_limiter.dependency())],
)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    user_repo: UserRepository = Depends(get_user_repository),
    token_repo: RefreshTokenRepository = Depends(get_refresh_token_repository),
):
    # The device token is bound to the current password hash: a password
    # change revokes every browser trusted before it.
    known = await user_repo.get_by_email(normalize_email(payload.email))
    device = trusted_device_id(
        request.cookies.get(LOGIN_DEVICE_COOKIE),
        payload.email,
        known.password_hash if known is not None else None,
    )
    # Check and count in one synchronous step (no await in between): an
    # admitted attempt uses the budget until its verdict, so concurrent
    # requests cannot test more than LOGIN_MAX_FAILURES passwords. A
    # blocked attempt answers 429 without argon2id (no timing leak).
    wait = account_lockout.begin(payload.email, device)
    if wait is not None:
        _log_lockout("login lockout activo", payload.email, request, device, wait)
        raise _lockout_429(wait)
    use_case = AuthenticateWithPassword(user_repo)
    try:
        user = await use_case.execute(email=payload.email, password=payload.password)
    except InvalidCredentialsError as exc:
        wait = account_lockout.fail(payload.email, device)
        if wait is not None:
            # The failure that locks already answers 429, with the real
            # time left (RF-P1-20).
            _log_lockout("login lockout iniciado", payload.email, request, device, wait)
            raise _lockout_429(wait) from exc
        # 401 genérico: no revela si el email existe o no tiene contraseña.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email o contraseña incorrectos",
        ) from exc
    except BaseException:
        # No verdict (DB error, cancelled request): free the slot.
        account_lockout.abandon(payload.email, device)
        raise
    account_lockout.succeed(payload.email, device)
    if device is None and user.password_hash:
        _trust_device(response, user.email, user.password_hash)

    tokens = await start_session(token_repo, str(user.id))
    set_session_cookies(response, tokens.access_token, tokens.refresh_token)

    return AuthResponse(
        user_id=str(user.id),
        email=user.email,
        role=user.role,
        google_id=user.google_id,
    )


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(register_limiter.dependency())],
)
async def register(
    payload: RegisterRequest,
    response: Response,
    user_repo: UserRepository = Depends(get_user_repository),
    token_repo: RefreshTokenRepository = Depends(get_refresh_token_repository),
):
    use_case = RegisterUser(user_repo)
    try:
        user = await use_case.execute(
            email=payload.email,
            password=payload.password,
            first_name=payload.first_name,
        )
    except EmailAlreadyRegisteredError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "email_already_registered",
                "message": "Ese email ya tiene una cuenta. Entrá o recuperá tu contraseña.",
            },
        ) from exc
    except WeakPasswordError as exc:
        # RF-P1-19: fortaleza por debajo del piso de servidor (spec
        # odd/tasks/password-strength-zxcvbn.md). Se evalúa antes que el
        # email duplicado: sin fuga de existencia.
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "password_too_weak",
                "message": "La contraseña es demasiado débil para una cuenta segura.",
                "suggestions": exc.suggestions,
            },
        ) from exc
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)
        ) from e

    # Registro = sesión iniciada (cookie httpOnly, sin paso extra en el cliente).
    tokens = await start_session(token_repo, str(user.id))
    set_session_cookies(response, tokens.access_token, tokens.refresh_token)

    return AuthResponse(
        user_id=str(user.id),
        email=user.email,
        role=user.role,
        google_id=user.google_id,
    )


@router.post(
    "/password-recovery",
    response_model=RecoveryAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(password_recovery_limiter.dependency())],
)
async def password_recovery(
    payload: PasswordRecoveryRequest,
    background_tasks: BackgroundTasks,
    mail_sender: EmailSender = Depends(get_email_sender),
    session_factory: async_sessionmaker = Depends(
        get_password_recovery_session_factory
    ),
    build_email: EmailBuilder = Depends(get_password_reset_email_builder),
):
    # El 503 es idéntico para cualquier email y se decide antes de tocar la
    # BD; todo lo que depende del usuario corre tras responder (F4/S2).
    if not mail_sender.is_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "mail_not_configured",
                "message": "No podemos enviar el correo ahora. Probá de nuevo más tarde.",
            },
        )
    background_tasks.add_task(
        deliver_password_recovery,
        payload.email,
        session_factory=session_factory,
        mail_sender=mail_sender,
        public_app_url=app_settings.PUBLIC_APP_URL,
        build_email=build_email,
    )
    return RecoveryAcceptedResponse(sent=True)


@router.post(
    "/reset-password",
    response_model=PasswordResetResponse,
    dependencies=[Depends(password_reset_limiter.dependency())],
)
async def reset_password(
    payload: PasswordResetRequest,
    response: Response,
    user_repo: UserRepository = Depends(get_user_repository),
    reset_repo: PasswordResetTokenRepository = Depends(
        get_password_reset_token_repository
    ),
    token_repo: RefreshTokenRepository = Depends(get_refresh_token_repository),
):
    use_case = ResetPassword(user_repo, reset_repo, token_repo)
    try:
        user_id = await use_case.execute(
            token=payload.token, new_password=payload.new_password
        )
    except InvalidResetTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "invalid_token",
                "message": "El enlace de recuperación es inválido o expiró. Solicitá uno nuevo.",
            },
        ) from exc
    except WeakPasswordError as exc:
        # RF-P1-19: mismo contrato que register (422 + suggestions).
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "password_too_weak",
                "message": "La contraseña es demasiado débil para una cuenta segura.",
                "suggestions": exc.suggestions,
            },
        ) from exc
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)
        ) from e
    user = await user_repo.get_by_id(user_id)
    if user is not None and user.password_hash:
        # The reset proved the email: unlock the account everywhere and trust
        # this browser (PR #172 review, point 4). Device tokens issued before
        # it no longer match the new hash (review 2, point 2).
        account_lockout.clear_email(user.email)
        _trust_device(response, user.email, user.password_hash)
    return PasswordResetResponse(reset=True)


@router.get("/me", response_model=UserInfo)
async def get_me(
    current_user: User = Depends(get_current_user),
    application_repo: BusinessApplicationRepository = Depends(
        get_business_application_repository
    ),
):
    application = await application_repo.get_by_user_id(current_user.id)
    return UserInfo(
        user_id=str(current_user.id),
        email=current_user.email,
        role=current_user.role,
        google_id=current_user.google_id,
        business_application_status=(application.status.value if application else None),
    )


@router.post("/refresh", status_code=status.HTTP_204_NO_CONTENT)
async def refresh_token(
    response: Response,
    refresh_cookie: str | None = Cookie(None, alias=REFRESH_COOKIE),
    token_repo: RefreshTokenRepository = Depends(get_refresh_token_repository),
):
    try:
        if not refresh_cookie:
            raise InvalidRefreshToken()
        tokens = await rotate_session(token_repo, refresh_cookie)
    except InvalidRefreshToken as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token"
        ) from exc
    set_session_cookies(response, tokens.access_token, tokens.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    refresh_cookie: str | None = Cookie(None, alias=REFRESH_COOKIE),
    token_repo: RefreshTokenRepository = Depends(get_refresh_token_repository),
):
    if refresh_cookie:
        await end_session(token_repo, refresh_cookie)
    clear_session_cookies(response)
