from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from data.db import get_db
from data.repositories.sql_storefront_settings_repository import (
    SQLStorefrontSettingsRepository,
)
from domain.repositories import StorefrontSettingsRepository


async def get_storefront_settings_repository(
    db: AsyncSession = Depends(get_db),
) -> StorefrontSettingsRepository:
    return SQLStorefrontSettingsRepository(db)
