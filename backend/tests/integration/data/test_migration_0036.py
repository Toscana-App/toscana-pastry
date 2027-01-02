"""0036_transfer_accounts: single-row account + append-only change log (US-TRA-01 T2)."""

import sqlite3
from pathlib import Path

import asyncpg
import pytest

from pg_support import CLUSTER_GROUP, URL

SCRIPT = (
    Path(__file__).resolve().parents[3] / "migrations" / "0036_transfer_accounts.sql"
)


def _portable_section() -> str:
    text = SCRIPT.read_text(encoding="utf-8")
    start = text.index("-- === upgrade (portable) ===")
    end = text.index("-- === upgrade (postgres only) ===")
    return text[start:end]


@pytest.fixture
def conn():
    connection = sqlite3.connect(":memory:")
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("CREATE TABLE users (id VARCHAR PRIMARY KEY, email VARCHAR)")
    connection.execute("INSERT INTO users VALUES ('u1', 'admin@example.com')")
    connection.executescript(_portable_section())
    yield connection
    connection.close()


def _insert_account(conn, row_id="singleton"):
    conn.execute(
        "INSERT INTO transfer_accounts (id, alias, cbu, holder_name, bank_name, "
        "holder_cuit, updated_at, updated_by) VALUES (?, 'toscana.pasteleria', "
        "'2850590909400012345675', 'Toscana SRL', 'Banco', '20123456786', "
        "'2026-12-26T10:00:00+00:00', 'u1')",
        (row_id,),
    )


