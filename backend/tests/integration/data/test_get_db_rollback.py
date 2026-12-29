"""US-SEC-05 S1: a request that fails must not commit its partial writes."""

import datetime

import pytest
import pytest_asyncio
from sqlalchemy import event, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from data import db
from data.db import DatabaseQueryTimeoutError, get_db
from data.models import Base, CustomerORM
from pg_support import make_test_engine


@pytest_asyncio.fixture
async def factory(monkeypatch):
    engine = make_test_engine()
    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    session_factory = async_sessionmaker(
        engine, expire_on_commit=False, class_=AsyncSession
    )
    monkeypatch.setattr(db, "AsyncSessionLocal", session_factory)
    yield session_factory
    await engine.dispose()


def _customer(customer_id: str) -> CustomerORM:
    return CustomerORM(
        id=customer_id,
        name="Maria",
        phone="351000",
        name_norm="maria",
        phone_norm="351000",
        created_at=datetime.datetime.now(datetime.UTC),
    )


async def _stored_ids(factory) -> list[str]:
    async with factory() as session:
        return list((await session.execute(select(CustomerORM.id))).scalars())


async def _write_then_fail(error: Exception) -> None:
    dependency = get_db()
    session = await anext(dependency)
    session.add(_customer("partial"))
    await session.flush()
    with pytest.raises(type(error)):
        await dependency.athrow(error)


async def test_failed_request_does_not_commit_its_writes(factory):
    await _write_then_fail(RuntimeError("endpoint failed"))
    assert await _stored_ids(factory) == []


async def test_query_timeout_rolls_back_before_the_503(factory):
    await _write_then_fail(DatabaseQueryTimeoutError("canceled"))
    assert await _stored_ids(factory) == []


async def test_successful_request_still_commits(factory):
    dependency = get_db()
    session = await anext(dependency)
    session.add(_customer("kept"))
    await session.commit()
    with pytest.raises(StopAsyncIteration):
        await anext(dependency)
    assert await _stored_ids(factory) == ["kept"]


async def test_rls_context_is_reset_after_a_failed_request(factory):
    statements: list[str] = []
    engine = factory.kw["bind"]

    def _record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", _record)
    try:
        await _write_then_fail(RuntimeError("endpoint failed"))
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", _record)
    assert any("set_config('app.current_user_id', ''" in s for s in statements)
