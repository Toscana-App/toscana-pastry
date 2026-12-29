import datetime

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import update

from data.db import get_db
from data.models import RefreshTokenORM
from data.repositories.sql_refresh_token_repository import SQLRefreshTokenRepository
from data.repositories.sql_user_repository import SQLUserRepository
from domain.auth.logic import decode_refresh_token
from main import app
from session_support import login_as


@pytest.mark.asyncio
async def test_health():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        response = await ac.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "healthy"}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload",
    [
        {"email": "admin@example.com"},
        {"google_id": "any-google-id"},
        {"email": "admin@example.com", "google_id": "any-google-id"},
        {},
    ],
)
async def test_login_without_password_never_creates_a_session(db_session, payload):
    async def override_get_db():
        async with db_session as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="https://test"
        ) as ac:
            response = await ac.post("/api/v1/auth/login", json=payload)
    finally:
        app.dependency_overrides = {}

    assert response.status_code == 422
    assert "auth_token" not in response.cookies
    assert "refresh_token" not in response.cookies


@pytest.mark.asyncio
async def test_me_unauthorized(db_session):
    async def override_get_db():
        async with db_session as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            response = await ac.get("/api/v1/auth/me")
            assert response.status_code == 401
    finally:
        app.dependency_overrides = {}


REFRESH_PATH = "/api/v1/auth"


@pytest.fixture
def auth_app(db_session):
    async def override_get_db():
        async with db_session as session:
            yield session

    async def get_user_repo_for_test():
        async with db_session as session:
            yield SQLUserRepository(session)

    from api.v1.auth.dependencies import get_user_repository

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_user_repository] = get_user_repo_for_test
    yield app
    app.dependency_overrides = {}


def _client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="https://test")


def _set_cookies(response) -> dict[str, str]:
    return {
        header.split("=", 1)[0]: header
        for header in response.headers.get_list("set-cookie")
    }


async def _login(ac):
    return await login_as(ac, email="test@example.com")


@pytest.mark.asyncio
async def test_refresh_sets_hardened_session_cookies(auth_app):
    async with _client() as ac:
        await _login(ac)
        response = await ac.post("/api/v1/auth/refresh")

    assert response.status_code == 204
    assert response.content == b""
    cookies = _set_cookies(response)
    for name in ("auth_token", "refresh_token"):
        header = cookies[name].lower()
        assert "httponly" in header
        assert "secure" in header
        assert "samesite=strict" in header
    assert "path=/;" in cookies["auth_token"].lower() + ";"
    assert f"path={REFRESH_PATH}".lower() in cookies["refresh_token"].lower()


@pytest.mark.asyncio
async def test_me_authenticated_with_access_cookie(auth_app):
    async with _client() as ac:
        await _login(ac)
        response = await ac.get("/api/v1/auth/me")

    assert response.status_code == 200
    assert response.json()["email"] == "test@example.com"


@pytest.mark.asyncio
async def test_me_still_accepts_bearer_header(auth_app):
    async with _client() as ac:
        tokens = await _login(ac)
        ac.cookies.clear()
        response = await ac.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {tokens.access_token}"},
        )

    assert response.status_code == 200


@pytest.mark.asyncio
async def test_refresh_rotates_both_cookies(auth_app):
    async with _client() as ac:
        await _login(ac)
        old_refresh = ac.cookies.get("refresh_token", path=REFRESH_PATH)
        response = await ac.post("/api/v1/auth/refresh")
        new_refresh = ac.cookies.get("refresh_token", path=REFRESH_PATH)
        me = await ac.get("/api/v1/auth/me")

    assert response.status_code == 204
    assert set(_set_cookies(response)) == {"auth_token", "refresh_token"}
    assert new_refresh != old_refresh
    assert me.status_code == 200


async def _age_consumed_record(db_session, token: str, seconds: int) -> None:
    jti = decode_refresh_token(token)["jti"]
    await db_session.execute(
        update(RefreshTokenORM)
        .where(RefreshTokenORM.jti == jti)
        .values(
            revoked_at=datetime.datetime.now(datetime.UTC)
            - datetime.timedelta(seconds=seconds)
        )
    )
    await db_session.commit()


