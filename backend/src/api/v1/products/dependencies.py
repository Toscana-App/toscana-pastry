from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import IMAGE_STORAGE_LOCAL, IMAGE_STORAGE_S3, settings
from data.db import get_db
from data.repositories.sql_product_repository import SQLProductRepository
from data.storage.local_image_storage import LocalImageStorage
from data.storage.s3_image_storage import S3ImageStorage, build_s3_client
from domain.image_storage import ImageStorage


def get_product_repository(
    db: AsyncSession = Depends(get_db),
) -> SQLProductRepository:
    return SQLProductRepository(db)


@lru_cache(maxsize=1)
def cached_s3_client(
    endpoint_url: str,
    region: str,
    access_key_id: str,
    secret_access_key: str,
    addressing_style: str,
) -> Any:
    """One client per configuration: boto3 clients are thread-safe and slow to build."""
    return build_s3_client(
        endpoint_url=endpoint_url,
        region=region,
        access_key_id=access_key_id,
        secret_access_key=secret_access_key,
        addressing_style=addressing_style,
    )


def get_image_storage() -> ImageStorage:
    if settings.IMAGE_STORAGE == IMAGE_STORAGE_LOCAL:
        return LocalImageStorage(
            Path(settings.MEDIA_ROOT), settings.MEDIA_PUBLIC_BASE_URL
        )
    if settings.IMAGE_STORAGE == IMAGE_STORAGE_S3:
        client = cached_s3_client(
            settings.S3_ENDPOINT_URL,
            settings.S3_REGION,
            settings.S3_ACCESS_KEY_ID,
            settings.S3_SECRET_ACCESS_KEY,
            settings.S3_ADDRESSING_STYLE,
        )
        return S3ImageStorage(
            client, settings.S3_BUCKET, settings.MEDIA_PUBLIC_BASE_URL
        )
    raise RuntimeError(f"IMAGE_STORAGE inválido: {settings.IMAGE_STORAGE!r}")
