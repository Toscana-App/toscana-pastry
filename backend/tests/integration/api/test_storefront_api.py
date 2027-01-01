"""US-ENT-01 T3: storefront data for the portal and its admin form."""

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from api.v1.auth.dependencies import get_user_repository
from api.v1.storefront.router import storefront_admin_limiter
from data.db import get_db
from data.repositories.sql_user_repository import SQLUserRepository
from domain.allergens import DEFAULT_ALLERGEN_NOTICE, MAX_ALLERGEN_NOTICE_LENGTH
from domain.models import User, UserRole
from domain.storefront import MAX_PICKUP_ADDRESS_LENGTH, MAX_PICKUP_HOURS_LENGTH
from main import app
from session_support import login_as

PORTAL = "/api/v1/storefront"
ADMIN = "/api/v1/admin/storefront-settings"
PAYLOAD = {
    "pickup_address": "San Martín 123, Río Tercero",
    "pickup_hours": "Lunes a viernes de 9 a 18",
}


@pytest_asyncio.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session

    async def override_get_user_repository():
        yield SQLUserRepository(db_session)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_user_repository] = override_get_user_repository
    storefront_admin_limiter.reset()
    for email, role in (
        ("admin@example.com", UserRole.ADMIN),
        ("negocio@example.com", UserRole.NEGOCIO),
        ("cliente@example.com", UserRole.CUSTOMER),
    ):
        await SQLUserRepository(db_session).save(User(email=email, role=role))
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac
    finally:
        app.dependency_overrides = {}
        storefront_admin_limiter.reset()


async def _as(client: AsyncClient, email: str) -> None:
    tokens = await login_as(client, email=email)
    client.cookies.clear()
    client.headers["Authorization"] = f"Bearer {tokens.access_token}"


async def test_portal_reads_nulls_before_the_admin_loads_them(client):
    await _as(client, "cliente@example.com")
    response = await client.get(PORTAL)
    assert response.status_code == 200
    assert response.json() == {
        "pickup_address": None,
        "pickup_hours": None,
        "allergen_notice": DEFAULT_ALLERGEN_NOTICE,
    }


async def test_admin_saves_and_the_portal_reads_them(client):
    await _as(client, "admin@example.com")
    assert (await client.get(ADMIN)).json() is None

    saved = await client.put(ADMIN, json={**PAYLOAD, "pickup_hours": "  Lun a vie "})

    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert body["pickup_hours"] == "Lun a vie"
    assert body["updated_by"] == "admin@example.com"
    assert body["updated_at"]
    for email in ("negocio@example.com", "cliente@example.com"):
        await _as(client, email)
        assert (await client.get(PORTAL)).json() == {
            "pickup_address": PAYLOAD["pickup_address"],
            "pickup_hours": "Lun a vie",
            "allergen_notice": DEFAULT_ALLERGEN_NOTICE,
        }


@pytest.mark.parametrize("field", ["pickup_address", "pickup_hours"])
async def test_blank_fields_are_a_422_on_the_field(client, field):
    await _as(client, "admin@example.com")
    response = await client.put(ADMIN, json={**PAYLOAD, field: "  "})
    assert response.status_code == 422
    issue = response.json()["detail"][0]
    assert issue["loc"][-1] == field
    assert issue["msg"].startswith("Completá")


@pytest.mark.parametrize("field", ["pickup_address", "pickup_hours"])
async def test_missing_fields_are_a_422(client, field):
    await _as(client, "admin@example.com")
    payload = {k: v for k, v in PAYLOAD.items() if k != field}
    assert (await client.put(ADMIN, json=payload)).status_code == 422


@pytest.mark.parametrize(
    ("field", "cap"),
    [
        ("pickup_address", MAX_PICKUP_ADDRESS_LENGTH),
        ("pickup_hours", MAX_PICKUP_HOURS_LENGTH),
    ],
)
async def test_texts_over_the_cap_are_a_422(client, field, cap):
    await _as(client, "admin@example.com")
    response = await client.put(ADMIN, json={**PAYLOAD, field: "x" * (cap + 1)})
    assert response.status_code == 422


async def test_extra_field_is_a_422(client):
    await _as(client, "admin@example.com")
    response = await client.put(ADMIN, json={**PAYLOAD, "updated_by": "otro"})
    assert response.status_code == 422


async def test_other_roles_get_403_on_the_admin_routes(client):
    for email in ("negocio@example.com", "cliente@example.com"):
        await _as(client, email)
        assert (await client.get(ADMIN)).status_code == 403
        assert (await client.put(ADMIN, json=PAYLOAD)).status_code == 403


async def test_without_session_everything_is_401(client):
    client.headers.pop("Authorization", None)
    assert (await client.get(PORTAL)).status_code == 401
    assert (await client.get(ADMIN)).status_code == 401
    assert (await client.put(ADMIN, json=PAYLOAD)).status_code == 401


# US-RES-01 T5 (S6): the trace notice.


async def test_the_admin_saves_the_notice_and_the_portal_reads_it(client):
    await _as(client, "admin@example.com")
    notice = "  Puede contener <b>trazas</b> de maní.  "
    saved = await client.put(ADMIN, json={**PAYLOAD, "allergen_notice": notice})
    assert saved.status_code == 200, saved.text
    # Kept as plain text: the web and the PDF escape it.
    assert saved.json()["allergen_notice"] == "Puede contener <b>trazas</b> de maní."
    await _as(client, "cliente@example.com")
    portal = (await client.get(PORTAL)).json()
    assert portal["allergen_notice"] == "Puede contener <b>trazas</b> de maní."


async def test_a_save_without_the_notice_keeps_the_saved_one(client):
    await _as(client, "admin@example.com")
    await client.put(ADMIN, json={**PAYLOAD, "allergen_notice": "Aviso propio."})
    again = await client.put(ADMIN, json=PAYLOAD)
    assert again.json()["allergen_notice"] == "Aviso propio."


async def test_the_first_save_without_the_notice_uses_the_default(client):
    await _as(client, "admin@example.com")
    saved = await client.put(ADMIN, json=PAYLOAD)
    assert saved.json()["allergen_notice"] == DEFAULT_ALLERGEN_NOTICE


@pytest.mark.parametrize("notice", ["   ", "x" * (MAX_ALLERGEN_NOTICE_LENGTH + 1)])
async def test_a_blank_or_long_notice_is_a_422(client, notice):
    await _as(client, "admin@example.com")
    response = await client.put(ADMIN, json={**PAYLOAD, "allergen_notice": notice})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == "allergen_notice"


async def test_other_roles_cannot_change_the_notice(client):
    await _as(client, "negocio@example.com")
    response = await client.put(ADMIN, json={**PAYLOAD, "allergen_notice": "x"})
    assert response.status_code == 403
