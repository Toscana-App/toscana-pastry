"""Contrato 422 password_too_weak (RF-P1-19, spec odd/tasks/password-strength-zxcvbn.md).

Cubre register + reset-password con el piso de servidor zxcvbn:
- 422 con code/message/suggestions;
- sin fuga de existencia (pw débil + email conocido → 422, no 400);
- reset: token no se quema con pw débil; pw débil + token inválido → 422 (no 400);
- login NUNCA valida fortaleza (cuentas legacy débiles siguen entrando).
"""

import re

import pytest
from httpx import ASGITransport, AsyncClient

from api.v1.auth.router import get_email_sender, get_user_repository
from data.db import get_db
from data.repositories.sql_user_repository import SQLUserRepository
from domain.auth.passwords import hash_password
from domain.email import EmailMessage
from domain.models import User, UserRole
from main import app

WEAK_8 = "password1"  # 9 chars, score 0 → pasa longitud, cae en zxcvbn
WEAK_8B = "12345678"  # 8 chars, score 0
STRONG_A = "MiGata2026"  # score 3
STRONG_B = "CabraVieja#47tostado"  # score 4

TOKEN_RE = re.compile(r"token=([A-Za-z0-9_\-]+)")


class _CapturingSender:
    """Doble de EmailSender que captura en vez de enviar (sin red)."""

    is_configured = True

    def __init__(self) -> None:
        self.sent: list[EmailMessage] = []

    async def send(self, message: EmailMessage) -> None:
        self.sent.append(message)


@pytest.fixture
def strength_app(db_session):
    sender = _CapturingSender()

    async def override_get_db():
        async with db_session as session:
            yield session

    async def get_user_repo_for_test():
        async with db_session as session:
            yield SQLUserRepository(session)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_user_repository] = get_user_repo_for_test
    app.dependency_overrides[get_email_sender] = lambda: sender
    yield app, sender
    app.dependency_overrides = {}


def _client(app_):
    return AsyncClient(transport=ASGITransport(app=app_), base_url="https://test")


def _extract_token(sender: _CapturingSender) -> str:
    assert len(sender.sent) == 1
    match = TOKEN_RE.search(sender.sent[0].html)
    assert match, f"token no encontrado en el email: {sender.sent[0].html[:200]}"
    return match.group(1)


def _weak_detail(response) -> dict:
    body = response.json()
    detail = body["detail"]
    assert isinstance(detail, dict)
    assert detail["code"] == "password_too_weak"
    assert detail["message"]
    assert detail["suggestions"]
    return detail


# --- register --------------------------------------------------------------


@pytest.mark.asyncio
async def test_register_weak_password_422_with_suggestions(strength_app):
    app_, _ = strength_app
    async with _client(app_) as ac:
        r = await ac.post(
            "/api/v1/auth/register",
            json={"email": "nueva@example.com", "password": WEAK_8},
        )
    assert r.status_code == 422
    _weak_detail(r)


@pytest.mark.asyncio
async def test_register_weak_password_does_not_create_account(strength_app):
    app_, _ = strength_app
    async with _client(app_) as ac:
        r1 = await ac.post(
            "/api/v1/auth/register",
            json={"email": "nueva2@example.com", "password": WEAK_8B},
        )
        assert r1.status_code == 422
        # La cuenta NO quedó creada: con una fuerte pasa 201.
        r2 = await ac.post(
            "/api/v1/auth/register",
            json={"email": "nueva2@example.com", "password": STRONG_A},
        )
    assert r2.status_code == 201


@pytest.mark.asyncio
async def test_register_weak_password_known_email_no_enumeration(strength_app):
    app_, _ = strength_app
    async with _client(app_) as ac:
        r0 = await ac.post(
            "/api/v1/auth/register",
            json={"email": "existe@example.com", "password": STRONG_A},
        )
        assert r0.status_code == 201
        r = await ac.post(
            "/api/v1/auth/register",
            json={"email": "existe@example.com", "password": WEAK_8},
        )
    # Email duplicado + pw débil: 422 de fortaleza (NO 400 email_already) —
    # la fortaleza se evalúa antes que la duplicidad (spec D6).
    assert r.status_code == 422
    _weak_detail(r)


