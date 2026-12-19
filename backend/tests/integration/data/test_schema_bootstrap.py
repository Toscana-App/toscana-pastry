"""US-SEC-02: a new prod database gets its schema from a one-off bootstrap.

In prod the API connects as toscana_app, which can't create tables, so the
lifespan only checks that the schema exists. scripts/init_schema.py builds it
once, connected as the database owner.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest
import pytest_asyncio
from pg_support import TEST_DATABASE_URL
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from data.db import SchemaNotReadyError, assert_schema_ready, init_db
from data.models import Base

BACKEND = Path(__file__).resolve().parents[3]
SCRIPT = BACKEND / "scripts" / "init_schema.py"
EMPTY_SCHEMA = "us_sec_02_empty"


@pytest_asyncio.fixture
async def empty_engine():
    """An engine whose current schema has no tables, like a new database."""
    admin = create_async_engine(TEST_DATABASE_URL)
    async with admin.begin() as conn:
        await conn.execute(text(f"DROP SCHEMA IF EXISTS {EMPTY_SCHEMA} CASCADE"))
        await conn.execute(text(f"CREATE SCHEMA {EMPTY_SCHEMA}"))
    engine = create_async_engine(
        TEST_DATABASE_URL,
        connect_args={"server_settings": {"search_path": EMPTY_SCHEMA}},
    )
    try:
        yield engine
    finally:
        await engine.dispose()
        async with admin.begin() as conn:
            await conn.execute(text(f"DROP SCHEMA IF EXISTS {EMPTY_SCHEMA} CASCADE"))
        await admin.dispose()


async def test_a_database_without_tables_is_not_ready(empty_engine):
    with pytest.raises(SchemaNotReadyError, match="init_schema.py"):
        await assert_schema_ready(Base, empty_engine)


async def test_the_bootstrap_builds_a_ready_schema_and_can_repeat(empty_engine):
    await init_db(Base, bind=empty_engine)
    await init_db(Base, bind=empty_engine)

    await assert_schema_ready(Base, empty_engine)


async def test_a_database_missing_one_table_is_not_ready(empty_engine):
    await init_db(Base, bind=empty_engine)
    async with empty_engine.begin() as conn:
        await conn.execute(text("DROP TABLE refresh_tokens CASCADE"))

    with pytest.raises(SchemaNotReadyError, match="refresh_tokens"):
        await assert_schema_ready(Base, empty_engine)


def test_init_schema_script_runs_against_the_database():
    env = {**os.environ, "DATABASE_URL": TEST_DATABASE_URL, "ENVIRONMENT": "prod"}
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "Esquema listo" in result.stdout
