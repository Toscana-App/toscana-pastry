"""Lockout de cuenta por fuerza bruta (RF-P1-20, RNF-P1-11/12).

- Estado por email normalizado: ``{failures, locked_until}`` (UTC).
- ``max_failures`` verificaciones fallidas → bloqueo de ``lockout_seconds``.
- Expiración implícita: la comparación se hace en cada request; no hay cron.
- El éxito de login resetea el estado.

El estado vive en memoria del proceso (RNF-P1-10): un restart lo resetea
(fail-open) y con N workers el límite efectivo sería N×max_failures — deuda
declarada en ``odd/tasks/login-email-password.md`` (D8).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

# Defaultes de política (RF-P1-23): la API inyecta los values de settings
# (env-overridable); estos son solo el piso del dominio.
DEFAULT_MAX_FAILURES = 10
DEFAULT_LOCKOUT_SECONDS = 3600


def normalize_email(email: str) -> str:
    """Única fuente de normalización (RNF-P1-12): strip + casefold.

    casefold (no lower) para el borde unicode: ``"ß".casefold() == "ss"``,
    de modo que variantes de un mismo email chocan en la misma cuenta.
    """
    return email.strip().casefold()


@dataclass
class LockoutState:
    failures: int = 0
    locked_until: datetime | None = None


class AccountLockout:
    """Lockout de cuenta por email normalizado (reloj inyectable)."""

    def __init__(
        self,
        max_failures: int = DEFAULT_MAX_FAILURES,
        lockout_seconds: int = DEFAULT_LOCKOUT_SECONDS,
        now: Callable[[], datetime] | None = None,
    ):
        if max_failures < 1 or lockout_seconds < 1:
            raise ValueError("max_failures y lockout_seconds deben ser >= 1")
        self.max_failures = max_failures
        self.lockout_seconds = lockout_seconds
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._states: dict[str, LockoutState] = {}

    def check(self, email: str) -> float | None:
        """Segundos restantes de bloqueo, o ``None`` si la cuenta está libre.

        La expiración se descubre aquí (comparación por request, RNF-P1-11):
        al vencer, el estado se limpia y la cuenta vuelve al conteo normal.
        """
        key = normalize_email(email)
        state = self._states.get(key)
        if state is None or state.locked_until is None:
            return None
        remaining = (state.locked_until - self._now()).total_seconds()
        if remaining <= 0:
            state.failures = 0
            state.locked_until = None
            return None
        return remaining

    def record_failure(self, email: str) -> bool:
        """Suma un fallo de verificación.

        Devuelve ``True`` cuando este fallo es el que dispara el lockout
        (el caller responde 429 con el tiempo completo, no 401).
        """
        key = normalize_email(email)
        state = self._states.setdefault(key, LockoutState())
        state.failures += 1
        if state.failures >= self.max_failures:
            state.locked_until = self._now() + timedelta(
                seconds=self.lockout_seconds
            )
            state.failures = 0
            return True
        return False

    def record_success(self, email: str) -> None:
        """Login exitoso: resetea el estado (idempotente)."""
        key = normalize_email(email)
        state = self._states.get(key)
        if state is not None:
            state.failures = 0
            state.locked_until = None

    def reset(self) -> None:
        """Limpieza de tests: tira todo el estado."""
        self._states.clear()
