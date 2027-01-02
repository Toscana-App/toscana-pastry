"""0038_order_cancellation: cancellation columns on orders (US-CAN-01 T2)."""

import sqlite3
from pathlib import Path

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[3] / "migrations" / "0038_order_cancellation.sql"
)


def _portable_section() -> str:
    text = SCRIPT.read_text(encoding="utf-8")
    start = text.index("-- === upgrade (portable) ===")
    end = text.index("-- === upgrade (postgres only) ===")
    return text[start:end]


@pytest.fixture
def conn():
    connection = sqlite3.connect(":memory:")
    connection.execute(
        "CREATE TABLE orders (id VARCHAR PRIMARY KEY, status VARCHAR NOT NULL)"
    )
    connection.executemany(
        "INSERT INTO orders VALUES (?, ?)", [("o1", "new"), ("o2", "cancelled")]
    )
    connection.executescript(_portable_section())
    yield connection
    connection.close()


def test_columns_are_added_and_existing_orders_stay_null(conn):
    columns = {row[1]: row for row in conn.execute("PRAGMA table_info(orders)")}
    for name in (
        "cancel_requested_at",
        "cancelled_by",
        "cancel_reason",
        "cancel_note",
        "cancelled_at",
    ):
        assert name in columns
        assert columns[name][3] == 0  # nullable
    rows = conn.execute(
        "SELECT cancel_requested_at, cancelled_by, cancel_reason, cancel_note, "
        "cancelled_at FROM orders"
    ).fetchall()
    assert rows == [(None, None, None, None, None), (None, None, None, None, None)]


@pytest.mark.parametrize("value", ["customer", "admin", "system"])
def test_known_actors_are_accepted(conn, value):
    conn.execute("UPDATE orders SET cancelled_by = ? WHERE id = 'o2'", (value,))


def test_unknown_actor_is_rejected(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE orders SET cancelled_by = 'robot' WHERE id = 'o2'")


def test_script_has_sections_and_commented_downgrade():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "-- === upgrade (postgres only) ===" in text
    downgrade = text[text.index("-- === downgrade") :]
    assert all(line.startswith("--") for line in downgrade.splitlines() if line.strip())
    assert "cancel_requested_at" in downgrade
