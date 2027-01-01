"""0039_order_status_emails: preference, outbox and its RLS (US-MAIL-01 T3)."""

import datetime
import sqlite3
from pathlib import Path

import asyncpg
import pytest

from pg_support import CLUSTER_GROUP, URL

SCRIPT = (
    Path(__file__).resolve().parents[3] / "migrations" / "0039_order_status_emails.sql"
)
MIG_DB = "toscana_mig0039_test"
APP_PASSWORD = "toscana_app_password"  # same as the other RLS suites


def _section(start: str, end: str) -> str:
    text = SCRIPT.read_text(encoding="utf-8")
    return text[text.index(start) : text.index(end)]


def _portable() -> str:
    return _section(
        "-- === upgrade (portable) ===", "-- === upgrade (postgres only) ==="
    )


def _upgrade() -> str:
    return _section("-- === upgrade (portable) ===", "-- === downgrade (commented) ===")


@pytest.fixture
def conn():
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE users (id VARCHAR PRIMARY KEY, email VARCHAR)")
    connection.execute("CREATE TABLE orders (id VARCHAR PRIMARY KEY)")
    connection.execute("INSERT INTO users VALUES ('u1', 'a@example.com')")
    connection.execute("INSERT INTO orders VALUES ('o1')")
    connection.executescript(_portable())
    yield connection
    connection.close()


def _notify(conn, event="confirmed", status="pending"):
    conn.execute(
        "INSERT INTO order_notifications (id, order_id, event, status, "
        "next_attempt_at, created_at) VALUES (?, 'o1', ?, ?, 'x', 'x')",
        (f"n-{event}-{status}", event, status),
    )


def test_existing_users_get_the_emails_on(conn):
    assert conn.execute("SELECT order_status_emails FROM users").fetchone() == (1,)


def test_one_row_per_order_and_event(conn):
    _notify(conn)
    with pytest.raises(sqlite3.IntegrityError):
        _notify(conn, status="sent")


def test_unknown_status_is_rejected(conn):
    with pytest.raises(sqlite3.IntegrityError):
        _notify(conn, status="lost")


def test_script_has_sections_and_commented_downgrade():
    text = SCRIPT.read_text(encoding="utf-8")
    downgrade = text[text.index("-- === downgrade") :]
    assert all(line.startswith("--") for line in downgrade.splitlines() if line.strip())
    assert "order_notifications" in downgrade


async def _connect(database: str, user: str = "", password: str = ""):
    return await asyncpg.connect(
        user=user or URL.username,
        password=password or URL.password,
        host=URL.host,
        port=URL.port,
        database=database,
    )


@pytest.mark.xdist_group(CLUSTER_GROUP)
async def test_rls_lets_admin_system_and_the_owner_write_only():
    admin = await _connect("postgres")
    try:
        await admin.execute(f'DROP DATABASE IF EXISTS "{MIG_DB}"')
        await admin.execute(f'CREATE DATABASE "{MIG_DB}"')
        role_created = not await admin.fetchval(
            "SELECT 1 FROM pg_roles WHERE rolname = 'toscana_app'"
        )
        if role_created:
            await admin.execute(
                f"CREATE ROLE toscana_app LOGIN PASSWORD '{APP_PASSWORD}'"
            )
    finally:
        await admin.close()
    owner = await _connect(MIG_DB)
    try:
        await owner.execute(
            "CREATE TABLE users (id VARCHAR PRIMARY KEY, email VARCHAR);"
            "CREATE TABLE orders (id VARCHAR PRIMARY KEY, customer_id VARCHAR);"
            "INSERT INTO orders VALUES ('oa', 'ua'), ('ob', 'ub');"
            "GRANT SELECT ON orders TO toscana_app;"
        )
        await owner.execute(_upgrade())
        if not role_created:
            # Reuse the cluster role with a password only for this database.
            await owner.execute(
                f"ALTER ROLE toscana_app LOGIN PASSWORD '{APP_PASSWORD}'"
            )
    finally:
        await owner.close()

    app = await _connect(MIG_DB, "toscana_app", APP_PASSWORD)
    now = datetime.datetime.now(datetime.UTC)
    insert = (
        "INSERT INTO order_notifications (id, order_id, event, next_attempt_at,"
        " created_at) VALUES ($1, $2, 'confirmed', $3, $3)"
    )

    async def ctx(role: str, user_id: str = "") -> None:
        await app.execute(
            "SELECT set_config('app.current_role', $1, false),"
            " set_config('app.current_user_id', $2, false)",
            role,
            user_id,
        )

    try:
        await ctx("customer", "ua")
        await app.execute(insert, "n1", "oa", now)
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await app.execute(insert, "n2", "ob", now)
        assert await app.fetchval("SELECT count(*) FROM order_notifications") == 1
        await ctx("admin")
        await app.execute(insert, "n3", "ob", now.replace(microsecond=1))
        await ctx("system")
        assert await app.fetchval("SELECT count(*) FROM order_notifications") == 2
        updated = await app.execute("UPDATE order_notifications SET status = 'sent'")
        assert updated == "UPDATE 2"
        await ctx("")
        assert await app.fetchval("SELECT count(*) FROM order_notifications") == 0
    finally:
        await app.close()
        admin = await _connect("postgres")
        try:
            await admin.execute(f'DROP DATABASE IF EXISTS "{MIG_DB}"')
            if role_created:
                await admin.execute("DROP ROLE IF EXISTS toscana_app")
        finally:
            await admin.close()
