"""Login lockout against brute force (RF-P1-20, RNF-P1-11/12).

- One counter per scope: the normalized email for untrusted clients, or the
  normalized email plus a trusted-device id (``login_device`` cookie). Every
  untrusted client shares one budget per email, whatever its IP, so a
  distributed attack still tests at most ``max_failures`` passwords. A
  trusted device has its own budget, so an attacker cannot lock the owner
  out of a browser where the owner already logged in.
- ``max_failures`` failed checks inside ``window_seconds`` lock the scope for
  ``lockout_seconds``. Expiry is implicit: compared on every request, no cron.
- ``begin`` checks and counts in one synchronous step (no ``await`` between
  them): attempts in flight use the budget, so concurrent requests cannot
  test more passwords than the limit.
- Memory is bounded: idle, expired and forgotten entries are dropped, and at
  ``max_entries`` the least recently seen entry is evicted. A locked entry or
  one with attempts in flight is never evicted, so a flood of random emails
  cannot free an active lock; if every entry is protected, new untrusted
  scopes are refused (429) until one frees up. Trusted-device scopes may go
  over the cap: they need a token from a real login, so they cannot be
  flooded.

State lives in the process memory (RNF-P1-10): a restart resets it and with
N workers the effective limit is N×max_failures — debt declared in
``odd/tasks/login-email-password.md`` (D8).
"""

from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from domain.auth.emails import normalize_email

# Policy defaults (RF-P1-23): the API injects the env-overridable settings.
DEFAULT_MAX_FAILURES = 10
DEFAULT_LOCKOUT_SECONDS = 3600
DEFAULT_MAX_ENTRIES = 10_000
# Wait suggested when the budget is fully taken by attempts still in flight
# (no lock yet): their result decides whether the scope locks.
IN_FLIGHT_RETRY_SECONDS = 1.0
# Wait suggested to a new untrusted scope when every tracked entry is locked
# or in flight (the table is full and nothing can be evicted).
TABLE_FULL_RETRY_SECONDS = 60.0

LockoutKey = tuple[str, str | None]


@dataclass
class LockoutState:
    failures: int = 0
    in_flight: int = 0
    window_started_at: datetime | None = None
    locked_until: datetime | None = None

    def is_idle(self) -> bool:
        return self.failures == 0 and self.in_flight == 0 and self.locked_until is None


