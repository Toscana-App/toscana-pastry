import datetime

import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from data.models import Base
from data.repositories.sql_refresh_token_repository import SQLRefreshTokenRepository

NOW = datetime.datetime(2026, 12, 28, 12, 0, tzinfo=datetime.UTC)
FUTURE = NOW + datetime.timedelta(days=30)
PAST = NOW - datetime.timedelta(seconds=1)


@pytest_asyncio.fixture
async def repo():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as session:
        yield SQLRefreshTokenRepository(session)
    await engine.dispose()


async def test_consume_marks_row_with_injected_now_and_get_reports_state(repo):
    await repo.add("old", "u1", "fam", FUTURE)
    assert await repo.consume("old", NOW)
    record = await repo.get("old")
    assert record is not None
    assert record.revoked_at == NOW
    assert record.expires_at == FUTURE
    assert record.successor_jti is None


async def test_second_consume_fails_and_get_distinguishes_consumed(repo):
    await repo.add("old", "u1", "fam", FUTURE)
    assert await repo.consume("old", NOW)
    assert not await repo.consume("old", NOW + datetime.timedelta(seconds=10))
    assert (await repo.get("old")).revoked_at == NOW


async def test_consume_expired_fails_and_get_distinguishes_expired(repo):
    await repo.add("old", "u1", "fam", PAST)
    assert not await repo.consume("old", NOW)
    record = await repo.get("old")
    assert record is not None
    assert record.revoked_at is None
    assert record.expires_at == PAST


async def test_get_unknown_jti_returns_none(repo):
    assert await repo.get("missing") is None
    assert not await repo.consume("missing", NOW)


async def test_record_successor_persists_link(repo):
    await repo.add("old", "u1", "fam", FUTURE)
    await repo.record_successor("old", "new")
    assert (await repo.get("old")).successor_jti == "new"


async def test_live_record_returns_newest_unrevoked_unexpired(repo):
    from data.models import RefreshTokenORM

    for jti, created in (("old", NOW - datetime.timedelta(minutes=1)), ("new", NOW)):
        repo.session.add(RefreshTokenORM(
            jti=jti, user_id="u1", family_id="fam",
            expires_at=FUTURE, created_at=created,
        ))
    await repo.session.commit()
    assert (await repo.live_record("fam", NOW)).jti == "new"


async def test_live_record_skips_revoked_and_expired(repo):
    await repo.add("revoked", "u1", "fam", FUTURE)
    await repo.add("expired", "u1", "fam", PAST)
    await repo.add("live", "u1", "fam", FUTURE)
    await repo.consume("revoked", NOW)
    assert (await repo.live_record("fam", NOW)).jti == "live"


async def test_live_record_returns_none_without_live_rows(repo):
    await repo.add("expired", "u1", "fam", PAST)
    await repo.add("revoked", "u1", "fam", FUTURE)
    await repo.consume("revoked", NOW)
    assert await repo.live_record("fam", NOW) is None
    assert await repo.live_record("other-family", NOW) is None


async def test_rotate_consumes_links_and_inserts_successor_atomically(repo):
    await repo.add("old", "u1", "fam", FUTURE)
    assert await repo.rotate("old", "new", "u1", "fam", FUTURE, NOW) is True
    old = await repo.get("old")
    assert old.revoked_at == NOW
    assert old.successor_jti == "new"
    new = await repo.get("new")
    assert new.revoked_at is None
    assert new.family_id == "fam"


async def test_rotate_rejects_consumed_or_expired_predecessor_without_inserting(repo):
    await repo.add("old", "u1", "fam", FUTURE)
    await repo.consume("old", NOW)
    assert await repo.rotate("old", "new", "u1", "fam", FUTURE, NOW) is False
    assert await repo.get("new") is None
    await repo.add("expired", "u1", "fam", PAST)
    assert await repo.rotate("expired", "new2", "u1", "fam", FUTURE, NOW) is False
    assert await repo.get("new2") is None


async def test_revoke_family_uses_injected_now(repo):
    await repo.add("old", "u1", "fam", FUTURE)
    await repo.revoke_family("fam", NOW)
    assert (await repo.get("old")).revoked_at == NOW
