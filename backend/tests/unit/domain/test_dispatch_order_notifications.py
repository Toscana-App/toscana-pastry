"""US-MAIL-01 T7: what the dispatcher does with each claimed row."""

import datetime
from dataclasses import dataclass, field

import pytest

from data.mail.templates import build_order_status_email
from domain.email import EmailMessage, EmailSender, MailDeliveryError
from domain.order import DeliveryMode
from domain.order_notifications import (
    FIRST_RETRY_WAIT,
    MAX_SEND_ATTEMPTS,
    ClaimedNotification,
    NotificationEvent,
    NotificationRecipient,
)
from domain.use_cases.dispatch_order_notifications import (
    DispatchOrderNotifications,
    NotificationLinks,
)

NOW = datetime.datetime(2027, 1, 2, 12, 0, tzinfo=datetime.UTC)


@dataclass
class FakeStore:
    rows: list[ClaimedNotification]
    recipients: dict[str, NotificationRecipient | None]
    pickup: tuple[str, str] | None = ("Av. San Martín 100", "de 9 a 13")
    sent: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    retried: list[tuple[str, datetime.datetime, str]] = field(default_factory=list)
    failed: list[tuple[str, str]] = field(default_factory=list)
    claims: int = 0

    async def claim_due(self, *, now, limit):
        self.claims += 1
        rows, self.rows = self.rows[:limit], self.rows[limit:]
        return rows

    async def recipient(self, order_id):
        return self.recipients.get(order_id)

    async def pickup_point(self):
        return self.pickup

    async def mark_sent(self, notification_id, *, now):
        self.sent.append(notification_id)

    async def mark_skipped(self, notification_id):
        self.skipped.append(notification_id)

    async def mark_retry(self, notification_id, *, at, error):
        self.retried.append((notification_id, at, error))

    async def mark_failed(self, notification_id, *, error):
        self.failed.append((notification_id, error))


class FakeSender(EmailSender):
    def __init__(self, *, fail: bool = False, configured: bool = True):
        self.fail = fail
        self.is_configured = configured
        self.messages: list[EmailMessage] = []

    async def send(self, message):
        if self.fail:
            raise MailDeliveryError("status 503")
        self.messages.append(message)


LINKS = NotificationLinks(
    orders_url="https://app.toscana.test/my-orders",
    unsubscribe_url=lambda user_id, issued_at, bound_to: (
        f"https://api.toscana.test/unsub?token=t-{user_id}-{issued_at:%Y%m%d%H%M}"
    ),
)
QUEUED_AT = datetime.datetime(2027, 1, 2, 11, 0, tzinfo=datetime.UTC)


def _row(nid="n1", order_id="o1", event=NotificationEvent.CONFIRMED, attempts=1):
    return ClaimedNotification(
        id=nid,
        order_id=order_id,
        event=event,
        attempts=attempts,
        created_at=QUEUED_AT,
    )


def _recipient(**overrides):
    values = {
        "user_id": "u1",
        "email": "ana@example.com",
        "opted_in": True,
        "order_code": "TOS-0001",
        "order_date": datetime.datetime(2027, 1, 9, 15, 0, tzinfo=datetime.UTC),
        "delivery_mode": DeliveryMode.PICKUP,
    }
    values.update(overrides)
    return NotificationRecipient(**values)


async def _run(store, sender=None):
    sender = sender or FakeSender()
    result = await DispatchOrderNotifications(
        store, sender, LINKS, build_order_status_email
    ).execute(now=NOW)
    return result, sender


@pytest.mark.asyncio
async def test_sends_and_marks_sent():
    store = FakeStore(rows=[_row()], recipients={"o1": _recipient()})
    result, sender = await _run(store)
    assert store.sent == ["n1"]
    assert result.sent == 1
    message = sender.messages[0]
    assert message.to == "ana@example.com"
    assert message.idempotency_key == "order-status:o1:confirmed"
    assert "TOS-0001" in message.subject
    assert "https://api.toscana.test/unsub?token=t-u1-202701021100" in message.text
    assert "https://app.toscana.test/my-orders" in message.text
    assert "Av. San Martín 100" in message.text


@pytest.mark.asyncio
async def test_the_order_date_is_the_stored_day_as_the_rest_of_the_app_reads_it():
    """Review of #268: an order for Saturday 9/1 is stored at 00:00 UTC; in
    Argentina that is Friday 21:00, but the mail must say Saturday."""
    midnight = datetime.datetime(2027, 1, 9, 0, 0, tzinfo=datetime.UTC)
    store = FakeStore(rows=[_row()], recipients={"o1": _recipient(order_date=midnight)})
    _, sender = await _run(store)
    assert "sábado 9 de enero" in sender.messages[0].text
    assert "viernes 8 de enero" not in sender.messages[0].text


@pytest.mark.asyncio
async def test_preference_off_skips_without_sending():
    store = FakeStore(rows=[_row()], recipients={"o1": _recipient(opted_in=False)})
    result, sender = await _run(store)
    assert store.skipped == ["n1"]
    assert sender.messages == []
    assert result.skipped == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("recipient", [None, "no-email"])
async def test_no_portal_user_or_no_email_skips(recipient):
    value = None if recipient is None else _recipient(email=None)
    store = FakeStore(rows=[_row()], recipients={"o1": value})
    _, sender = await _run(store)
    assert store.skipped == ["n1"]
    assert sender.messages == []


