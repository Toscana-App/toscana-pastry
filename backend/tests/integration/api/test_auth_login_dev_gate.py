import pytest
from httpx import ASGITransport, AsyncClient

from core.config import settings as app_settings
from data.db import get_db
from data.repositories.sql_user_repository import SQLUserRepository
from domain.models import User
from main import app

LOGIN_PATH = "/api/v1/auth/login"


@pytest.fixture
def auth_app(db_session):
    async def override_get_db():
        async with db_session as session:
            yield session

    async def get_user_repo_for_test():
        async with db_session as session:
            yield SQLUserRepository(session)

    from api.v1.auth.router import get_user_repository

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_user_repository] = get_user_repo_for_test
    yield app
    app.dependency_overrides = {}


def _client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="https://test")


@pytest.mark.asyncio
async def test_login_in_prod_mode_is_404_for_unknown_email(
    auth_app, monkeypatch, db_session
):
    monkeypatch.setattr(app_settings, "ENVIRONMENT", "prod")
    async with _client() as ac:
        response = await ac.post(
            LOGIN_PATH, json={"email": "fresh@example.com"}
        )

    assert response.status_code == 404
    async with db_session as session:
        assert (
            await SQLUserRepository(session).get_by_email("fresh@example.com")
            is None
        )


@pytest.mark.asyncio
async def test_login_in_prod_mode_is_404_for_existing_account(
    auth_app, monkeypatch, db_session
):
    async with db_session as session:
        await SQLUserRepository(session).save(User(email="known@example.com"))
    monkeypatch.setattr(app_settings, "ENVIRONMENT", "prod")
    async with _client() as ac:
        response = await ac.post(LOGIN_PATH, json={"email": "known@example.com"})

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_login_in_dev_mode_still_auto_creates(auth_app, monkeypatch, db_session):
    monkeypatch.setattr(app_settings, "ENVIRONMENT", "dev")
    async with _client() as ac:
        response = await ac.post(LOGIN_PATH, json={"email": "dev@example.com"})

    assert response.status_code == 200
    async with db_session as session:
        assert (
            await SQLUserRepository(session).get_by_email("dev@example.com")
            is not None
        )