async def _expire_record(db_session, token: str) -> None:
    jti = decode_refresh_token(token)["jti"]
    await db_session.execute(
        update(RefreshTokenORM)
        .where(RefreshTokenORM.jti == jti)
        .values(
            expires_at=datetime.datetime.now(datetime.UTC)
            - datetime.timedelta(seconds=1)
        )
    )
    await db_session.commit()


@pytest.mark.asyncio
async def test_retry_with_previous_token_inside_grace_window_returns_successor(
    auth_app,
):
    async with _client() as ac:
        await _login(ac)
        stolen = ac.cookies.get("refresh_token", path=REFRESH_PATH)
        assert (await ac.post("/api/v1/auth/refresh")).status_code == 204
        legit = ac.cookies.get("refresh_token", path=REFRESH_PATH)

        ac.cookies.clear()
        reuse = await ac.post("/api/v1/auth/refresh", cookies={"refresh_token": stolen})
        retried = ac.cookies.get("refresh_token", path=REFRESH_PATH)
        ac.cookies.clear()
        after = await ac.post("/api/v1/auth/refresh", cookies={"refresh_token": legit})

    assert reuse.status_code == 204
    assert decode_refresh_token(retried)["jti"] == decode_refresh_token(legit)["jti"]
    assert after.status_code == 204


@pytest.mark.asyncio
async def test_reusing_rotated_refresh_token_revokes_the_family(auth_app, db_session):
    async with _client() as ac:
        await _login(ac)
        stolen = ac.cookies.get("refresh_token", path=REFRESH_PATH)
        assert (await ac.post("/api/v1/auth/refresh")).status_code == 204
        legit = ac.cookies.get("refresh_token", path=REFRESH_PATH)

        await _age_consumed_record(db_session, stolen, seconds=31)

        ac.cookies.clear()
        reuse = await ac.post("/api/v1/auth/refresh", cookies={"refresh_token": stolen})
        ac.cookies.clear()
        after = await ac.post("/api/v1/auth/refresh", cookies={"refresh_token": legit})

    assert reuse.status_code == 401
    assert after.status_code == 401


@pytest.mark.asyncio
async def test_expired_token_is_rejected_without_revoking_family(auth_app, db_session):
    async with _client() as ac:
        await _login(ac)
        assert (await ac.post("/api/v1/auth/refresh")).status_code == 204
        legit = ac.cookies.get("refresh_token", path=REFRESH_PATH)

        await _expire_record(db_session, legit)

        ac.cookies.clear()
        expired = await ac.post(
            "/api/v1/auth/refresh", cookies={"refresh_token": legit}
        )

    assert expired.status_code == 401
    record = await SQLRefreshTokenRepository(db_session).get(
        decode_refresh_token(legit)["jti"]
    )
    assert record.revoked_at is None


@pytest.mark.asyncio
async def test_refresh_without_or_with_invalid_cookie_is_401(auth_app):
    async with _client() as ac:
        missing = await ac.post("/api/v1/auth/refresh")
        invalid = await ac.post(
            "/api/v1/auth/refresh", cookies={"refresh_token": "invalid_token"}
        )

    assert missing.status_code == 401
    assert invalid.status_code == 401


@pytest.mark.asyncio
async def test_logout_revokes_session_and_clears_cookies(auth_app):
    async with _client() as ac:
        await _login(ac)
        refresh = ac.cookies.get("refresh_token", path=REFRESH_PATH)
        response = await ac.post("/api/v1/auth/logout")
        ac.cookies.clear()
        after = await ac.post(
            "/api/v1/auth/refresh", cookies={"refresh_token": refresh}
        )

    assert response.status_code == 204
    cleared = _set_cookies(response)
    assert set(cleared) == {"auth_token", "refresh_token"}
    assert all("max-age=0" in h.lower() for h in cleared.values())
    assert after.status_code == 401


@pytest.mark.asyncio
async def test_logout_without_session_is_204(auth_app):
    async with _client() as ac:
        response = await ac.post("/api/v1/auth/logout")

    assert response.status_code == 204
