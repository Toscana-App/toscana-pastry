"""Order status emails (US-MAIL-01): which change mails what, and retries.

A row in `order_notifications` is written in the same commit as the status
change (outbox, ADR 0009); the dispatcher sends it later and retries with a
growing wait. One row per (order, event): the same change processed twice
sends one mail, and the same key goes to Resend as `Idempotency-Key`.
"""

import datetime
from dataclasses import dataclass
from enum import StrEnum

from domain.cancellation import CancelledBy
from domain.order import DeliveryMode
from domain.order_states import OrderStatus


class NotificationEvent(StrEnum):
    CONFIRMED = "confirmed"
    READY_FOR_PICKUP = "ready_for_pickup"
    OUT_FOR_DELIVERY = "out_for_delivery"
    CANCELLED_BY_SHOP = "cancelled_by_shop"
    CANCELLED_BY_CUSTOMER = "cancelled_by_customer"
    CANCELLED_UNPAID = "cancelled_unpaid"
    DELIVERED = "delivered"


class NotificationStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"
    # No portal user with email, or the customer turned the emails off.
    SKIPPED = "skipped"


MAX_SEND_ATTEMPTS = 6
FIRST_RETRY_WAIT = datetime.timedelta(minutes=1)
# While a dispatcher sends a claimed row, nobody else takes it; after this
# lease a crashed send is retried (Resend dedupes by Idempotency-Key).
SEND_LEASE = datetime.timedelta(minutes=5)
# A row older than this is not sent: turning the emails on must not mail
# customers about orders from weeks ago (review of #268).
STALE_AFTER = datetime.timedelta(days=1)

_CANCELLATION_EVENTS = {
    CancelledBy.CUSTOMER: NotificationEvent.CANCELLED_BY_CUSTOMER,
    CancelledBy.ADMIN: NotificationEvent.CANCELLED_BY_SHOP,
    CancelledBy.SYSTEM: NotificationEvent.CANCELLED_UNPAID,
}


def event_for_status(
    status: OrderStatus | str, *, delivery_mode: DeliveryMode | str
) -> NotificationEvent | None:
    """The mail of a non-cancel status; `preparing` and `new` send none."""
    status = OrderStatus(status)
    if status == OrderStatus.CANCELLED:
        raise ValueError("a cancellation mail depends on who cancelled")
    if status == OrderStatus.CONFIRMED:
        return NotificationEvent.CONFIRMED
    if status == OrderStatus.PENDING_DELIVERY:
        if DeliveryMode(delivery_mode) == DeliveryMode.PICKUP:
            return NotificationEvent.READY_FOR_PICKUP
        return NotificationEvent.OUT_FOR_DELIVERY
    if status == OrderStatus.DELIVERED:
        return NotificationEvent.DELIVERED
    return None


def event_for_cancellation(by: CancelledBy | str) -> NotificationEvent:
    """D-D2: "Cancelaste" for the customer, "Cancelamos" otherwise."""
    return _CANCELLATION_EVENTS[CancelledBy(by)]


def idempotency_key(order_id: str, event: NotificationEvent | str) -> str:
    return f"order-status:{order_id}:{NotificationEvent(event).value}"


def next_attempt_at(
    attempts: int, *, now: datetime.datetime
) -> datetime.datetime | None:
    """When to retry after `attempts` failed sends; None after the last one."""
    if attempts >= MAX_SEND_ATTEMPTS:
        return None
    return now + FIRST_RETRY_WAIT * (2 ** (attempts - 1))


def should_send(*, email: str | None, opted_in: bool) -> bool:
    return bool(email) and opted_in


@dataclass(frozen=True)
class ClaimedNotification:
    """A due row the dispatcher took; `attempts` already counts this send."""

    id: str
    order_id: str
    event: NotificationEvent
    attempts: int
    # When the row was queued: the unsubscribe token is issued from it, so
    # every retry sends the same body under the same Idempotency-Key.
    created_at: datetime.datetime


@dataclass(frozen=True)
class NotificationRecipient:
    """Who gets the mail of an order, read when it is sent (S6)."""

    user_id: str
    email: str | None
    opted_in: bool
    order_code: str
    order_date: datetime.datetime
    delivery_mode: DeliveryMode
    # The order's status now: a mail it already left behind is not sent.
    order_status: str = OrderStatus.CONFIRMED.value
    # When the customer last turned the emails on: it binds the unsubscribe
    # link (review of #268).
    emails_enabled_at: datetime.datetime | None = None


# How far along the order is, as the mails see it: `preparing` sends no mail
# and is still "confirmed" news. `cancelled` is past every other mail.
_PROGRESS: dict[str, int] = {
    OrderStatus.NEW.value: 0,
    OrderStatus.CONFIRMED.value: 1,
    OrderStatus.PREPARING.value: 1,
    OrderStatus.PENDING_DELIVERY.value: 2,
    OrderStatus.DELIVERED.value: 3,
    OrderStatus.CANCELLED.value: 4,
}
_EVENT_PROGRESS: dict[NotificationEvent, int] = {
    NotificationEvent.CONFIRMED: 1,
    NotificationEvent.READY_FOR_PICKUP: 2,
    NotificationEvent.OUT_FOR_DELIVERY: 2,
    NotificationEvent.DELIVERED: 3,
    NotificationEvent.CANCELLED_BY_SHOP: 4,
    NotificationEvent.CANCELLED_BY_CUSTOMER: 4,
    NotificationEvent.CANCELLED_UNPAID: 4,
}


def is_outdated(event: NotificationEvent | str, *, order_status: str) -> bool:
    """The order already moved past this mail (a late retry): do not send it.

    Without it a "Confirmamos tu pedido" that retries could arrive after
    "Cancelamos tu pedido" (review of #268).
    """
    return _PROGRESS.get(order_status, 0) > _EVENT_PROGRESS[NotificationEvent(event)]


@dataclass(frozen=True)
class OrderStatusMail:
    """What the template needs to write one order status email."""

    to: str
    event: NotificationEvent
    order_code: str
    order_date: datetime.date
    delivery_mode: DeliveryMode
    pickup_address: str | None
    pickup_hours: str | None
    orders_url: str
    unsubscribe_url: str
    idempotency_key: str
