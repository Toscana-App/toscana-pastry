"""0040_product_allergens: allergens, review flag, trace notice, tags out (US-RES-01 T2)."""

import json
import sqlite3
from pathlib import Path

import asyncpg
import pytest

from domain.allergens import DEFAULT_ALLERGEN_NOTICE
from pg_support import CLUSTER_GROUP, URL

SCRIPT = (
    Path(__file__).resolve().parents[3] / "migrations" / "0040_product_allergens.sql"
)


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
    connection.execute(
        "CREATE TABLE products (id VARCHAR PRIMARY KEY, name VARCHAR, tags JSON)"
    )
    connection.execute(
        "CREATE TABLE storefront_settings (id VARCHAR PRIMARY KEY, pickup_address VARCHAR)"
    )
    connection.execute("INSERT INTO products VALUES ('p1', 'Torta', '[\"Vegano\"]')")
    connection.execute(
        "INSERT INTO storefront_settings VALUES ('singleton', 'Calle 1')"
    )
    connection.executescript(_portable())
    yield connection
    connection.close()


def test_current_products_contain_tree_nuts_and_stay_unreviewed(conn):
    allergens, reviewed, name, tags = conn.execute(
        "SELECT allergens, allergens_reviewed, name, tags FROM products"
    ).fetchone()
    assert json.loads(allergens) == ["tree_nuts"]
    assert reviewed == 0
    assert (name, json.loads(tags)) == ("Torta", ["Vegano"])


def test_a_new_product_starts_with_no_allergens(conn):
    conn.execute("INSERT INTO products (id, name, tags) VALUES ('p2', 'Tarta', '[]')")
    allergens, reviewed = conn.execute(
        "SELECT allergens, allergens_reviewed FROM products WHERE id = 'p2'"
    ).fetchone()
    assert (json.loads(allergens), reviewed) == ([], 0)


def test_the_notice_gets_the_default_text(conn):
    [notice] = conn.execute(
        "SELECT allergen_notice FROM storefront_settings"
    ).fetchone()
    assert notice == DEFAULT_ALLERGEN_NOTICE


def test_script_has_sections_and_commented_downgrade():
    text = SCRIPT.read_text(encoding="utf-8")
    downgrade = text[text.index("-- === downgrade") :]
    assert all(line.startswith("--") for line in downgrade.splitlines() if line.strip())


MIG_DB = "toscana_mig0040_test"


@pytest.mark.xdist_group(CLUSTER_GROUP)
async def test_postgres_upgrade_removes_the_forbidden_tags_only():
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
        await db.execute(
            "CREATE TABLE products (id VARCHAR PRIMARY KEY, name VARCHAR NOT NULL,"
            " tags JSONB NOT NULL DEFAULT '[]');"
            "CREATE TABLE storefront_settings (id VARCHAR PRIMARY KEY,"
            " pickup_address VARCHAR(200) NOT NULL);"
            "INSERT INTO storefront_settings VALUES ('singleton', 'Calle 1');"
        )
        rows = {
            "p1": ["Sin TACC", "Vegano", "sin gluten"],
            "p2": ["SIN-GLUTEN", "Sín glutén", "sin_tacc"],
            "p3": ["Sin azúcar", "Keto"],
            "p4": [],
        }
        for product_id, tags in rows.items():
            await db.execute(
                "INSERT INTO products (id, name, tags) VALUES ($1, 'Torta', $2::jsonb)",
                product_id,
                json.dumps(tags),
            )
        await db.execute(_upgrade())

        result = {
            row["id"]: (json.loads(row["tags"]), json.loads(row["allergens"]), row["r"])
            for row in await db.fetch(
                "SELECT id, tags, allergens, allergens_reviewed AS r FROM products"
            )
        }
        assert result == {
            "p1": (["Vegano"], ["tree_nuts"], False),
            "p2": ([], ["tree_nuts"], False),
            "p3": (["Sin azúcar", "Keto"], ["tree_nuts"], False),
            "p4": ([], ["tree_nuts"], False),
        }
        column_type = await db.fetchval(
            "SELECT data_type FROM information_schema.columns"
            " WHERE table_name = 'products' AND column_name = 'allergens'"
        )
        assert column_type == "jsonb"
        await db.execute("INSERT INTO products (id, name) VALUES ('p5', 'Nuevo')")
        assert (
            json.loads(
                await db.fetchval("SELECT allergens FROM products WHERE id = 'p5'")
            )
            == []
        )
        notice = await db.fetchval("SELECT allergen_notice FROM storefront_settings")
        assert notice == DEFAULT_ALLERGEN_NOTICE
    finally:
        await db.close()
        conn = await admin()
        try:
            await conn.execute(f'DROP DATABASE IF EXISTS "{MIG_DB}"')
        finally:
            await conn.close()
