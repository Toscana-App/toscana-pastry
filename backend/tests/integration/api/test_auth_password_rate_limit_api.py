"""Per-IP limits on the password routes (US-SEC-04 T3, decided on Dec 19).

Each route has its own bucket, and /me, /refresh and /logout have none, so
normal session traffic never spends the sign-in budget.
"""

import pytest
from httpx import ASGITransport, AsyncClient

from api.v1.auth.router import (
    LOGIN_MAX_PER_HOUR,
    PASSWORD_RECOVERY_MAX_PER_HOUR,
    PASSWORD_RESET_MAX_PER_HOUR,
    REGISTER_MAX_PER_HOUR,
    get_email_sender,
)
from api.v1.rate_limit import RATE_LIMITED_DETAIL
from data.db import get_db
from domain.email import EmailMessage
from main import app

STRONG = "CabraVieja#47tostado"


class _NullSender:
    is_configured = True

    async def send(self, message: EmailMessage) -> None:
        return None


@pytest.fixture
def auth_app(db_session):
    async def override_get_db():
        async with db_session as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_email_sender] = lambda: _NullSender()
    yield app
    app.dependency_overrides = {}


def _client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="https://test")


def _assert_rate_limited(response):
    assert response.status_code == 429
    assert response.json() == {"detail": RATE_LIMITED_DETAIL}
    # RF-P1-21 (#172): every 429 carries Retry-After for the frontend countdown.
    assert int(response.headers["retry-after"]) > 0


@pytest.mark.asyncio
async def test_login_is_limited_per_ip_across_emails(auth_app):
    async with _client() as ac:
        statuses = [
            (
                await ac.post(
                    "/api/v1/auth/login",
                    json={"email": f"nadie{i}@example.com", "password": STRONG},
                )
            ).status_code
            for i in range(LOGIN_MAX_PER_HOUR)
        ]
        blocked = await ac.post(
            "/api/v1/auth/login",
            json={"email": "otro@example.com", "password": STRONG},
        )

    assert set(statuses) == {401}
    _assert_rate_limited(blocked)


@pytest.mark.asyncio
async def test_register_is_limited_per_ip(auth_app):
    async with _client() as ac:
        statuses = [
            (
                await ac.post(
                    "/api/v1/auth/register",
                    json={"email": f"nuevo{i}@example.com", "password": STRONG},
                )
            ).status_code
            for i in range(REGISTER_MAX_PER_HOUR)
        ]
        blocked = await ac.post(
            "/api/v1/auth/register",
            json={"email": "uno-mas@example.com", "password": STRONG},
        )

    assert set(statuses) == {201}
    _assert_rate_limited(blocked)


@pytest.mark.asyncio
async def test_password_recovery_is_limited_per_ip(auth_app):
    async with _client() as ac:
        statuses = [
            (
                await ac.post(
                    "/api/v1/auth/password-recovery",
                    json={"email": f"x{i}@example.com"},
                )
            ).status_code
            for i in range(PASSWORD_RECOVERY_MAX_PER_HOUR)
        ]
        blocked = await ac.post(
            "/api/v1/auth/password-recovery", json={"email": "y@example.com"}
        )

    assert set(statuses) == {202}
    _assert_rate_limited(blocked)


@pytest.mark.asyncio
async def test_password_reset_is_limited_per_ip(auth_app):
    payload = {"token": "token-que-no-existe", "new_password": STRONG}
    async with _client() as ac:
        statuses = [
            (await ac.post("/api/v1/auth/reset-password", json=payload)).status_code
            for _ in range(PASSWORD_RESET_MAX_PER_HOUR)
        ]
        blocked = await ac.post("/api/v1/auth/reset-password", json=payload)

    assert 429 not in statuses
    _assert_rate_limited(blocked)


@pytest.mark.asyncio
async def test_each_password_route_has_its_own_bucket(auth_app):
    async with _client() as ac:
        for i in range(PASSWORD_RECOVERY_MAX_PER_HOUR + 1):
            await ac.post(
                "/api/v1/auth/password-recovery", json={"email": f"z{i}@example.com"}
            )
        register = await ac.post(
            "/api/v1/auth/register",
            json={"email": "aparte@example.com", "password": STRONG},
        )

    assert register.status_code == 201


@pytest.mark.asyncio
async def test_session_routes_have_no_limit(auth_app):
    async with _client() as ac:
        me = [(await ac.get("/api/v1/auth/me")).status_code for _ in range(40)]
        refresh = [
            (await ac.post("/api/v1/auth/refresh")).status_code for _ in range(40)
        ]
        logout = [
            (await ac.post("/api/v1/auth/logout")).status_code for _ in range(40)
        ]

    assert set(me) == {401}
    assert set(refresh) == {401}
    assert set(logout) == {204}
