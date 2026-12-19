"""US-SEC-01: there is no credentialless login in any environment.

Replaces the dev-only gate of RF-P1-13: without a password the login answers
422 in dev and prod alike, sets no session and creates no account.
"""

import pytest
from httpx import ASGITransport, AsyncClient

from core.config import settings as app_settings
from data.db import get_db
from data.repositories.sql_user_repository import SQLUserRepository
from domain.models import User
from main import app

LOGIN_PATH = "/api/v1/auth/login"
ENVIRONMENTS = ("dev", "prod")


@pytest.fixture
def auth_app(db_session):
    async def override_get_db():
        async with db_session as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    yield app
    app.dependency_overrides = {}


def _client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="https://test")


@pytest.mark.asyncio
@pytest.mark.parametrize("environment", ENVIRONMENTS)
async def test_login_without_password_does_not_create_the_account(
    auth_app, monkeypatch, db_session, environment
):
    monkeypatch.setattr(app_settings, "ENVIRONMENT", environment)
    async with _client() as ac:
        response = await ac.post(LOGIN_PATH, json={"email": "fresh@example.com"})

    assert response.status_code == 422
    assert "auth_token" not in response.cookies
    async with db_session as session:
        assert (
            await SQLUserRepository(session).get_by_email("fresh@example.com")
            is None
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("environment", ENVIRONMENTS)
async def test_login_without_password_does_not_sign_in_an_existing_account(
    auth_app, monkeypatch, db_session, environment
):
    async with db_session as session:
        await SQLUserRepository(session).save(User(email="known@example.com"))
    monkeypatch.setattr(app_settings, "ENVIRONMENT", environment)
    async with _client() as ac:
        response = await ac.post(LOGIN_PATH, json={"email": "known@example.com"})

    assert response.status_code == 422
    assert "auth_token" not in response.cookies
    assert "refresh_token" not in response.cookies
