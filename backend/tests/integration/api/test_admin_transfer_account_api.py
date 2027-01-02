"""US-TRA-01 T4: admin endpoints of the transfer account."""

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from api.v1.admin.router import transfer_account_limiter
from api.v1.auth.dependencies import get_user_repository
from data.db import get_db
from data.models import TransferAccountChangeORM
from data.repositories.sql_user_repository import SQLUserRepository
from domain.models import User, UserRole
from main import app
from session_support import login_as

PATH = "/api/v1/admin/transfer-account"
VALID_CBU = "2850590909400012345675"


def _payload(**overrides) -> dict:
    payload = {
        "alias": "toscana.pasteleria",
        "cbu": VALID_CBU,
        "holder_name": "Toscana SRL",
        "bank_name": "Banco de Prueba",
        "holder_cuit": "20123456786",
    }
    payload.update(overrides)
    return payload


@pytest_asyncio.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session

    async def override_get_user_repository():
        yield SQLUserRepository(db_session)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_user_repository] = override_get_user_repository
    transfer_account_limiter.reset()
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
        transfer_account_limiter.reset()


async def _as(client: AsyncClient, email: str) -> None:
    tokens = await login_as(client, email=email)
    client.cookies.clear()
    client.headers["Authorization"] = f"Bearer {tokens.access_token}"


async def test_get_without_account_returns_null(client):
    await _as(client, "admin@example.com")
    response = await client.get(PATH)
    assert response.status_code == 200
    assert response.json() is None


async def test_put_stores_the_account_and_logs_the_change(client, db_session):
    await _as(client, "admin@example.com")

    response = await client.put(PATH, json=_payload(alias="Toscana.Pasteleria"))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["alias"] == "toscana.pasteleria"
    assert body["cbu"] == VALID_CBU
    assert body["updated_by"] == "admin@example.com"
    assert body["updated_at"]
    again = (await client.get(PATH)).json()
    assert again == body
    count = await db_session.scalar(
        select(func.count()).select_from(TransferAccountChangeORM)
    )
    assert count == 5


async def test_invalid_cbu_is_a_422_on_the_field(client):
    await _as(client, "admin@example.com")
    response = await client.put(PATH, json=_payload(cbu=VALID_CBU[:-1] + "0"))
    assert response.status_code == 422
    issue = response.json()["detail"][0]
    assert issue["loc"][-1] == "cbu"
    assert "verificador" in issue["msg"]
    assert not issue["msg"].startswith("Value error")


async def test_short_alias_is_a_422(client):
    await _as(client, "admin@example.com")
    response = await client.put(PATH, json=_payload(alias="abc"))
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == "alias"


async def test_extra_field_is_a_422(client):
    await _as(client, "admin@example.com")
    response = await client.put(PATH, json=_payload(updated_by="otro"))
    assert response.status_code == 422


async def test_other_roles_get_403(client):
    for email in ("negocio@example.com", "cliente@example.com"):
        await _as(client, email)
        assert (await client.get(PATH)).status_code == 403
        assert (await client.put(PATH, json=_payload())).status_code == 403


async def test_without_session_is_401(client):
    client.headers.pop("Authorization", None)
    assert (await client.get(PATH)).status_code == 401
    assert (await client.put(PATH, json=_payload())).status_code == 401


# Review of #264: edits made at the same time.


async def test_the_response_carries_the_version(client):
    await _as(client, "admin@example.com")

    first = (await client.put(PATH, json=_payload())).json()
    second = (
        await client.put(
            PATH, json=_payload(alias="nuevo.alias", version=first["version"])
        )
    ).json()

    assert first["version"] == 1
    assert second["version"] == 2
    assert (await client.get(PATH)).json()["version"] == 2


async def test_a_stale_version_is_a_409_with_a_code(client):
    await _as(client, "admin@example.com")
    first = (await client.put(PATH, json=_payload())).json()
    await client.put(PATH, json=_payload(alias="nuevo.alias", version=first["version"]))

    response = await client.put(
        PATH, json=_payload(alias="tercer.alias", version=first["version"])
    )

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "transfer_account_changed"
    assert "Recargá" in body["detail"]
    assert (await client.get(PATH)).json()["alias"] == "nuevo.alias"


async def test_a_bad_version_is_a_422(client):
    await _as(client, "admin@example.com")
    for version in (0, -1, "uno"):
        response = await client.put(PATH, json=_payload(version=version))
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"][-1] == "version"


async def test_a_fullwidth_cuit_is_a_422(client):
    await _as(client, "admin@example.com")
    fullwidth = "".join(chr(ord(d) + 0xFEE0) for d in "20123456786")
    response = await client.put(PATH, json=_payload(holder_cuit=fullwidth))
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == "holder_cuit"


async def test_too_long_values_get_a_spanish_message(client):
    await _as(client, "admin@example.com")
    for field in ("alias", "cbu", "holder_name", "bank_name", "holder_cuit"):
        response = await client.put(PATH, json=_payload(**{field: "9" * 500}))
        assert response.status_code == 422, field
        issue = response.json()["detail"][0]
        assert issue["loc"][-1] == field
        assert "String should" not in issue["msg"], issue["msg"]
