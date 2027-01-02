"""Seed the transfer account in tests (US-TRA-01).

Fake values that pass the CBU check digits; never a real account.
"""

import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from data.repositories.sql_transfer_account_repository import (
    SQLTransferAccountRepository,
)
from data.repositories.sql_user_repository import SQLUserRepository
from domain.bank_account import StoredTransferAccount, TransferAccount
from domain.models import User, UserRole

FAKE_CBU = "2850590909400012345675"
FAKE_ACCOUNT = TransferAccount.create(
    alias="toscana.pasteleria",
    cbu=FAKE_CBU,
    holder_name="Toscana SRL",
    bank_name="Banco de Prueba",
    holder_cuit="20123456786",
)
SEED_ADMIN_EMAIL = "seed-admin@example.com"


async def seed_transfer_account(
    session: AsyncSession, account: TransferAccount = FAKE_ACCOUNT
) -> StoredTransferAccount:
    users = SQLUserRepository(session)
    admin = await users.get_by_email(SEED_ADMIN_EMAIL)
    if admin is None:
        admin = await users.save(User(email=SEED_ADMIN_EMAIL, role=UserRole.ADMIN))
    return await SQLTransferAccountRepository(session).save(
        account,
        user_id=admin.id,
        user_email=admin.email,
        now=datetime.datetime.now(datetime.UTC),
    )
