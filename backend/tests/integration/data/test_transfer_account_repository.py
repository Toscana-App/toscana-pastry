"""US-TRA-01 T3: transfer account repository with its change log (Postgres)."""

import datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from data.models import TransferAccountChangeORM, TransferAccountORM
from data.repositories.sql_transfer_account_repository import (
    SQLTransferAccountRepository,
)
from data.repositories.sql_user_repository import SQLUserRepository
from domain.bank_account import TransferAccount
from domain.models import User, UserRole

NOW = datetime.datetime(2026, 12, 26, 10, 0, tzinfo=datetime.UTC)
LATER = NOW + datetime.timedelta(hours=1)
VALID_CBU = "2850590909400012345675"


def _account(**overrides) -> TransferAccount:
    values = {
        "alias": "toscana.pasteleria",
        "cbu": VALID_CBU,
        "holder_name": "Toscana SRL",
        "bank_name": "Banco de Prueba",
        "holder_cuit": "20123456786",
    }
    values.update(overrides)
    return TransferAccount.create(**values)


@pytest.fixture
async def admin(db_session) -> User:
    return await SQLUserRepository(db_session).save(
        User(email="admin@example.com", role=UserRole.ADMIN)
    )


async def _log(db_session) -> list[TransferAccountChangeORM]:
    result = await db_session.execute(
        select(TransferAccountChangeORM).order_by(
            TransferAccountChangeORM.changed_at, TransferAccountChangeORM.field
        )
    )
    return list(result.scalars())


async def test_get_without_account_is_none(db_session):
    assert await SQLTransferAccountRepository(db_session).get() is None


async def test_first_save_stores_the_account_and_logs_every_field(db_session, admin):
    repo = SQLTransferAccountRepository(db_session)

    stored = await repo.save(
        _account(), user_id=admin.id, user_email=admin.email, now=NOW
    )

    assert stored.account == _account()
    assert stored.updated_at == NOW
    assert stored.updated_by_email == "admin@example.com"
    log = await _log(db_session)
    assert {row.field for row in log} == {
        "alias",
        "cbu",
        "holder_name",
        "bank_name",
        "holder_cuit",
    }
    assert all(row.old_value is None and row.changed_by == admin.id for row in log)


async def test_saving_the_same_values_writes_nothing(db_session, admin):
    repo = SQLTransferAccountRepository(db_session)
    await repo.save(_account(), user_id=admin.id, user_email=admin.email, now=NOW)

    stored = await repo.save(
        _account(), user_id=admin.id, user_email=admin.email, now=LATER
    )

    assert stored.updated_at == NOW
    assert len(await _log(db_session)) == 5


async def test_changing_the_alias_logs_old_and_new(db_session, admin):
    repo = SQLTransferAccountRepository(db_session)
    await repo.save(_account(), user_id=admin.id, user_email=admin.email, now=NOW)

    stored = await repo.save(
        _account(alias="nuevo.alias"),
        user_id=admin.id,
        user_email=admin.email,
        now=LATER,
    )

    assert stored.account.alias == "nuevo.alias"
    assert stored.updated_at == LATER
    changes = [row for row in await _log(db_session) if row.changed_at == LATER]
    assert [(row.field, row.old_value, row.new_value) for row in changes] == [
        ("alias", "toscana.pasteleria", "nuevo.alias")
    ]
    fresh = await SQLTransferAccountRepository(db_session).get()
    assert fresh is not None and fresh.account.alias == "nuevo.alias"


async def test_a_failing_log_write_rolls_the_change_back(
    db_session, admin, monkeypatch
):
    repo = SQLTransferAccountRepository(db_session)
    await repo.save(_account(), user_id=admin.id, user_email=admin.email, now=NOW)

    def broken_rows(changes, *, user_id, user_email, now):
        # new_value NOT NULL: the insert fails after the account row is updated.
        return [
            TransferAccountChangeORM(
                changed_at=now, changed_by=user_id, field="alias", new_value=None
            )
        ]

    monkeypatch.setattr(repo, "_change_rows", broken_rows)
    with pytest.raises(IntegrityError):
        await repo.save(
            _account(alias="nuevo.alias"),
            user_id=admin.id,
            user_email=admin.email,
            now=LATER,
        )
    await db_session.rollback()

    stored = await SQLTransferAccountRepository(db_session).get()
    assert stored is not None
    assert stored.account.alias == "toscana.pasteleria"
    count = await db_session.scalar(
        select(func.count()).select_from(TransferAccountChangeORM)
    )
    assert count == 5
    assert (
        await db_session.scalar(select(func.count()).select_from(TransferAccountORM))
        == 1
    )


# Review of #264: who changed it survives the user, and a version number.


async def test_the_log_keeps_the_email_after_the_user_is_deleted(db_session, admin):
    from data.models import UserORM

    repo = SQLTransferAccountRepository(db_session)
    await repo.save(_account(), user_id=admin.id, user_email=admin.email, now=NOW)

    await db_session.execute(UserORM.__table__.delete().where(UserORM.id == admin.id))
    await db_session.commit()

    log = await _log(db_session)
    assert {row.changed_by for row in log} == {None}
    assert {row.changed_by_email for row in log} == {"admin@example.com"}


async def test_each_change_bumps_the_version(db_session, admin):
    repo = SQLTransferAccountRepository(db_session)

    first = await repo.save(
        _account(), user_id=admin.id, user_email=admin.email, now=NOW
    )
    same = await repo.save(
        _account(), user_id=admin.id, user_email=admin.email, now=LATER
    )
    second = await repo.save(
        _account(alias="nuevo.alias"),
        user_id=admin.id,
        user_email=admin.email,
        now=LATER,
        expected_version=first.version,
    )

    assert first.version == 1
    assert same.version == 1
    assert second.version == 2


async def test_an_old_version_is_rejected_and_nothing_changes(db_session, admin):
    from domain.bank_account import TransferAccountConflictError

    repo = SQLTransferAccountRepository(db_session)
    first = await repo.save(
        _account(), user_id=admin.id, user_email=admin.email, now=NOW
    )
    await repo.save(
        _account(alias="otro.alias"),
        user_id=admin.id,
        user_email=admin.email,
        now=LATER,
        expected_version=first.version,
    )

    with pytest.raises(TransferAccountConflictError):
        await repo.save(
            _account(alias="tercer.alias"),
            user_id=admin.id,
            user_email=admin.email,
            now=LATER,
            expected_version=first.version,
        )

    stored = await SQLTransferAccountRepository(db_session).get()
    assert stored is not None
    assert stored.account.alias == "otro.alias"
    assert stored.version == 2
    assert len(await _log(db_session)) == 6


async def test_a_version_for_an_account_that_does_not_exist_is_a_conflict(
    db_session, admin
):
    from domain.bank_account import TransferAccountConflictError

    with pytest.raises(TransferAccountConflictError):
        await SQLTransferAccountRepository(db_session).save(
            _account(),
            user_id=admin.id,
            user_email=admin.email,
            now=NOW,
            expected_version=1,
        )
    assert await SQLTransferAccountRepository(db_session).get() is None
