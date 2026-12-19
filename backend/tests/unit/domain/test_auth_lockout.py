"""Login lockout against brute force (RF-P1-20/23, RNF-P1-11/12).

Pure domain: per-scope state ``{failures, in_flight, locked_until}`` keyed by
normalized email plus an optional trusted-device id, injectable UTC clock,
implicit expiry by comparison (no cron).

Review of PR #172 (code-reviewer, Dec 19):
1. check and count happen in one synchronous step (no race with ``await``).
2. memory is bounded: idle, expired and old entries are dropped, with a cap.
3. a trusted device has its own counter: an attacker cannot lock it out.
4. ``clear_email`` drops every lock of an email (password reset).
"""

from datetime import datetime, timedelta, timezone

import pytest

from domain.auth.lockout import AccountLockout


class FakeClock:
    def __init__(self, start: datetime):
        self.current = start

    def __call__(self) -> datetime:
        return self.current

    def advance(self, seconds: float) -> None:
        self.current += timedelta(seconds=seconds)


T0 = datetime(2026, 12, 17, 0, 0, 0, tzinfo=timezone.utc)
EMAIL = "a@b.com"


def _lockout(clock, max_failures=10, lockout_seconds=3600, **kwargs) -> AccountLockout:
    return AccountLockout(
        max_failures=max_failures,
        lockout_seconds=lockout_seconds,
        now=clock,
        **kwargs,
    )


def _fail(lo: AccountLockout, email: str = EMAIL, device: str | None = None):
    """One full failed attempt: admitted, then verification failed."""
    assert lo.begin(email, device) is None
    return lo.fail(email, device)


def _lock(lo: AccountLockout, email: str = EMAIL, device: str | None = None) -> None:
    for _ in range(lo.max_failures):
        _fail(lo, email, device)
    assert lo.begin(email, device) is not None


# --- transitions (RF-P1-20) --------------------------------------------------


def test_invalid_config_rejected():
    with pytest.raises(ValueError):
        AccountLockout(max_failures=0)
    with pytest.raises(ValueError):
        AccountLockout(lockout_seconds=0)
    with pytest.raises(ValueError):
        AccountLockout(max_entries=0)


def test_nine_failures_do_not_lock():
    lo = _lockout(FakeClock(T0))
    for _ in range(9):
        assert _fail(lo) is None
    assert lo.begin(EMAIL) is None


def test_tenth_failure_locks_and_reports_full_lockout():
    lo = _lockout(FakeClock(T0))
    for i in range(10):
        wait = _fail(lo)
        assert (wait is not None) is (i == 9)
    assert wait == 3600
    assert lo.begin(EMAIL) == 3600


def test_blocked_attempt_reports_decreasing_seconds_and_does_not_extend():
    clock = FakeClock(T0)
    lo = _lockout(clock)
    _lock(lo)
    clock.advance(100)
    assert lo.begin(EMAIL) == 3500
    clock.advance(800)
    assert lo.begin(EMAIL) == 2700


def test_success_resets_failures():
    lo = _lockout(FakeClock(T0))
    for _ in range(9):
        _fail(lo)
    assert lo.begin(EMAIL) is None
    lo.succeed(EMAIL)
    for _ in range(9):
        assert _fail(lo) is None
    assert lo.begin(EMAIL) is None


def test_expired_lock_unlocks_implicitly_and_restarts_count():
    clock = FakeClock(T0)
    lo = _lockout(clock)
    _lock(lo)
    clock.advance(3600)
    for _ in range(9):
        assert _fail(lo) is None
    assert lo.begin(EMAIL) is None


def test_failures_outside_the_window_are_forgotten():
    clock = FakeClock(T0)
    lo = _lockout(clock)
    for _ in range(9):
        _fail(lo)
    clock.advance(3600)
    # The old 9 left the window: one more failure does not lock.
    assert _fail(lo) is None


def test_custom_thresholds_from_config():
    lo = _lockout(FakeClock(T0), max_failures=3, lockout_seconds=60)
    assert _fail(lo) is None
    assert _fail(lo) is None
    assert _fail(lo) == 60
    assert lo.begin(EMAIL) == 60


def test_accounts_are_independent():
    lo = _lockout(FakeClock(T0))
    _lock(lo, "victim@example.com")
    for _ in range(9):
        assert _fail(lo, "other@example.com") is None
    assert lo.begin("other@example.com") is None


def test_email_key_is_normalized():
    lo = _lockout(FakeClock(T0))
    for _ in range(10):
        _fail(lo, "  User@Example.COM ")
    assert lo.begin("user@example.com") is not None


# --- 1. race: check and count in one step ------------------------------------


