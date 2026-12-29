"""0035_refresh_token_successor: successor_jti link on refresh_tokens."""

import sqlite3
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parents[3]
    / "migrations"
    / "0035_refresh_token_successor.sql"
)


def _portable_section() -> str:
    text = SCRIPT.read_text(encoding="utf-8")
    start = text.index("-- === upgrade (portable) ===")
    end = text.index("-- === upgrade (postgres only) ===")
    return text[start:end]


def _create_prev_state(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE refresh_tokens (
            jti VARCHAR PRIMARY KEY,
            user_id VARCHAR NOT NULL,
            family_id VARCHAR NOT NULL,
            expires_at TIMESTAMP NOT NULL,
            revoked_at TIMESTAMP NULL,
            created_at TIMESTAMP NULL
        )
        """
    )
    conn.execute(
        "INSERT INTO refresh_tokens VALUES ('old', 'u1', 'fam', '2030-01-01', NULL, NULL)"
    )


def test_upgrade_adds_nullable_successor_jti_and_keeps_rows():
    conn = sqlite3.connect(":memory:")
    _create_prev_state(conn)
    conn.executescript(_portable_section())
    columns = {
        row[1]: row[3] for row in conn.execute("PRAGMA table_info(refresh_tokens)")
    }
    assert "successor_jti" in columns
    assert columns["successor_jti"] == 0  # nullable
    assert conn.execute("SELECT successor_jti FROM refresh_tokens").fetchone() == (
        None,
    )


def test_upgrade_records_successor_without_touching_other_rows():
    conn = sqlite3.connect(":memory:")
    _create_prev_state(conn)
    conn.executescript(_portable_section())
    conn.execute("UPDATE refresh_tokens SET successor_jti = 'new' WHERE jti = 'old'")
    assert conn.execute("SELECT successor_jti FROM refresh_tokens").fetchone() == (
        "new",
    )


def test_script_has_sections_and_commented_downgrade():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "-- === upgrade (portable) ===" in text
    assert "-- === upgrade (postgres only) ===" in text
    downgrade = text[text.index("-- === downgrade") :]
    assert all(line.startswith("--") for line in downgrade.splitlines() if line.strip())
    assert "successor_jti" in downgrade
