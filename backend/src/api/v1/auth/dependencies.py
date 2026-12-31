from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from core.config import settings as app_settings
from data.db import AsyncSessionLocal, get_db
from data.mail import ResendEmailSender
from data.mail.templates import build_password_reset_email
from data.repositories.sql_business_application_repository import (
    SQLBusinessApplicationRepository,
)
from data.repositories.sql_google_nonce_repository import SQLGoogleNonceRepository
from data.repositories.sql_password_reset_token_repository import (
    SQLPasswordResetTokenRepository,
)
from data.repositories.sql_refresh_token_repository import SQLRefreshTokenRepository
from data.repositories.sql_user_repository import SQLUserRepository
from domain.business_application import BusinessApplicationRepository
from domain.email import EmailSender
from domain.repositories import (
    GoogleNonceRepository,
    PasswordResetTokenRepository,
    RefreshTokenRepository,
    UserRepository,
)
from domain.use_cases.request_password_recovery import EmailBuilder


async def get_user_repository(db: AsyncSession = Depends(get_db)) -> UserRepository:
    yield SQLUserRepository(db)


async def get_business_application_repository(
    db: AsyncSession = Depends(get_db),
) -> BusinessApplicationRepository:
    yield SQLBusinessApplicationRepository(db)


async def get_refresh_token_repository(
    db: AsyncSession = Depends(get_db),
) -> RefreshTokenRepository:
    yield SQLRefreshTokenRepository(db)


async def get_google_nonce_repository(
    db: AsyncSession = Depends(get_db),
) -> GoogleNonceRepository:
    yield SQLGoogleNonceRepository(db)


async def get_password_reset_token_repository(
    db: AsyncSession = Depends(get_db),
) -> PasswordResetTokenRepository:
    yield SQLPasswordResetTokenRepository(db)


async def get_email_sender() -> EmailSender:
    yield ResendEmailSender(
        api_key=app_settings.RESEND_API_KEY,
        api_base=app_settings.RESEND_API_BASE,
        from_email=app_settings.EMAILS_FROM_EMAIL,
    )


def get_password_recovery_session_factory() -> async_sessionmaker:
    """Session factory for the background recovery delivery (own session)."""
    return AsyncSessionLocal


def get_password_reset_email_builder() -> EmailBuilder:
    return build_password_reset_email
