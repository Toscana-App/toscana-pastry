"""Password recovery delivery, run after the 202 response (F4/S2).

Own session per run, built from an injectable factory (same pattern as
`run_payment_expiry_sweep`). No transaction or lock is held across the
HTTP send: each repository primitive commits on its own. Any failure
after the response is logged without personal data and swallowed, so a
Resend outage never turns into a 500.
"""

import logging

from sqlalchemy.ext.asyncio import async_sessionmaker

from core.config import settings as app_settings
from data.db import AsyncSessionLocal
from data.mail import ResendEmailSender
from data.mail.templates import build_password_reset_email
from data.repositories.sql_password_reset_token_repository import (
    SQLPasswordResetTokenRepository,
)
from data.repositories.sql_user_repository import SQLUserRepository
from domain.email import EmailSender
from domain.use_cases.request_password_recovery import (
    EmailBuilder,
    RequestPasswordRecovery,
)

logger = logging.getLogger(__name__)


async def deliver_password_recovery(
    email: str,
    *,
    session_factory: async_sessionmaker | None = None,
    mail_sender: EmailSender | None = None,
    public_app_url: str | None = None,
    build_email: EmailBuilder | None = None,
) -> None:
    factory = session_factory if session_factory is not None else AsyncSessionLocal
    sender = (
        mail_sender
        if mail_sender is not None
        else ResendEmailSender(
            api_key=app_settings.RESEND_API_KEY,
            api_base=app_settings.RESEND_API_BASE,
            from_email=app_settings.EMAILS_FROM_EMAIL,
        )
    )
    builder = build_email if build_email is not None else build_password_reset_email
    async with factory() as session:
        try:
            use_case = RequestPasswordRecovery(
                SQLUserRepository(session),
                SQLPasswordResetTokenRepository(session),
                sender,
                public_app_url or app_settings.PUBLIC_APP_URL,
                builder,
            )
            await use_case.execute(email)
        except Exception as exc:  # noqa: BLE001 - background: never raise
            await session.rollback()
            logger.error("Password recovery delivery failed: %s", type(exc).__name__)
