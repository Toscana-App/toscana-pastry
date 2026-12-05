from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from data.models import TenantORM
from domain.models import Tenant
from domain.repositories import TenantRepository


def _to_domain(orm: TenantORM) -> Tenant:
    return Tenant(
        id=orm.id,
        user_id=orm.user_id,
        name=orm.name,
        currency=orm.currency,
        city=orm.city,
    )


class SQLTenantRepository(TenantRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_user_id(self, user_id: str) -> Tenant | None:
        result = await self.session.execute(
            select(TenantORM).where(TenantORM.user_id == user_id)
        )
        orm = result.scalars().first()
        return _to_domain(orm) if orm else None

    async def save(self, tenant: Tenant) -> Tenant:
        result = await self.session.execute(
            select(TenantORM).where(TenantORM.user_id == tenant.user_id)
        )
        orm = result.scalars().first()
        if orm is None:
            orm = TenantORM(
                id=tenant.id,
                user_id=tenant.user_id,
                name=tenant.name,
                currency=tenant.currency,
                city=tenant.city,
            )
            self.session.add(orm)
        else:
            orm.name = tenant.name
            orm.currency = tenant.currency
            orm.city = tenant.city
        await self.session.commit()
        return tenant