"""US-CAN-01 T3: cancellation writes are atomic (Postgres)."""

import asyncio
import datetime
import json
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from data.models import CouponORM, OrderEventORM, OrderORM
from data.repositories.sql_order_repository import (
    SQLOrderCancellationStore,
    SQLOrderRepository,
)
from domain.cancellation import CancelledBy, CancelOutcome
from domain.order import Order, OrderItem, PaymentMethod
from domain.payment_states import PaymentStatus
from domain.use_cases.cancel_own_order import CancelOwnOrder
from pg_support import make_test_engine

NOW = datetime.datetime(2027, 1, 2, 12, 0, tzinfo=datetime.UTC)
OWNER = "u-owner"


async def _seed(db_session, **overrides) -> Order:
    db_session.add(
        CouponORM(
            id="c1", code="PROMO", code_key="promo", type="percent", value="10", uses=1
        )
    )
    await db_session.commit()
    values = {
        "customer_id": OWNER,
        "date": NOW,
        "items": [
            OrderItem(
                product_id="p1",
                product_name="Torta",
                quantity=1,
                unit_price=Decimal("1000"),
            )
        ],
        "payment_method": PaymentMethod.CASH,
        "payment_status": PaymentStatus.PENDING,
        "coupon_code": "PROMO",
    }
    values.update(overrides)
    order = Order(**values)
    await SQLOrderRepository(db_session).add(order)
    return order


async def _events(session, order_id) -> list[OrderEventORM]:
    rows = await session.execute(
        select(OrderEventORM).where(OrderEventORM.order_id == order_id)
    )
    return list(rows.scalars())


async def _uses(session) -> int:
    return (await session.get(CouponORM, "c1", populate_existing=True)).uses


async def test_cancel_writes_status_actor_reason_event_and_coupon(db_session):
    order = await _seed(db_session)

    result = await CancelOwnOrder(SQLOrderCancellationStore(db_session)).execute(
        order.id, customer_id=OWNER, reason="Cambié la fecha", note=None, now=NOW
    )

    assert result.outcome is CancelOutcome.CANCELLED
    orm = await db_session.get(OrderORM, order.id, populate_existing=True)
    assert orm.status == "cancelled"
    assert orm.cancelled_by == "customer"
    assert orm.cancel_reason == "Cambié la fecha"
    [event] = await _events(db_session, order.id)
    assert event.type == "cancelled"
    assert json.loads(event.payload) == {
        "from": "new",
        "by": "customer",
        "actor_id": OWNER,
        "reason": "Cambié la fecha",
    }
    assert await _uses(db_session) == 0
    fresh = await SQLOrderRepository(db_session).get(order.id)
    assert fresh.cancelled_by is CancelledBy.CUSTOMER


async def test_request_keeps_the_order_new_and_logs_it(db_session):
    order = await _seed(
        db_session,
        payment_method=PaymentMethod.MERCADOPAGO,
        payment_status=PaymentStatus.PENDING,
    )

    result = await CancelOwnOrder(SQLOrderCancellationStore(db_session)).execute(
        order.id, customer_id=OWNER, reason="Otro motivo", note="Viajo", now=NOW
    )

    assert result.outcome is CancelOutcome.REQUESTED
    orm = await db_session.get(OrderORM, order.id, populate_existing=True)
    assert (orm.status, orm.cancel_requested_at, orm.cancel_note) == (
        "new",
        NOW,
        "Viajo",
    )
    assert [e.type for e in await _events(db_session, order.id)] == ["cancel_requested"]
    assert await _uses(db_session) == 1


async def test_a_failing_event_write_leaves_nothing(db_session, monkeypatch):
    order = await _seed(db_session)
    store = SQLOrderCancellationStore(db_session)

    def broken_event(order_id, event_type, payload, at):
        db_session.add(OrderEventORM(id=None, order_id=order_id, type=event_type))

    monkeypatch.setattr(store, "_add_order_event", broken_event)
    with pytest.raises(Exception):  # noqa: B017 - any flush failure must roll back
        await CancelOwnOrder(store).execute(
            order.id, customer_id=OWNER, reason=None, note=None, now=NOW
        )

    orm = await db_session.get(OrderORM, order.id, populate_existing=True)
    assert orm.status == "new" and orm.cancelled_by is None
    assert await _events(db_session, order.id) == []
    assert await _uses(db_session) == 1


async def test_two_concurrent_cancels_cancel_once(db_session):
    order = await _seed(db_session)
    engine = make_test_engine()
    try:

        async def cancel():
            async with AsyncSession(engine, expire_on_commit=False) as session:
                return await CancelOwnOrder(SQLOrderCancellationStore(session)).execute(
                    order.id, customer_id=OWNER, reason=None, note=None, now=NOW
                )

        results = await asyncio.gather(cancel(), cancel())
        async with AsyncSession(engine) as session:
            events = await _events(session, order.id)
            uses = await _uses(session)
    finally:
        await engine.dispose()

    assert [r.outcome for r in results] == [CancelOutcome.CANCELLED] * 2
    assert len(events) == 1
    assert uses == 0
