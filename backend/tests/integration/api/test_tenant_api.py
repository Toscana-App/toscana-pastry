import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from api.v1.tenant.router import get_tenant_repository
from data.db import get_db
from data.repositories.sql_tenant_repository import SQLTenantRepository
from main import app

TENANT_PATH = "/api/v1/tenant"


@pytest_asyncio.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session

    async def override_get_tenant_repository():
        yield SQLTenantRepository(db_session)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_tenant_repository] = override_get_tenant_repository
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


@pytest.mark.asyncio
async def test_get_tenant_without_tenant_returns_404(client):
    headers = await _auth(client, "owner@example.com")
    response = await client.get(TENANT_PATH, headers=headers)
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_post_tenant_creates_with_defaults(client):
    headers = await _auth(client, "owner@example.com")
    response = await client.post(
        TENANT_PATH, json={"name": "Repostería La Flor"}, headers=headers
    )
    assert response.status_code == 201
    tenant = response.json()["tenant"]
    assert tenant["name"] == "Repostería La Flor"
    assert tenant["currency"] == "ARS"
    assert tenant["city"] is None


@pytest.mark.asyncio
async def test_post_tenant_duplicate_returns_409(client):
    headers = await _auth(client, "owner@example.com")
    await client.post(TENANT_PATH, json={"name": "Uno"}, headers=headers)
    response = await client.post(
        TENANT_PATH, json={"name": "Otro"}, headers=headers
    )
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_post_tenant_empty_name_returns_422(client):
    headers = await _auth(client, "owner@example.com")
    response = await client.post(TENANT_PATH, json={"name": ""}, headers=headers)
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_post_tenant_city_too_long_returns_422(client):
    headers = await _auth(client, "owner@example.com")
    response = await client.post(
        TENANT_PATH, json={"name": "X", "city": "x" * 121}, headers=headers
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_put_tenant_partial_update(client):
    headers = await _auth(client, "owner@example.com")
    await client.post(
        TENANT_PATH, json={"name": "Repostería La Flor"}, headers=headers
    )
    response = await client.put(
        TENANT_PATH, json={"city": "Río Tercero"}, headers=headers
    )
    assert response.status_code == 200
    tenant = response.json()["tenant"]
    assert tenant["city"] == "Río Tercero"
    assert tenant["name"] == "Repostería La Flor"
    fetched = await client.get(TENANT_PATH, headers=headers)
    assert fetched.json()["tenant"]["city"] == "Río Tercero"
    assert fetched.json()["tenant"]["name"] == "Repostería La Flor"


@pytest.mark.asyncio
async def test_put_tenant_explicit_null_city_clears(client):
    headers = await _auth(client, "owner@example.com")
    await client.post(
        TENANT_PATH,
        json={"name": "Repostería La Flor", "city": "Río Tercero"},
        headers=headers,
    )
    response = await client.put(
        TENANT_PATH, json={"city": None}, headers=headers
    )
    assert response.status_code == 200
    assert response.json()["tenant"]["city"] is None
    fetched = await client.get(TENANT_PATH, headers=headers)
    assert fetched.json()["tenant"]["city"] is None
    assert fetched.json()["tenant"]["name"] == "Repostería La Flor"


@pytest.mark.asyncio
async def test_tenant_endpoints_require_session(client):
    assert (await client.get(TENANT_PATH)).status_code == 401
    assert (await client.post(TENANT_PATH, json={"name": "X"})).status_code == 401
    assert (await client.put(TENANT_PATH, json={"city": "X"})).status_code == 401