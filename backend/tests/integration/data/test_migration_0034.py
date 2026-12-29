"""0034_payment_expiry_sweep_rls: system policy on orders (payment-expiry-sweep T2).

RLS policies are PostgreSQL-only, so the portable section is a no-op; the test
asserts the script shape (sections + commented downgrade) and that the
portable section runs clean on SQLite.
"""

import sqlite3
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parents[3]
    / "migrations"
    / "0034_payment_expiry_sweep_rls.sql"
)


def _portable_section() -> str:
    text = SCRIPT.read_text(encoding="utf-8")
    start = text.index("-- === upgrade (portable) ===")
    end = text.index("-- === upgrade (postgres only) ===")
    return text[start:end]


def test_portable_section_runs_on_sqlite():
    conn = sqlite3.connect(":memory:")
    conn.executescript(_portable_section())  # no-op: must not raise
    assert True


def test_script_scopes_the_system_policy_to_select_and_update_only():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "policy_system_orders" in text
    assert "FOR SELECT" in text
    assert "FOR UPDATE" in text
    # The sweep must not be able to insert or delete orders.
    assert "FOR ALL" not in text
    assert "FOR INSERT" not in text
    assert "FOR DELETE" not in text
    assert "app.current_role', true) = 'system'" in text


def test_script_has_sections_and_commented_downgrade():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "-- === upgrade (postgres only) ===" in text
    downgrade = text[text.index("-- === downgrade") :]
    assert all(line.startswith("--") for line in downgrade.splitlines() if line.strip())
    assert "policy_system_orders" in downgrade
