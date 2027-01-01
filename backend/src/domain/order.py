from __future__ import annotations

import datetime
import uuid
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from domain.cancellation import CancelledBy
from domain.order_states import OrderStatus, is_known_status
from domain.payment_states import (
    PaymentStatus,
    is_known_payment_status,
    transition,
)
from domain.variants import variant_display_name


class PaymentMethod(StrEnum):
    MERCADOPAGO = "mercadopago"
    CASH = "cash"
    TRANSFER = "transfer"


class DeliveryMode(StrEnum):
    DELIVERY = "delivery"
    PICKUP = "pickup"

    @property
    def label(self) -> str:
        """US-ENT-01 S3: the one name checkout, WhatsApp, PDF and mails use."""
        return _DELIVERY_MODE_LABELS[self]


_DELIVERY_MODE_LABELS: dict[DeliveryMode, str] = {
    DeliveryMode.DELIVERY: "Envío a domicilio",
    DeliveryMode.PICKUP: "Retiro en el local",
}


PAYMENT_EXPIRY = datetime.timedelta(hours=24)
_CENT = Decimal("0.01")


class OrderValidationError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class OrderItem:
    product_id: str
    product_name: str
    quantity: int
    unit_price: Decimal
    portion_note: str = ""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    portions: int = 0
    variant_id: str | None = None
    variant_name: str | None = None

    @property
    def display_name(self) -> str:
        return variant_display_name(self.product_name, self.variant_name)

    @property
    def total(self) -> Decimal:
        return self.unit_price * self.quantity


_CODE_PREFIX = "TP"
_CODE_LENGTH = 6


def _generate_code() -> str:
    return f"{_CODE_PREFIX}{uuid.uuid4().hex[:_CODE_LENGTH].upper()}"


