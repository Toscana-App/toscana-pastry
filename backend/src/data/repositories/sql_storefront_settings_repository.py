"""SQL repository of the storefront settings (US-ENT-01)."""

import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from data.models import StorefrontSettingsORM, UserORM
from domain.repositories import StorefrontSettingsRepository
from domain.storefront import StoredStorefrontSettings, StorefrontSettings

_SINGLETON_ID = "singleton"


class SQLStorefrontSettingsRepository(StorefrontSettingsRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self) -> StoredStorefrontSettings | None:
        row = (
            await self.session.execute(
                select(StorefrontSettingsORM, UserORM.email)
                .outerjoin(UserORM, UserORM.id == StorefrontSettingsORM.updated_by)
                .where(StorefrontSettingsORM.id == _SINGLETON_ID)
            )
        ).first()
        if row is None:
            return None
        orm, email = row
        return StoredStorefrontSettings(
            settings=StorefrontSettings(
                pickup_address=orm.pickup_address,
                pickup_hours=orm.pickup_hours,
                allergen_notice=orm.allergen_notice,
            ),
            updated_at=orm.updated_at,
            updated_by_email=email,
        )

    async def save(
        self, settings: StorefrontSettings, *, user_id: str, now: datetime.datetime
    ) -> StoredStorefrontSettings:
        values = {
            "pickup_address": settings.pickup_address,
            "pickup_hours": settings.pickup_hours,
            "allergen_notice": settings.allergen_notice,
            "updated_at": now,
            "updated_by": user_id,
        }
        # One statement: two admins saving at once never collide on the insert.
        await self.session.execute(
            pg_insert(StorefrontSettingsORM)
            .values(id=_SINGLETON_ID, **values)
            .on_conflict_do_update(index_elements=["id"], set_=values)
        )
        await self.session.commit()
        stored = await self.get()
        if stored is None:
            raise RuntimeError("storefront settings row missing right after a save")
        return stored
