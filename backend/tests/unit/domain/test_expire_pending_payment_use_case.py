"""T1 — shared payment-expiry use case (odd/tasks/payment-expiry-sweep.md).

The domain decides via `is_payment_expired`; the store only applies the
transition under its optimistic guard. Both the customer-return path
(`_expire_if_due`) and the periodic sweep go through this use case.
"""

import datetime
from decimal import Decimal

import pytest

from domain.order import Order, OrderItem, OrderStatus, PaymentMethod, PaymentStatus
from domain.use_cases.expire_pending_payment import ExpirePendingPayment

T0 = datetime.datetime(2026, 1, 1, 12, 0, tzinfo=datetime.UTC)


def _mp_order(created_at: datetime.datetime = T0) -> Order:
    return Order(
        customer_id="c1",
        date=created_at,
        items=[OrderItem("p1", "Torta", 1, Decimal("1000"))],
        payment_method=PaymentMethod.MERCADOPAGO,
        payment_status=PaymentStatus.PENDING,
        created_at=created_at,
    )


class _FakeStore:
    """Records calls; `get` returns a cancelled copy when expiry applied."""

    def __init__(self, *, applied: bool = True) -> None:
        self.applied = applied
        self.expired_ids: list[str] = []
        self.gets: list[str] = []

    async def get(self, order_id: str) -> Order | None:
        self.gets.append(order_id)
        if not self.applied:
            return None
        order = _mp_order()
        order.id = order_id
        order.status = OrderStatus.CANCELLED
        order.payment_status = PaymentStatus.FAILED
        return order

    async def expire_pending_payment(self, order_id: str) -> bool:
        self.expired_ids.append(order_id)
        return self.applied


@pytest.mark.asyncio
async def test_expired_order_is_cancelled_through_the_shared_use_case():
    order = _mp_order()
    order.id = "o1"
    store = _FakeStore()
    now = T0 + datetime.timedelta(hours=24)

    result = await ExpirePendingPayment(store).execute(order, now)

    assert store.expired_ids == ["o1"]
    assert result.status == OrderStatus.CANCELLED
    assert result.payment_status == PaymentStatus.FAILED


@pytest.mark.asyncio
async def test_order_younger_than_24h_is_untouched_and_store_is_not_called():
    order = _mp_order()
    order.id = "o1"
    store = _FakeStore()
    now = T0 + datetime.timedelta(hours=23, minutes=59)

    result = await ExpirePendingPayment(store).execute(order, now)

    assert store.expired_ids == []
    assert result is order
    assert result.status == OrderStatus.NEW


@pytest.mark.asyncio
async def test_lost_race_returns_the_order_unchanged():
    # Another path (customer return or a second sweep) won the optimistic
    # guard: rowcount != 1, the coupon must not be released twice.
    order = _mp_order()
    order.id = "o1"
    store = _FakeStore(applied=False)
    now = T0 + datetime.timedelta(hours=25)

    result = await ExpirePendingPayment(store).execute(order, now)

    assert store.expired_ids == ["o1"]
    assert result is order
    assert result.status == OrderStatus.NEW


@pytest.mark.asyncio
async def test_paid_order_is_never_expired_by_the_use_case():
    order = _mp_order()
    order.id = "o1"
    order.payment_status = PaymentStatus.APPROVED
    order.paid_at = T0
    store = _FakeStore()
    now = T0 + datetime.timedelta(hours=48)

    result = await ExpirePendingPayment(store).execute(order, now)

    assert store.expired_ids == []
    assert result is order
