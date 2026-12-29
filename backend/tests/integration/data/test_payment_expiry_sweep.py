"""T3 — candidate scan + periodic sweep (odd/tasks/payment-expiry-sweep.md).

The candidate read filters by state only (`new` + `pending` + unpaid, no time
predicate): the domain decides expiry via `is_payment_expired` through the
shared use case, and the transition is applied under the optimistic guard.
"""

import datetime
import inspect
import uuid
from decimal import Decimal

import pytest_asyncio
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from data.accent import accent_fold
from data.models import Base, CouponORM, OrderORM
from data.payment_expiry_sweep import run_payment_expiry_sweep
from data.repositories.sql_order_repository import SQLOrderRepository
from domain.order import Order, OrderItem, OrderStatus, PaymentMethod, PaymentStatus

T0 = datetime.datetime(2026, 1, 1, 12, 0, tzinfo=datetime.UTC)


@pytest_asyncio.fixture
async def factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    @event.listens_for(engine.sync_engine, "connect")
    def _fns(dbapi_connection, connection_record):
        dbapi_connection.create_function(
            "accent_fold", 1, accent_fold, deterministic=True
        )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def _seed_order(
    factory,
    *,
    created_at: datetime.datetime,
    status: OrderStatus = OrderStatus.NEW,
    payment_status: PaymentStatus | None = PaymentStatus.PENDING,
    paid_at: datetime.datetime | None = None,
    coupon_code: str | None = None,
) -> Order:
    order = Order(
        customer_id=str(uuid.uuid4()),
        date=created_at,
        items=[OrderItem("p", "Torta", 1, Decimal(1000))],
        payment_method=PaymentMethod.MERCADOPAGO,
        status=status,
        payment_status=payment_status,
        paid_at=paid_at,
        coupon_code=coupon_code,
        created_at=created_at,
    )
    async with factory() as session:
        await SQLOrderRepository(session).add(order)
    return order


async def _seed_coupon(factory, uses: int) -> None:
    async with factory() as session:
        session.add(
            CouponORM(
                id="c1",
                code="PROMO",
                code_key="promo",
                type="percent",
                value="10",
                uses=uses,
            )
        )
        await session.commit()


async def _row(factory, order_id: str) -> OrderORM:
    async with factory() as session:
        return (
            await session.execute(select(OrderORM).where(OrderORM.id == order_id))
        ).scalar_one()


async def _coupon_uses(factory) -> int:
    async with factory() as session:
        return (await session.execute(select(CouponORM))).scalar_one().uses


async def test_sweep_expires_order_past_24h_and_releases_coupon(factory):
    await _seed_coupon(factory, uses=1)
    order = await _seed_order(factory, created_at=T0, coupon_code="PROMO")
    now = T0 + datetime.timedelta(hours=25)

    expired = await run_payment_expiry_sweep(now=now, session_factory=factory)

    assert expired == 1
    row = await _row(factory, order.id)
    assert row.status == OrderStatus.CANCELLED
    assert row.payment_status == PaymentStatus.FAILED
    assert await _coupon_uses(factory) == 0


async def test_sweep_leaves_order_younger_than_24h_untouched(factory):
    await _seed_coupon(factory, uses=1)
    now = T0 + datetime.timedelta(hours=23, minutes=59)
    order = await _seed_order(
        factory, created_at=now - datetime.timedelta(hours=1), coupon_code="PROMO"
    )

    expired = await run_payment_expiry_sweep(now=now, session_factory=factory)

    assert expired == 0
    row = await _row(factory, order.id)
    assert row.status == OrderStatus.NEW
    assert row.payment_status == PaymentStatus.PENDING
    assert await _coupon_uses(factory) == 1


async def test_sweep_leaves_paid_confirmed_cancelled_untouched(factory):
    stale = T0 - datetime.timedelta(hours=25)
    paid = await _seed_order(
        factory, created_at=stale, payment_status=PaymentStatus.APPROVED, paid_at=stale
    )
    confirmed = await _seed_order(
        factory, created_at=stale, status=OrderStatus.CONFIRMED
    )
    cancelled = await _seed_order(
        factory, created_at=stale, status=OrderStatus.CANCELLED, payment_status=None
    )

    expired = await run_payment_expiry_sweep(now=T0, session_factory=factory)

    assert expired == 0
    assert (await _row(factory, paid.id)).status == OrderStatus.NEW
    assert (await _row(factory, confirmed.id)).status == OrderStatus.CONFIRMED
    assert (await _row(factory, cancelled.id)).status == OrderStatus.CANCELLED


async def test_second_sweep_run_is_a_noop(factory):
    await _seed_coupon(factory, uses=1)
    order = await _seed_order(factory, created_at=T0, coupon_code="PROMO")
    now = T0 + datetime.timedelta(hours=25)

    first = await run_payment_expiry_sweep(now=now, session_factory=factory)
    second = await run_payment_expiry_sweep(now=now, session_factory=factory)

    assert (first, second) == (1, 0)
    assert (await _row(factory, order.id)).status == OrderStatus.CANCELLED
    assert await _coupon_uses(factory) == 0


async def test_customer_return_and_sweep_expire_once(factory):
    # Acceptance criterion 3: sweep + customer return expire once and the
    # coupon is released exactly once (optimistic guard, rowcount == 1).
    await _seed_coupon(factory, uses=1)
    order = await _seed_order(factory, created_at=T0, coupon_code="PROMO")
    now = T0 + datetime.timedelta(hours=25)
    async with factory() as session:
        applied = await SQLOrderRepository(session).expire_pending_payment(order.id)
    assert applied is True

    expired = await run_payment_expiry_sweep(now=now, session_factory=factory)

    assert expired == 0
    assert await _coupon_uses(factory) == 0


async def test_candidate_read_filters_by_state_only(factory):
    stale = T0 - datetime.timedelta(hours=25)
    old_pending = await _seed_order(factory, created_at=stale)
    fresh_pending = await _seed_order(
        factory, created_at=T0 - datetime.timedelta(hours=1)
    )
    await _seed_order(factory, created_at=stale, status=OrderStatus.CONFIRMED)
    await _seed_order(
        factory, created_at=stale, payment_status=PaymentStatus.APPROVED, paid_at=stale
    )

    async with factory() as session:
        candidates = await SQLOrderRepository(session).list_payment_expiry_candidates()

    # The 1-hour-old order is a candidate too: the read filters by state only,
    # the 24 h decision belongs to the domain.
    assert {order.id for order in candidates} == {old_pending.id, fresh_pending.id}


def test_candidate_query_has_no_time_filter():
    source = inspect.getsource(SQLOrderRepository.list_payment_expiry_candidates)
    assert "created_at" not in source
