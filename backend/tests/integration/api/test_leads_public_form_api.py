"""Public contact form (`POST /api/v1/leads`) wired like production (US-SEC-04).

Unlike `test_leads_api.py`, these tests do not override `get_lead_repository`:
they go through the real dependency chain with only `get_db` pointed at the test
database, so a broken dependency shows up as a failure here.
"""

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from api.v1.leads.router import LEADS_MAX_PER_HOUR
from data.db import get_db
from data.models import LeadORM
from main import app
from data.repositories.sql_user_repository import SQLUserRepository
from domain.models import User, UserRole
from session_support import login_as

LEADS_PATH = "/api/v1/leads"

VALID_LEAD = {
    "name": "Juan Perez",
    "email": "juan@example.com",
    "customer_type": "consumer",
    "message": "Quiero info de tortas",
}


@pytest_asyncio.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="https://test"
        ) as ac:
            yield ac
    finally:
        app.dependency_overrides.pop(get_db, None)


async def _lead_count(db_session) -> int:
    return await db_session.scalar(select(func.count()).select_from(LeadORM))


@pytest.mark.asyncio
async def test_create_lead_without_repository_override_persists_the_row(
    client, db_session
):
    response = await client.post(LEADS_PATH, json=VALID_LEAD)

    assert response.status_code == 202
    lead_id = response.json()["id"]
    row = await db_session.get(LeadORM, lead_id)
    assert row is not None
    assert row.email == "juan@example.com"


@pytest.mark.asyncio
async def test_sixth_lead_in_an_hour_from_one_ip_is_429(client, db_session):
    statuses = [
        (await client.post(LEADS_PATH, json=VALID_LEAD)).status_code
        for _ in range(LEADS_MAX_PER_HOUR)
    ]
    blocked = await client.post(LEADS_PATH, json=VALID_LEAD)

    assert LEADS_MAX_PER_HOUR == 5
    assert statuses == [202] * LEADS_MAX_PER_HOUR
    assert blocked.status_code == 429
    assert blocked.json()["detail"].startswith("Demasiadas solicitudes")
    assert await _lead_count(db_session) == LEADS_MAX_PER_HOUR


@pytest.mark.asyncio
async def test_honeypot_with_value_is_202_and_saves_nothing(client, db_session):
    response = await client.post(
        LEADS_PATH, json=VALID_LEAD | {"website": "https://spam.example"}
    )

    assert response.status_code == 202
    assert response.json()["id"]
    assert await _lead_count(db_session) == 0


@pytest.mark.asyncio
async def test_empty_honeypot_saves_the_lead(client, db_session):
    response = await client.post(LEADS_PATH, json=VALID_LEAD | {"website": ""})

    assert response.status_code == 202
    assert await _lead_count(db_session) == 1


@pytest.mark.asyncio
async def test_unknown_field_is_422(client, db_session):
    response = await client.post(LEADS_PATH, json=VALID_LEAD | {"read": True})

    assert response.status_code == 422
    assert await _lead_count(db_session) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("email", ["no-es-un-email", "a@", "@example.com"])
async def test_invalid_email_is_422(client, db_session, email):
    response = await client.post(LEADS_PATH, json=VALID_LEAD | {"email": email})

    assert response.status_code == 422
    assert await _lead_count(db_session) == 0


@pytest.mark.asyncio
async def test_patch_missing_lead_answers_in_spanish(client, db_session):
    await SQLUserRepository(db_session).save(
        User(id="admin-leads", email="admin-leads@example.com", role=UserRole.ADMIN)
    )
    await login_as(client, email="admin-leads@example.com")

    response = await client.patch(
        f"{LEADS_PATH}/no-existe/read", json={"read": True}
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Consulta no encontrada"
