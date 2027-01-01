"""US-MAIL-01 T4: every status change writes its mail row in the same commit."""

import datetime
from decimal import Decimal

import pytest
from sqlalchemy import select

from data.models import OrderNotificationORM, OrderORM
from data.repositories.sql_delivery_link_repository import SQLDeliveryLinkRepository
from data.repositories.sql_order_repository import (
    SQLOrderCancellationStore,
    SQLOrderRepository,
    SQLReceiptVerificationStore,
)
from domain.order import DeliveryMode, Order, OrderItem, PaymentMethod
from domain.orders import OrderItemSnapshot
from domain.payment_states import PaymentStatus
from domain.use_cases.cancel_own_order import CancelOwnOrder
from domain.use_cases.confirm_receipt import ConfirmReceipt
from domain.use_cases.transition_order_status import TransitionOrderStatus

NOW = datetime.datetime.now(datetime.UTC)


async def _order(db_session, **overrides) -> Order:
    item = OrderItem(
        product_id="p1",
        product_name="Torta",
        quantity=1,
        unit_price=Decimal("1000"),
        portions=1,
    )
    values = {
        "customer_id": "u1",
        "customer_name": "cliente",
        "customer_phone": "3571000000",
        "date": NOW,
        "items": [item],
        "payment_method": PaymentMethod.CASH,
        "payment_status": PaymentStatus.PENDING,
    }
    values.update(overrides)
    order = Order(**values)
    order.snapshots[item.id] = OrderItemSnapshot(rounded=Decimal("1000"))
    await SQLOrderRepository(db_session).add(order)
    return order


async def _events(db_session, order_id) -> list[str]:
    rows = await db_session.execute(
        select(OrderNotificationORM.event).where(
            OrderNotificationORM.order_id == order_id
        )
    )
    return sorted(rows.scalars())


async def _transition(db_session, order_id, target):
    repo = SQLOrderRepository(db_session)
    return await TransitionOrderStatus(
        repo, SQLDeliveryLinkRepository(db_session)
    ).execute(order_id, target)


async def test_admin_confirm_writes_one_row(db_session):
    order = await _order(db_session)
    await _transition(db_session, order.id, "confirmed")
    assert await _events(db_session, order.id) == ["confirmed"]


async def test_the_whole_life_of_a_pickup_order(db_session):
    order = await _order(db_session, delivery_mode=DeliveryMode.PICKUP)
    for target in ("confirmed", "preparing", "pending_delivery", "delivered"):
        await _transition(db_session, order.id, target)
    assert await _events(db_session, order.id) == [
        "confirmed",
        "delivered",
        "ready_for_pickup",
    ]


async def test_confirming_the_receipt_writes_one_confirmed_row(db_session):
    order = await _order(db_session, payment_method=PaymentMethod.TRANSFER)
    orm = await db_session.get(OrderORM, order.id)
    orm.receipt_file = "pdf"
    orm.receipt_uploaded_at = NOW
    await db_session.commit()

    await ConfirmReceipt(SQLReceiptVerificationStore(db_session)).execute(order.id)

    assert await _events(db_session, order.id) == ["confirmed"]


async def test_the_same_event_twice_keeps_one_row(db_session):
    order = await _order(db_session)
    repo = SQLOrderRepository(db_session)
    await repo.enqueue_notification(order.id, "confirmed", at=NOW)
    await repo.enqueue_notification(order.id, "confirmed", at=NOW)
    await db_session.commit()
    assert await _events(db_session, order.id) == ["confirmed"]


@pytest.mark.parametrize(
    ("who", "event"),
    [("customer", "cancelled_by_customer"), ("admin", "cancelled_by_shop")],
)
async def test_cancellations_write_their_variant(db_session, who, event):
    order = await _order(db_session)
    if who == "customer":
        await CancelOwnOrder(SQLOrderCancellationStore(db_session)).execute(
            order.id, customer_id="u1", reason=None, note=None, now=NOW
        )
    else:
        await _transition(db_session, order.id, "cancelled")
    assert await _events(db_session, order.id) == [event]


async def test_the_24h_expiry_writes_the_unpaid_variant(db_session):
    order = await _order(
        db_session,
        payment_method=PaymentMethod.MERCADOPAGO,
        payment_status=PaymentStatus.PENDING,
    )
    assert await SQLOrderRepository(db_session).expire_pending_payment(order.id)
    assert await _events(db_session, order.id) == ["cancelled_unpaid"]


async def test_a_rolled_back_change_leaves_no_row(db_session, monkeypatch):
    order = await _order(db_session)
    repo = SQLOrderRepository(db_session)

    async def broken_revoke(*args, **kwargs):
        raise RuntimeError("boom")

    links = SQLDeliveryLinkRepository(db_session)
    monkeypatch.setattr(links, "revoke_active", broken_revoke)
    with pytest.raises(RuntimeError):
        await TransitionOrderStatus(repo, links).execute(order.id, "cancelled")
    assert await _events(db_session, order.id) == []
    assert (
        await db_session.get(OrderORM, order.id, populate_existing=True)
    ).status == "new"