class AccountLockout:
    """Login lockout per email and trusted device (injectable clock)."""

    def __init__(
        self,
        max_failures: int = DEFAULT_MAX_FAILURES,
        lockout_seconds: int = DEFAULT_LOCKOUT_SECONDS,
        window_seconds: int | None = None,
        max_entries: int = DEFAULT_MAX_ENTRIES,
        now: Callable[[], datetime] | None = None,
    ):
        window = lockout_seconds if window_seconds is None else window_seconds
        if min(max_failures, lockout_seconds, window, max_entries) < 1:
            raise ValueError(
                "max_failures, lockout_seconds, window_seconds y max_entries deben ser >= 1"
            )
        self.max_failures = max_failures
        self.lockout_seconds = lockout_seconds
        self.window_seconds = window
        self.max_entries = max_entries
        self._now = now or (lambda: datetime.now(timezone.utc))
        # Ordered by last access: the first entry is the least recently seen.
        self._states: OrderedDict[LockoutKey, LockoutState] = OrderedDict()
        self._last_sweep: datetime | None = None

    def __len__(self) -> int:
        return len(self._states)

    def begin(self, email: str, device: str | None = None) -> float | None:
        """Admit a login attempt, or return the seconds to wait.

        ``None``: admitted, and the attempt counts against the budget until
        ``fail``, ``succeed`` or ``abandon`` closes it. A number: the scope is
        locked (or its budget is taken by attempts in flight), and the caller
        answers 429 without checking the password.
        """
        now = self._now()
        state = self._state(self._key(email, device), now, create=True)
        if state is None:
            return TABLE_FULL_RETRY_SECONDS
        if state.locked_until is not None:
            return self._remaining(state, now)
        if state.failures + state.in_flight >= self.max_failures:
            return IN_FLIGHT_RETRY_SECONDS
        state.in_flight += 1
        return None

    def fail(self, email: str, device: str | None = None) -> float | None:
        """Close an admitted attempt whose password check failed.

        Returns the seconds left when the scope is locked (this failure
        locked it, or another one did first), else ``None``. A lock is never
        extended by failures that were already in flight.
        """
        now = self._now()
        state = self._state(self._key(email, device), now, create=True)
        if state is None:
            return None
        state.in_flight = max(0, state.in_flight - 1)
        if state.locked_until is not None:
            return self._remaining(state, now)
        if state.window_started_at is None:
            state.window_started_at = now
        state.failures += 1
        if state.failures < self.max_failures:
            return None
        state.locked_until = now + timedelta(seconds=self.lockout_seconds)
        state.failures = 0
        state.window_started_at = None
        return self._remaining(state, now)

    def succeed(self, email: str, device: str | None = None) -> None:
        """Close an admitted attempt that passed: the scope starts clean."""
        self._states.pop(self._key(email, device), None)

    def abandon(self, email: str, device: str | None = None) -> None:
        """Close an admitted attempt that ended without a verdict (error)."""
        key = self._key(email, device)
        state = self._states.get(key)
        if state is None:
            return
        state.in_flight = max(0, state.in_flight - 1)
        if state.is_idle():
            del self._states[key]

    def clear_email(self, email: str) -> None:
        """Drop every lock and counter of an email (password reset)."""
        normalized = normalize_email(email)
        for key in [k for k in self._states if k[0] == normalized]:
            del self._states[key]

    def failures(self, email: str, device: str | None = None) -> int:
        """Failures counted in the current window (0 when unknown)."""
        state = self._state(self._key(email, device), self._now(), create=False)
        return state.failures if state is not None else 0

    def reset(self) -> None:
        """Test cleanup: drop all state."""
        self._states.clear()
        self._last_sweep = None

    @staticmethod
    def _key(email: str, device: str | None) -> LockoutKey:
        return (normalize_email(email), device)

    @staticmethod
    def _remaining(state: LockoutState, now: datetime) -> float:
        if state.locked_until is None:
            raise RuntimeError("lockout state without locked_until")
        return (state.locked_until - now).total_seconds()

    def _refresh(self, state: LockoutState, now: datetime) -> None:
        """Implicit expiry: an ended lock or failure window is forgotten."""
        if state.locked_until is not None and state.locked_until <= now:
            state.locked_until = None
            state.failures = 0
            state.window_started_at = None
        if (
            state.window_started_at is not None
            and (now - state.window_started_at).total_seconds() >= self.window_seconds
        ):
            state.failures = 0
            state.window_started_at = None

    def _state(
        self, key: LockoutKey, now: datetime, create: bool
    ) -> LockoutState | None:
        self._sweep(now)
        state = self._states.get(key)
        if state is not None:
            self._refresh(state, now)
            if state.is_idle() and not create:
                del self._states[key]
                return None
            self._states.move_to_end(key)
            return state
        if not create:
            return None
        trusted = key[1] is not None
        if (
            len(self._states) >= self.max_entries
            and not self._evict_one()
            and not trusted
        ):
            return None
        state = LockoutState()
        self._states[key] = state
        return state

    def _evict_one(self) -> bool:
        """Evict the least recently seen entry that holds no active lock.

        Locked entries and entries with attempts in flight are skipped: losing
        them would let an attacker reset a lock by flooding new emails.
        """
        now = self._now()
        for key, state in self._states.items():
            self._refresh(state, now)
            if state.locked_until is None and state.in_flight == 0:
                del self._states[key]
                return True
        return False

    def _sweep(self, now: datetime) -> None:
        """Drop idle entries, at most once per window (amortized cost)."""
        if (
            self._last_sweep is not None
            and (now - self._last_sweep).total_seconds() < self.window_seconds
        ):
            return
        self._last_sweep = now
        for key in list(self._states):
            state = self._states[key]
            self._refresh(state, now)
            if state.is_idle():
                del self._states[key]
