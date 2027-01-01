"""US-TRA-01 T6: when a portal order still waits for a transfer, and how much."""

import datetime
from decimal import Decimal

import pytest

from domain.order import Order, OrderItem, PaymentMethod
from domain.order_states import OrderStatus

NOW = datetime.datetime(2026, 12, 26, 12, 0, tzinfo=datetime.UTC)


def _order(**overrides) -> Order:
    values = {
        "customer_id": "u1",
        "date": NOW,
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
    return Order(**values)


def test_transfer_order_without_receipt_awaits_the_transfer():
    assert _order().awaits_transfer() is True


def test_amount_due_is_total_minus_discount_with_two_decimals():
    assert _order().amount_due == Decimal("12500.00")
    assert str(_order(discount_amount=Decimal("1250")).amount_due) == "11250.00"


@pytest.mark.parametrize("method", [PaymentMethod.CASH, PaymentMethod.MERCADOPAGO])
def test_other_payment_methods_do_not_await_a_transfer(method):
    assert _order(payment_method=method).awaits_transfer() is False


@pytest.mark.parametrize(
    "status", [OrderStatus.CONFIRMED, OrderStatus.CANCELLED, OrderStatus.DELIVERED]
)
def test_orders_past_new_do_not_await_a_transfer(status):
    assert _order(status=status).awaits_transfer() is False


def test_an_uploaded_receipt_stops_the_wait():
    order = _order(receipt_file="r.pdf", receipt_uploaded_at=NOW)
    assert order.awaits_transfer() is False


def test_a_deleted_receipt_brings_the_wait_back():
    order = _order(
        receipt_file="r.pdf", receipt_uploaded_at=NOW, receipt_deleted_at=NOW
    )
    assert order.awaits_transfer() is True
