import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from api.v1.profile.router import get_user_repository
from data.db import get_db
from data.repositories.sql_user_repository import SQLUserRepository
from main import app
from session_support import login_as

PROFILE_PATH = "/api/v1/profile"


@pytest_asyncio.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session

    async def override_get_user_repository():
        yield SQLUserRepository(db_session)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_user_repository] = override_get_user_repository
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac
    finally:
        app.dependency_overrides = {}


async def _auth(client: AsyncClient, email: str) -> dict[str, str]:
    tokens = await login_as(client, email=email)
    return {"Authorization": f"Bearer {tokens.access_token}"}


@pytest.mark.asyncio
async def test_d1_get_profile_new_user_returns_nulls(client):
    headers = await _auth(client, "profile-d1@example.com")
    response = await client.get(PROFILE_PATH, headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["first_name"] is None
    assert body["last_name"] is None
    assert body["birthdate"] is None
    assert body["phone"] is None
    assert body["onboarding_complete"] is False


@pytest.mark.asyncio
async def test_d2_patch_profile_persists_and_completes(client):
    headers = await _auth(client, "profile-d2@example.com")
    response = await client.patch(
        PROFILE_PATH,
        json={
            "first_name": "María",
            "last_name": "González",
            "birthdate": "1990-05-14",
            "phone": "3574123456",
        },
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["first_name"] == "María"
    assert body["last_name"] == "González"
    assert body["birthdate"] == "1990-05-14"
    assert body["phone"] == "+" + "543574123456"
    assert body["onboarding_complete"] is True
    fetched = await client.get(PROFILE_PATH, headers=headers)
    assert fetched.json()["onboarding_complete"] is True


@pytest.mark.asyncio
async def test_d3_patch_phone_too_short_returns_422(client):
    headers = await _auth(client, "profile-d3@example.com")
    response = await client.patch(PROFILE_PATH, json={"phone": "12"}, headers=headers)
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_d4_patch_empty_first_name_returns_422(client):
    headers = await _auth(client, "profile-d4@example.com")
    response = await client.patch(
        PROFILE_PATH, json={"first_name": ""}, headers=headers
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_d5_patch_first_name_too_long_returns_422(client):
    headers = await _auth(client, "profile-d5@example.com")
    response = await client.patch(
        PROFILE_PATH, json={"first_name": "x" * 61}, headers=headers
    )
    assert response.status_code == 422


@pytest.mark.asyncio
@pytest.mark.asyncio
async def test_d6_patch_phone_is_normalized(client):
    headers = await _auth(client, "profile-d6@example.com")
    # Se normaliza a E.164 (misma normalización del checkout).
    response = await client.patch(
        PROFILE_PATH, json={"phone": "3571 499595"}, headers=headers
    )
    assert response.status_code == 200
    assert response.json()["phone"] == "+" + "543571499595"
    fetched = await client.get(PROFILE_PATH, headers=headers)
    assert fetched.json()["phone"] == "+" + "543571499595"


async def test_d7_patch_last_name_keeps_first_name(client):
    headers = await _auth(client, "profile-d7@example.com")
    await client.patch(
        PROFILE_PATH,
        json={"first_name": "María"},
        headers=headers,
    )
    response = await client.patch(
        PROFILE_PATH, json={"last_name": "Pérez"}, headers=headers
    )
    assert response.status_code == 200
    body = response.json()
    assert body["first_name"] == "María"
    assert body["last_name"] == "Pérez"


@pytest.mark.asyncio
async def test_d8_endpoints_require_session(client):
    assert (await client.get(PROFILE_PATH)).status_code == 401
    assert (
        await client.patch(PROFILE_PATH, json={"first_name": "X"})
    ).status_code == 401


@pytest.mark.asyncio
async def test_d9_patch_invalid_calendar_birthdate_returns_422(client):
    headers = await _auth(client, "profile-d9@example.com")
    response = await client.patch(
        PROFILE_PATH, json={"birthdate": "2024-02-30"}, headers=headers
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_d10_patch_future_birthdate_returns_422(client):
    headers = await _auth(client, "profile-d10@example.com")
    response = await client.patch(
        PROFILE_PATH, json={"birthdate": "2027-06-01"}, headers=headers
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_d11_patch_birthdate_before_1900_returns_422(client):
    headers = await _auth(client, "profile-d11@example.com")
    response = await client.patch(
        PROFILE_PATH, json={"birthdate": "1899-12-31"}, headers=headers
    )
    assert response.status_code == 422


# ─── US-MAIL-01 T8: order status emails preference ───────────────────────


async def test_order_status_emails_is_on_by_default(client):
    headers = await _auth(client, "mails@example.com")
    body = (await client.get("/api/v1/profile", headers=headers)).json()
    assert body["order_status_emails"] is True


async def test_patch_turns_order_status_emails_off_and_keeps_the_rest(client):
    headers = await _auth(client, "mails-off@example.com")
    await client.patch("/api/v1/profile", json={"first_name": "Ana"}, headers=headers)

    response = await client.patch(
        "/api/v1/profile", json={"order_status_emails": False}, headers=headers
    )

    assert response.status_code == 200
    assert response.json()["order_status_emails"] is False
    assert response.json()["first_name"] == "Ana"
    again = (await client.get("/api/v1/profile", headers=headers)).json()
    assert again["order_status_emails"] is False


async def test_order_status_emails_must_be_a_boolean(client):
    headers = await _auth(client, "mails-bad@example.com")
    response = await client.patch(
        "/api/v1/profile", json={"order_status_emails": "no"}, headers=headers
    )
    assert response.status_code == 422


async def test_profile_patch_still_rejects_extra_fields(client):
    headers = await _auth(client, "mails-extra@example.com")
    response = await client.patch(
        "/api/v1/profile", json={"order_emails": False}, headers=headers
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_patch_writes_only_the_fields_it_sends(client, db_session):
    """Review of #268: a PATCH of the name must not undo an unsubscribe that
    landed between reading the user and saving it."""
    from sqlalchemy.ext.asyncio import AsyncSession

    from domain.use_cases import UpdateUserProfile

    await _auth(client, "profile-race@example.com")
    repo = SQLUserRepository(db_session)
    user = await repo.get_by_email("profile-race@example.com")
    original_get = repo.get_by_id

    async def read_then_unsubscribe(user_id):
        read = await original_get(user_id)
        # The unsubscribe link, as another request with its own session.
        async with AsyncSession(db_session.bind) as other:
            await SQLUserRepository(other).set_order_status_emails(user_id, False)
        # This session no longer holds the row, as after a commit elsewhere.
        db_session.expunge_all()
        return read

    repo.get_by_id = read_then_unsubscribe  # type: ignore[method-assign]
    await UpdateUserProfile(repo).execute(user.id, first_name="Ana")

    db_session.expunge_all()
    stored = await SQLUserRepository(db_session).get_by_id(user.id)
    assert stored.first_name == "Ana"
    assert stored.order_status_emails is False
