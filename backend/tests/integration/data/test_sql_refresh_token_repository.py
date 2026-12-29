import datetime

import pytest_asyncio
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from data.models import Base, RefreshTokenORM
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


async def _revoke(repo, jti):
    await repo.session.execute(
        update(RefreshTokenORM).where(RefreshTokenORM.jti == jti).values(revoked_at=NOW)
    )
    await repo.session.commit()


async def test_get_unknown_jti_returns_none(repo):
    assert await repo.get("missing") is None


async def test_record_successor_persists_link(repo):
    await repo.add("old", "u1", "fam", FUTURE)
    await repo.record_successor("old", "new")
    assert (await repo.get("old")).successor_jti == "new"


async def test_live_record_returns_newest_unrevoked_unexpired(repo):
    from data.models import RefreshTokenORM

    for jti, created in (("old", NOW - datetime.timedelta(minutes=1)), ("new", NOW)):
        repo.session.add(
            RefreshTokenORM(
                jti=jti,
                user_id="u1",
                family_id="fam",
                expires_at=FUTURE,
                created_at=created,
            )
        )
    await repo.session.commit()
    assert (await repo.live_record("fam", NOW)).jti == "new"


async def test_live_record_skips_revoked_and_expired(repo):
    await repo.add("revoked", "u1", "fam", FUTURE)
    await repo.add("expired", "u1", "fam", PAST)
    await repo.add("live", "u1", "fam", FUTURE)
    await _revoke(repo, "revoked")
    assert (await repo.live_record("fam", NOW)).jti == "live"


async def test_live_record_returns_none_without_live_rows(repo):
    await repo.add("expired", "u1", "fam", PAST)
    await repo.add("revoked", "u1", "fam", FUTURE)
    await _revoke(repo, "revoked")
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
    await _revoke(repo, "old")
    assert await repo.rotate("old", "new", "u1", "fam", FUTURE, NOW) is False
    assert await repo.get("new") is None
    await repo.add("expired", "u1", "fam", PAST)
    assert await repo.rotate("expired", "new2", "u1", "fam", FUTURE, NOW) is False
    assert await repo.get("new2") is None


async def test_revoke_family_uses_injected_now(repo):
    await repo.add("old", "u1", "fam", FUTURE)
    await repo.revoke_family("fam", NOW)
    assert (await repo.get("old")).revoked_at == NOW
