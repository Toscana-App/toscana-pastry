import sqlite3
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[3] / "migrations" / "0024_user_profile.sql"


def _portable_section() -> str:
    text = SCRIPT.read_text(encoding="utf-8")
    start = text.index("-- === upgrade (portable) ===")
    end = text.index("-- === upgrade (postgres only) ===")
    return text[start:end].replace("ADD COLUMN IF NOT EXISTS", "ADD COLUMN")


def _create_users_prev_state(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE users (
            id VARCHAR PRIMARY KEY,
            email VARCHAR NOT NULL UNIQUE,
            google_id VARCHAR UNIQUE,
            role VARCHAR NOT NULL DEFAULT 'customer',
            created_at DATETIME
        )
        """
    )


def test_upgrade_adds_profile_columns():
    conn = sqlite3.connect(":memory:")
    _create_users_prev_state(conn)
    conn.execute("INSERT INTO users (id, email) VALUES ('u1', 'a@b.com')")

    conn.executescript(_portable_section())

    columns = {row[1]: row for row in conn.execute("PRAGMA table_info(users)")}
    assert "first_name" in columns
    assert "last_name" in columns
    assert "birthdate" in columns
    assert "phone" in columns
    for name in ("first_name", "last_name", "birthdate", "phone"):
        assert columns[name][3] == 0

    row = conn.execute(
        "SELECT id, email, first_name, last_name, birthdate, phone FROM users"
    ).fetchone()
    assert row == ("u1", "a@b.com", None, None, None, None)


def test_script_has_sections_and_commented_downgrade():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "-- === upgrade (portable) ===" in text
    assert "-- === upgrade (postgres only) ===" in text
    for name in ("first_name", "last_name", "birthdate", "phone"):
        assert name in text
    downgrade = text[text.index("-- === downgrade") :]
    assert all(line.startswith("--") for line in downgrade.splitlines() if line.strip())
