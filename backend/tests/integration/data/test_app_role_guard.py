import asyncpg
import pytest
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

from data.db import UnsafeDatabaseRoleError, assert_restricted_role, build_engine
from pg_support import CLUSTER_GROUP, TEST_DATABASE_URL, URL

pytestmark = pytest.mark.xdist_group(CLUSTER_GROUP)

APP_ROLE = "toscana_app"
# Same test-only password the RLS suite uses for this role.
APP_ROLE_TEST_PASSWORD = "toscana_app_password"
BYPASS_ROLE = "toscana_bypass_test"


async def _admin_connect() -> asyncpg.Connection:
    return await asyncpg.connect(
        user=URL.username,
        password=URL.password,
        host=URL.host,
        port=URL.port,
        database=URL.database,
    )


async def _ensure_role(name: str, attributes: str) -> None:
    admin = await _admin_connect()
    try:
        exists = await admin.fetchval("SELECT 1 FROM pg_roles WHERE rolname = $1", name)
        if not exists:
            await admin.execute(f"CREATE ROLE {name} WITH LOGIN")
        await admin.execute(
            f"ALTER ROLE {name} WITH LOGIN {attributes} "
            f"PASSWORD '{APP_ROLE_TEST_PASSWORD}'"
        )
    finally:
        await admin.close()


def _role_url(name: str) -> str:
    url = make_url(TEST_DATABASE_URL).set(
        username=name, password=APP_ROLE_TEST_PASSWORD
    )
    return url.render_as_string(hide_password=False)


async def test_restricted_app_role_passes():
    await _ensure_role(APP_ROLE, "NOSUPERUSER NOBYPASSRLS")
    engine = build_engine(_role_url(APP_ROLE), poolclass=NullPool)
    try:
        await assert_restricted_role(engine)
    finally:
        await engine.dispose()


async def test_superuser_connection_is_refused():
    engine = build_engine(TEST_DATABASE_URL, poolclass=NullPool)
    try:
        with pytest.raises(UnsafeDatabaseRoleError, match="superuser"):
            await assert_restricted_role(engine)
    finally:
        await engine.dispose()


async def test_bypassrls_connection_is_refused():
    await _ensure_role(BYPASS_ROLE, "NOSUPERUSER BYPASSRLS")
    engine = build_engine(_role_url(BYPASS_ROLE), poolclass=NullPool)
    try:
        with pytest.raises(UnsafeDatabaseRoleError, match="BYPASSRLS"):
            await assert_restricted_role(engine)
    finally:
        await engine.dispose()
        admin = await _admin_connect()
        try:
            await admin.execute(f"DROP ROLE IF EXISTS {BYPASS_ROLE}")
        finally:
            await admin.close()
