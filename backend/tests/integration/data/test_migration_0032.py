"""0032_products_image_placeholder: nullable blur placeholder column (US-IMG-06 T2)."""

import sqlite3
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parents[3]
    / "migrations"
    / "0032_products_image_placeholder.sql"
)


def _portable_section() -> str:
    text = SCRIPT.read_text(encoding="utf-8")
    start = text.index("-- === upgrade (portable) ===")
    end = text.index("-- === upgrade (postgres only) ===")
    return text[start:end]


def _products_after_0031(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE products (id VARCHAR PRIMARY KEY, name VARCHAR NOT NULL, image_key VARCHAR)"
    )


def test_upgrade_adds_a_nullable_column_and_existing_rows_stay_null():
    conn = sqlite3.connect(":memory:")
    _products_after_0031(conn)
    conn.executemany(
        "INSERT INTO products (id, name, image_key) VALUES (?, ?, ?)",
        [("p1", "Budín", "products/p1/0123456789abcdef.webp"), ("p2", "Torta", None)],
    )

    conn.executescript(_portable_section())

    columns = {row[1]: row for row in conn.execute("PRAGMA table_info(products)")}
    assert "image_placeholder" in columns
    assert columns["image_placeholder"][3] == 0  # notnull flag: NULL allowed
    assert dict(conn.execute("SELECT id, image_placeholder FROM products")) == {
        "p1": None,
        "p2": None,
    }
    conn.execute(
        "UPDATE products SET image_placeholder = 'data:image/webp;base64,AA' WHERE id = 'p1'"
    )


def test_script_has_sections_and_commented_downgrade():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "-- === upgrade (postgres only) ===" in text
    downgrade = text[text.index("-- === downgrade") :]
    assert all(line.startswith("--") for line in downgrade.splitlines() if line.strip())
    assert "image_placeholder" in downgrade
