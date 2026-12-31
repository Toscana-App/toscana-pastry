import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from data.models import PasswordResetTokenORM
from domain.repositories import PasswordResetTokenRepository


class SQLPasswordResetTokenRepository(PasswordResetTokenRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        user_id: str,
        token_hash: str,
        expires_at: datetime.datetime,
    ) -> None:
        self.session.add(
            PasswordResetTokenORM(
                user_id=user_id,
                token_hash=token_hash,
                expires_at=expires_at,
            )
        )
        await self.session.commit()

    async def consume(self, token_hash: str) -> "str | None":
        """De un solo uso: revoca en la misma sentencia y devuelve el user_id."""
        now = datetime.datetime.now(datetime.UTC)
        result = await self.session.execute(
            update(PasswordResetTokenORM)
            .where(
                PasswordResetTokenORM.token_hash == token_hash,
                PasswordResetTokenORM.consumed_at.is_(None),
                PasswordResetTokenORM.expires_at > now,
            )
            .values(consumed_at=now)
            .returning(PasswordResetTokenORM.user_id)
        )
        user_id = result.scalar_one_or_none()
        await self.session.commit()
        return user_id

    async def revoke_others(
        self,
        user_id: str,
        *,
        except_token_hash: str | None = None,
        created_before: datetime.datetime | None = None,
    ) -> None:
        conditions = [
            PasswordResetTokenORM.user_id == user_id,
            PasswordResetTokenORM.consumed_at.is_(None),
        ]
        if except_token_hash is not None:
            conditions.append(PasswordResetTokenORM.token_hash != except_token_hash)
        if created_before is not None:
            conditions.append(PasswordResetTokenORM.created_at < created_before)
        await self.session.execute(
            update(PasswordResetTokenORM)
            .where(*conditions)
            .values(consumed_at=datetime.datetime.now(datetime.UTC))
        )
        await self.session.commit()

    async def user_id_for_token(self, token_hash: str) -> "str | None":
        """Pre-lee SIN consumir (RF-P1-19: no quemar el link por pw débil)."""
        result = await self.session.execute(
            select(PasswordResetTokenORM.user_id).where(
                PasswordResetTokenORM.token_hash == token_hash,
                PasswordResetTokenORM.consumed_at.is_(None),
                PasswordResetTokenORM.expires_at > datetime.datetime.now(datetime.UTC),
            )
        )
        return result.scalar_one_or_none()
