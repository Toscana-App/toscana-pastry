import pytest
from httpx import ASGITransport, AsyncClient

import domain.auth.google as google_domain
from core.config import settings as app_settings
from data.db import get_db
from data.repositories.sql_user_repository import SQLUserRepository
from domain.models import User, UserRole
from main import app
from api.v1.auth.cookies import GOOGLE_PREAUTH_COOKIE
from api.v1.auth.google import GOOGLE_SIGNIN_FAILED_DETAIL

NONCE_PATH = "/api/v1/auth/google/nonce"
SIGNIN_PATH = "/api/v1/auth/google/signin"
LINK_PATH = "/api/v1/auth/google/link"

SAME_ORIGIN = {"sec-fetch-site": "same-origin"}
CROSS_SITE = {"sec-fetch-site": "cross-site", "origin": "https://evil.example"}

LOCAL_EMAIL = "user@gmail.com"
GOOGLE_SUB = "google-sub-1"


@pytest.fixture
def google_config(monkeypatch):
    monkeypatch.setattr(app_settings, "GOOGLE_CLIENT_ID", "test-client-id")
    monkeypatch.setattr(app_settings, "GOOGLE_AUTO_CREATE", True)


class _FakeVerify:

    def __init__(self, payload=None, exc=None):
        self.payload = payload
        self.exc = exc
        self.calls = 0

    def __call__(self, credential, transport, client_id):
        self.calls += 1
        if self.exc is not None:
            raise self.exc
        assert self.payload is not None
        return dict(self.payload)


def _payload(nonce, email=LOCAL_EMAIL, sub=GOOGLE_SUB, email_verified=True):
    return {
        "sub": sub,
        "email": email,
        "email_verified": email_verified,
        "aud": "test-client-id",
        "nonce": nonce,
    }


@pytest.fixture
def link_app(db_session, google_config):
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


async def _fetch_nonce(ac) -> str:
    response = await ac.get(NONCE_PATH, headers=SAME_ORIGIN)
    assert response.status_code == 200
    return response.json()["nonce"]


async def _login_local(ac, email=LOCAL_EMAIL) -> None:
    response = await ac.post("/api/v1/auth/login", json={"email": email})
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_link_without_session_is_401(link_app, monkeypatch):
    verify = _FakeVerify(payload=_payload("n"))
    monkeypatch.setattr(google_domain, "verify_oauth2_token", verify)
    async with _client() as ac:
        nonce = await _fetch_nonce(ac)
        verify.payload = _payload(nonce)
        response = await ac.post(
            LINK_PATH, json={"credential": "***"}, headers=SAME_ORIGIN
        )

    assert response.status_code == 401
    assert verify.calls == 0


@pytest.mark.asyncio
async def test_link_happy_path_links_and_signin_no_longer_conflicts(
    link_app, monkeypatch, db_session
):
    verify = _FakeVerify(payload=None)
    monkeypatch.setattr(google_domain, "verify_oauth2_token", verify)
    async with _client() as ac:
        await _login_local(ac)
        nonce = await _fetch_nonce(ac)
        verify.payload = _payload(nonce)
        link = await ac.post(
            LINK_PATH, json={"credential": "***"}, headers=SAME_ORIGIN
        )
        nonce2 = await _fetch_nonce(ac)
        verify.payload = _payload(nonce2)
        signin = await ac.post(
            SIGNIN_PATH, json={"credential": "***"}, headers=SAME_ORIGIN
        )

    assert link.status_code == 200
    body = link.json()
    assert body["state"] == "linked"
    assert body["google_id"] == GOOGLE_SUB
    assert body["email"] == LOCAL_EMAIL
    assert body["user_id"]
    assert signin.status_code == 200
    assert signin.json()["state"] == "signed_in"

    async with db_session as session:
        user = await SQLUserRepository(session).get_by_email(LOCAL_EMAIL)
    assert user is not None
    assert user.google_id == GOOGLE_SUB


@pytest.mark.asyncio
async def test_link_email_mismatch_is_403_and_not_linked(
    link_app, monkeypatch, db_session
):
    verify = _FakeVerify(payload=None)
    monkeypatch.setattr(google_domain, "verify_oauth2_token", verify)
    async with _client() as ac:
        await _login_local(ac)
        nonce = await _fetch_nonce(ac)
        verify.payload = _payload(nonce, email="other@gmail.com")
        response = await ac.post(
            LINK_PATH, json={"credential": "***"}, headers=SAME_ORIGIN
        )

    assert response.status_code == 403
    assert "no coincide" in response.json()["detail"]
    async with db_session as session:
        user = await SQLUserRepository(session).get_by_email(LOCAL_EMAIL)
    assert user.google_id is None


@pytest.mark.asyncio
async def test_link_already_linked_same_google_id_is_idempotent(
    link_app, monkeypatch, db_session
):
    async with db_session as session:
        await SQLUserRepository(session).save(
            User(email=LOCAL_EMAIL, google_id=GOOGLE_SUB)
        )
    verify = _FakeVerify(payload=None)
    monkeypatch.setattr(google_domain, "verify_oauth2_token", verify)
    async with _client() as ac:
        await _login_local(ac)
        nonce = await _fetch_nonce(ac)
        verify.payload = _payload(nonce)
        response = await ac.post(
            LINK_PATH, json={"credential": "***"}, headers=SAME_ORIGIN
        )

    assert response.status_code == 200
    assert response.json()["state"] == "linked"