@pytest.mark.asyncio
async def test_register_strong_password_201(strength_app):
    app_, _ = strength_app
    async with _client(app_) as ac:
        r = await ac.post(
            "/api/v1/auth/register",
            json={
                "email": "fuerte@example.com",
                "password": STRONG_B,
                "first_name": "Gaspar",
            },
        )
    assert r.status_code == 201
    assert r.json()["email"] == "fuerte@example.com"


@pytest.mark.asyncio
async def test_register_short_password_422_length(strength_app):
    app_, _ = strength_app
    async with _client(app_) as ac:
        r = await ac.post(
            "/api/v1/auth/register",
            json={"email": "corta@example.com", "password": "1234567"},
        )
    assert r.status_code == 422
    # 7 chars: la schema (min_length=8) lo corta antes que el handler —
    # 422 de validación de pydantic (lista de errores).
    detail = r.json()["detail"]
    assert isinstance(detail, list)
    assert any(e["type"] == "string_too_short" for e in detail)


# --- reset-password ---------------------------------------------------------


@pytest.mark.asyncio
async def _register_and_get_recovery_token(
    app_, sender, email: str, pw: str = STRONG_A
) -> str:
    async with _client(app_) as ac:
        r0 = await ac.post(
            "/api/v1/auth/register", json={"email": email, "password": pw}
        )
        assert r0.status_code == 201, r0.text
        sender.sent.clear()
        r1 = await ac.post("/api/v1/auth/password-recovery", json={"email": email})
    assert r1.status_code == 202, r1.text
    return _extract_token(sender)


@pytest.mark.asyncio
async def test_reset_weak_password_422_and_token_survives(strength_app):
    app_, sender = strength_app
    token = await _register_and_get_recovery_token(app_, sender, "reset1@example.com")
    async with _client(app_) as ac:
        r1 = await ac.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "new_password": WEAK_8},
        )
        assert r1.status_code == 422
        _weak_detail(r1)
        # El token NO se quemó: con una fuerte el mismo link sirve (spec D6/ODD).
        r2 = await ac.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "new_password": STRONG_B},
        )
    assert r2.status_code == 200
    assert r2.json() == {"reset": True}


@pytest.mark.asyncio
async def test_reset_weak_password_invalid_token_422_not_400(strength_app):
    app_, _ = strength_app
    async with _client(app_) as ac:
        r = await ac.post(
            "/api/v1/auth/reset-password",
            json={"token": "token-que-no-existe-000", "new_password": WEAK_8B},
        )
    # Sin token válido no hay contexto de identidad: igual 422 de fortaleza,
    # nunca 400 invalid_token (no filtra validez de token por fortaleza).
    assert r.status_code == 422
    _weak_detail(r)


@pytest.mark.asyncio
async def test_reset_strong_password_invalid_token_400(strength_app):
    app_, _ = strength_app
    async with _client(app_) as ac:
        r = await ac.post(
            "/api/v1/auth/reset-password",
            json={"token": "token-que-no-existe-001", "new_password": STRONG_B},
        )
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "invalid_token"


@pytest.mark.asyncio
async def test_reset_strong_password_full_flow(strength_app):
    app_, sender = strength_app
    token = await _register_and_get_recovery_token(app_, sender, "reset2@example.com")
    async with _client(app_) as ac:
        r1 = await ac.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "new_password": STRONG_B},
        )
        assert r1.status_code == 200
        # El token fue de un solo uso: reutilizarlo → 400.
        r2 = await ac.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "new_password": STRONG_A},
        )
        assert r2.status_code == 400
        # La contraseña nueva funciona en login.
        r3 = await ac.post(
            "/api/v1/auth/login",
            json={"email": "reset2@example.com", "password": STRONG_B},
        )
    assert r3.status_code == 200


# --- login nunca valida fortaleza ------------------------------------------


@pytest.mark.asyncio
async def test_login_does_not_check_strength_for_legacy_accounts(
    strength_app, db_session
):
    app_, _ = strength_app
    # Cuenta legacy (pre-feature) con contraseña débil: sigue pudiendo entrar.
    async with db_session as session:
        repo = SQLUserRepository(session)
        user = User(
            email="legacy@example.com",
            role=UserRole.CUSTOMER,
            password_hash=hash_password(WEAK_8),
        )
        await repo.save(user)
    async with _client(app_) as ac:
        r = await ac.post(
            "/api/v1/auth/login",
            json={"email": "legacy@example.com", "password": WEAK_8},
        )
    assert r.status_code == 200
