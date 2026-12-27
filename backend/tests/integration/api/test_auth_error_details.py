"""Auth errors say the same thing whatever went wrong (US-SEC-13, security.md §6)."""

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from api.v1.auth.cookies import ACCESS_COOKIE
from api.v1.dependencies import (
    FORBIDDEN_DETAIL,
    INVALID_SESSION_DETAIL,
    get_current_user,
)
from data.db import get_db
from domain.auth.logic import create_access_token
from domain.models import User, UserRole
from main import app

ME_PATH = "/api/v1/auth/me"
CART_PATH = "/api/v1/cart"
ADMIN_ONLY_PATH = "/api/v1/tenant/settings"


@pytest.fixture
def db_app(db_session):
    async def override_get_db():
        async with db_session as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield
    finally:
        app.dependency_overrides = {}


def _client(cookies: "dict[str, str] | None" = None) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", cookies=cookies
    )


def _cookie_cases() -> "list[pytest.param]":
    return [
        pytest.param(None, id="no-token"),
        pytest.param({ACCESS_COOKIE: "not-a-jwt"}, id="broken-token"),
        pytest.param({ACCESS_COOKIE: create_access_token({})}, id="missing-sub"),
        pytest.param(
            {ACCESS_COOKIE: create_access_token({"sub": str(uuid.uuid4())})},
            id="unknown-user",
        ),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("cookies", _cookie_cases())
async def test_every_401_has_the_same_detail(db_app, cookies):
    async with _client(cookies) as ac:
        response = await ac.get(ME_PATH)

    assert response.status_code == 401
    assert response.json() == {"detail": INVALID_SESSION_DETAIL}


@pytest.mark.asyncio
async def test_role_guard_403_does_not_name_the_roles():
    admin = User(email="admin@example.com", role=UserRole.ADMIN)
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        async with _client() as ac:
            response = await ac.get(CART_PATH)
    finally:
        app.dependency_overrides = {}

    assert response.status_code == 403
    assert response.json() == {"detail": FORBIDDEN_DETAIL}
    for role in UserRole:
        assert role.value not in response.text


@pytest.mark.asyncio
async def test_admin_guard_403_uses_the_generic_detail():
    customer = User(email="cliente@example.com", role=UserRole.CUSTOMER)
    app.dependency_overrides[get_current_user] = lambda: customer
    try:
        async with _client() as ac:
            response = await ac.get(ADMIN_ONLY_PATH)
    finally:
        app.dependency_overrides = {}

    assert response.status_code == 403
    assert response.json() == {"detail": FORBIDDEN_DETAIL}
