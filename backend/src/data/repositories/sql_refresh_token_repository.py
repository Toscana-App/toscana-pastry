import datetime
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from data.models import RefreshTokenORM
from domain.repositories import RefreshTokenRecord, RefreshTokenRepository


class SQLRefreshTokenRepository(RefreshTokenRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def add(
        self, jti: str, user_id: str, family_id: str, expires_at: datetime.datetime
    ) -> None:
        self.session.add(
            RefreshTokenORM(
                jti=jti, user_id=user_id, family_id=family_id, expires_at=expires_at
            )
        )
        await self.session.commit()

    async def get(self, jti: str) -> Optional[RefreshTokenRecord]:
        row = (
            await self.session.execute(
                select(RefreshTokenORM).where(RefreshTokenORM.jti == jti)
            )
        ).scalar_one_or_none()
        if row is None:
            return None
        return RefreshTokenRecord(
            jti=row.jti,
            user_id=row.user_id,
            family_id=row.family_id,
            expires_at=_as_utc(row.expires_at),
            revoked_at=_as_utc(row.revoked_at) if row.revoked_at is not None else None,
            successor_jti=row.successor_jti,
        )

    async def consume(self, jti: str, now: datetime.datetime) -> bool:
        result = await self.session.execute(
            update(RefreshTokenORM)
            .where(
                RefreshTokenORM.jti == jti,
                RefreshTokenORM.revoked_at.is_(None),
                RefreshTokenORM.expires_at > now,
            )
            .values(revoked_at=now)
        )
        await self.session.commit()
        return result.rowcount == 1

    async def rotate(
        self,
        predecessor_jti: str,
        successor_jti: str,
        user_id: str,
        family_id: str,
        expires_at: datetime.datetime,
        now: datetime.datetime,
    ) -> bool:
        result = await self.session.execute(
            update(RefreshTokenORM)
            .where(
                RefreshTokenORM.jti == predecessor_jti,
                RefreshTokenORM.revoked_at.is_(None),
                RefreshTokenORM.expires_at > now,
            )
            .values(revoked_at=now)
        )
        if result.rowcount != 1:
            await self.session.rollback()
            return False
        self.session.add(
            RefreshTokenORM(
                jti=successor_jti,
                user_id=user_id,
                family_id=family_id,
                expires_at=expires_at,
            )
        )
        await self.session.execute(
            update(RefreshTokenORM)
            .where(RefreshTokenORM.jti == predecessor_jti)
            .values(successor_jti=successor_jti)
        )
        await self.session.commit()
        return True

    async def record_successor(self, predecessor_jti: str, successor_jti: str) -> None:
        await self.session.execute(
            update(RefreshTokenORM)
            .where(RefreshTokenORM.jti == predecessor_jti)
            .values(successor_jti=successor_jti)
        )
        await self.session.commit()

    async def live_record(
        self, family_id: str, now: datetime.datetime
    ) -> Optional[RefreshTokenRecord]:
        row = (
            await self.session.execute(
                select(RefreshTokenORM)
                .where(
                    RefreshTokenORM.family_id == family_id,
                    RefreshTokenORM.revoked_at.is_(None),
                    RefreshTokenORM.expires_at > now,
                )
                .order_by(RefreshTokenORM.created_at.desc(), RefreshTokenORM.jti.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if row is None:
            return None
        return RefreshTokenRecord(
            jti=row.jti,
            user_id=row.user_id,
            family_id=row.family_id,
            expires_at=_as_utc(row.expires_at),
            revoked_at=None,
            successor_jti=row.successor_jti,
        )

    async def revoke_family(self, family_id: str, now: datetime.datetime) -> None:
        await self.session.execute(
            update(RefreshTokenORM)
            .where(
                RefreshTokenORM.family_id == family_id,
                RefreshTokenORM.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        await self.session.commit()

    async def revoke_all_for_user(self, user_id: str) -> None:
        await self.session.execute(
            update(RefreshTokenORM)
            .where(
                RefreshTokenORM.user_id == user_id,
                RefreshTokenORM.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.datetime.now(datetime.UTC))
        )
        await self.session.commit()


def _as_utc(value: datetime.datetime) -> datetime.datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=datetime.UTC)
