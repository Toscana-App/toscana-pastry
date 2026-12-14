from pathlib import Path

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import IMAGE_STORAGE_LOCAL, settings
from data.db import get_db
from data.repositories.sql_product_repository import SQLProductRepository
from data.storage.local_image_storage import LocalImageStorage
from domain.image_storage import ImageStorage


def get_product_repository(
    db: AsyncSession = Depends(get_db),
) -> SQLProductRepository:
    return SQLProductRepository(db)


def get_image_storage() -> ImageStorage:
    if settings.IMAGE_STORAGE == IMAGE_STORAGE_LOCAL:
        return LocalImageStorage(
            Path(settings.MEDIA_ROOT), settings.MEDIA_PUBLIC_BASE_URL
        )
    raise RuntimeError(f"IMAGE_STORAGE inválido: {settings.IMAGE_STORAGE!r}")
