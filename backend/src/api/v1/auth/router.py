from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from domain.models import User
from domain.repositories import (
    PasswordResetTokenRepository,
    RefreshTokenRepository,
    UserRepository,
)
from domain.email import EmailSender, MailNotConfiguredError
from domain.auth.passwords import WeakPasswordError
from domain.use_cases import (
    AuthenticateWithPassword,
    InvalidCredentialsError,
    InvalidResetTokenError,
    RegisterUser,
    EmailAlreadyRegisteredError,
    RequestPasswordRecovery,
    ResetPassword,
)
from domain.auth.sessions import (
    InvalidRefreshToken,
    end_session,
    rotate_session,
    start_session,
)
from core.config import settings as app_settings
from api.v1.dependencies import get_current_user
from api.v1.rate_limit import SlidingWindowRateLimiter, client_ip_key
from api.v1.auth.cookies import (
    REFRESH_COOKIE,
    clear_session_cookies,
    set_session_cookies,
)
from api.v1.auth.dependencies import (
    get_business_application_repository,
    get_email_sender,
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
from domain.business_application import BusinessApplicationRepository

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
# Brute force (RF-P1-18): 5 failures per 5 min per email+IP, on top of the
# per-IP login budget.
login_failure_limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=300)

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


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
    key = f"{payload.email.strip().lower()}|{_client_ip(request)}"
    if login_failure_limiter.is_blocked(key):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Demasiados intentos fallidos. Intentá de nuevo en unos minutos.",
            headers={"Retry-After": str(login_failure_limiter.retry_after(key))},
        )
    use_case = AuthenticateWithPassword(user_repo)
    try:
        user = await use_case.execute(email=payload.email, password=payload.password)
    except InvalidCredentialsError:
        login_failure_limiter.record(key)
        # 401 genérico: no revela si el email existe o no tiene contraseña.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email o contraseña incorrectos",
        )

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
    except EmailAlreadyRegisteredError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "email_already_registered",
                "message": "Ese email ya tiene una cuenta. Entrá o recuperá tu contraseña.",
            },
        )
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
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e))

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
    user_repo: UserRepository = Depends(get_user_repository),
    reset_repo: PasswordResetTokenRepository = Depends(
        get_password_reset_token_repository
    ),
    mail_sender: EmailSender = Depends(get_email_sender),
):
    # 202 siempre (202 también para email inexistente): anti-enumeración.
    use_case = RequestPasswordRecovery(
        user_repo, reset_repo, mail_sender, app_settings.PUBLIC_APP_URL
    )
    try:
        await use_case.execute(email=payload.email)
    except MailNotConfiguredError:
        # Sin proveedor configurado: 503 explícita (RF-P1-16), nunca 500.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "mail_not_configured",
                "message": "No podemos enviar el correo ahora. Probá de nuevo más tarde.",
            },
        )
    return RecoveryAcceptedResponse(sent=True)


@router.post(
    "/reset-password",
    response_model=PasswordResetResponse,
    dependencies=[Depends(password_reset_limiter.dependency())],
)
async def reset_password(
    payload: PasswordResetRequest,
    user_repo: UserRepository = Depends(get_user_repository),
    reset_repo: PasswordResetTokenRepository = Depends(
        get_password_reset_token_repository
    ),
    token_repo: RefreshTokenRepository = Depends(get_refresh_token_repository),
):
    use_case = ResetPassword(user_repo, reset_repo, token_repo)
    try:
        await use_case.execute(token=payload.token, new_password=payload.new_password)
    except InvalidResetTokenError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "invalid_token",
                "message": "El enlace de recuperación es inválido o expiró. Solicitá uno nuevo.",
            },
        )
    except WeakPasswordError as exc:
        # RF-P1-19: mismo contrato que register (422 + suggestions).
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "password_too_weak",
                "message": "La contraseña es demasiado débil para una cuenta segura.",
                "suggestions": exc.suggestions,
            },
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e))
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
        business_application_status=(
            application.status.value if application else None
        ),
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
    except InvalidRefreshToken:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token"
        )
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
