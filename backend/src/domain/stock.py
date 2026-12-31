from dataclasses import dataclass, replace
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, Tuple

from domain.models import STOCK_REASONS, Ingredient, StockMovement, StockStatus


class InsufficientStockError(ValueError):
    pass


@dataclass(frozen=True)
class IntervalBound:
    """One end of a StockStatus interval.

    `value` is a literal Decimal bound; `None` means unbounded on that side.
    When `is_threshold` is True the bound is the ingredient's
    low_stock_threshold itself, not a literal.
    """

    value: Optional[Decimal] = None
    inclusive: bool = False
    is_threshold: bool = False


@dataclass(frozen=True)
class StockStatusInterval:
    lower: IntervalBound
    upper: IntervalBound


def stock_status_interval(status: StockStatus) -> StockStatusInterval:
    """The numeric interval a StockStatus means. Single definition of the
    rule: EMPTY is qty <= 0, LOW is 0 < qty <= threshold, OK is qty > threshold.
    """
    if status is StockStatus.EMPTY:
        return StockStatusInterval(
            lower=IntervalBound(),
            upper=IntervalBound(value=Decimal("0"), inclusive=True),
        )
    if status is StockStatus.LOW:
        return StockStatusInterval(
            lower=IntervalBound(value=Decimal("0")),
            upper=IntervalBound(inclusive=True, is_threshold=True),
        )
    return StockStatusInterval(
        lower=IntervalBound(is_threshold=True),
        upper=IntervalBound(),
    )


def _resolve(bound: IntervalBound, threshold: Decimal) -> Optional[Decimal]:
    if bound.is_threshold:
        return threshold
    return bound.value


def _qty_in_interval(
    qty: Decimal, interval: StockStatusInterval, threshold: Decimal
) -> bool:
    lower = _resolve(interval.lower, threshold)
    if lower is not None and (
        qty < lower or (qty == lower and not interval.lower.inclusive)
    ):
        return False
    upper = _resolve(interval.upper, threshold)
    if upper is not None and (
        qty > upper or (qty == upper and not interval.upper.inclusive)
    ):
        return False
    return True


def stock_status(qty: Decimal, threshold: Decimal) -> StockStatus:
    for status in (StockStatus.EMPTY, StockStatus.LOW, StockStatus.OK):
        if _qty_in_interval(qty, stock_status_interval(status), threshold):
            return status
    raise AssertionError("unreachable: intervals partition the number line")


def apply_movement(
    ingredient: Ingredient,
    qty_delta: Decimal,
    reason: str,
    ref: Optional[str] = None,
    now: Optional[datetime] = None,
) -> Tuple[Ingredient, StockMovement]:
    if reason not in STOCK_REASONS:
        raise ValueError(
            f"motivo invalido: {reason!r} (esperado: {', '.join(STOCK_REASONS)})"
        )
    if qty_delta == 0:
        raise ValueError("delta debe ser distinto de cero")
    new_qty = ingredient.stock_qty + qty_delta
    if new_qty < 0:
        raise InsufficientStockError(
            f"stock negativo: {ingredient.stock_qty} + ({qty_delta}) = {new_qty}"
        )
    movement = StockMovement(
        qty_delta=qty_delta,
        reason=reason,
        ref=ref,
        ingredient_id=ingredient.id,
        created_at=now or datetime.now(timezone.utc),
    )
    return replace(ingredient, stock_qty=new_qty), movement
