"""Password recovery delivery, run after the 202 response (F4/S2).

Own session per run, built from an injectable factory (same pattern as
`run_payment_expiry_sweep`). No transaction or lock is held across the
HTTP send: each repository primitive commits on its own. Any failure
after the response is logged without personal data and swallowed, so a
Resend outage never turns into a 500.
"""

import logging

from sqlalchemy.ext.asyncio import async_sessionmaker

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
    session_factory: async_sessionmaker,
    mail_sender: EmailSender,
    public_app_url: str,
    build_email: EmailBuilder,
) -> None:
    try:
        async with session_factory() as session:
            use_case = RequestPasswordRecovery(
                SQLUserRepository(session),
                SQLPasswordResetTokenRepository(session),
                mail_sender,
                public_app_url,
                build_email,
            )
            await use_case.execute(email)
    except Exception as exc:  # noqa: BLE001 - background: never raise
        logger.error("Password recovery delivery failed: %s", type(exc).__name__)
