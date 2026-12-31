"""Purchase order domain (Ola 1 T1, STK-02).

Pure functions over frozen dataclasses: no DB, no HTTP, no clock reads.
Quantities are ``Decimal``; ``unit_price`` is integer cents (``Money``
convention at the API edge). The API layer maps the error hierarchy to
status codes: transition/state errors -> 409, validation errors -> 422.

States (snake_case in API/domain)::

    draft -> sent -> partially_received -> closed

``partially_received`` is transient: it only lasts while some line still
has a remainder; when every line is complete the order is ``closed``.

Decisions honored here (approved, do not reopen):

- D2: the last received cost wins. A reception with its own
  ``unit_price`` uses it for the movement, but never overwrites the
  line's ordered price. Without a price, the ordered price applies.
- D9 (idempotency) and D10 (delete guards) live in the API/repository
  layers; this module only exposes ``is_open_status`` for D10.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field, replace
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Mapping, Sequence

MAX_STOCK_QTY: Decimal = Decimal("1000000")
MAX_UNIT_PRICE_CENTS: int = 1_000_000_000
MAX_ORDER_LINES: int = 100
MAX_RECEIVE_LINES: int = 100


class PurchaseOrderStatus(StrEnum):
    DRAFT = "draft"
    SENT = "sent"
    PARTIALLY_RECEIVED = "partially_received"
    CLOSED = "closed"


class PurchaseOrderError(ValueError):
    """Base for all purchase-order domain errors."""


class PurchaseOrderValidationError(PurchaseOrderError):
    """Invalid input (422 at the API edge)."""


class InvalidPurchaseOrderTransitionError(PurchaseOrderError):
    """Operation not allowed in the current state (409 at the API edge)."""


class OverReceptionError(PurchaseOrderValidationError):
    """Cumulative reception would exceed ``qty_ordered`` (422)."""


class CloseWithRemainderError(InvalidPurchaseOrderTransitionError):
    """Closing with a remainder requires ``void_remaining=True`` (409)."""


@dataclass(frozen=True)
class PurchaseOrderLine:
    ingredient_id: str
    qty_ordered: Decimal
    unit_price: int
    qty_received: Decimal = Decimal("0")
    id: str = field(default_factory=lambda: str(uuid.uuid4()))

    @property
    def qty_remaining(self) -> Decimal:
        return self.qty_ordered - self.qty_received

    @property
    def is_complete(self) -> bool:
        return self.qty_remaining == 0


@dataclass(frozen=True)
class PurchaseOrder:
    supplier_id: str | None
    supplier_name: str
    lines: tuple[PurchaseOrderLine, ...]
    status: PurchaseOrderStatus = PurchaseOrderStatus.DRAFT
    id: str = field(default_factory=lambda: str(uuid.uuid4()))


@dataclass(frozen=True)
class PurchaseOrderMovement:
    """One received line, as the stock layer will record it."""

    ingredient_id: str
    qty_delta: Decimal
    unit_price: int
    reason: str = "compra"
    ref: str = ""


@dataclass(frozen=True)
class ReceptionResult:
    order: PurchaseOrder
    movements: tuple[PurchaseOrderMovement, ...]


def is_known_status(status: str | PurchaseOrderStatus) -> bool:
    try:
        PurchaseOrderStatus(status)
    except ValueError:
        return False
    return True


def is_open_status(status: str | PurchaseOrderStatus) -> bool:
    """D10: orders in these states block supplier/ingredient deletion."""
    return PurchaseOrderStatus(status) in {
        PurchaseOrderStatus.DRAFT,
        PurchaseOrderStatus.SENT,
        PurchaseOrderStatus.PARTIALLY_RECEIVED,
    }


def has_remainder(order: PurchaseOrder) -> bool:
    return any(not line.is_complete for line in order.lines)


def effective_unit_price(line: PurchaseOrderLine, received_price: int | None) -> int:
    """D2 / BE-PO-18: received price when present, ordered price otherwise."""
    return line.unit_price if received_price is None else received_price


def _as_decimal(value: Decimal | int | str, field_name: str) -> Decimal:
    if isinstance(value, bool) or isinstance(value, float):
        raise PurchaseOrderValidationError(f"{field_name} debe ser un decimal")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise PurchaseOrderValidationError(
            f"{field_name} invalido: {value!r}"
        ) from None
    if not result.is_finite():
        raise PurchaseOrderValidationError(f"{field_name} debe ser finito")
    return result


def _as_cents(value: int, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise PurchaseOrderValidationError(
            f"{field_name} debe ser un entero de centavos"
        )
    if value < 0 or value > MAX_UNIT_PRICE_CENTS:
        raise PurchaseOrderValidationError(
            f"{field_name} fuera de rango: {value} (0..{MAX_UNIT_PRICE_CENTS})"
        )
    return value


def _as_qty(
    value: Decimal | int | str, field_name: str, *, allow_zero: bool = False
) -> Decimal:
    qty = _as_decimal(value, field_name)
    if qty < 0 or (qty == 0 and not allow_zero):
        raise PurchaseOrderValidationError(f"{field_name} debe ser mayor que 0")
    if qty > MAX_STOCK_QTY:
        raise PurchaseOrderValidationError(
            f"{field_name} excede el maximo {MAX_STOCK_QTY}"
        )
    return qty


def _require_unique_ingredients(ingredient_ids: Sequence[str], field_name: str) -> None:
    seen: set[str] = set()
    for ingredient_id in ingredient_ids:
        if not isinstance(ingredient_id, str) or not ingredient_id.strip():
            raise PurchaseOrderValidationError(
                f"{field_name} contiene un insumo invalido"
            )
        if ingredient_id in seen:
            raise PurchaseOrderValidationError(f"insumo repetido: {ingredient_id!r}")
        seen.add(ingredient_id)


def _line_from_mapping(raw: Mapping[str, object]) -> PurchaseOrderLine:
    try:
        ingredient_id = raw["ingredient_id"]
        qty_ordered = raw["qty_ordered"]
        unit_price = raw["unit_price"]
    except KeyError as exc:
        raise PurchaseOrderValidationError(
            f"linea sin campo requerido: {exc.args[0]}"
        ) from None
    if not isinstance(ingredient_id, str) or not ingredient_id.strip():
        raise PurchaseOrderValidationError("ingredient_id requerido")
    return PurchaseOrderLine(
        ingredient_id=ingredient_id,
        qty_ordered=_as_qty(qty_ordered, "qty_ordered"),
        unit_price=_as_cents(unit_price, "unit_price"),
    )


def create_purchase_order(
    *,
    supplier_id: str,
    supplier_name: str,
    lines: Sequence[Mapping[str, object]],
) -> PurchaseOrder:
    if not isinstance(supplier_id, str) or not supplier_id.strip():
        raise PurchaseOrderValidationError("supplier_id requerido")
    if not isinstance(supplier_name, str) or not supplier_name.strip():
        raise PurchaseOrderValidationError("supplier_name requerido")
    if not 1 <= len(lines) <= MAX_ORDER_LINES:
        raise PurchaseOrderValidationError(
            f"lines debe tener 1..{MAX_ORDER_LINES} elementos"
        )
    built = tuple(_line_from_mapping(line) for line in lines)
    _require_unique_ingredients([line.ingredient_id for line in built], "lines")
    return PurchaseOrder(
        supplier_id=supplier_id,
        supplier_name=supplier_name.strip(),
        lines=built,
    )


def send_purchase_order(order: PurchaseOrder) -> PurchaseOrder:
    if order.status is not PurchaseOrderStatus.DRAFT:
        raise InvalidPurchaseOrderTransitionError(
            f"send solo desde draft (estado actual: {order.status.value})"
        )
    if not order.lines or any(line.qty_ordered <= 0 for line in order.lines):
        raise PurchaseOrderValidationError(
            "send requiere al menos una linea con qty > 0"
        )
    return replace(order, status=PurchaseOrderStatus.SENT)


def receive_purchase_order(
    order: PurchaseOrder,
    lines: Sequence[Mapping[str, object]],
) -> ReceptionResult:
    if order.status not in {
        PurchaseOrderStatus.SENT,
        PurchaseOrderStatus.PARTIALLY_RECEIVED,
    }:
        raise InvalidPurchaseOrderTransitionError(
            f"receive solo desde sent/partially_received (estado actual: {order.status.value})"
        )
    if not 1 <= len(lines) <= MAX_RECEIVE_LINES:
        raise PurchaseOrderValidationError(
            f"lines debe tener 1..{MAX_RECEIVE_LINES} elementos"
        )

    by_ingredient = {line.ingredient_id: line for line in order.lines}
    parsed: list[tuple[PurchaseOrderLine, Decimal, int | None]] = []
    for raw in lines:
        try:
            ingredient_id = raw["ingredient_id"]
            qty_received = raw["qty_received"]
        except KeyError as exc:
            raise PurchaseOrderValidationError(
                f"recepcion sin campo requerido: {exc.args[0]}"
            ) from None
        if not isinstance(ingredient_id, str) or ingredient_id not in by_ingredient:
            raise PurchaseOrderValidationError(
                f"insumo no presente en la orden: {ingredient_id!r}"
            )
        price = raw.get("unit_price")
        parsed.append(
            (
                by_ingredient[ingredient_id],
                _as_qty(qty_received, "qty_received"),
                None if price is None else _as_cents(price, "unit_price"),
            )
        )
    _require_unique_ingredients([item[0].ingredient_id for item in parsed], "lines")

    # All-or-nothing: validate the whole batch before building anything.
    for line, qty, _price in parsed:
        if line.qty_received + qty > line.qty_ordered:
            raise OverReceptionError(
                f"sobrerecepcion de {line.ingredient_id}: "
                f"{line.qty_received} + {qty} > {line.qty_ordered}"
            )

    received_by_id = {line.ingredient_id: qty for line, qty, _ in parsed}
    new_lines = tuple(
        replace(
            line, qty_received=line.qty_received + received_by_id[line.ingredient_id]
        )
        if line.ingredient_id in received_by_id
        else line
        for line in order.lines
    )
    new_order = replace(
        order,
        lines=new_lines,
        status=(
            PurchaseOrderStatus.CLOSED
            if all(line.is_complete for line in new_lines)
            else PurchaseOrderStatus.PARTIALLY_RECEIVED
        ),
    )
    movements = tuple(
        PurchaseOrderMovement(
            ingredient_id=line.ingredient_id,
            qty_delta=qty,
            unit_price=effective_unit_price(line, price),
            ref=order.id,
        )
        for line, qty, price in parsed
    )
    return ReceptionResult(order=new_order, movements=movements)


def close_purchase_order(
    order: PurchaseOrder, *, void_remaining: bool = False
) -> PurchaseOrder:
    if order.status not in {
        PurchaseOrderStatus.SENT,
        PurchaseOrderStatus.PARTIALLY_RECEIVED,
    }:
        raise InvalidPurchaseOrderTransitionError(
            f"close solo desde sent/partially_received (estado actual: {order.status.value})"
        )
    if has_remainder(order) and not void_remaining:
        raise CloseWithRemainderError(
            "la orden tiene remanente: cerrar requiere void_remaining=True"
        )
    return replace(order, status=PurchaseOrderStatus.CLOSED)


def update_purchase_order(
    order: PurchaseOrder, lines: Sequence[Mapping[str, object]]
) -> PurchaseOrder:
    """Actualizar una orden solo desde estado ``draft``.

    - BE-PO-11: PATCH /purchase-orders/{id} con campo ``lines`` presente
      indica reemplazo completo; solo ``draft`` lo permite.
    - Valida lines: 1..100, ingredient_ids únicos, qty_ordered > 0, unit_price en rango,
      sin ingredientes repetidos.
    - En cualquier otro estado levanta ``InvalidPurchaseOrderTransitionError``.
    """
    if order.status is not PurchaseOrderStatus.DRAFT:
        raise InvalidPurchaseOrderTransitionError(
            f"update_purchase_order solo desde draft (estado actual: {order.status.value})"
        )
    if not 1 <= len(lines) <= 100:
        raise PurchaseOrderValidationError("lines debe tener 1..100 elementos")
    built = tuple(_line_from_mapping(line) for line in lines)
    _require_unique_ingredients([line.ingredient_id for line in built], "lines")
    return replace(order, lines=built)


def _line_from_mapping(raw: Mapping[str, object]) -> PurchaseOrderLine:
    try:
        ingredient_id = raw["ingredient_id"]
        qty_ordered = raw["qty_ordered"]
        unit_price = raw["unit_price"]
    except KeyError as exc:
        raise PurchaseOrderValidationError(
            f"linea sin campo requerido: {exc.args[0]}"
        ) from None
    if not isinstance(ingredient_id, str) or not ingredient_id.strip():
        raise PurchaseOrderValidationError("ingredient_id requerido")
    return PurchaseOrderLine(
        ingredient_id=ingredient_id,
        qty_ordered=_as_qty(qty_ordered, "qty_ordered"),
        unit_price=_as_cents(unit_price, "unit_price"),
    )
