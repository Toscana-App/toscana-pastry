"""0031_products_image_key: image_url -> image_key without the /media/ prefix (US-IMG-01 T5)."""

import sqlite3
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parents[3] / "migrations" / "0031_products_image_key.sql"
)


def _portable_section() -> str:
    text = SCRIPT.read_text(encoding="utf-8")
    start = text.index("-- === upgrade (portable) ===")
    end = text.index("-- === upgrade (postgres only) ===")
    return text[start:end]


def _create_products_prev_state(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE products (
            id VARCHAR PRIMARY KEY,
            name VARCHAR NOT NULL,
            image_url VARCHAR
        )
        """
    )


def test_upgrade_renames_column_and_strips_media_prefix():
    conn = sqlite3.connect(":memory:")
    _create_products_prev_state(conn)
    conn.executemany(
        "INSERT INTO products (id, name, image_url) VALUES (?, ?, ?)",
        [
            ("p1", "Budín", "/media/products/p1.png"),
            ("p2", "Torta", None),
            ("p3", "Alfajor", "products/p3/0123456789abcdef.webp"),
        ],
    )

    conn.executescript(_portable_section())

    columns = {row[1] for row in conn.execute("PRAGMA table_info(products)")}
    assert "image_key" in columns
    assert "image_url" not in columns
    rows = dict(conn.execute("SELECT id, image_key FROM products ORDER BY id"))
    assert rows == {
        "p1": "products/p1.png",
        "p2": None,
        "p3": "products/p3/0123456789abcdef.webp",
    }


def test_upgrade_is_safe_to_rerun_on_the_data_step():
    conn = sqlite3.connect(":memory:")
    _create_products_prev_state(conn)
    conn.execute(
        "INSERT INTO products (id, name, image_url) VALUES ('p1', 'B', '/media/products/p1.png')"
    )
    conn.executescript(_portable_section())
    data_step = [
        line for line in _portable_section().splitlines() if line.startswith("UPDATE")
    ]
    conn.executescript("\n".join(data_step))
    assert conn.execute("SELECT image_key FROM products").fetchone() == (
        "products/p1.png",
    )


def test_script_has_sections_and_commented_downgrade():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "-- === upgrade (portable) ===" in text
    assert "-- === upgrade (postgres only) ===" in text
    downgrade = text[text.index("-- === downgrade") :]
    assert all(line.startswith("--") for line in downgrade.splitlines() if line.strip())
    assert "image_url" in downgrade
