"""Send the due order status emails (US-MAIL-01 T7, ADR 0009).

The store hands over claimed rows (the claim already counted the attempt and
leased the row); this use case decides, per row, whether to send, and marks
the result. The preference and the email are read now, not when the row was
written, so turning the emails off stops what is queued (S6).
"""

import datetime
import logging
from collections.abc import Callable
from dataclasses import dataclass

from domain.email import (
    EmailMessage,
    EmailSender,
    MailAlreadySentError,
    MailDeliveryError,
)
from domain.order_notifications import (
    ClaimedNotification,
    OrderStatusMail,
    idempotency_key,
    is_outdated,
    next_attempt_at,
    should_send,
)
from domain.repositories import OrderNotificationStore

logger = logging.getLogger(__name__)

BATCH_SIZE = 50
OrderStatusMailBuilder = Callable[[OrderStatusMail], EmailMessage]
_MAX_ERROR = 200


@dataclass(frozen=True)
class NotificationLinks:
    orders_url: str
    # (user id, issued at, bound to) -> link; the same inputs give the same
    # link. bound_to is when the emails were last turned on ("" if never).
    unsubscribe_url: Callable[[str, datetime.datetime, str], str]


@dataclass
class DispatchResult:
    sent: int = 0
    skipped: int = 0
    retried: int = 0
    failed: int = 0


class DispatchOrderNotifications:
    def __init__(
        self,
        store: OrderNotificationStore,
        sender: EmailSender,
        links: NotificationLinks,
        build_mail: OrderStatusMailBuilder,
    ):
        self.store = store
        self.sender = sender
        self.links = links
        self.build_mail = build_mail

    async def execute(self, *, now: datetime.datetime) -> DispatchResult:
        result = DispatchResult()
        # Without Resend a send can only fail: leave the rows untouched so no
        # attempt is burned until it is configured.
        if not self.sender.is_configured:
            return result
        rows = await self.store.claim_due(now=now, limit=BATCH_SIZE)
        if not rows:
            return result
        pickup = await self.store.pickup_point()
        for row in rows:
            try:
                await self._dispatch(row, pickup, now, result)
            except MailDeliveryError as exc:
                await self._retry_or_fail(row, str(exc), now, result)
            except Exception as exc:  # noqa: BLE001 - one broken row must not stop the batch
                logger.exception("order-emails: row %s could not be sent", row.id)
                # Only the class name: the message may carry customer data.
                await self._retry_or_fail(row, type(exc).__name__, now, result)
        return result

    async def _retry_or_fail(
        self,
        row: ClaimedNotification,
        error: str,
        now: datetime.datetime,
        result: DispatchResult,
    ) -> None:
        error = error[:_MAX_ERROR]
        retry_at = next_attempt_at(row.attempts, now=now)
        if retry_at is None:
            await self.store.mark_failed(row.id, error=error)
            result.failed += 1
        else:
            await self.store.mark_retry(row.id, at=retry_at, error=error)
            result.retried += 1

    async def _dispatch(
        self,
        row: ClaimedNotification,
        pickup: tuple[str, str] | None,
        now: datetime.datetime,
        result: DispatchResult,
    ) -> None:
        recipient = await self.store.recipient(row.order_id)
        if (
            recipient is None
            or not should_send(email=recipient.email, opted_in=recipient.opted_in)
            or is_outdated(row.event, order_status=recipient.order_status)
        ):
            await self.store.mark_skipped(row.id)
            result.skipped += 1
            return
        address, hours = pickup if pickup else (None, None)
        message = self.build_mail(
            OrderStatusMail(
                to=recipient.email,
                event=row.event,
                order_code=recipient.order_code,
                # The rest of the app reads the stored UTC day as is: an order
                # for Saturday is saved at 00:00 UTC (review of #268).
                order_date=recipient.order_date.astimezone(datetime.UTC).date(),
                delivery_mode=recipient.delivery_mode,
                pickup_address=address,
                pickup_hours=hours,
                orders_url=self.links.orders_url,
                unsubscribe_url=self.links.unsubscribe_url(
                    recipient.user_id,
                    row.created_at,
                    recipient.emails_enabled_at.isoformat()
                    if recipient.emails_enabled_at
                    else "",
                ),
                idempotency_key=idempotency_key(row.order_id, row.event),
            )
        )
        try:
            await self.sender.send(message)
        except MailAlreadySentError:
            # An earlier try went through and its answer was lost.
            pass
        await self.store.mark_sent(row.id, now=now)
        result.sent += 1
