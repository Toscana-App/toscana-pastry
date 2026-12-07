import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from api.v1.auth.dependencies import (
    get_business_application_repository,
    get_user_repository,
)
from data.db import get_db
from data.repositories.sql_business_application_repository import (
    SQLBusinessApplicationRepository,
)
from data.repositories.sql_user_repository import SQLUserRepository
from main import app

BA_PATH = "/api/v1/business-applications"
DNI_VALID = "351" + "61234"


@pytest_asyncio.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session

    async def override_get_user_repository():
        yield SQLUserRepository(db_session)

    async def override_get_business_application_repository():
        yield SQLBusinessApplicationRepository(db_session)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_user_repository] = (
        override_get_user_repository
    )
    app.dependency_overrides[get_business_application_repository] = (
        override_get_business_application_repository
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac
    finally:
        app.dependency_overrides = {}


async def _auth(client: AsyncClient, email: str) -> dict[str, str]:
    response = await client.post("/api/v1/auth/login", json={"email": email})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.cookies['auth_token']}"}


def _payload(**overrides):
    payload = {
        "first_name": "María",
        "last_name": "González",
        "dni": DNI_VALID,
        "street_line_1": "San Martín 123",
        "city": "Córdoba",
    }
    payload.update(overrides)
    return payload


@pytest.mark.asyncio
async def test_d1_post_valid_creates_pending_application(client):
    headers = await _auth(client, "ba-d1@example.com")
    response = await client.post(BA_PATH, json=_payload(), headers=headers)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "pending"
    assert body["dni"] == DNI_VALID
    assert body["decided_at"] is None
    mine = await client.get(f"{BA_PATH}/mine", headers=headers)
    assert mine.status_code == 200
    assert mine.json()["dni"] == DNI_VALID


@pytest.mark.asyncio
async def test_d2_post_invalid_dni_returns_422(client):
    headers = await _auth(client, "ba-d2@example.com")
    response = await client.post(
        BA_PATH, json=_payload(dni="12"), headers=headers
    )
    assert response.status_code == 422
    assert "El DNI no es válido" in response.json()["detail"]


@pytest.mark.asyncio
async def test_post_with_extra_field_returns_422(client):
    headers = await _auth(client, "ba-extra@example.com")
    payload = _payload()
    payload["status"] = "approved"
    response = await client.post(BA_PATH, json=payload, headers=headers)
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_d3_post_with_pending_application_returns_409(client):
    headers = await _auth(client, "ba-d3@example.com")
    first = await client.post(BA_PATH, json=_payload(), headers=headers)
    assert first.status_code == 201
    second = await client.post(BA_PATH, json=_payload(), headers=headers)
    assert second.status_code == 409


@pytest.mark.asyncio
async def test_d5_get_mine_without_application_returns_404(client):
    headers = await _auth(client, "ba-d5@example.com")
    response = await client.get(f"{BA_PATH}/mine", headers=headers)
    assert response.status_code == 404
    assert response.json()["detail"] == "No tenés una solicitud de negocio."


@pytest.mark.asyncio
async def test_d10_auth_me_reflects_business_application_status(client):
    headers = await _auth(client, "ba-d10@example.com")
    me = await client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["business_application_status"] is None

    created = await client.post(BA_PATH, json=_payload(), headers=headers)
    assert created.status_code == 201
    me = await client.get("/api/v1/auth/me", headers=headers)
    assert me.json()["business_application_status"] == "pending"
