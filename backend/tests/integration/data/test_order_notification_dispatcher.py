"""US-MAIL-01 T7: the dispatcher against the outbox in Postgres."""

import asyncio
import datetime
import urllib.parse
import uuid
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from core.config import settings
from data.models import (
    CustomerORM,
    OrderNotificationORM,
    StorefrontSettingsORM,
    UserORM,
)
from data.order_notification_dispatcher import run_order_notification_dispatch
from data.repositories.sql_order_notification_repository import (
    SQLOrderNotificationStore,
)
from data.repositories.sql_order_repository import SQLOrderRepository
from domain.email import EmailSender, MailDeliveryError
from domain.order import DeliveryMode, Order, OrderItem, PaymentMethod
from domain.order_email_token import read_unsubscribe_token
from domain.order_notifications import (
    FIRST_RETRY_WAIT,
    MAX_SEND_ATTEMPTS,
    SEND_LEASE,
    NotificationEvent,
)
from domain.orders import OrderItemSnapshot
from pg_support import make_test_engine

NOW = datetime.datetime(2027, 1, 2, 12, 0, tzinfo=datetime.UTC)


class RecordingSender(EmailSender):
    def __init__(self, fail=False):
        self.is_configured = True
        self.fail = fail
        self.messages = []

    async def send(self, message):
        if self.fail:
            raise MailDeliveryError("Resend no respondió")
        self.messages.append(message)


@pytest_asyncio.fixture
async def factory():
    engine = make_test_engine()
    yield async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    await engine.dispose()


async def _user(factory, *, email="ana@example.com", opted_in=True) -> str:
    user_id = str(uuid.uuid4())
    async with factory() as session:
        session.add(
            UserORM(
                id=user_id, email=email, role="customer", order_status_emails=opted_in
            )
        )
        await session.commit()
    return user_id


async def _order(factory, customer_id, *, mode=DeliveryMode.PICKUP) -> Order:
    item = OrderItem(
        product_id="p1",
        product_name="Torta",
        quantity=1,
        unit_price=Decimal("1000"),
        portions=1,
    )
    order = Order(
        customer_id=customer_id,
        customer_name="Ana",
        date=NOW,
        items=[item],
        payment_method=PaymentMethod.CASH,
        delivery_mode=mode,
    )
    order.snapshots[item.id] = OrderItemSnapshot(rounded=Decimal("1000"))
    async with factory() as session:
        await SQLOrderRepository(session).add(order)
    return order


async def _queue(factory, order_id, event=NotificationEvent.CONFIRMED, at=NOW):
    async with factory() as session:
        await SQLOrderRepository(session).enqueue_notification(order_id, event, at=at)
        await session.commit()


async def _rows(factory) -> list[OrderNotificationORM]:
    async with factory() as session:
        return list((await session.execute(select(OrderNotificationORM))).scalars())


async def _run(factory, sender, now=NOW):
    return await run_order_notification_dispatch(
        now=now, session_factory=factory, sender=sender
    )


@pytest.mark.asyncio
async def test_sends_and_marks_sent(factory):
    user_id = await _user(factory)
    order = await _order(factory, user_id)
    await _queue(factory, order.id)
    sender = RecordingSender()

    result = await _run(factory, sender)

    assert result.sent == 1
    [row] = await _rows(factory)
    assert row.status == "sent"
    assert row.attempts == 1
    assert row.sent_at is not None
    [message] = sender.messages
    assert message.to == "ana@example.com"
    assert order.code in message.subject
    assert message.idempotency_key == f"order-status:{order.id}:confirmed"


@pytest.mark.asyncio
async def test_the_unsubscribe_link_carries_a_token_for_that_user(factory):
    user_id = await _user(factory)
    order = await _order(factory, user_id)
    await _queue(factory, order.id)
    sender = RecordingSender()
    await _run(factory, sender)

    [message] = sender.messages
    header = dict(message.headers)["List-Unsubscribe"].strip("<>")
    assert header.startswith(
        f"{settings.PUBLIC_BASE_URL}/api/v1/public/order-emails/unsubscribe?token="
    )
    token = urllib.parse.parse_qs(urllib.parse.urlparse(header).query)["token"][0]
    assert read_unsubscribe_token(token, secret=settings.SECRET_KEY, now=NOW) == user_id
    assert f"{settings.PUBLIC_APP_URL}/my-orders" in message.text


@pytest.mark.asyncio
async def test_the_pickup_mail_carries_the_shop_address(factory):
    async with factory() as session:
        session.add(
            StorefrontSettingsORM(
                id="singleton",
                pickup_address="Av. San Martín 100",
                pickup_hours="de 9 a 13",
                updated_at=NOW,
            )
        )
        await session.commit()
    user_id = await _user(factory)
    order = await _order(factory, user_id)
    await _queue(factory, order.id, NotificationEvent.READY_FOR_PICKUP)
    sender = RecordingSender()
    await _run(factory, sender)
    assert "Av. San Martín 100" in sender.messages[0].text