def test_concurrent_attempts_never_exceed_the_budget():
    """100 requests admitted before any verification ends: only 10 pass."""
    lo = _lockout(FakeClock(T0))
    admitted = sum(1 for _ in range(100) if lo.begin(EMAIL) is None)
    assert admitted == 10


def test_in_flight_attempts_that_fail_lock_once_without_extending():
    clock = FakeClock(T0)
    lo = _lockout(clock)
    for _ in range(10):
        assert lo.begin(EMAIL) is None
    waits = []
    for _ in range(10):
        waits.append(lo.fail(EMAIL))
        clock.advance(10)
    # The 10th failure locks; the lock starts there and is never extended.
    assert waits[:9] == [None] * 9
    assert waits[9] == 3600
    assert lo.begin(EMAIL) == 3590


def test_abandoned_attempt_frees_its_slot():
    lo = _lockout(FakeClock(T0), max_failures=1)
    assert lo.begin(EMAIL) is None
    assert lo.begin(EMAIL) is not None
    lo.abandon(EMAIL)
    assert lo.begin(EMAIL) is None


# --- 2. bounded memory -------------------------------------------------------


def test_success_drops_the_entry():
    lo = _lockout(FakeClock(T0))
    _fail(lo)
    assert len(lo) == 1
    assert lo.begin(EMAIL) is None
    lo.succeed(EMAIL)
    assert len(lo) == 0


def test_expired_and_forgotten_entries_are_swept():
    clock = FakeClock(T0)
    lo = _lockout(clock)
    _lock(lo, "locked@example.com")
    for i in range(50):
        _fail(lo, f"random{i}@example.com")
    assert len(lo) == 51
    clock.advance(3600)
    _fail(lo, "new@example.com")
    assert len(lo) == 1


def test_entries_are_capped_under_a_flood_of_emails():
    lo = _lockout(FakeClock(T0), max_entries=100)
    for i in range(5000):
        _fail(lo, f"random{i}@example.com")
    assert len(lo) <= 100


def test_cap_evicts_the_least_recently_seen_entry():
    lo = _lockout(FakeClock(T0), max_entries=3)
    _fail(lo, "a@x.com")
    _fail(lo, "b@x.com")
    _fail(lo, "a@x.com")
    _fail(lo, "c@x.com")
    _fail(lo, "d@x.com")
    assert lo.failures("a@x.com") == 2
    assert lo.failures("b@x.com") == 0


# --- 3. trusted device -------------------------------------------------------


def test_trusted_device_is_not_locked_by_untrusted_failures():
    lo = _lockout(FakeClock(T0))
    _lock(lo, "victim@example.com")
    assert lo.begin("victim@example.com", "device-1") is None


def test_trusted_device_has_its_own_budget():
    lo = _lockout(FakeClock(T0))
    _lock(lo, EMAIL, "device-1")
    assert lo.begin(EMAIL, "device-2") is None
    assert lo.begin(EMAIL) is None


# --- 4. password reset clears every lock of the email ------------------------


def test_clear_email_unlocks_every_scope():
    lo = _lockout(FakeClock(T0))
    _lock(lo, EMAIL)
    _lock(lo, EMAIL, "device-1")
    _fail(lo, "other@example.com")
    lo.clear_email(" A@B.com ")
    assert lo.begin(EMAIL) is None
    assert lo.begin(EMAIL, "device-1") is None
    assert lo.failures("other@example.com") == 1


# --- review 2 (Dec 19), point 1: the cap never frees an active lock ----------


def test_flood_of_random_emails_never_evicts_a_locked_entry():
    lo = _lockout(FakeClock(T0), max_entries=50)
    _lock(lo, "victim@example.com")
    for i in range(10_000):
        lo.begin(f"random{i}@example.com")
    assert lo.begin("victim@example.com") is not None


def test_flood_never_evicts_an_attempt_in_flight():
    lo = _lockout(FakeClock(T0), max_failures=1, max_entries=50)
    assert lo.begin("victim@example.com") is None
    for i in range(10_000):
        lo.begin(f"random{i}@example.com")
    # The in-flight attempt still holds the whole budget.
    assert lo.begin("victim@example.com") is not None
    assert lo.fail("victim@example.com") is not None


def test_table_full_of_locks_blocks_new_untrusted_keys():
    lo = _lockout(FakeClock(T0), max_entries=2)
    _lock(lo, "a@x.com")
    _lock(lo, "b@x.com")
    assert lo.begin("c@x.com") is not None
    assert len(lo) == 2


def test_table_full_of_locks_still_admits_trusted_devices():
    lo = _lockout(FakeClock(T0), max_entries=2)
    _lock(lo, "a@x.com")
    _lock(lo, "b@x.com")
    assert lo.begin("a@x.com", "device-1") is None
