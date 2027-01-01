from typing import List, Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from data.models import UserORM
from domain.models import User, UserRole


def _to_domain(orm_user: UserORM) -> User:
    raw_role = orm_user.role
    if isinstance(raw_role, str):
        raw_role = raw_role.lower()
    return User(
        id=orm_user.id,
        email=orm_user.email,
        role=UserRole(raw_role),
        google_id=orm_user.google_id,
        first_name=orm_user.first_name,
        last_name=orm_user.last_name,
        birthdate=orm_user.birthdate,
        phone=orm_user.phone,
        password_hash=orm_user.password_hash,
        order_status_emails=(
            True
            if orm_user.order_status_emails is None
            else bool(orm_user.order_status_emails)
        ),
    )


def user_to_orm(user: User) -> UserORM:
    return UserORM(
        id=str(user.id),
        email=user.email,
        role=user.role,
        google_id=user.google_id,
        first_name=user.first_name,
        last_name=user.last_name,
        birthdate=user.birthdate,
        phone=user.phone,
        password_hash=user.password_hash,
        order_status_emails=user.order_status_emails,
    )


class SQLUserRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_email(self, email: str) -> Optional[User]:
        result = await self.session.execute(
            select(UserORM).where(UserORM.email == email)
        )
        orm_user = result.scalars().first()
        return _to_domain(orm_user) if orm_user else None

    async def get_by_google_id(self, google_id: str) -> Optional[User]:
        result = await self.session.execute(
            select(UserORM).where(UserORM.google_id == google_id)
        )
        orm_user = result.scalars().first()
        return _to_domain(orm_user) if orm_user else None

    async def get_by_id(self, user_id: str) -> Optional[User]:
        result = await self.session.execute(
            select(UserORM).where(UserORM.id == user_id)
        )
        orm_user = result.scalars().first()
        return _to_domain(orm_user) if orm_user else None

    async def save(self, user: User) -> User:
        await self.session.merge(user_to_orm(user))
        await self.session.commit()
        return user

    async def set_password_hash(self, user_id: str, password_hash: str) -> None:
        await self.session.execute(
            update(UserORM)
            .where(UserORM.id == user_id)
            .values(password_hash=password_hash)
        )
        await self.session.commit()

    async def set_order_status_emails(self, user_id: str, enabled: bool) -> bool:
        """US-MAIL-01: the unsubscribe link; False when the user is gone."""
        result = await self.session.execute(
            update(UserORM)
            .where(UserORM.id == user_id)
            .values(order_status_emails=enabled)
        )
        await self.session.commit()
        return result.rowcount == 1

    async def get_all_by_role(self, role: UserRole) -> List[User]:
        result = await self.session.execute(select(UserORM).where(UserORM.role == role))
        return [_to_domain(u) for u in result.scalars().all()]

    async def get_all(self) -> List[User]:
        result = await self.session.execute(select(UserORM))
        return [_to_domain(u) for u in result.scalars().all()]