@pytest.mark.asyncio
async def test_resend_down_retries_later_and_then_sends(factory):
    user_id = await _user(factory)
    order = await _order(factory, user_id)
    await _queue(factory, order.id)

    result = await _run(factory, RecordingSender(fail=True))
    assert result.retried == 1
    [row] = await _rows(factory)
    assert row.status == "pending"
    assert row.attempts == 1
    assert row.last_error == "Resend no respondió"
    assert row.next_attempt_at == NOW + FIRST_RETRY_WAIT

    # Not due yet: nothing happens.
    sender = RecordingSender()
    assert (await _run(factory, sender, now=NOW + FIRST_RETRY_WAIT / 2)).sent == 0
    assert sender.messages == []

    result = await _run(factory, sender, now=NOW + FIRST_RETRY_WAIT)
    assert result.sent == 1
    [row] = await _rows(factory)
    assert row.status == "sent"
    assert row.attempts == 2


@pytest.mark.asyncio
async def test_after_the_last_attempt_the_row_is_failed(factory):
    user_id = await _user(factory)
    order = await _order(factory, user_id)
    await _queue(factory, order.id)
    now = NOW
    for _ in range(MAX_SEND_ATTEMPTS):
        await _run(factory, RecordingSender(fail=True), now=now)
        [row] = await _rows(factory)
        now = max(now, row.next_attempt_at)
    [row] = await _rows(factory)
    assert row.status == "failed"
    assert row.attempts == MAX_SEND_ATTEMPTS


@pytest.mark.asyncio
async def test_preference_turned_off_after_queueing_sends_nothing(factory):
    user_id = await _user(factory)
    order = await _order(factory, user_id)
    await _queue(factory, order.id)
    async with factory() as session:
        user = await session.get(UserORM, user_id)
        user.order_status_emails = False
        await session.commit()
    sender = RecordingSender()

    result = await _run(factory, sender)

    assert result.skipped == 1
    assert sender.messages == []
    assert (await _rows(factory))[0].status == "skipped"


@pytest.mark.asyncio
async def test_an_admin_order_for_a_customer_without_account_is_skipped(factory):
    customer_id = str(uuid.uuid4())
    async with factory() as session:
        session.add(
            CustomerORM(
                id=customer_id,
                name="Bar de la esquina",
                name_norm="bar de la esquina",
                phone="3571000000",
                phone_norm="3571000000",
                created_at=NOW,
            )
        )
        await session.commit()
    order = await _order(factory, customer_id)
    await _queue(factory, order.id)
    sender = RecordingSender()

    result = await _run(factory, sender)

    assert result.skipped == 1
    assert sender.messages == []


@pytest.mark.asyncio
async def test_without_resend_nothing_is_claimed(factory):
    user_id = await _user(factory)
    order = await _order(factory, user_id)
    await _queue(factory, order.id)
    sender = RecordingSender()
    sender.is_configured = False

    await _run(factory, sender)

    [row] = await _rows(factory)
    assert (row.status, row.attempts) == ("pending", 0)


@pytest.mark.asyncio
async def test_two_dispatchers_never_take_the_same_row(factory):
    user_id = await _user(factory)
    for _ in range(6):
        order = await _order(factory, user_id)
        await _queue(factory, order.id)

    async def claim():
        async with factory() as session:
            rows = await SQLOrderNotificationStore(session).claim_due(now=NOW, limit=6)
            return {row.id for row in rows}

    first, second = await asyncio.gather(claim(), claim())
    assert first.isdisjoint(second)
    assert len(first | second) == 6
    # The claim leased every row: a third dispatcher finds nothing due.
    async with factory() as session:
        assert (
            await SQLOrderNotificationStore(session).claim_due(now=NOW, limit=6) == []
        )
    assert {row.next_attempt_at for row in await _rows(factory)} == {NOW + SEND_LEASE}


@pytest.mark.asyncio
async def test_a_send_that_died_is_taken_again_after_the_lease(factory):
    user_id = await _user(factory)
    order = await _order(factory, user_id)
    await _queue(factory, order.id)
    async with factory() as session:
        await SQLOrderNotificationStore(session).claim_due(now=NOW, limit=1)
    sender = RecordingSender()

    assert (await _run(factory, sender, now=NOW + SEND_LEASE)).sent == 1
    assert sender.messages[0].idempotency_key == f"order-status:{order.id}:confirmed"


