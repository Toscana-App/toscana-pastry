"""Outbox of order status emails, as the dispatcher sees it (US-MAIL-01 T7).

The claim runs in its own short transaction: `FOR UPDATE SKIP LOCKED` so two
dispatchers never take the same row, then the row is leased by moving
`next_attempt_at` forward and the attempt is counted before anything is sent.
The send happens with no lock held; a dispatcher that dies mid-send leaves
the row to be taken again once the lease ends (Resend dedupes by key).
"""

import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from data.models import (
    OrderNotificationORM,
    OrderORM,
    StorefrontSettingsORM,
    UserORM,
)
from domain.order import DeliveryMode
from domain.order_notifications import (
    MAX_SEND_ATTEMPTS,
    SEND_LEASE,
    STALE_AFTER,
    ClaimedNotification,
    NotificationEvent,
    NotificationRecipient,
    NotificationStatus,
)
from domain.repositories import OrderNotificationStore

_STOREFRONT_ID = "singleton"


class SQLOrderNotificationStore(OrderNotificationStore):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def claim_due(
        self, *, now: datetime.datetime, limit: int
    ) -> list[ClaimedNotification]:
        pending = OrderNotificationORM.status == NotificationStatus.PENDING.value
        # Queued more than a day ago (the emails were off, or Resend was down
        # that long): not news any more, so it is dropped, not mailed.
        await self.session.execute(
            update(OrderNotificationORM)
            .where(pending, OrderNotificationORM.created_at < now - STALE_AFTER)
            .values(status=NotificationStatus.SKIPPED.value, last_error="vencido")
        )
        # A claim whose dispatcher died on its last attempt: no retry is left.
        await self.session.execute(
            update(OrderNotificationORM)
            .where(
                pending,
                OrderNotificationORM.attempts >= MAX_SEND_ATTEMPTS,
                OrderNotificationORM.next_attempt_at <= now,
            )
            .values(status=NotificationStatus.FAILED.value, last_error="sin respuesta")
        )
        rows = (
            (
                await self.session.execute(
                    select(OrderNotificationORM)
                    .where(pending, OrderNotificationORM.next_attempt_at <= now)
                    .order_by(OrderNotificationORM.next_attempt_at)
                    .limit(limit)
                    .with_for_update(skip_locked=True)
                )
            )
            .scalars()
            .all()
        )
        claimed = []
        for row in rows:
            row.attempts += 1
            row.next_attempt_at = now + SEND_LEASE
            claimed.append(
                ClaimedNotification(
                    id=row.id,
                    order_id=row.order_id,
                    event=NotificationEvent(row.event),
                    attempts=row.attempts,
                    created_at=_aware(row.created_at),
                )
            )
        await self.session.commit()
        return claimed

    async def recipient(self, order_id: str) -> NotificationRecipient | None:
        row = (
            await self.session.execute(
                select(
                    OrderORM.code,
                    OrderORM.date,
                    OrderORM.delivery_mode,
                    OrderORM.status,
                    UserORM.id,
                    UserORM.email,
                    UserORM.order_status_emails,
                    UserORM.order_emails_enabled_at,
                )
                # Admin orders for a customer without an account point to the
                # customers table: no user row, no mail (S6).
                .join(UserORM, UserORM.id == OrderORM.customer_id)
                .where(OrderORM.id == order_id)
            )
        ).first()
        if row is None:
            return None
        (
            code,
            date,
            delivery_mode,
            order_status,
            user_id,
            email,
            opted_in,
            enabled_at,
        ) = row
        return NotificationRecipient(
            user_id=user_id,
            email=email or None,
            opted_in=bool(opted_in),
            order_code=code,
            order_date=_aware(date),
            delivery_mode=DeliveryMode(delivery_mode),
            order_status=str(order_status),
            emails_enabled_at=_aware(enabled_at) if enabled_at else None,
        )

    async def pickup_point(self) -> tuple[str, str] | None:
        row = (
            await self.session.execute(
                select(
                    StorefrontSettingsORM.pickup_address,
                    StorefrontSettingsORM.pickup_hours,
                ).where(StorefrontSettingsORM.id == _STOREFRONT_ID)
            )
        ).first()
        if row is None or not row.pickup_address or not row.pickup_hours:
            return None
        return row.pickup_address, row.pickup_hours

    async def mark_sent(self, notification_id: str, *, now: datetime.datetime) -> None:
        await self._update(
            notification_id,
            status=NotificationStatus.SENT.value,
            sent_at=now,
            last_error=None,
        )

    async def mark_skipped(self, notification_id: str) -> None:
        await self._update(notification_id, status=NotificationStatus.SKIPPED.value)

    async def mark_retry(
        self, notification_id: str, *, at: datetime.datetime, error: str
    ) -> None:
        # Called after a failure, which may have left the transaction aborted.
        await self.session.rollback()
        await self._update(notification_id, next_attempt_at=at, last_error=error)

    async def mark_failed(self, notification_id: str, *, error: str) -> None:
        await self.session.rollback()
        await self._update(
            notification_id, status=NotificationStatus.FAILED.value, last_error=error
        )

    async def _update(self, notification_id: str, **values: object) -> None:
        await self.session.execute(
            update(OrderNotificationORM)
            .where(OrderNotificationORM.id == notification_id)
            .values(**values)
        )
        await self.session.commit()


def _aware(value: datetime.datetime) -> datetime.datetime:
    # SQLite drops the offset; stored values are UTC.
    if value.tzinfo is None:
        return value.replace(tzinfo=datetime.UTC)
    return value