@pytest.mark.asyncio
async def test_link_already_linked_different_google_id_is_409(
    link_app, monkeypatch, db_session
):
    async with db_session as session:
        await SQLUserRepository(session).save(
            User(email=LOCAL_EMAIL, google_id="google-old-sub")
        )
    verify = _FakeVerify(payload=None)
    monkeypatch.setattr(google_domain, "verify_oauth2_token", verify)
    async with _client() as ac:
        await _login_local(ac)
        nonce = await _fetch_nonce(ac)
        verify.payload = _payload(nonce)
        response = await ac.post(
            LINK_PATH, json={"credential": "***"}, headers=SAME_ORIGIN
        )

    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["state"] == "already_linked"
    async with db_session as session:
        user = await SQLUserRepository(session).get_by_email(LOCAL_EMAIL)
    assert user.google_id == "google-old-sub"


@pytest.mark.asyncio
async def test_link_google_id_taken_by_other_user_is_409(
    link_app, monkeypatch, db_session
):
    async with db_session as session:
        await SQLUserRepository(session).save(
            User(email="other@example.com", google_id=GOOGLE_SUB)
        )
        await SQLUserRepository(session).save(User(email=LOCAL_EMAIL))
    verify = _FakeVerify(payload=None)
    monkeypatch.setattr(google_domain, "verify_oauth2_token", verify)
    async with _client() as ac:
        await _login_local(ac)
        nonce = await _fetch_nonce(ac)
        verify.payload = _payload(nonce)
        response = await ac.post(
            LINK_PATH, json={"credential": "***"}, headers=SAME_ORIGIN
        )

    assert response.status_code == 409
    assert response.json()["detail"]["state"] == "already_linked"
    async with db_session as session:
        user = await SQLUserRepository(session).get_by_email(LOCAL_EMAIL)
    assert user.google_id is None


@pytest.mark.asyncio
async def test_link_cross_site_is_403_before_any_verification(
    link_app, monkeypatch
):
    verify = _FakeVerify(payload=_payload("n"))
    monkeypatch.setattr(google_domain, "verify_oauth2_token", verify)
    async with _client() as ac:
        await _login_local(ac)
        ac.cookies.set(GOOGLE_PREAUTH_COOKIE, "anything")
        response = await ac.post(
            LINK_PATH, json={"credential": "***"}, headers=CROSS_SITE
        )

    assert response.status_code == 403
    assert verify.calls == 0


@pytest.mark.asyncio
async def test_link_invalid_token_is_401(link_app, monkeypatch):
    verify = _FakeVerify(exc=ValueError("Invalid JWT signature"))
    monkeypatch.setattr(google_domain, "verify_oauth2_token", verify)
    async with _client() as ac:
        await _login_local(ac)
        nonce = await _fetch_nonce(ac)
        response = await ac.post(
            LINK_PATH, json={"credential": "***"}, headers=SAME_ORIGIN
        )

    assert response.status_code == 401
    # US-SEC-13: one generic Spanish answer; google-auth's text stays in the log.
    assert response.json()["detail"] == GOOGLE_SIGNIN_FAILED_DETAIL
    assert "invalid" not in response.text.lower()


@pytest.mark.asyncio
async def test_link_unverified_email_is_401(link_app, monkeypatch):
    verify = _FakeVerify(payload=None)
    monkeypatch.setattr(google_domain, "verify_oauth2_token", verify)
    async with _client() as ac:
        await _login_local(ac)
        nonce = await _fetch_nonce(ac)
        verify.payload = _payload(nonce, email_verified=False)
        response = await ac.post(
            LINK_PATH, json={"credential": "***"}, headers=SAME_ORIGIN
        )

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_link_replay_with_same_cookie_is_401(link_app, monkeypatch):
    verify = _FakeVerify(payload=None)
    monkeypatch.setattr(google_domain, "verify_oauth2_token", verify)
    async with _client() as ac:
        await _login_local(ac)
        nonce = await _fetch_nonce(ac)
        verify.payload = _payload(nonce)
        first = await ac.post(
            LINK_PATH, json={"credential": "***"}, headers=SAME_ORIGIN
        )
        second = await ac.post(
            LINK_PATH, json={"credential": "***"}, headers=SAME_ORIGIN
        )

    assert first.status_code == 200
    assert second.status_code == 401
    assert second.json()["detail"] == GOOGLE_SIGNIN_FAILED_DETAIL
    assert "nonce" not in second.text.lower()


@pytest.mark.asyncio
async def test_link_not_configured_is_404(link_app, monkeypatch):
    monkeypatch.setattr(app_settings, "GOOGLE_CLIENT_ID", "")
    async with _client() as ac:
        await _login_local(ac)
        response = await ac.post(
            LINK_PATH, json={"credential": "***"}, headers=SAME_ORIGIN
        )

    assert response.status_code == 404
