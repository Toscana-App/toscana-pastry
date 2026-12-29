import re
from pathlib import Path

import asyncpg
import pytest
import pytest_asyncio

from pg_support import CLUSTER_GROUP, URL

pytestmark = pytest.mark.xdist_group(CLUSTER_GROUP)

SCRIPT = (
    Path(__file__).resolve().parents[3] / "migrations" / "0027_restrict_app_role.sql"
)
APP_ROLE = "toscana_app"
# Test-only password the RLS suite logs in with; restored after each test.
RLS_TEST_PASSWORD = "toscana_app_password"


def _upgrade() -> str:
    return SCRIPT.read_text(encoding="utf-8").split("-- Downgrade")[0]


@pytest_asyncio.fixture
async def admin():
    conn = await asyncpg.connect(
        user=URL.username,
        password=URL.password,
        host=URL.host,
        port=URL.port,
        database=URL.database,
    )
    await conn.execute(
        f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
                CREATE ROLE {APP_ROLE} WITH LOGIN;
            END IF;
        END
        $$;
        ALTER ROLE {APP_ROLE} WITH PASSWORD '{RLS_TEST_PASSWORD}';
        GRANT USAGE, CREATE ON SCHEMA public TO {APP_ROLE};
        COMMENT ON ROLE {APP_ROLE} IS NULL;
        """
    )
    try:
        yield conn
    finally:
        await conn.execute(
            f"ALTER ROLE {APP_ROLE} WITH PASSWORD '{RLS_TEST_PASSWORD}';"
            f"GRANT CREATE ON SCHEMA public TO {APP_ROLE};"
            f"COMMENT ON ROLE {APP_ROLE} IS NULL;"
        )
        await conn.close()


async def test_upgrade_revokes_create_on_public_schema(admin):
    await admin.execute(_upgrade())
    can_create = await admin.fetchval(
        "SELECT has_schema_privilege($1, 'public', 'CREATE')", APP_ROLE
    )
    can_use = await admin.fetchval(
        "SELECT has_schema_privilege($1, 'public', 'USAGE')", APP_ROLE
    )
    assert can_create is False
    assert can_use is True


async def test_upgrade_clears_the_placeholder_password(admin):
    await admin.execute(_upgrade())
    password = await admin.fetchval(
        "SELECT rolpassword FROM pg_authid WHERE rolname = $1", APP_ROLE
    )
    assert password is None


async def test_upgrade_is_idempotent(admin):
    await admin.execute(_upgrade())
    await admin.execute(_upgrade())
    attributes = await admin.fetchrow(
        "SELECT rolcanlogin, rolsuper, rolbypassrls FROM pg_roles WHERE rolname = $1",
        APP_ROLE,
    )
    assert tuple(attributes) == (True, False, False)


async def test_rerun_keeps_the_password_set_by_the_runbook(admin):
    await admin.execute(_upgrade())
    # Runbook step: the real password comes from a secret after the migration.
    await admin.execute(f"ALTER ROLE {APP_ROLE} WITH PASSWORD 'from-the-secret'")

    await admin.execute(_upgrade())

    password = await admin.fetchval(
        "SELECT rolpassword FROM pg_authid WHERE rolname = $1", APP_ROLE
    )
    assert password is not None


def test_script_has_no_password_and_a_commented_downgrade():
    text = SCRIPT.read_text(encoding="utf-8")
    assert re.search(r"PASSWORD\s+'", text, re.IGNORECASE) is None
    assert "-- Upgrade" in text
    downgrade = text[text.index("-- Downgrade") :]
    assert all(line.startswith("--") for line in downgrade.splitlines() if line.strip())
