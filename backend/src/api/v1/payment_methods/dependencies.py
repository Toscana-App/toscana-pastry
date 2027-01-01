from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from data.db import get_db
from data.repositories.sql_transfer_account_repository import (
    SQLTransferAccountRepository,
)
from domain.repositories import TransferAccountRepository


async def get_transfer_account_repository(
    db: AsyncSession = Depends(get_db),
) -> TransferAccountRepository:
    return SQLTransferAccountRepository(db)
