"""Review of #268: the `system` RLS context must survive every commit.

The sweep and the dispatcher commit many times in one session; after each
commit the session can take another pooled connection. The test engine uses
NullPool, so every transaction runs on a new connection: the worst case.
"""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from data.system_rls import enter_system_rls, reset_rls
from pg_support import make_test_engine

_ROLE = text("SELECT current_setting('app.current_role', true)")


async def test_every_transaction_of_the_session_runs_as_system():
    engine = make_test_engine()
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    try:
        async with factory() as session:
            await enter_system_rls(session)
            assert (await session.execute(_ROLE)).scalar() == "system"
            await session.commit()
            assert (await session.execute(_ROLE)).scalar() == "system"
            await session.rollback()
            assert (await session.execute(_ROLE)).scalar() == "system"
            await session.commit()
            await reset_rls(session)
            assert (await session.execute(_ROLE)).scalar() in ("", None)
    finally:
        await engine.dispose()


async def test_the_context_does_not_leak_to_other_sessions():
    engine = make_test_engine()
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    try:
        async with factory() as session:
            await enter_system_rls(session)
            await session.execute(_ROLE)
            await session.commit()
        async with factory() as other:
            assert (await other.execute(_ROLE)).scalar() in ("", None)
    finally:
        await engine.dispose()
