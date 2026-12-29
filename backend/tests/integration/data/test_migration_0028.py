from pathlib import Path

import asyncpg
import pytest
import pytest_asyncio

from pg_support import CLUSTER_GROUP, URL

pytestmark = pytest.mark.xdist_group(CLUSTER_GROUP)

MIGRATION = (
    Path(__file__).resolve().parents[3] / "migrations" / "0028_product_variants.sql"
)

MIG_DB = "toscana_mig0028_test"


def _upgrade_sql() -> str:
    script = MIGRATION.read_text(encoding="utf-8")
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
        role_created = not await admin.fetchval(
            "SELECT 1 FROM pg_roles WHERE rolname = 'toscana_app'"
        )
        if role_created:
            await admin.execute("CREATE ROLE toscana_app NOLOGIN")
    finally:
        await admin.close()
    connection = await asyncpg.connect(
        user=URL.username,
        password=URL.password,
        host=URL.host,
        port=URL.port,
        database=MIG_DB,
    )
    await connection.execute(
        "CREATE TABLE products (id VARCHAR PRIMARY KEY, name VARCHAR NOT NULL)"
    )
    await connection.execute(
        "INSERT INTO products VALUES ('p1', 'Budín'), ('p2', 'Torta')"
    )
    await connection.execute(_upgrade_sql())
    try:
        yield connection
    finally:
        await connection.close()
        admin = await _admin_connection()
        try:
            await admin.execute(f'DROP DATABASE IF EXISTS "{MIG_DB}"')
            # Other suites (test_rls_policies) create this role with LOGIN;
            # leaving a NOLOGIN copy behind would break them.
            if role_created:
                await admin.execute("DROP ROLE IF EXISTS toscana_app")
        finally:
            await admin.close()


async def _add_variant(
    conn, variant_id, product_id="p1", name="Chocolate", deleted=False
):
    await conn.execute(
        "INSERT INTO product_variants (id, product_id, name, deleted_at) "
        "VALUES ($1, $2, $3, CASE WHEN $4 THEN now() END)",
        variant_id,
        product_id,
        name,
        deleted,
    )


async def test_creates_variant_tables(conn):
    tables = {
        row["table_name"]
        for row in await conn.fetch(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
        )
    }

    assert {"product_variants", "variant_recipe_items"} <= tables


async def test_live_names_are_unique_per_product_ignoring_case(conn):
    await _add_variant(conn, "v1", name="Chocolate")

    with pytest.raises(asyncpg.UniqueViolationError):
        await _add_variant(conn, "v2", name="chocolate")


async def test_same_name_is_allowed_in_another_product(conn):
    await _add_variant(conn, "v1", product_id="p1")
    await _add_variant(conn, "v2", product_id="p2")


async def test_deleted_variant_frees_its_name(conn):
    await _add_variant(conn, "v1", deleted=True)
    await _add_variant(conn, "v2")


@pytest.mark.parametrize("name", ["A", " A ", "x" * 41])
async def test_name_length_is_checked(conn, name):
    with pytest.raises(
        (asyncpg.CheckViolationError, asyncpg.StringDataRightTruncationError)
    ):
        await _add_variant(conn, "v1", name=name)


async def test_variant_must_belong_to_an_existing_product(conn):
    with pytest.raises(asyncpg.ForeignKeyViolationError):
        await _add_variant(conn, "v1", product_id="missing")


async def test_product_and_variant_pair_is_referenceable(conn):
    constraints = {
        row["conname"]
        for row in await conn.fetch(
            "SELECT conname FROM pg_constraint WHERE conrelid = 'product_variants'::regclass"
        )
    }

    assert "uq_product_variants_product_id_id" in constraints


async def test_extras_are_deleted_with_their_variant(conn):
    await _add_variant(conn, "v1")
    await conn.execute(
        "INSERT INTO variant_recipe_items (id, variant_id, ingredient_id, qty, unit) "
        "VALUES ('e1', 'v1', 'cocoa', '20', 'g')"
    )

    await conn.execute("DELETE FROM product_variants WHERE id = 'v1'")

    assert await conn.fetchval("SELECT count(*) FROM variant_recipe_items") == 0


async def test_app_role_can_read_and_write_the_new_tables(conn):
    for table in ("product_variants", "variant_recipe_items"):
        for privilege in ("SELECT", "INSERT", "UPDATE", "DELETE"):
            assert await conn.fetchval(
                "SELECT has_table_privilege('toscana_app', $1, $2)", table, privilege
            ), (table, privilege)


async def test_upgrade_is_idempotent(conn):
    await conn.execute(_upgrade_sql())


def test_downgrade_is_commented():
    text = MIGRATION.read_text(encoding="utf-8")
    downgrade = text[text.index("-- === downgrade (commented) ===") :]
    assert all(line.startswith("--") for line in downgrade.splitlines() if line.strip())
