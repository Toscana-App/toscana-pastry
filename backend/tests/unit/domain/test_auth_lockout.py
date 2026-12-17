"""Lockout de cuenta por fuerza bruta (RF-P1-20/23, RNF-P1-11/12).

Domino puro: estado {failures, locked_until} por email normalizado,
reloj inyectable (UTC), expiración implícita por comparación (sin cron).
"""

from datetime import datetime, timedelta, timezone

from domain.auth.lockout import (
    AccountLockout,
    normalize_email,
)


class FakeClock:
    def __init__(self, start: datetime):
        self.current = start

    def __call__(self) -> datetime:
        return self.current

    def advance(self, seconds: float) -> None:
        self.current += timedelta(seconds=seconds)


T0 = datetime(2026, 12, 17, 0, 0, 0, tzinfo=timezone.utc)


def _lockout(clock, max_failures=10, lockout_seconds=3600) -> AccountLockout:
    return AccountLockout(
        max_failures=max_failures, lockout_seconds=lockout_seconds, now=clock
    )


# --- normalización (RNF-P1-12) ---------------------------------------------


def test_normalize_email_strip_and_casefold():
    assert normalize_email("  USer@Example.COM ") == "user@example.com"


def test_normalize_email_unicode_casefold():
    # "ß".casefold() == "ss": dos emails distintos para el usuario deben
    # chocar en la misma cuenta de lockout.
    assert normalize_email("Strasse@Beispiel.de") == normalize_email(
        "STRASS E@beispiel.de".replace(" ", "")
    )
    assert normalize_email("straße@example.de") == "strasse@example.de"


def test_normalization_is_per_email_key():
    clock = FakeClock(T0)
    lo = _lockout(clock)
    for _ in range(9):
        lo.record_failure("  User@Example.com ")
    assert lo.check("user@example.com") is None
    # La décima normalizada igual también dispara el lockout.
    assert lo.record_failure("USER@example.com ") is True
    assert lo.check("user@example.com") is not None


# --- transiciones (RF-P1-20) -------------------------------------------------


def test_nine_failures_do_not_lock():
    clock = FakeClock(T0)
    lo = _lockout(clock)
    for _ in range(9):
        assert lo.record_failure("a@b.com") is False
    assert lo.check("a@b.com") is None


def test_tenth_failure_locks_and_reports_retry():
    clock = FakeClock(T0)
    lo = _lockout(clock)
    for i in range(10):
        triggered = lo.record_failure("a@b.com")
        assert triggered is (i == 9)
    remaining = lo.check("a@b.com")
    assert remaining is not None
    assert 3599 <= remaining <= 3600


def test_check_while_locked_returns_decreasing_seconds():
    clock = FakeClock(T0)
    lo = _lockout(clock)
    for _ in range(10):
        lo.record_failure("a@b.com")
    first = lo.check("a@b.com")
    clock.advance(100)
    second = lo.check("a@b.com")
    assert second == first - 100
    # Durante el lockout el contador no se toca: a los 900 s quedan 2700.
    clock.advance(800)
    assert lo.check("a@b.com") == 2700


def test_success_resets_failures():
    clock = FakeClock(T0)
    lo = _lockout(clock)
    for _ in range(9):
        lo.record_failure("a@b.com")
    lo.record_success("a@b.com")
    # Con el contador a cero, 9 fallos más NO bloquean.
    for _ in range(9):
        assert lo.record_failure("a@b.com") is False
    assert lo.check("a@b.com") is None


def test_expired_lock_unlocks_implicitly():
    clock = FakeClock(T0)
    lo = _lockout(clock)
    for _ in range(10):
        lo.record_failure("a@b.com")
    assert lo.check("a@b.com") is not None
    clock.advance(3600)
    # Sin cron: la expiración se descubre en la comparación por request.
    assert lo.check("a@b.com") is None
    # Y el conteo vuelve a empezar desde cero (no se acumula lo viejo).
    for _ in range(9):
        assert lo.record_failure("a@b.com") is False
    assert lo.check("a@b.com") is None


def test_locked_until_is_utc_aware():
    clock = FakeClock(T0)
    lo = _lockout(clock)
    for _ in range(10):
        lo.record_failure("a@b.com")
    state = lo._states["a@b.com"]  # noqa: SLF001 — contrato del estado
    assert state.locked_until.tzinfo is not None
    assert (state.locked_until - T0) == timedelta(seconds=3600)


def test_accounts_are_independent():
    clock = FakeClock(T0)
    lo = _lockout(clock)
    for _ in range(10):
        lo.record_failure("victim@example.com")
    # La víctima bloqueada no afecta a otra cuenta...
    for _ in range(9):
        assert lo.record_failure("other@example.com") is False
    assert lo.check("other@example.com") is None
    # ...ni a un email con distinta normalización de otro.
    assert lo.check("Victim@EXAMPLE.com") is not None


def test_custom_thresholds_from_config():
    clock = FakeClock(T0)
    lo = _lockout(clock, max_failures=3, lockout_seconds=60)
    assert lo.record_failure("a@b.com") is False
    assert lo.record_failure("a@b.com") is False
    assert lo.record_failure("a@b.com") is True
    remaining = lo.check("a@b.com")
    assert remaining == 60