# ─── Review of #268 ─────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_rows_queued_more_than_a_day_ago_are_dropped_not_mailed(factory):
    """Turning the emails on must not mail about weeks-old orders."""
    user_id = await _user(factory)
    old = await _order(factory, user_id)
    fresh = await _order(factory, user_id)
    await _queue(factory, old.id, at=NOW - datetime.timedelta(days=2))
    await _queue(factory, fresh.id, at=NOW - datetime.timedelta(hours=1))
    sender = RecordingSender()

    result = await _run(factory, sender)

    assert result.sent == 1
    assert [m.idempotency_key for m in sender.messages] == [
        f"order-status:{fresh.id}:confirmed"
    ]
    rows = {row.order_id: row for row in await _rows(factory)}
    assert rows[old.id].status == "skipped"
    assert rows[old.id].attempts == 0


@pytest.mark.asyncio
async def test_a_claim_that_died_on_its_last_attempt_ends_failed(factory):
    user_id = await _user(factory)
    order = await _order(factory, user_id)
    await _queue(factory, order.id)
    async with factory() as session:
        row = (await session.execute(select(OrderNotificationORM))).scalar_one()
        row.attempts = MAX_SEND_ATTEMPTS
        await session.commit()
    sender = RecordingSender()

    await _run(factory, sender)

    [row] = await _rows(factory)
    assert row.status == "failed"
    assert sender.messages == []


@pytest.mark.asyncio
async def test_an_order_stored_at_midnight_utc_keeps_its_day(factory):
    user_id = await _user(factory)
    order = await _order(factory, user_id)
    async with factory() as session:
        from data.models import OrderORM

        orm = await session.get(OrderORM, order.id)
        orm.date = datetime.datetime(2027, 1, 9, 0, 0, tzinfo=datetime.UTC)
        await session.commit()
    await _queue(factory, order.id)
    sender = RecordingSender()

    await _run(factory, sender)

    assert "sábado 9 de enero" in sender.messages[0].text


@pytest.mark.asyncio
async def test_a_retry_sends_the_same_body(factory):
    user_id = await _user(factory)
    order = await _order(factory, user_id)
    await _queue(factory, order.id)

    class FailOnceRecording(RecordingSender):
        async def send(self, message):
            self.messages.append(message)
            if len(self.messages) == 1:
                raise MailDeliveryError("Resend no respondió")

    sender = FailOnceRecording()
    await _run(factory, sender)
    await _run(factory, sender, now=NOW + FIRST_RETRY_WAIT)

    first, second = sender.messages
    assert first.idempotency_key == second.idempotency_key
    assert (first.html, first.text, first.headers) == (
        second.html,
        second.text,
        second.headers,
    )
    assert (await _rows(factory))[0].status == "sent"


@pytest.mark.asyncio
async def test_a_key_resend_already_took_is_marked_sent(factory):
    from domain.email import MailAlreadySentError

    user_id = await _user(factory)
    order = await _order(factory, user_id)
    await _queue(factory, order.id)

    class AlreadySent(RecordingSender):
        async def send(self, message):
            raise MailAlreadySentError("ya enviado")

    result = await _run(factory, AlreadySent())

    assert result.sent == 1
    assert (await _rows(factory))[0].status == "sent"


# ─── Review of #268 ─────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_a_mail_the_order_already_moved_past_is_skipped(factory):
    from sqlalchemy import update

    from data.models import OrderORM

    user_id = await _user(factory)
    order = await _order(factory, user_id)
    await _queue(factory, order.id, NotificationEvent.CONFIRMED)
    async with factory() as session:
        await session.execute(
            update(OrderORM).where(OrderORM.id == order.id).values(status="cancelled")
        )
        await session.commit()
    sender = RecordingSender()

    result = await _run(factory, sender)

    assert result.skipped == 1 and result.sent == 0
    assert sender.messages == []
    [row] = await _rows(factory)
    assert row.status == "skipped"


@pytest.mark.asyncio
async def test_the_link_is_signed_with_when_the_emails_were_turned_on(factory):
    from sqlalchemy import update

    from domain.order_email_token import InvalidUnsubscribeToken

    user_id = await _user(factory)
    switched_on = datetime.datetime(2026, 12, 30, 8, 0, tzinfo=datetime.UTC)
    async with factory() as session:
        await session.execute(
            update(UserORM)
            .where(UserORM.id == user_id)
            .values(order_emails_enabled_at=switched_on)
        )
        await session.commit()
    order = await _order(factory, user_id)
    await _queue(factory, order.id)
    sender = RecordingSender()
    await _run(factory, sender)

    [message] = sender.messages
    header = dict(message.headers)["List-Unsubscribe"].strip("<>")
    token = urllib.parse.parse_qs(urllib.parse.urlparse(header).query)["token"][0]
    assert (
        read_unsubscribe_token(
            token, secret=settings.SECRET_KEY, now=NOW, bound_to=switched_on.isoformat()
        )
        == user_id
    )
    with pytest.raises(InvalidUnsubscribeToken):
        read_unsubscribe_token(token, secret=settings.SECRET_KEY, now=NOW)
