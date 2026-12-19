"""UC-08/09/10: contrato de registro/login/recuperación/reset por email+password.

Complementa test_password_strength_api.py (piso 422 de fortaleza):
- login: 200 + cookies httpOnly; pw incorrecta 401 genérico; email inexistente
  o cuenta Google sin contraseña → 401 idéntico (anti-enumeración); fuerza
  bruta: 5 fallos → 429 + Retry-After (RF-P1-18).
- recuperación: email inexistente → 202 sin efectos (sin email, sin token);
  sender sin configurar → 503 mail_not_configured; error de entrega → 202
  logueado, NUNCA 500 genérico (security §10 / RF-P1-16).
- reset: revoca TODAS las sesiones del usuario (la cookie vieja deja de servir).
"""

import re

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from main import app
from data.db import get_db
from data.models import PasswordResetTokenORM
from data.repositories.sql_user_repository import SQLUserRepository
from api.v1.auth.router import (
    credential_auth_limiter,
    login_failure_limiter,
    get_email_sender,
)
from domain.auth.passwords import hash_password
from domain.email import EmailMessage, MailDeliveryError
from domain.models import User, UserRole

STRONG_A = "MiGata2026"
STRONG_B = "CabraVieja#47tostado"

TOKEN_RE = re.compile(r"token=([A-Za-z0-9_\-]+)")
GENERIC_401 = "Email o contraseña incorrectos"


class _CapturingSender:
    """Doble de EmailSender que captura en vez de enviar (sin red)."""

    is_configured = True

    def __init__(self) -> None:
        self.sent: list[EmailMessage] = []

    async def send(self, message: EmailMessage) -> None:
        self.sent.append(message)


class _BrokenSender:
    """Configurado pero la entrega falla (p. ej. dominio no verificado)."""

    is_configured = True

    async def send(self, message: EmailMessage) -> None:
        raise MailDeliveryError("status 403")


class _UnconfiguredSender:
    is_configured = False

    async def send(self, message: EmailMessage) -> None:
        raise MailDeliveryError("no configurado")


@pytest.fixture
def auth_app(db_session):
    sender = _CapturingSender()
    credential_auth_limiter.reset()
    login_failure_limiter.reset()

    async def override_get_db():
        async with db_session as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_email_sender] = lambda: sender
    yield app, sender
    app.dependency_overrides = {}


def _client(app_):
    return AsyncClient(transport=ASGITransport(app=app_), base_url="https://test")


def _client_with_cookie(app_, refresh_value: str):
    """Client dedicado con la refresh cookie vieja (sin jar del test)."""
    return AsyncClient(
        transport=ASGITransport(app=app_),
        base_url="https://test",
        cookies={"refresh_token": refresh_value},
    )


async def _register(app_, email: str, password: str = STRONG_A) -> int:
    async with _client(app_) as ac:
        r = await ac.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password},
        )
    assert r.status_code == 201, r.text
    return r.status_code


async def _reset_token_count(db_session) -> int:
    async with db_session as session:
        return await session.scalar(
            select(func.count()).select_from(PasswordResetTokenORM)
        )


def _extract_token(sender: _CapturingSender) -> str:
    assert len(sender.sent) == 1
    match = TOKEN_RE.search(sender.sent[0].html)
    assert match, f"token no encontrado en el email: {sender.sent[0].html[:200]}"
    return match.group(1)


# --- login (UC-09) ----------------------------------------------------------


@pytest.mark.asyncio
async def test_login_success_200_with_httponly_cookies(auth_app, db_session):
    app_, _ = auth_app
    await _register(app_, "login1@example.com")
    async with _client(app_) as ac:
        r = await ac.post(
            "/api/v1/auth/login",
            json={"email": "login1@example.com", "password": STRONG_A},
        )
    assert r.status_code == 200
    assert r.json()["email"] == "login1@example.com"
    assert r.cookies.get("refresh_token")
    set_cookie = r.headers.get("set-cookie", "")
    assert "httponly" in set_cookie.lower()
    assert "samesite=strict" in set_cookie.lower()


@pytest.mark.asyncio
async def test_login_wrong_password_401_generic(auth_app):
    app_, _ = auth_app
    await _register(app_, "login2@example.com")
    async with _client(app_) as ac:
        r = await ac.post(
            "/api/v1/auth/login",
            json={"email": "login2@example.com", "password": "OtraClave#99x"},
        )
    assert r.status_code == 401
    assert r.json()["detail"] == GENERIC_401


@pytest.mark.asyncio
async def test_login_unknown_email_same_401_message(auth_app):
    """Anti-enumeración: el 401 no revela si el email existe."""
    app_, _ = auth_app
    async with _client(app_) as ac:
        r = await ac.post(
            "/api/v1/auth/login",
            json={"email": "nadie@example.com", "password": STRONG_A},
        )
    assert r.status_code == 401
    assert r.json()["detail"] == GENERIC_401


@pytest.mark.asyncio
async def test_login_google_account_without_password_401_generic(auth_app, db_session):
    """Cuenta Google (sin password_hash) → 401 idéntico, con costo de timing."""
    app_, _ = auth_app
    async with db_session as session:
        repo = SQLUserRepository(session)
        await repo.save(
            User(email="google-only@example.com", role=UserRole.CUSTOMER)
        )
    async with _client(app_) as ac:
        r = await ac.post(
            "/api/v1/auth/login",
            json={"email": "google-only@example.com", "password": STRONG_A},
        )
    assert r.status_code == 401
    assert r.json()["detail"] == GENERIC_401


