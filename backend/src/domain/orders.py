from __future__ import annotations

import datetime
import re
import unicodedata
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Dict, Optional

from domain.order_states import is_known_status
from domain.variants import variant_display_name

_PHONE_DIGITS = re.compile(r"\d+")


class OrderNotEditableError(Exception):
    def __init__(self, current: str):
        self.current = current
        super().__init__("Solo se puede editar un pedido en estado nuevo")


class InsufficientOrderStockError(Exception):
    def __init__(
        self,
        shortage: Dict[str, Decimal],
        available: Optional[Dict[str, Decimal]] = None,
        required: Optional[Dict[str, Decimal]] = None,
    ):
        self.shortage = shortage
        self.available = available if available is not None else {}
        self.required = required if required is not None else {}
        super().__init__(
            f"stock insuficiente en {len(shortage)} insumo(s) para el pedido"
        )


def normalize_customer_name(name: str) -> str:
    folded = "".join(
        char
        for char in unicodedata.normalize("NFD", name.strip().casefold())
        if unicodedata.category(char) != "Mn"
    )
    return folded


def normalize_phone(phone: str) -> str:
    match = _PHONE_DIGITS.findall(phone)
    if not match:
        raise ValueError("El telefono no contiene digitos")
    return "".join(match)


@dataclass(frozen=True)
class Customer:
    name: str
    phone: str
    id: Optional[str] = None
    delivery_address: Optional[str] = None
    created_at: Optional[datetime.datetime] = None

    def __post_init__(self):
        name = self.name.strip()
        if len(name) < 2 or len(name) > 120:
            raise ValueError(
                "El nombre del cliente debe tener entre 2 y 120 caracteres"
            )
        object.__setattr__(self, "name", name)
        phone = normalize_phone(self.phone)
        if not (5 <= len(phone) <= 20):
            raise ValueError("El telefono debe tener entre 5 y 20 digitos")
        object.__setattr__(self, "phone", phone)
        if self.delivery_address is not None:
            stripped = self.delivery_address.strip()
            if len(stripped) > 500:
                raise ValueError(
                    "La direccion de entrega no puede superar 500 caracteres"
                )
            object.__setattr__(self, "delivery_address", stripped or None)
        if self.id is None:
            object.__setattr__(self, "id", str(uuid.uuid4()))

    @property
    def name_norm(self) -> str:
        return normalize_customer_name(self.name)

    @property
    def phone_norm(self) -> str:
        return self.phone


@dataclass(frozen=True)
class OrderItem:
    product_id: str
    qty: int
    portions: int
    note: str = ""
    product_name: str = ""
    id: str | None = None
    position: int = 0
    variant_id: str | None = None
    variant_name: str | None = None

    def __post_init__(self):
        if self.qty < 1:
            raise ValueError("La cantidad del item debe ser al menos 1")
        if self.portions < 1:
            raise ValueError("Las porciones del item deben ser al menos 1")
        if len(self.note) > 200:
            raise ValueError("La nota del item debe tener hasta 200 caracteres")
        if self.id is None:
            object.__setattr__(self, "id", str(uuid.uuid4()))

    @property
    def display_name(self) -> str:
        return variant_display_name(self.product_name, self.variant_name)

    @property
    def safe_id(self) -> str:
        if self.id is None:
            raise ValueError("OrderItem.id is None - __post_init__ was not called")
        return self.id or ""


@dataclass(frozen=True)
class OrderItemSnapshotLine:
    ingredient_id: str
    ingredient_name: str
    qty: Decimal
    unit: str
    cost: Decimal
    is_missing: bool = False


@dataclass(frozen=True)
class OrderItemSnapshot:
    lines: tuple[OrderItemSnapshotLine, ...] = ()
    materials: Decimal = Decimal("0")
    waste: Decimal = Decimal("0")
    materials_con_merma: Decimal = Decimal("0")
    labor: Decimal = Decimal("0")
    gas: Decimal = Decimal("0")
    base: Decimal = Decimal("0")
    margin_pct: Decimal = Decimal("0")
    final: Decimal = Decimal("0")
    rounded: Decimal = Decimal("0")
    missing: tuple[str, ...] = ()

    @property
    def complete(self) -> bool:
        return not self.missing


@dataclass(frozen=True)
class Order:
    customer_id: str
    customer_name: str
    customer_phone: str
    date: datetime.date
    status: str = "new"
    margin_pct: Decimal | None = None
    created_at: datetime.datetime | None = None
    updated_at: datetime.datetime | None = None
    whatsapp_sent_at: datetime.datetime | None = None
    id: str | None = None
    paid: bool = False
    payment_method: str = "cash"
    delivery_mode: str = "delivery"
    receipt_file: str | None = None
    receipt_content_type: str | None = None
    receipt_uploaded_at: datetime.datetime | None = None
    receipt_viewed_at: datetime.datetime | None = None
    # US-CAN-01: cancellation data (see domain/cancellation.py).
    cancel_requested_at: datetime.datetime | None = None
    cancelled_by: str | None = None
    cancel_reason: str | None = None
    cancel_note: str | None = None
    paid_at: datetime.datetime | None = None
    cancelled_at: datetime.datetime | None = None

    items: tuple[OrderItem, ...] = field(default=(), compare=False)
    snapshots: dict[str, OrderItemSnapshot] = field(default_factory=dict, compare=False)

    def __post_init__(self):
        if not is_known_status(self.status):
            raise ValueError(f"Estado de pedido desconocido: {self.status}")
        if not isinstance(self.date, datetime.date):
            raise ValueError("El pedido necesita una fecha")
        if self.id is None:
            object.__setattr__(self, "id", str(uuid.uuid4()))
        if self.payment_method != "transfer" and any(
            (
                self.receipt_file is not None,
                self.receipt_content_type is not None,
                self.receipt_uploaded_at is not None,
                self.receipt_viewed_at is not None,
            )
        ):
            raise ValueError(
                "El comprobante solo existe para pedidos con pago por transferencia"
            )

    @property
    def paid_after_cancel(self) -> bool:
        """US-CAN-01 S8: money came in for an order already cancelled.

        Only when the payment is later than the cancellation: a payment made
        before a request that Toscana then accepted is not one (review of
        #267). Without both dates the order of events is unknown: False.
        """
        return (
            self.status == "cancelled"
            and self.paid_at is not None
            and self.cancelled_at is not None
            and self.paid_at > self.cancelled_at
        )

    @property
    def total(self) -> Decimal:
        return sum(
            (self.snapshots[item.id].rounded for item in self.items),
            Decimal("0"),
        )


@dataclass(frozen=True)
class WeeklyProductTotal:
    """Units of one product + flavor to prepare in a week (US-SAB-05)."""

    product_id: str
    product_name: str
    variant_id: Optional[str]
    variant_name: Optional[str]
    qty: int
    orders: int

    @property
    def display_name(self) -> str:
        return variant_display_name(self.product_name, self.variant_name)
