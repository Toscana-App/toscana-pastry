from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from data.db import get_db
from data.repositories.sql_lead_repository import SQLLeadRepository


async def get_lead_repository(
    db: AsyncSession = Depends(get_db),
) -> SQLLeadRepository:
    return SQLLeadRepository(db)
