"""T2 — RLS `system` policy on orders (odd/tasks/payment-expiry-sweep.md).

The periodic sweep runs as `toscana_app` with `app.current_role = 'system'`:
it must be able to read every order (candidate scan) and apply the expiry
transition (UPDATE new/pending -> cancelled/failed), and nothing else.
Customer/admin scoping from 0018 must keep working (permissive policies are
OR-combined; verified empirically before writing the migration).
"""

import datetime
import uuid
from pathlib import Path

import asyncpg
import pytest
import pytest_asyncio

from pg_support import CLUSTER_GROUP, URL

pytestmark = pytest.mark.xdist_group(CLUSTER_GROUP)

RLS_ROLE = "toscana_app"
RLS_PASSWORD = "***"
MIGRATION_PATHS = (
    Path(__file__).resolve().parents[2] / "migrations" / "0018_rls_role_policies.sql",
    Path(__file__).resolve().parents[2]
    / "migrations"
    / "0026_business_applications_rls.sql",
    Path(__file__).resolve().parents[2]
    / "migrations"
    / "0034_payment_expiry_sweep_rls.sql",
)


def _conn_args(user: str, password: str) -> dict:
    return {
        "user": user,
        "password": password,
        "host": URL.host,
        "port": URL.port,
        "database": URL.database,
    }


async def _admin_connect() -> asyncpg.Connection:
    return await asyncpg.connect(**_conn_args(URL.username, URL.password))


async def _app_connect() -> asyncpg.Connection:
    return await asyncpg.connect(**_conn_args(RLS_ROLE, RLS_PASSWORD))


async def _apply_rls(admin: asyncpg.Connection) -> None:
    policies = await admin.fetch(
        "SELECT policyname, tablename FROM pg_policies WHERE schemaname = 'public'"
    )
    for row in policies:
        await admin.execute(
            f'DROP POLICY IF EXISTS "{row["policyname"]}" ON public."{row["tablename"]}"'
        )
    upgrade_paths = []
    for migration_path in MIGRATION_PATHS:
        upgrade = migration_path.read_text().split("-- === downgrade")[0]
        upgrade = upgrade.replace(
            "ON DATABASE toscana_db", f'ON DATABASE "{URL.database}"'
        )
        upgrade_paths.append(upgrade)
    await admin.execute("\n".join(upgrade_paths))


async def _seed(admin: asyncpg.Connection) -> dict:
    now = datetime.datetime.now(datetime.UTC)
    suffix = uuid.uuid4().hex[:8]
    user_a = f"user-a-{suffix}"
    user_b = f"user-b-{suffix}"
    order_a = f"order-a-{suffix}"
    order_b = f"order-b-{suffix}"
    await admin.execute(
        "INSERT INTO users (id, email, role) VALUES ($1, $2, 'customer'), ($3, $4, 'customer')",
        user_a,
        f"{user_a}@test.local",
        user_b,
        f"{user_b}@test.local",
    )
    for order_id, customer_id, code in (
        (order_a, user_a, f"#SA{suffix[:4]}"),
        (order_b, user_b, f"#SB{suffix[:4]}"),
    ):
        await admin.execute(
            "INSERT INTO orders (id, customer_id, code, status, date, payment_method,"
            " delivery_mode, delivery_address, payment_status, created_at)"
            " VALUES ($1, $2, $3, 'new', $4, 'mercadopago', 'delivery', '',"
            " 'pending', $4)",
            order_id,
            customer_id,
            code,
            now,
        )
    return {"user_a": user_a, "user_b": user_b, "order_a": order_a, "order_b": order_b}


async def _set_ctx(conn: asyncpg.Connection, role: str = "", user_id: str = "") -> None:
    await conn.execute(
        "SELECT set_config('app.current_user_id', $1, false),"
        " set_config('app.current_role', $2, false),"
        " set_config('app.webhook_order_id', '', false)",
        user_id,
        role,
    )


