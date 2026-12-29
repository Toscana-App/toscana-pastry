import time

import pytest
from sqlalchemy import text
from sqlalchemy.pool import NullPool

from core.config import settings
from data.db import DatabaseQueryTimeoutError, build_engine
from pg_support import TEST_DATABASE_URL, make_test_engine


async def test_slow_query_is_cut_at_the_statement_timeout():
    engine = build_engine(
        TEST_DATABASE_URL, statement_timeout_ms=100, poolclass=NullPool
    )
    try:
        async with engine.connect() as conn:
            started = time.monotonic()
            with pytest.raises(DatabaseQueryTimeoutError):
                await conn.execute(text("SELECT pg_sleep(2)"))
            assert time.monotonic() - started < 1.5
    finally:
        await engine.dispose()


async def test_query_under_the_timeout_runs():
    engine = build_engine(
        TEST_DATABASE_URL, statement_timeout_ms=1000, poolclass=NullPool
    )
    try:
        async with engine.connect() as conn:
            assert (await conn.execute(text("SELECT 1"))).scalar() == 1
            assert (await conn.execute(text("SHOW statement_timeout"))).scalar() == "1s"
    finally:
        await engine.dispose()


async def test_test_engine_uses_the_configured_timeout():
    engine = make_test_engine()
    try:
        async with engine.connect() as conn:
            value = (
                await conn.execute(
                    text(
                        "SELECT setting FROM pg_settings WHERE name = 'statement_timeout'"
                    )
                )
            ).scalar()
        assert value == str(settings.DB_STATEMENT_TIMEOUT_MS)
    finally:
        await engine.dispose()
