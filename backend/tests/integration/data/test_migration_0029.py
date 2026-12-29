"""Migration 0029 (US-SAB-06) on a database that already holds carts and orders.

Builds the pre-0029 shape of the line tables by hand (tests elsewhere use
create_all, which already has the new columns), loads existing rows and the
0018 cart policy, then applies 0028 and 0029.
"""

from pathlib import Path

import asyncpg
import pytest
import pytest_asyncio

from pg_support import CLUSTER_GROUP, URL

pytestmark = pytest.mark.xdist_group(CLUSTER_GROUP)

MIGRATIONS = Path(__file__).resolve().parents[3] / "migrations"
MIG_DB = "toscana_mig0029_test"

_LEGACY_SCHEMA = """
CREATE TABLE users (id VARCHAR PRIMARY KEY);
CREATE TABLE products (id VARCHAR PRIMARY KEY, name VARCHAR NOT NULL);
CREATE TABLE cart_items (
  user_id    VARCHAR NOT NULL REFERENCES users(id),
  product_id VARCHAR NOT NULL,
  qty        INTEGER NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, product_id)
);
CREATE TABLE order_items (
  id VARCHAR PRIMARY KEY,
  order_id VARCHAR NOT NULL,
  product_id VARCHAR NOT NULL,
  product_name VARCHAR NOT NULL,
  quantity INTEGER NOT NULL
);
CREATE TABLE budget_items (
  id VARCHAR PRIMARY KEY,
  budget_id VARCHAR NOT NULL,
  product_id VARCHAR NOT NULL,
  product_name VARCHAR NOT NULL,
  qty INTEGER NOT NULL
);
ALTER TABLE cart_items ENABLE ROW LEVEL SECURITY;
CREATE POLICY policy_owner_cart_items ON cart_items
  USING (user_id = current_setting('app.current_user_id', true))
  WITH CHECK (user_id = current_setting('app.current_user_id', true));
INSERT INTO users VALUES ('u1'), ('u2');
INSERT INTO products VALUES ('p1', 'Budín'), ('p2', 'Torta');
INSERT INTO cart_items (user_id, product_id, qty) VALUES
  ('u1', 'p1', 2), ('u1', 'p2', 1), ('u2', 'p1', 5);
INSERT INTO order_items VALUES ('oi1', 'o1', 'p1', 'Budín', 3);
INSERT INTO budget_items VALUES ('bi1', 'b1', 'p2', 'Torta', 1);
"""


def _upgrade_sql(name: str) -> str:
    script = (MIGRATIONS / name).read_text(encoding="utf-8")
    start = script.index("-- === upgrade (portable) ===")
    end = script.index("-- === downgrade (commented) ===")
    return script[start:end]


async def _admin_connection() -> asyncpg.Connection:
    return await asyncpg.connect(
        user=URL.username,
        password=URL.password,
        host=URL.host,
        port=URL.port,
        database="postgres",
    )


@pytest_asyncio.fixture
async def conn():
    admin = await _admin_connection()
    try:
        await admin.execute(f'DROP DATABASE IF EXISTS "{MIG_DB}"')
        await admin.execute(f'CREATE DATABASE "{MIG_DB}"')
    finally:
        await admin.close()
    connection = await asyncpg.connect(
        user=URL.username,
        password=URL.password,
        host=URL.host,
        port=URL.port,
        database=MIG_DB,
    )
    await connection.execute(_LEGACY_SCHEMA)
    await connection.execute(_upgrade_sql("0028_product_variants.sql"))
    await connection.execute(
        "INSERT INTO product_variants (id, product_id, name) VALUES "
        "('v-choco', 'p1', 'Chocolate'), ('v-limon', 'p1', 'Limón'), "
        "('v-torta', 'p2', 'Frutilla')"
    )
    await connection.execute(_upgrade_sql("0029_variant_lines.sql"))
    try:
        yield connection
    finally:
        await connection.close()
        admin = await _admin_connection()
        try:
            await admin.execute(f'DROP DATABASE IF EXISTS "{MIG_DB}"')
        finally:
            await admin.close()


async def _columns(conn, table: str) -> dict[str, tuple[str, str, int | None]]:
    rows = await conn.fetch(
        "SELECT column_name, data_type, is_nullable, character_maximum_length "
        "FROM information_schema.columns WHERE table_name = $1",
        table,
    )
    return {
        r["column_name"]: (
            r["data_type"],
            r["is_nullable"],
            r["character_maximum_length"],
        )
        for r in rows
    }