async def _cleanup(admin: asyncpg.Connection, ids: dict) -> None:
    order_ids = [ids["order_a"], ids["order_b"]]
    user_ids = [ids["user_a"], ids["user_b"]]
    await admin.execute("DELETE FROM orders WHERE id = ANY($1::text[])", order_ids)
    await admin.execute("DELETE FROM users WHERE id = ANY($1::text[])", user_ids)


@pytest_asyncio.fixture
async def rls_seed():
    admin = await _admin_connect()
    try:
        # Reset the app-role password before connecting (same pattern as
        # tests/integration/data/test_migration_0027.py): other suites on a
        # shared test DB may leave it on a runbook value mid-run.
        await admin.execute(f"ALTER ROLE {RLS_ROLE} WITH PASSWORD '{RLS_PASSWORD}'")
        await _apply_rls(admin)
        ids = await _seed(admin)
        yield ids
        await _cleanup(admin, ids)
    finally:
        await admin.close()


@pytest.mark.asyncio
async def test_system_role_reads_every_order(rls_seed):
    conn = await _app_connect()
    try:
        await _set_ctx(conn, role="system")
        rows = await conn.fetch("SELECT id FROM orders")
        assert {row["id"] for row in rows} == {rls_seed["order_a"], rls_seed["order_b"]}
    finally:
        await conn.close()


@pytest.mark.asyncio
async def test_system_role_applies_the_expiry_transition(rls_seed):
    conn = await _app_connect()
    try:
        await _set_ctx(conn, role="system")
        result = await conn.execute(
            "UPDATE orders SET status = 'cancelled', payment_status = 'failed'"
            " WHERE id = $1 AND status = 'new' AND payment_status = 'pending'",
            rls_seed["order_a"],
        )
        assert result.endswith("UPDATE 1")
        row = await conn.fetchrow(
            "SELECT status, payment_status FROM orders WHERE id = $1",
            rls_seed["order_a"],
        )
        assert row["status"] == "cancelled"
        assert row["payment_status"] == "failed"
    finally:
        await conn.close()


@pytest.mark.asyncio
async def test_system_role_cannot_insert_or_delete_orders(rls_seed):
    conn = await _app_connect()
    try:
        await _set_ctx(conn, role="system")
        # INSERT: no permissive INSERT policy covers 'system' -> WITH CHECK
        # violation raises.
        with pytest.raises(asyncpg.PostgresError):
            await conn.execute(
                "INSERT INTO orders (id, customer_id, code, status, date,"
                " payment_method, delivery_mode, delivery_address, created_at)"
                " VALUES ('injected', $1, '#INJ', 'new', now(), 'cash',"
                " 'delivery', '', now())",
                rls_seed["user_a"],
            )
        # DELETE: the system policies are SELECT/UPDATE only, so the row is
        # not visible to DELETE -> 0 rows affected, order untouched.
        result = await conn.execute(
            "DELETE FROM orders WHERE id = $1", rls_seed["order_a"]
        )
        assert result.endswith("DELETE 0")
        row = await conn.fetchval(
            "SELECT status FROM orders WHERE id = $1", rls_seed["order_a"]
        )
        assert row is not None
    finally:
        await conn.close()


@pytest.mark.asyncio
async def test_customer_scoping_still_holds_with_the_system_policy(rls_seed):
    conn = await _app_connect()
    try:
        # Customer A sees only their own order...
        await _set_ctx(conn, role="customer", user_id=rls_seed["user_a"])
        rows = await conn.fetch("SELECT id FROM orders")
        assert {row["id"] for row in rows} == {rls_seed["order_a"]}
        # ...and cannot update someone else's order (WITH CHECK still enforced).
        result = await conn.execute(
            "UPDATE orders SET status = 'cancelled' WHERE id = $1",
            rls_seed["order_b"],
        )
        assert result.endswith("UPDATE 0")
        # An anonymous process sees nothing (no role, no user).
        await _set_ctx(conn, role="", user_id="")
        rows = await conn.fetch("SELECT id FROM orders")
        assert rows == []
    finally:
        await conn.close()