@dataclass
class Order:
    customer_id: str
    date: datetime.datetime
    items: list[OrderItem]
    customer_name: str = ""
    customer_phone: str = ""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    code: str = field(default_factory=_generate_code)
    status: OrderStatus = OrderStatus.NEW
    payment_method: PaymentMethod = PaymentMethod.CASH
    delivery_mode: DeliveryMode = DeliveryMode.DELIVERY
    delivery_address: str = ""
    coupon_code: str | None = None
    discount_amount: Decimal | None = None
    payment_reference: str | None = None
    paid_at: datetime.datetime | None = None
    payment_status: PaymentStatus | None = None
    receipt_file: str | None = None
    receipt_content_type: str | None = None
    receipt_size_bytes: int | None = None
    receipt_uploaded_at: datetime.datetime | None = None
    receipt_viewed_at: datetime.datetime | None = None
    receipt_deleted_at: datetime.datetime | None = None
    # US-CAN-01: a pending request keeps the order `new`; `cancelled_by` says
    # who cancelled it.
    cancel_requested_at: datetime.datetime | None = None
    cancelled_by: CancelledBy | None = None
    cancel_reason: str | None = None
    cancel_note: str | None = None
    created_at: datetime.datetime = field(
        default_factory=lambda: datetime.datetime.now(datetime.UTC)
    )
    snapshots: dict = field(default_factory=dict, compare=False)

    def __post_init__(self) -> None:
        if not is_known_status(self.status):
            raise ValueError(f"Estado de pedido desconocido: {self.status}")
        if self.payment_status is not None and not is_known_payment_status(
            self.payment_status
        ):
            raise ValueError(f"Estado de pago desconocido: {self.payment_status}")
        if self.delivery_mode == DeliveryMode.PICKUP:
            object.__setattr__(self, "delivery_address", None)
        if self.payment_method is not PaymentMethod.TRANSFER and any(
            (
                self.receipt_file is not None,
                self.receipt_content_type is not None,
                self.receipt_size_bytes is not None,
                self.receipt_uploaded_at is not None,
                self.receipt_viewed_at is not None,
                self.receipt_deleted_at is not None,
            )
        ):
            raise ValueError(
                "El comprobante solo existe para pedidos con pago por transferencia"
            )

    @property
    def paid(self) -> bool:
        return self.paid_at is not None

    @property
    def total(self) -> Decimal:
        return sum((item.total for item in self.items), start=Decimal("0"))

    @property
    def amount_due(self) -> Decimal:
        """What the customer pays: items total minus the coupon discount."""
        return (self.total - (self.discount_amount or Decimal("0"))).quantize(
            _CENT, rounding=ROUND_HALF_UP
        )

    def has_current_receipt(self) -> bool:
        return self.receipt_file is not None and self.receipt_deleted_at is None

    def counts_as_paid_for_cancellation(self) -> bool:
        """US-CAN-01 S4: money may have moved, so a cancel becomes a request.

        Approved payment, Mercado Pago in progress (decision 5) or a current
        transfer receipt not rejected (PC1). Cash never counts.
        """
        if self.paid_at is not None:
            return True
        if self.payment_method is PaymentMethod.MERCADOPAGO:
            return self.payment_status == PaymentStatus.PENDING
        if self.payment_method is PaymentMethod.TRANSFER:
            return (
                self.has_current_receipt()
                and self.payment_status != PaymentStatus.REJECTED
            )
        return False

    def awaits_transfer(self) -> bool:
        """US-TRA-01: a transfer order still new and without a current receipt."""
        return (
            self.payment_method is PaymentMethod.TRANSFER
            and self.status == OrderStatus.NEW
            and not self.has_current_receipt()
        )

    @classmethod
    def place_portal(
        cls,
        *,
        customer_id: str,
        date: datetime.datetime,
        items: list[OrderItem],
        payment_method: PaymentMethod,
        delivery_mode: DeliveryMode,
        delivery_address: str | None,
        customer_name: str = "",
        customer_phone: str = "",
        coupon_code: str | None = None,
        now: datetime.datetime | None = None,
    ) -> Order:
        now = now or datetime.datetime.now(datetime.UTC)
        if not items:
            raise OrderValidationError("order_requires_items")
        if delivery_mode == DeliveryMode.DELIVERY and not (
            delivery_address and delivery_address.strip()
        ):
            raise OrderValidationError("delivery_requires_address")
        order_date = date.replace(tzinfo=None) if date.tzinfo else date
        today = now.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
        if order_date < today:
            raise OrderValidationError("date_must_be_today_or_later")
        offline_payment = payment_method in (
            PaymentMethod.CASH,
            PaymentMethod.TRANSFER,
        )
        return cls(
            customer_id=customer_id,
            date=order_date,
            items=items,
            customer_name=customer_name,
            customer_phone=customer_phone,
            payment_method=payment_method,
            delivery_mode=delivery_mode,
            delivery_address=delivery_address or "",
            coupon_code=coupon_code,
            payment_status=PaymentStatus.PENDING if offline_payment else None,
            created_at=now,
        )

    def confirm_payment(self, reference: str, status: PaymentStatus) -> None:
        """Snapshot the approved payment: paid_at + payment_reference.

        payment_reference invariants (I1-I3):
        I1: payment_reference is non-null only once the order is paid
            (paid_at non-null); paid is monotonic.
        I2: For MercadoPago orders, payment_reference is the reference of
            the approved attempt.
        I3: Non-approved payment events (pending/rejected/failed) never set
            payment_reference nor paid_at; use register_payment_event.
        """
        if self.paid:
            raise ValueError("Order is already paid; paid is monotonic")
        if self.payment_method is not PaymentMethod.MERCADOPAGO:
            raise ValueError("confirm_payment only applies to MercadoPago orders")
        if status is not PaymentStatus.APPROVED:
            raise ValueError("confirm_payment only applies to approved payments")
        transition(self.payment_status, status)
        self.paid_at = datetime.datetime.now(datetime.UTC)
        self.payment_reference = reference
        self.payment_status = status

    def register_payment_event(self, status: PaymentStatus) -> None:
        """Record a non-approved provider event: payment_status only."""
        if self.paid:
            raise ValueError("Order is already paid; paid is monotonic")
        if self.payment_method in (
            PaymentMethod.CASH,
            PaymentMethod.TRANSFER,
        ):
            raise ValueError("Cash and transfer orders have no provider payment status")
        if status is PaymentStatus.APPROVED:
            raise ValueError("Use confirm_payment to register approved payments")
        transition(self.payment_status, status)
        self.payment_status = status

    def mark_manual_payment(self, reference: str) -> None:
        if self.paid:
            raise ValueError("Order is already paid")
        if self.payment_method not in (
            PaymentMethod.CASH,
            PaymentMethod.TRANSFER,
        ):
            raise ValueError("mark_manual_payment is only for cash and transfer orders")
        transition(self.payment_status, PaymentStatus.APPROVED)
        self.paid_at = datetime.datetime.now(datetime.UTC)
        self.payment_reference = reference
        self.payment_status = PaymentStatus.APPROVED

    def init_mercadopago(self) -> None:
        if self.status != OrderStatus.NEW:
            raise ValueError("payment_method is immutable after order confirmation")
        self.payment_method = PaymentMethod.MERCADOPAGO


def is_payment_expired(order: Order, now: datetime.datetime) -> bool:
    if (
        order.payment_method != PaymentMethod.MERCADOPAGO
        or order.status != OrderStatus.NEW
        or order.paid
        or order.payment_status != PaymentStatus.PENDING
    ):
        return False
    created_at = order.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=datetime.UTC)
    return now - created_at >= PAYMENT_EXPIRY