async def test_existing_cart_lines_get_an_id_and_no_variant(conn):
    rows = await conn.fetch(
        "SELECT id, user_id, product_id, variant_id, qty FROM cart_items "
        "ORDER BY user_id, product_id"
    )
    assert [(r["user_id"], r["product_id"], r["qty"]) for r in rows] == [
        ("u1", "p1", 2),
        ("u1", "p2", 1),
        ("u2", "p1", 5),
    ]
    assert all(r["variant_id"] is None for r in rows)
    ids = [r["id"] for r in rows]
    assert all(ids) and len(set(ids)) == 3


async def test_primary_key_is_the_line_id(conn):
    columns = await conn.fetch(
        "SELECT a.attname FROM pg_index i "
        "JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey) "
        "WHERE i.indrelid = 'cart_items'::regclass AND i.indisprimary"
    )
    assert [c["attname"] for c in columns] == ["id"]


async def test_old_code_can_still_insert_without_id(conn):
    await conn.execute(
        "INSERT INTO cart_items (user_id, product_id, qty) VALUES ('u2', 'p2', 1)"
    )
    line_id = await conn.fetchval(
        "SELECT id FROM cart_items WHERE user_id = 'u2' AND product_id = 'p2'"
    )
    assert line_id


async def test_same_product_with_two_variants_is_two_lines(conn):
    await conn.execute("DELETE FROM cart_items WHERE user_id = 'u2'")
    await conn.execute(
        "INSERT INTO cart_items (user_id, product_id, variant_id, qty) VALUES "
        "('u2', 'p1', 'v-choco', 1), ('u2', 'p1', 'v-limon', 2)"
    )
    count = await conn.fetchval("SELECT count(*) FROM cart_items WHERE user_id = 'u2'")
    assert count == 2


async def test_same_variant_twice_is_rejected(conn):
    await conn.execute(
        "INSERT INTO cart_items (user_id, product_id, variant_id, qty) "
        "VALUES ('u2', 'p1', 'v-choco', 1)"
    )
    with pytest.raises(asyncpg.UniqueViolationError):
        await conn.execute(
            "INSERT INTO cart_items (user_id, product_id, variant_id, qty) "
            "VALUES ('u2', 'p1', 'v-choco', 3)"
        )


async def test_two_lines_without_variant_are_rejected(conn):
    # u1 already has p1 without variant: NULL counts as a value.
    with pytest.raises(asyncpg.UniqueViolationError):
        await conn.execute(
            "INSERT INTO cart_items (user_id, product_id, qty) VALUES ('u1', 'p1', 1)"
        )


async def test_variant_of_another_product_is_rejected(conn):
    with pytest.raises(asyncpg.ForeignKeyViolationError):
        await conn.execute(
            "INSERT INTO cart_items (user_id, product_id, variant_id, qty) "
            "VALUES ('u2', 'p2', 'v-choco', 1)"
        )


async def test_unknown_variant_is_rejected(conn):
    with pytest.raises(asyncpg.ForeignKeyViolationError):
        await conn.execute(
            "INSERT INTO cart_items (user_id, product_id, variant_id, qty) "
            "VALUES ('u2', 'p2', 'nope', 1)"
        )


async def test_order_and_budget_items_get_nullable_variant_columns(conn):
    for table in ("order_items", "budget_items"):
        columns = await _columns(conn, table)
        assert columns["variant_id"][:2] == ("character varying", "YES")
        assert columns["variant_name"] == ("character varying", "YES", 40)
    assert await conn.fetchval("SELECT variant_id FROM order_items") is None
    assert await conn.fetchval("SELECT variant_name FROM budget_items") is None


async def test_cart_policy_is_untouched(conn):
    policies = await conn.fetch(
        "SELECT policyname FROM pg_policies WHERE tablename = 'cart_items'"
    )
    assert [p["policyname"] for p in policies] == ["policy_owner_cart_items"]
    rls = await conn.fetchval(
        "SELECT relrowsecurity FROM pg_class WHERE relname = 'cart_items'"
    )
    assert rls is True


async def test_constraint_names(conn):
    names = {
        r["conname"]
        for r in await conn.fetch(
            "SELECT conname FROM pg_constraint WHERE conrelid = 'cart_items'::regclass"
        )
    }
    assert {"uq_cart_items_user_product_variant", "fk_cart_items_variant"} <= names


async def test_is_idempotent(conn):
    await conn.execute(_upgrade_sql("0029_variant_lines.sql"))
    count = await conn.fetchval("SELECT count(*) FROM cart_items")
    assert count == 3


def test_downgrade_is_commented_out():
    script = (MIGRATIONS / "0029_variant_lines.sql").read_text(encoding="utf-8")
    downgrade = script[script.index("-- === downgrade (commented) ===") :]
    statements = [
        line
        for line in downgrade.splitlines()[1:]
        if line.strip() and not line.lstrip().startswith("--")
    ]
    assert statements == []
