"""SQL repository of the transfer account and its change log (US-TRA-01)."""

import datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from data.models import TransferAccountChangeORM, TransferAccountORM, UserORM
from domain.bank_account import (
    StoredTransferAccount,
    TransferAccount,
    TransferAccountConflictError,
    diff_transfer_accounts,
)
from domain.repositories import TransferAccountRepository

_SINGLETON_ID = "singleton"


def _to_account(orm: TransferAccountORM) -> TransferAccount:
    return TransferAccount(
        alias=orm.alias,
        cbu=orm.cbu,
        holder_name=orm.holder_name,
        bank_name=orm.bank_name,
        holder_cuit=orm.holder_cuit,
    )


class SQLTransferAccountRepository(TransferAccountRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self) -> StoredTransferAccount | None:
        row = (
            await self.session.execute(
                select(TransferAccountORM, UserORM.email)
                .outerjoin(UserORM, UserORM.id == TransferAccountORM.updated_by)
                .where(TransferAccountORM.id == _SINGLETON_ID)
            )
        ).first()
        if row is None:
            return None
        orm, email = row
        return StoredTransferAccount(
            account=_to_account(orm),
            updated_at=orm.updated_at,
            updated_by_email=email,
            version=orm.version,
        )

    async def save(
        self,
        account: TransferAccount,
        *,
        user_id: str,
        user_email: str,
        now: datetime.datetime,
        expected_version: int | None = None,
    ) -> StoredTransferAccount:
        # Lock the row so two admins saving at once log against the right
        # previous value.
        orm = (
            await self.session.execute(
                select(TransferAccountORM)
                .where(TransferAccountORM.id == _SINGLETON_ID)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if expected_version is not None and (
            orm is None or orm.version != expected_version
        ):
            await self.session.rollback()  # release the lock
            raise TransferAccountConflictError()
        before = _to_account(orm) if orm is not None else None
        changes = diff_transfer_accounts(before, account)
        if not changes:
            await self.session.rollback()  # release the lock
            return await self._get_saved()

        values = {
            "alias": account.alias,
            "cbu": account.cbu,
            "holder_name": account.holder_name,
            "bank_name": account.bank_name,
            "holder_cuit": account.holder_cuit,
            "updated_at": now,
            "updated_by": user_id,
        }
        if orm is None:
            self.session.add(TransferAccountORM(id=_SINGLETON_ID, version=1, **values))
        else:
            for key, value in values.items():
                setattr(orm, key, value)
            orm.version = orm.version + 1
        self.session.add_all(
            self._change_rows(changes, user_id=user_id, user_email=user_email, now=now)
        )
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            if orm is None:
                # A concurrent first save won the singleton insert.
                raise TransferAccountConflictError() from exc
            raise
        return await self._get_saved()

    async def _get_saved(self) -> StoredTransferAccount:
        stored = await self.get()
        if stored is None:
            raise RuntimeError("transfer account row missing right after a save")
        return stored

    def _change_rows(
        self,
        changes: list[tuple[str, str | None, str]],
        *,
        user_id: str,
        user_email: str,
        now: datetime.datetime,
    ) -> list[TransferAccountChangeORM]:
        return [
            TransferAccountChangeORM(
                changed_at=now,
                changed_by=user_id,
                changed_by_email=user_email,
                field=field,
                old_value=old,
                new_value=new,
            )
            for field, old, new in changes
        ]
