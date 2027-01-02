"""US-MAIL-01 T2: which status change mails what, and the retry policy."""

import datetime

import pytest

from domain.cancellation import CancelledBy
from domain.order import DeliveryMode
from domain.order_notifications import (
    MAX_SEND_ATTEMPTS,
    NotificationEvent,
    event_for_cancellation,
    event_for_status,
    idempotency_key,
    next_attempt_at,
    should_send,
)
from domain.order_states import OrderStatus

NOW = datetime.datetime(2027, 1, 2, 12, 0, tzinfo=datetime.UTC)


@pytest.mark.parametrize(
    ("status", "mode", "event"),
    [
        (OrderStatus.CONFIRMED, DeliveryMode.DELIVERY, NotificationEvent.CONFIRMED),
        (OrderStatus.PREPARING, DeliveryMode.DELIVERY, None),
        (OrderStatus.NEW, DeliveryMode.DELIVERY, None),
        (
            OrderStatus.PENDING_DELIVERY,
            DeliveryMode.PICKUP,
            NotificationEvent.READY_FOR_PICKUP,
        ),
        (
            OrderStatus.PENDING_DELIVERY,
            DeliveryMode.DELIVERY,
            NotificationEvent.OUT_FOR_DELIVERY,
        ),
        (OrderStatus.DELIVERED, DeliveryMode.PICKUP, NotificationEvent.DELIVERED),
    ],
)
def test_each_status_maps_to_its_mail(status, mode, event):
    assert event_for_status(status, delivery_mode=mode) == event


def test_the_stored_strings_work_too():
    assert (
        event_for_status("pending_delivery", delivery_mode="pickup")
        is NotificationEvent.READY_FOR_PICKUP
    )


def test_cancelled_goes_through_who_cancelled():
    with pytest.raises(ValueError):
        event_for_status(OrderStatus.CANCELLED, delivery_mode=DeliveryMode.DELIVERY)


@pytest.mark.parametrize(
    ("by", "event"),
    [
        (CancelledBy.CUSTOMER, NotificationEvent.CANCELLED_BY_CUSTOMER),
        (CancelledBy.ADMIN, NotificationEvent.CANCELLED_BY_SHOP),
        (CancelledBy.SYSTEM, NotificationEvent.CANCELLED_UNPAID),
        ("admin", NotificationEvent.CANCELLED_BY_SHOP),
    ],
)
def test_three_cancellation_variants(by, event):
    assert event_for_cancellation(by) is event


def test_idempotency_key_is_stable_and_per_event():
    key = idempotency_key("o1", NotificationEvent.CONFIRMED)
    assert key == idempotency_key("o1", NotificationEvent.CONFIRMED)
    assert key != idempotency_key("o1", NotificationEvent.DELIVERED)
    assert key != idempotency_key("o2", NotificationEvent.CONFIRMED)
    assert len(key) <= 256


def test_the_wait_grows_with_each_attempt():
    waits = [next_attempt_at(attempt, now=NOW) - NOW for attempt in range(1, 6)]
    assert waits == sorted(waits)
    assert waits[0] == datetime.timedelta(minutes=1)
    assert waits[1] == datetime.timedelta(minutes=2)


def test_there_is_a_last_attempt():
    assert next_attempt_at(MAX_SEND_ATTEMPTS, now=NOW) is None


@pytest.mark.parametrize(
    ("email", "opted_in", "expected"),
    [
        ("cliente@example.com", True, True),
        ("cliente@example.com", False, False),
        (None, True, False),
        ("", True, False),
    ],
)
def test_who_gets_a_mail(email, opted_in, expected):
    assert should_send(email=email, opted_in=opted_in) is expected
