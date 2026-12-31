"""Count sessions and replenishment suggestion (Ola 1 T5, STK-06).

Pure functions over frozen dataclasses: no DB, no HTTP, no clock reads
(``now`` is always injected). Quantities are ``Decimal``. The API layer
maps the error hierarchy to status codes: transition/state errors -> 409,
validation errors -> 422.

Sessions freeze ``expected_qty`` at open; loading counts never touches
stock. Closing generates an adjustment only where ``counted != expected``
(``counted - expected``, D7), requires a cause for every difference, and
rejects (all-or-nothing) an adjustment that would leave stock negative.

The replenishment suggestion derives only from real consumption:
``stock_movements`` with reason ``pedido``, net of ``anulacion`` (D6),
inside the window (default 30 days, D4). It never uses current stock or
the LOW threshold and never persists anything.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from enum import StrEnum
from typing import Iterable, Mapping, Sequence

MAX_STOCK_QTY: Decimal = Decimal("1000000")
MAX_SESSION_LINES: int = 100
MAX_LOAD_LINES: int = 100
MAX_CAUSE_NOTE_LEN: int = 200
CAUSES: tuple[str, ...] = ("merma", "rotura", "error_carga", "devolucion", "otro")

DEFAULT_WINDOW_DAYS: int = 30
MIN_WINDOW_DAYS: int = 1
MAX_WINDOW_DAYS: int = 365
COVERAGE_DAYS: int = 7
_AVG_QUANTUM = Decimal("0.0001")
_SUGGESTED_QUANTUM = Decimal("0.01")


class CountSessionStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


class CountSessionError(ValueError):
    """Base for all count-session domain errors."""


class CountSessionValidationError(CountSessionError):
    """Invalid input (422 at the API edge)."""


class InvalidCountSessionTransitionError(CountSessionError):
    """Operation not allowed in the current state (409 at the API edge)."""


class UncountedLinesError(CountSessionValidationError):
    """Closing with a line whose ``counted_qty`` is still null (422)."""


class MissingCauseError(CountSessionValidationError):
    """Closing with a difference and no cause (422)."""


class NegativeStockAdjustmentError(CountSessionValidationError):
    """An adjustment would leave stock negative (422, all-or-nothing)."""


@dataclass(frozen=True)
class CountSessionLine:
    ingredient_id: str
    expected_qty: Decimal
    counted_qty: Decimal | None = None
    cause: str | None = None
    cause_note: str | None = None
    id: str = field(default_factory=lambda: str(uuid.uuid4()))

    @property
    def difference(self) -> Decimal | None:
        if self.counted_qty is None:
            return None
        return self.counted_qty - self.expected_qty


@dataclass(frozen=True)
class CountSession:
    lines: tuple[CountSessionLine, ...]
    status: CountSessionStatus = CountSessionStatus.OPEN
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: datetime | None = None
    closed_at: datetime | None = None


@dataclass(frozen=True)
class CountAdjustment:
    """One generated stock movement for a difference."""

    ingredient_id: str
    qty_delta: Decimal
    reason: str = "ajuste"
    ref: str = ""
    cause: str | None = None


@dataclass(frozen=True)
class CloseResult:
    session: CountSession
    adjustments: tuple[CountAdjustment, ...]
    moved_ingredients: tuple[str, ...]


@dataclass(frozen=True)
class ReplenishmentSuggestion:
    ingredient_id: str
    window_days: int
    consumed_qty: Decimal
    avg_daily_consumption: Decimal
    suggested_qty: Decimal
    suggested_until: str


def is_known_status(status: str | CountSessionStatus) -> bool:
    try:
        CountSessionStatus(status)
    except ValueError:
        return False
    return True


def is_known_cause(cause: str) -> bool:
    return cause in CAUSES


def _as_decimal(value: Decimal | int | str, field_name: str) -> Decimal:
    if isinstance(value, bool) or isinstance(value, float):
        raise CountSessionValidationError(f"{field_name} debe ser un decimal")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise CountSessionValidationError(f"{field_name} invalido: {value!r}") from None
    if not result.is_finite():
        raise CountSessionValidationError(f"{field_name} debe ser finito")
    return result


def _as_qty(
    value: Decimal | int | str, field_name: str, *, allow_zero: bool = True
) -> Decimal:
    qty = _as_decimal(value, field_name)
    if qty < 0 or (qty == 0 and not allow_zero):
        raise CountSessionValidationError(f"{field_name} debe ser mayor o igual que 0")
    if qty > MAX_STOCK_QTY:
        raise CountSessionValidationError(
            f"{field_name} excede el maximo {MAX_STOCK_QTY}"
        )
    return qty


def open_count_session(
    *,
    ingredient_ids: Sequence[str],
    expected_quantities: Mapping[str, Decimal | int | str],
    created_at: datetime | None = None,
) -> CountSession:
    if not 1 <= len(ingredient_ids) <= MAX_SESSION_LINES:
        raise CountSessionValidationError(
            f"ingredient_ids debe tener 1..{MAX_SESSION_LINES} elementos"
        )
    seen: set[str] = set()
    for ingredient_id in ingredient_ids:
        if not isinstance(ingredient_id, str) or not ingredient_id.strip():
            raise CountSessionValidationError("ingredient_ids contiene un id invalido")
        if ingredient_id in seen:
            raise CountSessionValidationError(f"insumo repetido: {ingredient_id!r}")
        seen.add(ingredient_id)
    lines = []
    for ingredient_id in ingredient_ids:
        if ingredient_id not in expected_quantities:
            raise CountSessionValidationError(
                f"falta expected_qty para {ingredient_id!r}"
            )
        lines.append(
            CountSessionLine(
                ingredient_id=ingredient_id,
                expected_qty=_as_qty(
                    expected_quantities[ingredient_id], "expected_qty"
                ),
            )
        )
    return CountSession(lines=tuple(lines), created_at=created_at)


def load_counts(
    session: CountSession, lines: Sequence[Mapping[str, object]]
) -> CountSession:
    if session.status is not CountSessionStatus.OPEN:
        raise InvalidCountSessionTransitionError(
            f"load_counts solo en open (estado actual: {session.status.value})"
        )
    if not 1 <= len(lines) <= MAX_LOAD_LINES:
        raise CountSessionValidationError(
            f"lines debe tener 1..{MAX_LOAD_LINES} elementos"
        )

    by_ingredient = {line.ingredient_id: line for line in session.lines}
    updated: dict[str, CountSessionLine] = {}
    for raw in lines:
        ingredient_id = raw.get("ingredient_id")
        if not isinstance(ingredient_id, str) or ingredient_id not in by_ingredient:
            raise CountSessionValidationError(
                f"insumo no presente en la sesion: {ingredient_id!r}"
            )
        current = by_ingredient[ingredient_id]
        has_counted = "counted_qty" in raw
        if not has_counted and ("cause" in raw or "cause_note" in raw):
            raise CountSessionValidationError(
                "cause/cause_note requieren counted_qty en la misma linea"
            )
        if not has_counted:
            updated[ingredient_id] = current
            continue
        counted_value = raw["counted_qty"]
        if counted_value is None:  # explicit null clears the count and its cause
            updated[ingredient_id] = replace(
                current, counted_qty=None, cause=None, cause_note=None
            )
            continue
        counted = _as_qty(counted_value, "counted_qty")
        difference = counted - current.expected_qty
        cause = current.cause
        cause_note = current.cause_note
        if "cause" in raw:
            new_cause = raw["cause"]
            if new_cause is not None and not is_known_cause(new_cause):
                raise CountSessionValidationError(
                    f"causa fuera de catalogo: {new_cause!r}"
                )
            if difference == 0 and new_cause is not None:
                raise CountSessionValidationError("causa en linea sin diferencia")
            cause = new_cause
        elif difference == 0:
            cause, cause_note = None, None
        if "cause_note" in raw:
            note = raw["cause_note"]
            if note is not None:
                if not isinstance(note, str) or len(note) > MAX_CAUSE_NOTE_LEN:
                    raise CountSessionValidationError(
                        f"cause_note debe ser texto de hasta {MAX_CAUSE_NOTE_LEN} caracteres"
                    )
            cause_note = note
        updated[ingredient_id] = replace(
            current, counted_qty=counted, cause=cause, cause_note=cause_note
        )
    return replace(
        session,
        lines=tuple(updated.get(line.ingredient_id, line) for line in session.lines),
    )


def close_count_session(
    session: CountSession,
    *,
    current_stock: Mapping[str, Decimal | int | str],
    moved_ingredient_ids: Iterable[str] = (),
    now: datetime | None = None,
) -> CloseResult:
    if session.status is not CountSessionStatus.OPEN:
        raise InvalidCountSessionTransitionError(
            f"close solo desde open (estado actual: {session.status.value})"
        )
    if any(line.counted_qty is None for line in session.lines):
        raise UncountedLinesError("hay lineas sin contar")
    adjustments: list[CountAdjustment] = []
    for line in session.lines:
        difference = line.difference
        if difference is None or difference == 0:
            continue
        if line.cause is None:
            raise MissingCauseError(f"diferencia sin causa: {line.ingredient_id}")
        adjustments.append(
            CountAdjustment(
                ingredient_id=line.ingredient_id,
                qty_delta=difference,
                ref=session.id,
                cause=line.cause,
            )
        )
    # All-or-nothing: validate every adjustment before building anything.
    for adjustment in adjustments:
        if adjustment.ingredient_id not in current_stock:
            raise CountSessionValidationError(
                f"sin stock actual para {adjustment.ingredient_id!r}"
            )
        current = _as_decimal(current_stock[adjustment.ingredient_id], "stock actual")
        if current + adjustment.qty_delta < 0:
            raise NegativeStockAdjustmentError(
                f"el ajuste dejaría stock negativo en {adjustment.ingredient_id}"
            )
    moved = set(moved_ingredient_ids)
    moved_ingredients = tuple(
        line.ingredient_id for line in session.lines if line.ingredient_id in moved
    )
    return CloseResult(
        session=replace(session, status=CountSessionStatus.CLOSED, closed_at=now),
        adjustments=tuple(adjustments),
        moved_ingredients=moved_ingredients,
    )


def replenishment_suggestion(
    *,
    ingredient_id: str,
    movements: Sequence[Mapping[str, object]],
    window_days: int = DEFAULT_WINDOW_DAYS,
    now: datetime,
) -> ReplenishmentSuggestion:
    if isinstance(window_days, bool) or not isinstance(window_days, int):
        raise CountSessionValidationError("window_days debe ser un entero")
    if not MIN_WINDOW_DAYS <= window_days <= MAX_WINDOW_DAYS:
        raise CountSessionValidationError(
            f"window_days fuera de rango: {window_days} ({MIN_WINDOW_DAYS}..{MAX_WINDOW_DAYS})"
        )
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    start = now - timedelta(days=window_days)

    pedido_total = Decimal("0")
    anulacion_total = Decimal("0")
    for raw in movements:
        if raw.get("ingredient_id") != ingredient_id:
            continue
        reason = raw.get("reason")
        if reason not in ("pedido", "anulacion"):
            continue
        created_at = raw.get("created_at")
        if not isinstance(created_at, datetime) or created_at < start:
            continue
        qty = _as_decimal(raw.get("qty_delta"), "qty_delta")
        if reason == "pedido":
            pedido_total += qty
        else:
            anulacion_total += qty
    consumed = max(Decimal("0"), -pedido_total - anulacion_total)
    avg = (consumed / window_days).quantize(_AVG_QUANTUM, rounding=ROUND_HALF_UP)
    suggested = (avg * COVERAGE_DAYS).quantize(
        _SUGGESTED_QUANTUM, rounding=ROUND_HALF_UP
    )
    return ReplenishmentSuggestion(
        ingredient_id=ingredient_id,
        window_days=window_days,
        consumed_qty=consumed,
        avg_daily_consumption=avg,
        suggested_qty=suggested,
        suggested_until=(
            now.astimezone(timezone.utc).date() + timedelta(days=COVERAGE_DAYS)
        ).isoformat(),
    )
