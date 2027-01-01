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
        await db.execute(_upgrade_sql())
        await db.execute(_upgrade_sql())  # idempotent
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