def test_creates_both_tables(conn):
    tables = {
        row[0]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    assert {"transfer_accounts", "transfer_account_changes"} <= tables


def test_the_single_row_can_be_inserted_only_once(conn):
    _insert_account(conn)
    with pytest.raises(sqlite3.IntegrityError):
        _insert_account(conn)


def test_a_second_row_with_another_id_is_rejected(conn):
    with pytest.raises(sqlite3.IntegrityError):
        _insert_account(conn, row_id="other")


def test_change_log_accepts_rows(conn):
    conn.execute(
        "INSERT INTO transfer_account_changes (id, changed_at, changed_by, field, "
        "old_value, new_value) VALUES ('c1', '2026-12-26T10:00:00+00:00', 'u1', "
        "'alias', NULL, 'toscana.pasteleria')"
    )
    assert conn.execute("SELECT count(*) FROM transfer_account_changes").fetchone() == (
        1,
    )


def test_script_has_sections_and_commented_downgrade():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "-- === upgrade (postgres only) ===" in text
    downgrade = text[text.index("-- === downgrade") :]
    assert all(line.startswith("--") for line in downgrade.splitlines() if line.strip())
    assert "transfer_account_changes" in downgrade


# ─── Postgres: full script and privileges of the app role ─────────────────

MIG_DB = "toscana_mig0036_test"


def _upgrade_sql() -> str:
    text = SCRIPT.read_text(encoding="utf-8")
    return text[
        text.index("-- === upgrade (portable) ===") : text.index(
            "-- === downgrade (commented) ==="
        )
    ]


@pytest.mark.xdist_group(CLUSTER_GROUP)
async def test_postgres_upgrade_is_idempotent_and_the_log_is_append_only():
    async def admin():
        return await asyncpg.connect(
            user=URL.username,
            password=URL.password,
            host=URL.host,
            port=URL.port,
            database="postgres",
        )

    conn = await admin()
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{MIG_DB}"')
        await conn.execute(f'CREATE DATABASE "{MIG_DB}"')
        role_created = not await conn.fetchval(
            "SELECT 1 FROM pg_roles WHERE rolname = 'toscana_app'"
        )
        if role_created:
            await conn.execute("CREATE ROLE toscana_app NOLOGIN")
    finally:
        await conn.close()
    db = await asyncpg.connect(
        user=URL.username,
        password=URL.password,
        host=URL.host,
        port=URL.port,
        database=MIG_DB,
    )
    try:
        await db.execute("CREATE TABLE users (id VARCHAR PRIMARY KEY)")
        # A database that ran the script before the review of #264: tables
        # without version and changed_by_email.
        await db.execute(
            "CREATE TABLE transfer_accounts (id VARCHAR PRIMARY KEY, "
            "alias VARCHAR(20) NOT NULL, cbu VARCHAR(22) NOT NULL, "
            "holder_name VARCHAR(100) NOT NULL, bank_name VARCHAR(100) NOT NULL, "
            "holder_cuit VARCHAR(11) NOT NULL, "
            "updated_at TIMESTAMP WITH TIME ZONE NOT NULL, updated_by VARCHAR NULL)"
        )
        await db.execute(
            "CREATE TABLE transfer_account_changes (id VARCHAR PRIMARY KEY, "
            "changed_at TIMESTAMP WITH TIME ZONE NOT NULL, changed_by VARCHAR NULL, "
            "field VARCHAR(20) NOT NULL, old_value VARCHAR(100) NULL, "
            "new_value VARCHAR(100) NOT NULL)"
        )
        await db.execute(_upgrade_sql())
        await db.execute(_upgrade_sql())  # idempotent
        columns = {
            (row["table_name"], row["column_name"])
            for row in await db.fetch(
                "SELECT table_name, column_name FROM information_schema.columns "
                "WHERE table_name LIKE 'transfer_account%'"
            )
        }
        assert ("transfer_accounts", "version") in columns
        assert ("transfer_account_changes", "changed_by_email") in columns
        privileges = {
            (table, privilege): await db.fetchval(
                "SELECT has_table_privilege('toscana_app', $1, $2)", table, privilege
            )
            for table in ("transfer_accounts", "transfer_account_changes")
            for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE")
        }
        assert privileges[("transfer_accounts", "UPDATE")] is True
        assert privileges[("transfer_account_changes", "INSERT")] is True
        assert privileges[("transfer_account_changes", "UPDATE")] is False
        assert privileges[("transfer_account_changes", "DELETE")] is False
    finally:
        await db.close()
        conn = await admin()
        try:
            await conn.execute(f'DROP DATABASE IF EXISTS "{MIG_DB}"')
            if role_created:
                await conn.execute("DROP ROLE IF EXISTS toscana_app")
        finally:
            await conn.close()


APP_PASSWORD = "toscana_app_password"  # same as the other RLS suites
RLS_DB = "toscana_mig0036_rls_test"


async def _connect(database: str, user: str = "", password: str = ""):
    return await asyncpg.connect(
        user=user or URL.username,
        password=password or URL.password,
        host=URL.host,
        port=URL.port,
        database=database,
    )


@pytest.mark.xdist_group(CLUSTER_GROUP)
async def test_rls_lets_every_role_read_and_only_the_admin_write():
    """Review of #264: the destination account is the most sensitive value."""
    admin = await _connect("postgres")
    try:
        await admin.execute(f'DROP DATABASE IF EXISTS "{RLS_DB}"')
        await admin.execute(f'CREATE DATABASE "{RLS_DB}"')
        role_created = not await admin.fetchval(
            "SELECT 1 FROM pg_roles WHERE rolname = 'toscana_app'"
        )
        if role_created:
            await admin.execute(
                f"CREATE ROLE toscana_app LOGIN PASSWORD '{APP_PASSWORD}'"
            )
        else:
            await admin.execute(
                f"ALTER ROLE toscana_app LOGIN PASSWORD '{APP_PASSWORD}'"
            )
    finally:
        await admin.close()
    owner = await _connect(RLS_DB)
    try:
        await owner.execute(
            "CREATE TABLE users (id VARCHAR PRIMARY KEY);"
            "INSERT INTO users VALUES ('admin-1');"
            "GRANT SELECT ON users TO toscana_app;"
        )
        await owner.execute(_upgrade_sql())
        await owner.execute(
            "INSERT INTO transfer_accounts (alias, cbu, holder_name, bank_name,"
            " holder_cuit, updated_at) VALUES ('toscana.pasteleria',"
            " '2850590909400012345675', 'Toscana SRL', 'Banco', '20123456786', now())"
        )
    finally:
        await owner.close()

    app = await _connect(RLS_DB, "toscana_app", APP_PASSWORD)

    async def as_role(role: str) -> None:
        await app.execute("SELECT set_config('app.current_role', $1, false)", role)

    change = (
        "INSERT INTO transfer_account_changes (id, changed_at, field, new_value)"
        " VALUES ($1, now(), 'cbu', 'x')"
    )
    try:
        for role in ("customer", "negocio", "admin"):
            await as_role(role)
            assert await app.fetchval("SELECT count(*) FROM transfer_accounts") == 1
        for role in ("customer", "negocio", "system", ""):
            await as_role(role)
            updated = await app.execute("UPDATE transfer_accounts SET alias = 'otro'")
            assert updated == "UPDATE 0"
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await app.execute(change, f"c-{role or 'none'}")
            assert (
                await app.fetchval("SELECT count(*) FROM transfer_account_changes") == 0
            )
        await as_role("")
        assert await app.fetchval("SELECT count(*) FROM transfer_accounts") == 0
        await as_role("admin")
        assert (
            await app.execute("UPDATE transfer_accounts SET alias = 'nuevo.alias'")
            == "UPDATE 1"
        )
        await app.execute(change, "c-admin")
        assert await app.fetchval("SELECT count(*) FROM transfer_account_changes") == 1
    finally:
        await app.close()
        admin = await _connect("postgres")
        try:
            await admin.execute(f'DROP DATABASE IF EXISTS "{RLS_DB}"')
            if role_created:
                await admin.execute("DROP ROLE IF EXISTS toscana_app")
        finally:
            await admin.close()
