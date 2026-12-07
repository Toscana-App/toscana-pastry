
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from data.models import BusinessApplicationORM
from domain.business_application import (
    BusinessApplication,
    BusinessApplicationRepository,
    BusinessApplicationStatus,
)


def _to_domain(orm_app: BusinessApplicationORM) -> BusinessApplication:
    raw_status = orm_app.status
    if isinstance(raw_status, str):
        raw_status = raw_status.lower()
    return BusinessApplication(
        id=orm_app.id,
        user_id=orm_app.user_id,
        first_name=orm_app.first_name,
        last_name=orm_app.last_name,
        dni=orm_app.dni,
        street_line_1=orm_app.street_line_1,
        city=orm_app.city,
        status=BusinessApplicationStatus(raw_status),
        created_at=orm_app.created_at,
        decided_at=orm_app.decided_at,
    )

def _to_orm(app: BusinessApplication) -> BusinessApplicationORM:
    return BusinessApplicationORM(
        id=str(app.id),
        user_id=str(app.user_id),
        first_name=app.first_name,
        last_name=app.last_name,
        dni=app.dni,
        street_line_1=app.street_line_1,
        city=app.city,
        status=app.status.value,
        created_at=app.created_at,
        decided_at=app.decided_at,
    )

class SQLBusinessApplicationRepository(BusinessApplicationRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_user_id(self, user_id: str) -> BusinessApplication | None:
        result = await self.session.execute(
            select(BusinessApplicationORM).where(BusinessApplicationORM.user_id == user_id)
        )
        orm_app = result.scalars().first()
        return _to_domain(orm_app) if orm_app else None

    async def get_by_id(self, application_id: str) -> BusinessApplication | None:
        result = await self.session.execute(
            select(BusinessApplicationORM).where(BusinessApplicationORM.id == application_id)
        )
        orm_app = result.scalars().first()
        return _to_domain(orm_app) if orm_app else None

    async def list(
        self, status: BusinessApplicationStatus | None
    ) -> list[BusinessApplication]:
        query = select(BusinessApplicationORM)
        if status is not None:
            query = query.where(BusinessApplicationORM.status == status.value)
        query = query.order_by(BusinessApplicationORM.created_at.asc())
        result = await self.session.execute(query)
        return [_to_domain(a) for a in result.scalars().all()]

    async def save(self, application: BusinessApplication) -> BusinessApplication:
        await self.session.merge(_to_orm(application))
        await self.session.commit()
        return application