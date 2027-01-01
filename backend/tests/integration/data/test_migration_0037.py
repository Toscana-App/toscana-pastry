"""0037_storefront_settings: single-row pickup address and hours (US-ENT-01 T2)."""

import sqlite3
from pathlib import Path

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[3] / "migrations" / "0037_storefront_settings.sql"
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
    connection.execute("CREATE TABLE users (id VARCHAR PRIMARY KEY)")
    connection.execute("INSERT INTO users VALUES ('u1')")
    connection.executescript(_portable_section())
    connection.executescript(_portable_section())  # idempotent
    yield connection
    connection.close()


def _insert(conn, row_id="singleton", address="San Martín 123", hours="Lun a vie"):
    conn.execute(
        "INSERT INTO storefront_settings (id, pickup_address, pickup_hours, "
        "updated_at, updated_by) VALUES (?, ?, ?, '2027-01-01T10:00:00+00:00', 'u1')",
        (row_id, address, hours),
    )


def test_the_single_row_can_be_inserted_only_once(conn):
    _insert(conn)
    with pytest.raises(sqlite3.IntegrityError):
        _insert(conn)


def test_a_row_with_another_id_is_rejected(conn):
    with pytest.raises(sqlite3.IntegrityError):
        _insert(conn, row_id="other")


@pytest.mark.parametrize("column", ["address", "hours"])
def test_pickup_data_is_required(conn, column):
    with pytest.raises(sqlite3.IntegrityError):
        _insert(conn, **{column: None})


def test_script_has_sections_and_commented_downgrade():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "-- === upgrade (postgres only) ===" in text
    downgrade = text[text.index("-- === downgrade") :]
    assert all(line.startswith("--") for line in downgrade.splitlines() if line.strip())
    assert "storefront_settings" in downgrade
