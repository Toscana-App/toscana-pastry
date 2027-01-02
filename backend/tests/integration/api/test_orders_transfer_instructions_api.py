"""US-TRA-01 T6: transfer_instructions in the portal order detail (Postgres)."""

import datetime
from decimal import Decimal

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from api.v1.dependencies import get_current_user
from data.db import get_db
from data.models import OrderORM
from data.repositories.sql_order_repository import SQLOrderRepository
from data.repositories.sql_user_repository import SQLUserRepository
from domain.bank_account import TransferAccount
from domain.models import User, UserRole
from domain.order import Order, OrderItem, PaymentMethod
from main import app
from transfer_account_support import FAKE_ACCOUNT, FAKE_CBU, seed_transfer_account

CUSTOMER = User(email="cliente@example.com", role=UserRole.CUSTOMER)
OTHER = User(email="otro@example.com", role=UserRole.CUSTOMER)


@pytest_asyncio.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session

    current = {"user": CUSTOMER}

    async def _current_user():
        return current["user"]

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = _current_user
    for user in (CUSTOMER, OTHER):
        await SQLUserRepository(db_session).save(user)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ax:
            ax.current = current  # type: ignore[attr-defined]
            yield ax
    finally:
        app.dependency_overrides.clear()


async def _order(db_session, **overrides) -> Order:
    values = {
        "customer_id": CUSTOMER.id,
        "customer_name": CUSTOMER.email,
        "date": datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=2),
        "items": [
            OrderItem(
                product_id="p1",
                product_name="Torta",
                quantity=2,
                unit_price=Decimal("6250"),
            )
        ],
        "payment_method": PaymentMethod.TRANSFER,
    }
    values.update(overrides)
    order = Order(**values)
    await SQLOrderRepository(db_session).add(order)
    return order


async def _detail(client, order: Order) -> dict:
    response = await client.get(f"/api/v1/orders/mine/{order.code}")
    assert response.status_code == 200, response.text
    return response.json()


async def test_pending_transfer_order_carries_the_instructions(client, db_session):
    await seed_transfer_account(db_session)
    order = await _order(db_session, discount_amount=Decimal("1250"))

    instructions = (await _detail(client, order))["transfer_instructions"]

    assert instructions == {
        "account": {
            "alias": FAKE_ACCOUNT.alias,
            "cbu": FAKE_CBU,
            "holder_name": FAKE_ACCOUNT.holder_name,
            "bank_name": FAKE_ACCOUNT.bank_name,
            "holder_cuit": FAKE_ACCOUNT.holder_cuit,
        },
        "amount": "11250.00",
        "concept": order.code,
    }


async def test_the_list_carries_them_too(client, db_session):
    await seed_transfer_account(db_session)
    order = await _order(db_session)

    response = await client.get("/api/v1/orders/mine")

    [listed] = [o for o in response.json()["orders"] if o["id"] == order.id]
    assert listed["transfer_instructions"]["amount"] == "12500.00"


@pytest.mark.parametrize(
    "overrides",
    [
        {"payment_method": PaymentMethod.CASH},
        {"payment_method": PaymentMethod.MERCADOPAGO},
    ],
)
async def test_other_methods_have_none(client, db_session, overrides):
    await seed_transfer_account(db_session)
    order = await _order(db_session, **overrides)
    assert (await _detail(client, order))["transfer_instructions"] is None


async def test_an_uploaded_receipt_hides_them(client, db_session):
    await seed_transfer_account(db_session)
    order = await _order(db_session)
    orm = await db_session.get(OrderORM, order.id)
    orm.receipt_file = "pdf"
    orm.receipt_content_type = "application/pdf"
    orm.receipt_size_bytes = 10
    orm.receipt_uploaded_at = datetime.datetime.now(datetime.UTC)
    await db_session.commit()

    assert (await _detail(client, order))["transfer_instructions"] is None


async def test_an_order_past_new_has_none(client, db_session):
    await seed_transfer_account(db_session)
    order = await _order(db_session)
    orm = await db_session.get(OrderORM, order.id)
    orm.status = "confirmed"
    await db_session.commit()

    assert (await _detail(client, order))["transfer_instructions"] is None


async def test_without_account_there_are_none(client, db_session):
    order = await _order(db_session)
    assert (await _detail(client, order))["transfer_instructions"] is None


async def test_a_new_alias_shows_on_pending_orders(client, db_session):
    await seed_transfer_account(db_session)
    order = await _order(db_session)
    changed = TransferAccount.create(
        alias="nuevo.alias",
        cbu=FAKE_CBU,
        holder_name=FAKE_ACCOUNT.holder_name,
        bank_name=FAKE_ACCOUNT.bank_name,
        holder_cuit=FAKE_ACCOUNT.holder_cuit,
    )
    await seed_transfer_account(db_session, changed)

    instructions = (await _detail(client, order))["transfer_instructions"]
    assert instructions["account"]["alias"] == "nuevo.alias"


async def test_another_customer_still_gets_404(client, db_session):
    await seed_transfer_account(db_session)
    order = await _order(db_session)
    client.current["user"] = OTHER

    response = await client.get(f"/api/v1/orders/mine/{order.code}")
    assert response.status_code == 404
