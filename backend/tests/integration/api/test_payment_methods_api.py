"""US-TRA-01 T5: available payment methods and transfer without account."""

import datetime

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from api.v1.auth.dependencies import get_user_repository
from data.db import get_db
from data.repositories.sql_transfer_account_repository import (
    SQLTransferAccountRepository,
)
from data.repositories.sql_user_repository import SQLUserRepository
from domain.bank_account import TransferAccount
from domain.models import User, UserRole
from main import app
from session_support import login_as

PATH = "/api/v1/payment-methods"
ACCOUNT = TransferAccount.create(
    alias="toscana.pasteleria",
    cbu="2850590909400012345675",
    holder_name="Toscana SRL",
    bank_name="Banco de Prueba",
    holder_cuit="20123456786",
)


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


async def _as(client: AsyncClient, email: str) -> None:
    tokens = await login_as(client, email=email)
    client.cookies.clear()
    client.headers["Authorization"] = f"Bearer {tokens.access_token}"


async def _store_account(db_session) -> None:
    admin = await SQLUserRepository(db_session).save(
        User(email="admin@example.com", role=UserRole.ADMIN)
    )
    await SQLTransferAccountRepository(db_session).save(
        ACCOUNT,
        user_id=admin.id,
        user_email=admin.email,
        now=datetime.datetime.now(datetime.UTC),
    )


async def test_with_account_transfer_is_listed_with_its_data(client, db_session):
    await _store_account(db_session)
    await _as(client, "cliente@example.com")

    response = await client.get(PATH)

    assert response.status_code == 200
    body = response.json()
    assert body["methods"] == ["mercadopago", "cash", "transfer"]
    assert body["transfer_account"] == {
        "alias": "toscana.pasteleria",
        "cbu": "2850590909400012345675",
        "holder_name": "Toscana SRL",
        "bank_name": "Banco de Prueba",
        "holder_cuit": "20123456786",
    }


async def test_without_account_transfer_is_not_listed(client):
    await _as(client, "negocio@example.com")

    body = (await client.get(PATH)).json()

    assert body["methods"] == ["mercadopago", "cash"]
    assert body["transfer_account"] is None


async def test_without_session_is_401(client):
    assert (await client.get(PATH)).status_code == 401
