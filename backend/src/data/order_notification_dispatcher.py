"""Lifespan task that sends the order status emails (US-MAIL-01 T7, ADR 0009).

One fresh session per run with the RLS `system` context (0034 on orders, 0039
on order_notifications). The use case decides what each claimed row gets; a
failing run is logged and the next one tries again.
"""

import asyncio
import datetime
import logging
from urllib.parse import urlencode

from sqlalchemy.ext.asyncio import async_sessionmaker

from core.config import Settings
from core.config import settings as app_settings
from data.db import AsyncSessionLocal
from data.mail.resend import ResendEmailSender
from data.mail.templates import build_order_status_email
from data.repositories.sql_order_notification_repository import (
    SQLOrderNotificationStore,
)
from data.system_rls import enter_system_rls, reset_rls
from domain.email import EmailSender
from domain.order_email_token import make_unsubscribe_token
from domain.use_cases.dispatch_order_notifications import (
    DispatchOrderNotifications,
    DispatchResult,
    NotificationLinks,
)

logger = logging.getLogger(__name__)

UNSUBSCRIBE_PATH = "/api/v1/public/order-emails/unsubscribe"


def notification_links(settings: Settings) -> NotificationLinks:
    """Mis pedidos in the app (needs login) and the signed unsubscribe link.

    The token is issued from the row's queue time, not the run's clock, so a
    retry sends the same body under the same Idempotency-Key (review #268).
    """
    api = settings.PUBLIC_BASE_URL.rstrip("/")

    def unsubscribe_url(
        user_id: str, issued_at: datetime.datetime, bound_to: str
    ) -> str:
        token = make_unsubscribe_token(
            user_id, secret=settings.SECRET_KEY, now=issued_at, bound_to=bound_to
        )
        return f"{api}{UNSUBSCRIBE_PATH}?{urlencode({'token': token})}"

    return NotificationLinks(
        orders_url=f"{settings.PUBLIC_APP_URL.rstrip('/')}/my-orders",
        unsubscribe_url=unsubscribe_url,
    )


def _default_sender(settings: Settings) -> EmailSender:
    return ResendEmailSender(
        api_key=settings.RESEND_API_KEY,
        api_base=settings.RESEND_API_BASE,
        from_email=settings.EMAILS_FROM_EMAIL,
    )


async def run_order_notification_dispatch(
    now: datetime.datetime | None = None,
    session_factory: async_sessionmaker | None = None,
    sender: EmailSender | None = None,
    settings: Settings | None = None,
) -> DispatchResult:
    """One run: sends every due row of the batch and marks the result."""
    settings = settings or app_settings
    now = now or datetime.datetime.now(datetime.UTC)
    factory = session_factory if session_factory is not None else AsyncSessionLocal
    sender = sender if sender is not None else _default_sender(settings)
    async with factory() as session:
        try:
            await enter_system_rls(session)
            result = await DispatchOrderNotifications(
                SQLOrderNotificationStore(session),
                sender,
                notification_links(settings),
                build_order_status_email,
            ).execute(now=now)
            if result.sent or result.retried or result.failed:
                logger.info(
                    "order-emails: %d sent, %d skipped, %d to retry, %d failed",
                    result.sent,
                    result.skipped,
                    result.retried,
                    result.failed,
                )
            return result
        except Exception:
            await session.rollback()
            raise
        finally:
            await reset_rls(session)


async def order_notification_dispatch_loop(interval_seconds: int) -> None:
    """Lifespan task: run now, then every interval; never blocks requests."""
    sender = _default_sender(app_settings)
    if not sender.is_configured:
        logger.warning("order-emails: Resend is not configured, nothing is sent")
    while True:
        try:
            await run_order_notification_dispatch(sender=sender)
        except Exception:
            logger.exception("order-emails dispatch run failed")
        await asyncio.sleep(interval_seconds)


def start_order_notification_dispatcher(settings: Settings) -> asyncio.Task | None:
    """Start the dispatcher when the config switch is on; None otherwise."""
    if not settings.ORDER_EMAILS_ENABLED:
        return None
    return asyncio.create_task(
        order_notification_dispatch_loop(settings.ORDER_EMAILS_INTERVAL_SECONDS)
    )