@pytest.mark.asyncio
async def test_login_brute_force_429_after_5_failures(auth_app):
    """RF-P1-18: 5 fallos por email+IP → 429 + Retry-After (aunque la pw sea buena)."""
    app_, _ = auth_app
    await _register(app_, "brute@example.com")
    async with _client(app_) as ac:
        for _ in range(5):
            r = await ac.post(
                "/api/v1/auth/login",
                json={"email": "brute@example.com", "password": "Mala#12345"},
            )
            assert r.status_code == 401
        r_blocked = await ac.post(
            "/api/v1/auth/login",
            json={"email": "brute@example.com", "password": STRONG_A},
        )
    assert r_blocked.status_code == 429
    assert r_blocked.headers.get("retry-after")


# --- recuperación (UC-10) ---------------------------------------------------


@pytest.mark.asyncio
async def test_recovery_unknown_email_202_no_side_effects(auth_app, db_session):
    app_, sender = auth_app
    async with _client(app_) as ac:
        r = await ac.post(
            "/api/v1/auth/password-recovery",
            json={"email": "fantasma@example.com"},
        )
    assert r.status_code == 202
    assert sender.sent == []
    assert await _reset_token_count(db_session) == 0


@pytest.mark.asyncio
async def test_recovery_unconfigured_sender_503(auth_app, db_session):
    app_, _ = auth_app
    await _register(app_, "sin-mail@example.com")
    app.dependency_overrides[get_email_sender] = lambda: _UnconfiguredSender()
    async with _client(app_) as ac:
        r = await ac.post(
            "/api/v1/auth/password-recovery",
            json={"email": "sin-mail@example.com"},
        )
    assert r.status_code == 503
    assert r.json()["detail"]["code"] == "mail_not_configured"


@pytest.mark.asyncio
async def test_recovery_delivery_error_202_never_500(auth_app, db_session):
    """RF-P1-16: proveedor configurado pero rechazo de entrega → 202 genérico
    (logueado), nunca 500. El token persistido queda vigente hasta el TTL."""
    app_, _ = auth_app
    await _register(app_, "roto@example.com")
    app.dependency_overrides[get_email_sender] = lambda: _BrokenSender()
    async with _client(app_) as ac:
        r = await ac.post(
            "/api/v1/auth/password-recovery",
            json={"email": "roto@example.com"},
        )
    assert r.status_code == 202
    assert await _reset_token_count(db_session) == 1


# --- reset: revocación de sesiones (UC-10) ---------------------------------


@pytest.mark.asyncio
async def test_reset_revokes_all_sessions(auth_app):
    app_, sender = auth_app
    async with _client(app_) as ac:
        r_reg = await ac.post(
            "/api/v1/auth/register",
            json={"email": "reset-sesiones@example.com", "password": STRONG_A},
        )
        old_refresh = r_reg.cookies.get("refresh_token")
        assert old_refresh
        r_rec = await ac.post(
            "/api/v1/auth/password-recovery",
            json={"email": "reset-sesiones@example.com"},
        )
        assert r_rec.status_code == 202
        token = _extract_token(sender)
        r_reset = await ac.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "new_password": STRONG_B},
        )
        assert r_reset.status_code == 200
        # La sesión anterior murió: la refresh cookie vieja ya no rota.
        async with _client_with_cookie(app_, old_refresh) as ac_old:
            r_old = await ac_old.post("/api/v1/auth/refresh")
        # Y la cuenta sigue viva con la contraseña nueva.
        r_new = await ac.post(
            "/api/v1/auth/login",
            json={"email": "reset-sesiones@example.com", "password": STRONG_B},
        )
    assert r_old.status_code == 401
    assert r_new.status_code == 200


@pytest.mark.asyncio
async def test_reset_pw_derived_from_first_name_422_and_token_not_burned(auth_app):
    """RF-P1-19: contraseña derivada del first_name se rechaza con la identidad
    completa (no desarmada en caracteres), y el token NO se quema: el retry
    con contraseña fuerte en el mismo link debe funcionar."""
    app_, sender = auth_app
    async with _client(app_) as ac:
        r_reg = await ac.post(
            "/api/v1/auth/register",
            json={
                "email": "reset-identidad@example.com",
                "password": STRONG_A,
                "first_name": "Gaspar",
            },
        )
        assert r_reg.status_code == 201, r_reg.text
        r_rec = await ac.post(
            "/api/v1/auth/password-recovery",
            json={"email": "reset-identidad@example.com"},
        )
        assert r_rec.status_code == 202
        token = _extract_token(sender)
        # "gaspar2026" = nombre + año: con la identidad completa marca score 1
        # (debajo del piso 2); el star-expansion en caracteres la dejaba pasar.
        r_weak = await ac.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "new_password": "gaspar2026"},
        )
        assert r_weak.status_code == 422, r_weak.text
        detail = r_weak.json()["detail"]
        assert detail["code"] == "password_too_weak"
        # El link no se quemó: retry con contraseña fuerte en el mismo token.
        r_strong = await ac.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "new_password": STRONG_B},
        )
    assert r_strong.status_code == 200, r_strong.text