@pytest.mark.asyncio
async def test_a_failed_send_is_retried_later_with_a_growing_wait():
    store = FakeStore(rows=[_row(attempts=2)], recipients={"o1": _recipient()})
    result, _ = await _run(store, FakeSender(fail=True))
    [(nid, at, error)] = store.retried
    assert nid == "n1"
    assert at == NOW + FIRST_RETRY_WAIT * 2
    assert error == "status 503"
    assert result.retried == 1
    assert store.sent == []


@pytest.mark.asyncio
async def test_the_last_attempt_marks_failed():
    store = FakeStore(
        rows=[_row(attempts=MAX_SEND_ATTEMPTS)], recipients={"o1": _recipient()}
    )
    result, _ = await _run(store, FakeSender(fail=True))
    assert store.failed == [("n1", "status 503")]
    assert store.retried == []
    assert result.failed == 1


@pytest.mark.asyncio
async def test_without_resend_configured_nothing_is_claimed():
    store = FakeStore(rows=[_row()], recipients={"o1": _recipient()})
    result, _ = await _run(store, FakeSender(configured=False))
    assert store.claims == 0
    assert result.sent == 0


@pytest.mark.asyncio
async def test_one_bad_row_does_not_stop_the_others():
    store = FakeStore(
        rows=[_row("n1", "o1"), _row("n2", "o2")],
        recipients={"o1": _recipient(), "o2": _recipient(user_id="u2")},
    )

    class FlakySender(FakeSender):
        async def send(self, message):
            if message.idempotency_key.startswith("order-status:o1"):
                raise MailDeliveryError("Resend no respondió")
            self.messages.append(message)

    await _run(store, FlakySender())
    assert store.sent == ["n2"]
    assert [nid for nid, _, _ in store.retried] == ["n1"]


# Review of #268.


@pytest.mark.asyncio
async def test_the_unsubscribe_link_is_the_same_on_every_retry():
    """The body must not change between tries: Resend dedupes by key."""
    texts = []
    for _ in range(2):
        store = FakeStore(rows=[_row()], recipients={"o1": _recipient()})
        _, sender = await _run(store)
        texts.append(sender.messages[0].text)
    assert texts[0] == texts[1]


@pytest.mark.asyncio
async def test_a_key_resend_already_took_reads_as_sent():
    from domain.email import MailAlreadySentError

    class AlreadySent(FakeSender):
        async def send(self, message):
            raise MailAlreadySentError("ya enviado")

    store = FakeStore(rows=[_row(attempts=3)], recipients={"o1": _recipient()})
    result, _ = await _run(store, AlreadySent())
    assert store.sent == ["n1"]
    assert store.retried == [] and store.failed == []
    assert result.sent == 1


@pytest.mark.asyncio
async def test_an_unexpected_error_on_one_row_is_retried_and_the_rest_go_on():
    store = FakeStore(
        rows=[_row("n1", "o1"), _row("n2", "o2")],
        recipients={"o1": _recipient(), "o2": _recipient(user_id="u2")},
    )

    def broken_builder(mail):
        if mail.idempotency_key.startswith("order-status:o1"):
            raise KeyError("plantilla rota")
        return build_order_status_email(mail)

    result = await DispatchOrderNotifications(
        store, FakeSender(), LINKS, broken_builder
    ).execute(now=NOW)
    assert store.sent == ["n2"]
    [(nid, _, error)] = store.retried
    assert nid == "n1"
    assert error == "KeyError"
    assert result.retried == 1


@pytest.mark.asyncio
async def test_an_unexpected_error_on_the_last_attempt_marks_failed():
    class Recipientless(FakeStore):
        async def recipient(self, order_id):
            raise RuntimeError("boom")

    store = Recipientless(
        rows=[_row(attempts=MAX_SEND_ATTEMPTS)], recipients={"o1": _recipient()}
    )
    await _run(store)
    assert store.failed == [("n1", "RuntimeError")]


# Review of #268: a mail the order already left behind is not sent.


@pytest.mark.parametrize(
    ("event", "current", "sent"),
    [
        (NotificationEvent.CONFIRMED, "confirmed", True),
        (NotificationEvent.CONFIRMED, "preparing", True),
        (NotificationEvent.CONFIRMED, "pending_delivery", False),
        (NotificationEvent.CONFIRMED, "cancelled", False),
        (NotificationEvent.READY_FOR_PICKUP, "delivered", False),
        (NotificationEvent.OUT_FOR_DELIVERY, "pending_delivery", True),
        (NotificationEvent.DELIVERED, "delivered", True),
        (NotificationEvent.CANCELLED_BY_SHOP, "cancelled", True),
    ],
)
async def test_a_mail_the_order_moved_past_is_skipped(event, current, sent):
    store = FakeStore(
        rows=[_row(event=event)], recipients={"o1": _recipient(order_status=current)}
    )

    result, sender = await _run(store)

    assert (store.sent == ["n1"]) is sent
    assert (store.skipped == ["n1"]) is (not sent)
    assert len(sender.messages) == (1 if sent else 0)


async def test_the_unsubscribe_link_is_bound_to_the_last_switch_on():
    seen = []
    links = NotificationLinks(
        orders_url=LINKS.orders_url,
        unsubscribe_url=lambda user_id, issued_at, bound_to: (
            seen.append(bound_to) or "https://api.toscana.test/unsub?token=t"
        ),
    )
    switched_on = datetime.datetime(2026, 12, 30, 8, 0, tzinfo=datetime.UTC)
    store = FakeStore(
        rows=[_row()], recipients={"o1": _recipient(emails_enabled_at=switched_on)}
    )

    await DispatchOrderNotifications(
        store, FakeSender(), links, build_order_status_email
    ).execute(now=NOW)

    assert seen == [switched_on.isoformat()]
