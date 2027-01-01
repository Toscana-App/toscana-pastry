from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from api.v1.money import Money, Pct, Qty
from api.v1.payment_methods.schemas import TransferAccountPublic
from api.v1.request_limits import MAX_ADMIN_LIST_ITEMS, MAX_ID_LENGTH


class PaidResponse(BaseModel):
    paid: bool


class PaymentInitResponse(BaseModel):
    reference: str
    checkout_url: str


PaymentStatus = Literal["pending", "approved", "rejected", "failed"]


class PaymentStatusResponse(BaseModel):
    status: PaymentStatus | None
    paid: bool
    payment_reference: str | None = None
    updated_at: dt.datetime | None = None


class WebhookResponse(BaseModel):
    ok: bool = True


class WebhookNotificationData(BaseModel):
    id: str | int = Field(..., description="Provider payment id")


class WebhookNotification(BaseModel):
    type: str | None = None
    data: WebhookNotificationData | None = None


class OrderItemSchema(BaseModel):
    product_id: str
    product_name: str
    variant_id: str | None = None
    variant_name: str | None = None
    display_name: str
    quantity: int
    unit_price: Decimal
    portion_note: str = ""
    total: Decimal


# Same values as domain.cancellation.CancelledBy.
CancelledByName = Literal["customer", "admin", "system"]
# Same values as domain.cancellation.CANCEL_REASONS.
CancelReason = Literal["Me equivoqué al pedir", "Cambié la fecha", "Otro motivo"]
MAX_CANCEL_NOTE_LENGTH = 200


class CancelOwnOrderRequest(BaseModel):
    """US-CAN-01 S1: both optional; a note only with "Otro motivo"."""

    model_config = ConfigDict(extra="forbid")

    reason: CancelReason | None = None
    note: str | None = Field(default=None, max_length=MAX_CANCEL_NOTE_LENGTH)


class TransferInstructions(BaseModel):
    """US-TRA-01 S6: where and how much to transfer, computed on the server."""

    account: TransferAccountPublic
    # Two decimals as a string ("12500.00"): the frontend copies it as is.
    amount: str
    concept: str


class OrderDetailSchema(BaseModel):
    id: str
    code: str
    customer_id: str
    status: str
    date: dt.datetime
    payment_method: str
    delivery_mode: str
    delivery_address: str | None = None
    coupon_code: str | None = None
    discount_amount: Decimal | None = None
    paid: bool
    payment_status: PaymentStatus | None = None
    total: Decimal
    items: list[OrderItemSchema]
    created_at: dt.datetime
    receipt_uploaded: bool = False
    receipt_content_type: str | None = None
    receipt_uploaded_at: dt.datetime | None = None
    receipt_viewed_at: dt.datetime | None = None
    transfer_instructions: TransferInstructions | None = None
    # US-CAN-01 T7: the customer sees their request and who cancelled.
    cancel_requested: bool = False
    cancelled_by: CancelledByName | None = None


class OrderListSchema(BaseModel):
    orders: list[OrderDetailSchema]
    total: int
    page: int
    page_size: int


# Portal order caps (US-SEC-06, docs/specs/security.md §8).
MAX_PORTAL_ORDER_ITEMS = 50
MAX_ITEM_QUANTITY = 999
MAX_PRODUCT_ID_LENGTH = 36
MAX_PORTION_NOTE_LENGTH = 200
MAX_DELIVERY_ADDRESS_LENGTH = 300
MAX_COUPON_CODE_LENGTH = 50

# Same values as domain.order.PaymentMethod and DeliveryMode.
PortalPaymentMethod = Literal["mercadopago", "cash", "transfer"]
PortalDeliveryMode = Literal["delivery", "pickup"]


class PortalOrderItemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(..., min_length=1, max_length=MAX_PRODUCT_ID_LENGTH)
    # Left out of the dump when null so the idempotency hash of a body without
    # flavors stays the same as before US-SAB-04.
    variant_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_ID_LENGTH,
        exclude_if=lambda value: value is None,
    )
    quantity: int = Field(..., ge=1, le=MAX_ITEM_QUANTITY)
    portion_note: str = Field(default="", max_length=MAX_PORTION_NOTE_LENGTH)


class PortalOrderCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[PortalOrderItemRequest] = Field(
        ..., min_length=1, max_length=MAX_PORTAL_ORDER_ITEMS
    )
    date: dt.datetime
    phone: str = Field(..., min_length=1, max_length=30, pattern=r"^\+?\d{10,15}$")
    # US-ENT-01 S6: required; checkout preselects nothing (D-D3).
    delivery_mode: PortalDeliveryMode
    delivery_address: str | None = Field(
        default=None, max_length=MAX_DELIVERY_ADDRESS_LENGTH
    )
    payment_method: PortalPaymentMethod = "cash"
    coupon_code: str | None = Field(default=None, max_length=MAX_COUPON_CODE_LENGTH)


class OrderWindowResponse(BaseModel):
    open: bool
    reopens_at: dt.datetime | None = None
    message: str = ""


OrderStatus = Literal[
    "new", "confirmed", "preparing", "pending_delivery", "delivered", "cancelled"
]


class OrderItemInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=1, max_length=36)
    variant_id: Optional[str] = Field(default=None, min_length=1, max_length=36)
    qty: int = Field(ge=1)
    portions: Optional[int] = Field(default=None, ge=1, le=999)
    note: str = Field(default="", max_length=200)


class OrderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: str = Field(min_length=1, max_length=36)
    date: dt.date
    margin_pct: Optional[Pct] = None
    items: List[OrderItemInput] = Field(min_length=1, max_length=MAX_ADMIN_LIST_ITEMS)


class OrderUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    customer_id: Optional[str] = Field(default=None, min_length=1, max_length=36)
    date: Optional[dt.date] = None
    margin_pct: Optional[Pct] = None
    items: Optional[List[OrderItemInput]] = Field(
        default=None, min_length=1, max_length=MAX_ADMIN_LIST_ITEMS
    )


class OrderStatusPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: OrderStatus


class OrderPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    margin_pct: Optional[Pct] = None
    items: List[OrderItemInput] = Field(min_length=1, max_length=MAX_ADMIN_LIST_ITEMS)


class SnapshotLineResponse(BaseModel):
    ingredient_id: str
    ingredient_name: str
    qty: Qty
    unit: str
    cost: Money
    is_missing: bool = False


class OrderItemBreakdown(BaseModel):
    materials: Money
    waste: Money
    materials_con_merma: Money
    labor: Money
    gas: Money
    base: Money
    margin_pct: Pct
    final: Money
    rounded: Money


class OrderItemResponse(BaseModel):
    product_id: str
    product_name: str
    variant_id: Optional[str] = None
    variant_name: Optional[str] = None
    display_name: str
    qty: int
    portions: int
    note: str
    complete: bool
    missing_ingredients: List[str]
    price: OrderItemBreakdown
    lines: List[SnapshotLineResponse]
    rounded: Money


class OrderCustomerResponse(BaseModel):
    id: str
    name: str = ""
    phone: str = ""


class OrderListItem(BaseModel):
    id: str
    customer_name: str
    customer_phone: str | None
    date: dt.date
    status: OrderStatus
    item_count: int
    total: Money
    paid: bool = False
    payment_method: str = "cash"
    created_at: str
    receipt_uploaded: bool = False
    receipt_content_type: Optional[str] = None
    receipt_uploaded_at: Optional[str] = None
    receipt_viewed_at: Optional[str] = None
    # US-CAN-01: a pending customer request, and money after a cancel.
    cancel_requested: bool = False
    cancelled_by: CancelledByName | None = None
    cancel_reason: str | None = None
    paid_after_cancel: bool = False


class OrderListResponse(BaseModel):
    items: List[OrderListItem]
    total: int
    page: int
    page_size: int


class OrderInvoiceSummary(BaseModel):
    numero: int
    cae: str
    cae_vto: str
    pdf_url: str


class OrderDetailResponse(BaseModel):
    id: str
    customer: OrderCustomerResponse
    date: dt.date
    status: OrderStatus
    margin_pct: Optional[Pct] = None
    items: List[OrderItemResponse]
    total: Money
    paid: bool = False
    payment_method: str = "cash"
    whatsapp_sent_at: Optional[str] = None
    created_at: str
    updated_at: str
    invoice: OrderInvoiceSummary | None = None
    receipt_uploaded: bool = False
    receipt_content_type: Optional[str] = None
    receipt_uploaded_at: Optional[str] = None
    receipt_viewed_at: Optional[str] = None
    # US-CAN-01 T7: the admin sees the whole request, note included.
    cancel_requested: bool = False
    cancel_requested_at: Optional[str] = None
    cancelled_by: CancelledByName | None = None
    cancel_reason: str | None = None
    cancel_note: str | None = None
    paid_after_cancel: bool = False


class OrderPreviewItemResponse(BaseModel):
    product_id: str
    product_name: str
    variant_id: Optional[str] = None
    variant_name: Optional[str] = None
    display_name: str
    qty: int
    portions: int
    complete: bool
    missing_ingredients: List[str]
    price: OrderItemBreakdown
    lines: List[SnapshotLineResponse]
    rounded: Money


class OrderPreviewResponse(BaseModel):
    margin_pct: Pct
    tenant_margin_pct: Pct
    items: List[OrderPreviewItemResponse]
    total: Money


class InsufficientStockItem(BaseModel):
    ingredient_id: str
    ingredient_name: str
    available: Qty
    required: Qty


class InsufficientStockResponse(BaseModel):
    insufficient_stock: List[InsufficientStockItem]


class WhatsAppLinkResponse(BaseModel):
    url: str
    message: str


class WeeklyRange(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    from_: dt.date = Field(alias="from")
    to: dt.date


class WeeklyItem(BaseModel):
    id: str
    customer: str
    date: dt.date
    items_count: int
    total: Money
    paid: bool
    payment_method: str


class WeeklyTotals(BaseModel):
    amount: Money
    paid: Money
    unpaid: Money


class WeeklyProductRow(BaseModel):
    """Units of one product + flavor to prepare in the week (US-SAB-05)."""

    product_id: str
    product_name: str
    variant_id: Optional[str] = None
    variant_name: Optional[str] = None
    display_name: str
    qty: int
    orders: int


class WeeklySummaryResponse(BaseModel):
    week: WeeklyRange
    items: List[WeeklyItem]
    products: List[WeeklyProductRow] = []
    totals: WeeklyTotals
