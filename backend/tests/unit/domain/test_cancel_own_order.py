"""US-CAN-01 T1: the customer cancels, or asks to cancel, an order still `new`."""

import datetime
from decimal import Decimal

import pytest

from domain.cancellation import (
    CancelledBy,
    CancelOutcome,
    CancelValidationError,
    OrderNotCancellableError,
    validate_cancel_reason,
)
from domain.order import Order, OrderItem, PaymentMethod
from domain.order_states import OrderStatus
from domain.payment_states import PaymentStatus
from domain.use_cases.cancel_own_order import CancelOwnOrder, OwnOrderNotFoundError

NOW = datetime.datetime(2027, 1, 2, 12, 0, tzinfo=datetime.UTC)
OWNER = "u-owner"


def _order(**overrides) -> Order:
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
    }
    values.update(overrides)
    return Order(**values)


class FakeStore:
    def __init__(self, order: Order | None) -> None:
        self.order = order
        self.cancelled: list[dict] = []
        self.requested: list[dict] = []
        self.commits = 0
        self.rollbacks = 0

    async def lock_order(self, order_id):
        return self.order

    async def mark_cancelled(self, order_id, **kwargs):
        self.cancelled.append(kwargs)

    async def mark_cancel_requested(self, order_id, **kwargs):
        self.requested.append(kwargs)

    async def enqueue_notification(self, order_id, event, *, at):
        self.notifications = [*getattr(self, "notifications", []), (order_id, event)]

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1


async def _run(store, **kwargs):
    values = {"customer_id": OWNER, "reason": None, "note": None, "now": NOW}
    values.update(kwargs)
    return await CancelOwnOrder(store).execute("o1", **values)


async def test_new_cash_order_is_cancelled_by_the_customer():
    store = FakeStore(_order())

    result = await _run(store, reason="Me equivoqué al pedir")

    assert result.outcome is CancelOutcome.CANCELLED
    assert result.order.status == OrderStatus.CANCELLED
    assert result.order.cancelled_by is CancelledBy.CUSTOMER
    assert store.cancelled == [
        {
            "by": CancelledBy.CUSTOMER,
            "previous_status": OrderStatus.NEW,
            "reason": "Me equivoqué al pedir",
            "note": None,
            "actor_id": OWNER,
            "at": NOW,
        }
    ]
    assert store.commits == 1


async def test_mercadopago_not_started_is_cancelled():
    store = FakeStore(
        _order(payment_method=PaymentMethod.MERCADOPAGO, payment_status=None)
    )
    assert (await _run(store)).outcome is CancelOutcome.CANCELLED


@pytest.mark.parametrize(
    "overrides",
    [
        # Mercado Pago in progress (decision 5).
        {
            "payment_method": PaymentMethod.MERCADOPAGO,
            "payment_status": PaymentStatus.PENDING,
        },
        # Approved payment.
        {
            "payment_method": PaymentMethod.MERCADOPAGO,
            "payment_status": PaymentStatus.APPROVED,
            "paid_at": NOW,
            "payment_reference": "mp-1",
        },
        # PC1: transfer receipt uploaded and not rejected.
        {
            "payment_method": PaymentMethod.TRANSFER,
            "receipt_file": "pdf",
            "receipt_uploaded_at": NOW,
        },
    ],
)
async def test_an_order_with_a_payment_becomes_a_request(overrides):
    store = FakeStore(_order(**overrides))

    result = await _run(store, reason="Otro motivo", note="Me mudé")

    assert result.outcome is CancelOutcome.REQUESTED
    assert result.order.status == OrderStatus.NEW
    assert result.order.cancel_requested_at == NOW
    assert store.cancelled == []
    assert store.requested == [
        {"reason": "Otro motivo", "note": "Me mudé", "actor_id": OWNER, "at": NOW}
    ]


async def test_transfer_without_receipt_is_cancelled():
    store = FakeStore(_order(payment_method=PaymentMethod.TRANSFER))
    assert (await _run(store)).outcome is CancelOutcome.CANCELLED


async def test_transfer_with_a_deleted_receipt_is_cancelled():
    store = FakeStore(
        _order(
            payment_method=PaymentMethod.TRANSFER,
            receipt_file="pdf",
            receipt_uploaded_at=NOW,
            receipt_deleted_at=NOW,
        )
    )
    assert (await _run(store)).outcome is CancelOutcome.CANCELLED


@pytest.mark.parametrize(
    "status",
    [OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.DELIVERED],
)
async def test_an_order_past_new_is_not_cancellable(status):
    store = FakeStore(_order(status=status))
    with pytest.raises(OrderNotCancellableError):
        await _run(store)
    assert store.cancelled == [] and store.commits == 0
    assert store.rollbacks == 1


async def test_an_order_cancelled_by_someone_else_is_not_cancellable():
    store = FakeStore(
        _order(status=OrderStatus.CANCELLED, cancelled_by=CancelledBy.ADMIN)
    )
    with pytest.raises(OrderNotCancellableError):
        await _run(store)


async def test_cancelling_twice_is_idempotent():
    store = FakeStore(
        _order(status=OrderStatus.CANCELLED, cancelled_by=CancelledBy.CUSTOMER)
    )
    result = await _run(store)
    assert result.outcome is CancelOutcome.CANCELLED
    assert store.cancelled == [] and store.commits == 0


async def test_a_second_request_does_not_duplicate():
    store = FakeStore(
        _order(
            payment_method=PaymentMethod.MERCADOPAGO,
            payment_status=PaymentStatus.PENDING,
            cancel_requested_at=NOW,
        )
    )
    result = await _run(store)
    assert result.outcome is CancelOutcome.REQUESTED
    assert store.requested == [] and store.commits == 0


@pytest.mark.parametrize("order", [None, "other-owner"])
async def test_missing_or_foreign_orders_are_not_found(order):
    store = FakeStore(None if order is None else _order(customer_id=order))
    with pytest.raises(OwnOrderNotFoundError):
        await _run(store)
    assert store.cancelled == [] and store.requested == []


def test_reason_must_be_one_of_the_list():
    with pytest.raises(CancelValidationError):
        validate_cancel_reason("Porque sí", None)


def test_note_only_goes_with_other_reason():
    with pytest.raises(CancelValidationError):
        validate_cancel_reason("Cambié la fecha", "una nota")


def test_note_over_200_is_rejected():
    with pytest.raises(CancelValidationError):
        validate_cancel_reason("Otro motivo", "x" * 201)


def test_blank_note_is_dropped():
    assert validate_cancel_reason("Otro motivo", "   ") == ("Otro motivo", None)


def test_no_reason_is_fine():
    assert validate_cancel_reason(None, None) == (None, None)


def test_cash_never_counts_as_a_payment():
    assert _order().counts_as_paid_for_cancellation() is False


def test_rejected_transfer_receipt_does_not_count():
    order = _order(
        payment_method=PaymentMethod.TRANSFER,
        payment_status=PaymentStatus.REJECTED,
        receipt_file="pdf",
        receipt_uploaded_at=NOW,
    )
    assert order.counts_as_paid_for_cancellation() is False


async def test_customer_cancel_queues_cancelaste_mail():
    store = FakeStore(_order())
    await _run(store)
    assert store.notifications == [(store.order.id, "cancelled_by_customer")]


async def test_a_request_queues_no_mail():
    store = FakeStore(
        _order(
            payment_method=PaymentMethod.MERCADOPAGO,
            payment_status=PaymentStatus.PENDING,
        )
    )
    await _run(store)
    assert getattr(store, "notifications", []) == []
