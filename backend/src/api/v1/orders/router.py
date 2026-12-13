
import asyncio
import dataclasses
import datetime
import hashlib
import io
import re
from csv import writer as csv_writer
from decimal import ROUND_HALF_UP, Decimal
from email.utils import format_datetime
from typing import Dict, List, Literal, Optional, Tuple, cast
from urllib.parse import quote

from fastapi import (
    APIRouter,
    Depends,
    File,
    Header,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi import status as http_status

from api.v1.coupons.dependencies import get_coupon_repository
from api.v1.csv_export import csv_safe
from api.v1.dependencies import require_admin, get_current_user
from api.v1.ingredients.dependencies import get_ingredient_repository
from api.v1.orders.dependencies import (
    get_checkout_provider,
    get_customer_repository,
    get_now,
    get_order_repository,
    get_product_repository,
)
from api.v1.settings.dependencies import get_settings_repository
from api.v1.invoicing.dependencies import get_invoice_repository
from api.v1.orders.schemas import (
    InsufficientStockItem,
    OrderCustomerResponse,
    OrderCreate,
    OrderDetailResponse,
    OrderItemBreakdown,
    OrderItemInput,
    OrderItemResponse,
    OrderInvoiceSummary,
    OrderListItem,
    OrderListResponse,
    OrderPreviewItemResponse,
    OrderPreviewRequest,
    OrderPreviewResponse,
    OrderStatusPatch,
    OrderUpdate,
    SnapshotLineResponse,
    WeeklyItem,
    WeeklyProductRow,
    WeeklyRange,
    WeeklySummaryResponse,
    WeeklyTotals,
    WhatsAppLinkResponse,
)
from api.v1.money import decimal_to_cents, format_money_cents
from api.v1.pdf.dependencies import get_pdf_client
from data.pdf.client import PdfClient
from api.v1.orders.schemas import OrderStatus as P6OrderStatus
from api.v1.orders.schemas import (
    OrderDetailSchema,
    OrderItemSchema,
    OrderListSchema,
    PaidResponse,
    PaymentInitResponse,
    PaymentStatusResponse,
    PortalOrderCreateRequest,
)
from api.v1.orders.receipt_service import (
    MAX_RECEIPT_BYTES,
    ReceiptValidationError,
    delete_receipt as delete_receipt_file,
    read_receipt as read_receipt_file,
    validate_receipt,
    write_receipt as write_receipt_file,
)
from data.repositories.sql_order_repository import (
    SQLReceiptVerificationStore,
    SQLOrderRepository,
)
from data.repositories.sql_coupon_repository import SQLCouponRepository
from domain.cart import compute_discount, validate_coupon_for_cart
from domain.checkout_provider import CheckoutProvider, PaymentProviderError
from domain.invoicing import Invoice
from domain.models import User, UserRole
from domain.order import (
    DeliveryMode,
    Order,
    OrderItem,
    OrderStatus,
    OrderValidationError,
    PaymentMethod,
    PaymentStatus,
    is_payment_expired,
)
from domain.pricing_service import resolve_audience, derive_audience_price
from data.repositories.sql_ingredient_repository import SQLIngredientRepository
from data.repositories.sql_delivery_link_repository import SQLDeliveryLinkRepository
from domain.models import BusinessSettings, Ingredient, Product
from domain.cart import Coupon
from domain.order_pricing import (
    check_stock,
    plan_order_deductions,
    price_order_item,
)
from domain.product_price import derive_product_price
from domain.order_states import InvalidStatusTransitionError
from domain.orders import (
    InsufficientOrderStockError,
    OrderItemSnapshot,
    OrderNotEditableError,
)
from domain.orders import Order as P6Order
from domain.orders import OrderItem as P6OrderItem
from domain.pricing import UnitConversionError, round_to_step
from domain.repositories import (
    CustomerRepository,
    IngredientRepository,
    OrderRepository,
    ProductRepository,
    SettingsRepository,
)
from domain.receipt import ReceiptVerificationError
from domain.use_cases.confirm_receipt import ConfirmReceipt
from domain.use_cases.delete_receipt import DeleteReceipt
from domain.use_cases.reject_receipt import RejectReceipt
from domain.use_cases.upload_receipt import UploadReceipt
from domain.use_cases.transition_order_status import TransitionOrderStatus
from domain.use_cases import GetSettings
from domain.variants import VariantError, resolve_variant, with_variant

router = APIRouter(prefix="/orders", tags=["orders"])

_PAYMENT_CURRENCY = "ARS"



@router.patch("/{id}/paid", response_model=PaidResponse)
async def mark_order_paid(
    id: str,
    repo: SQLOrderRepository = Depends(get_order_repository),
    _admin: User = Depends(require_admin),
):
    order = await repo.get(id)
    if order is None:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND, detail="Order not found"
        )

    if order.paid:
        raise HTTPException(
            status_code=http_status.HTTP_409_CONFLICT,
            detail="order_already_paid",
        )

    if order.payment_method == PaymentMethod.TRANSFER:
        if order.receipt_file is None or order.receipt_deleted_at is not None:
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="receipt_required",
            )
        store = SQLReceiptVerificationStore(repo.session)
        try:
            await ConfirmReceipt(store).execute(order.id)
        except ReceiptVerificationError as exc:
            raise _receipt_http_error(exc)
        return PaidResponse(paid=True)

    if order.payment_method == PaymentMethod.MERCADOPAGO:
        if order.payment_status not in (None, PaymentStatus.PENDING):
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail="payment_in_progress",
            )
        order.confirm_payment(reference="manual", status=PaymentStatus.APPROVED)
    else:
        order.mark_manual_payment(reference="manual")

    reference = order.payment_reference
    payment_status = order.payment_status
    if reference is None or payment_status is None:
        raise HTTPException(
            status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="payment_state_inconsistent",
        )
    result = await repo.update_payment_status(
        order_id=order.id,
        reference=reference,
        status=payment_status,
        paid_at=order.paid_at,
    )

    if result is None:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND, detail="Order not found"
        )

    return PaidResponse(paid=True)


_FINAL_PAYMENT_STATUSES = (
    PaymentStatus.APPROVED,
    PaymentStatus.REJECTED,
    PaymentStatus.FAILED,
)


async def _load_recipe_ingredients(
    repo: IngredientRepository, products: List[Product]
) -> Dict[str, Ingredient]:
    ids = {i for product in products for i in product.ingredient_ids()}
    if not ids:
        return {}
    return {ingredient.id: ingredient for ingredient in await repo.get_many(list(ids))}


async def _get_own_order(repo: SQLOrderRepository, order_id: str, user: User) -> Order:
    order = await repo.get(order_id)
    if order is None or (user.role != UserRole.ADMIN and order.customer_id != user.id):
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND, detail="Order not found"
        )
    return order


async def _expire_if_due(
    repo: SQLOrderRepository, order: Order, now: datetime.datetime
) -> Order:
    if is_payment_expired(order, now) and await repo.expire_pending_payment(order.id):
        return await repo.get(order.id) or order
    return order



@router.post("/{id}/payment", response_model=PaymentInitResponse)
async def initiate_payment(
    id: str,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    repo: SQLOrderRepository = Depends(get_order_repository),
    user: User = Depends(get_current_user),
    provider: CheckoutProvider = Depends(get_checkout_provider),
    now: datetime.datetime = Depends(get_now),
):
    order = await _get_own_order(repo, id, user)
    order = await _expire_if_due(repo, order, now)

    saved = await repo.get_payment_attempt(order.id, idempotency_key)
    if saved is not None:
        return PaymentInitResponse(
            reference=saved.reference, checkout_url=saved.checkout_url
        )

    if order.payment_method != PaymentMethod.MERCADOPAGO:
        raise HTTPException(
            status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="payment_method_not_mercadopago",
        )

    if order.status != OrderStatus.NEW:
        raise HTTPException(
            status_code=http_status.HTTP_409_CONFLICT,
            detail="order_not_payable",
        )

    if order.paid or order.payment_status in _FINAL_PAYMENT_STATUSES:
        raise HTTPException(
            status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="payment_finalized",
        )
    if order.payment_status == PaymentStatus.PENDING:
        raise HTTPException(
            status_code=http_status.HTTP_409_CONFLICT,
            detail="payment_in_progress",
        )

    if not await repo.claim_payment_pending(order.id):
        current = await repo.get(order.id)
        if current is not None and (
            current.paid or current.payment_status in _FINAL_PAYMENT_STATUSES
        ):
            raise HTTPException(
                status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="payment_finalized",
            )
        raise HTTPException(
            status_code=http_status.HTTP_409_CONFLICT,
            detail="payment_in_progress",
        )

    amount = order.total - (order.discount_amount or Decimal("0"))
    try:
        result = await provider.create_payment(order.id, float(amount), _PAYMENT_CURRENCY)
    except PaymentProviderError as err:
        await repo.release_payment_pending(order.id)
        raise HTTPException(
            status_code=http_status.HTTP_502_BAD_GATEWAY,
            detail="payment_provider_error",
        ) from err
    except Exception:
        await repo.release_payment_pending(order.id)
        raise

    result = await repo.save_payment_attempt(order.id, idempotency_key, result)
    return PaymentInitResponse(
        reference=result.reference,
        checkout_url=result.checkout_url,
    )



@router.get("/{id}/payment", response_model=PaymentStatusResponse)
async def get_payment_status(
    id: str,
    repo: SQLOrderRepository = Depends(get_order_repository),
    user: User = Depends(get_current_user),
    now: datetime.datetime = Depends(get_now),
):
    order = await _get_own_order(repo, id, user)
    order = await _expire_if_due(repo, order, now)

    return PaymentStatusResponse(
        status=order.payment_status.value if order.payment_status else None,
        paid=order.paid,
        payment_reference=order.payment_reference,
        updated_at=order.created_at,
    )


def _retry_after_header(reopens_at: datetime.datetime | None) -> dict[str, str] | None:
    if reopens_at is None:
        return None
    if reopens_at.tzinfo is None:
        reopens_at = reopens_at.replace(tzinfo=datetime.UTC)
    return {"Retry-After": format_datetime(reopens_at, usegmt=True)}



def _variant_http_error(code: str, variant_id: str | None) -> HTTPException:
    """Portal flavor error: the frontend shows which flavor failed."""
    return HTTPException(
        status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail={"code": code, "variant_id": variant_id},
    )


def _order_detail_schema(order: Order) -> OrderDetailSchema:
    return OrderDetailSchema(
        id=order.id,
        code=order.code,
        customer_id=order.customer_id,
        status=order.status.value,
        date=order.date,
        payment_method=order.payment_method.value,
        delivery_mode=order.delivery_mode if isinstance(order.delivery_mode, str) else order.delivery_mode.value,
        delivery_address=order.delivery_address or None,
        coupon_code=order.coupon_code,
        discount_amount=order.discount_amount,
        paid=order.paid,
        payment_status=order.payment_status.value if order.payment_status else None,
        total=order.total,
        items=[
            OrderItemSchema(
                product_id=item.product_id,
                product_name=item.product_name,
                variant_id=item.variant_id,
                variant_name=item.variant_name,
                display_name=item.display_name,
                quantity=item.quantity,
                unit_price=item.unit_price,
                portion_note=item.portion_note,
                total=item.total,
            )
            for item in order.items
        ],
        created_at=order.created_at,
        receipt_uploaded=(
            order.receipt_file is not None
            and order.receipt_deleted_at is None
        ),
        receipt_content_type=order.receipt_content_type,
        receipt_uploaded_at=order.receipt_uploaded_at,
        receipt_viewed_at=order.receipt_viewed_at,
    )


@router.post("/", response_model=OrderDetailSchema)
async def create_order_portal(
    body: PortalOrderCreateRequest,
    idempotency_key: str = Header(..., alias="Idempotency-Key"),
    user: User = Depends(get_current_user),
    repo: SQLOrderRepository = Depends(get_order_repository),
    product_repo: ProductRepository = Depends(get_product_repository),
    ingredient_repo: IngredientRepository = Depends(get_ingredient_repository),
    settings_repo=Depends(get_settings_repository),
    coupon_repo: SQLCouponRepository = Depends(get_coupon_repository),
):
    body_hash = hashlib.sha256(body.model_dump_json().encode("utf-8")).hexdigest()
    saved = await repo.find_order_idempotency(user.id, idempotency_key)
    if saved is not None:
        if SQLOrderRepository._idempotency_expired(
            saved, datetime.datetime.now(datetime.UTC)
        ):
            # Clave vencida (TTL 24 h): se descarta y se crea de nuevo.
            await repo.delete_order_idempotency(user.id, idempotency_key)
        elif saved.body_hash != body_hash:
            raise HTTPException(
                status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="idempotency_key_mismatch",
            )
        else:
            existing = await repo.get(saved.order_id)
            if existing is not None:
                # Reintento con la misma clave y el mismo body: mismo pedido.
                return _order_detail_schema(existing)
            # Clave huérfana (pedido eliminado): descartar y continuar.
            await repo.delete_order_idempotency(user.id, idempotency_key)

    window = await repo.get_order_window()
    if not window.open:
        raise HTTPException(
            status_code=http_status.HTTP_409_CONFLICT,
            detail="order_window_closed",
            headers=_retry_after_header(window.reopens_at),
        )

    try:
        payment_method = PaymentMethod(body.payment_method)
    except ValueError:
        raise HTTPException(
            status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="invalid_payment_method",
        )

    try:
        delivery_mode = DeliveryMode(body.delivery_mode)
    except ValueError:
        delivery_mode = DeliveryMode.DELIVERY

    audience = resolve_audience(user.role, None)
    business = await GetSettings(settings_repo).execute()
    items: list[OrderItem] = []
    snapshots: dict[str, OrderItemSnapshot] = {}
    all_ingredients: dict[str, Ingredient] = {}
    for item_data in body.items:
        product = await product_repo.get(item_data.product_id)
        if product is None:
            raise HTTPException(
                status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="product_not_found",
            )
        if not product.available:
            raise HTTPException(
                status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="product_not_available",
            )
        try:
            variant = resolve_variant(product, item_data.variant_id)
        except VariantError as error:
            raise _variant_http_error(error.code, item_data.variant_id) from error
        listed_name = product.name
        # The snapshot keeps the effective recipe (base + extras), so stock
        # deduction and give-back work unchanged.
        product = with_variant(product, variant)
        ingredients_by_id = await _load_recipe_ingredients(
            ingredient_repo, [product]
        )
        price = derive_product_price(product, ingredients_by_id, business)
        if not price.complete or price.breakdown is None:
            if variant is not None:
                raise _variant_http_error(
                    "variant_not_available", item_data.variant_id
                )
            raise HTTPException(
                status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="product_not_available",
            )
        unit_price = derive_audience_price(
            price.breakdown.rounded, business.consumer_markup_pct, audience
        )
        item = OrderItem(
            product_id=product.id,
            product_name=listed_name,
            quantity=item_data.quantity,
            unit_price=unit_price,
            portion_note=item_data.portion_note,
            portions=product.servings,
            variant_id=variant.id if variant else None,
            variant_name=variant.name if variant else None,
        )
        items.append(item)
        line_total = (unit_price * item_data.quantity).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        snapshots[item.id] = dataclasses.replace(
            price_order_item(
                product,
                ingredients_by_id,
                business,
                qty=item_data.quantity,
                portions=product.servings,
            ),
            rounded=line_total,
        )
        all_ingredients.update(ingredients_by_id)

    stock_by_id = {
        ingredient.id: ingredient.stock_qty
        for ingredient in all_ingredients.values()
    }
    stock_units = {
        ingredient.id: ingredient.unit for ingredient in all_ingredients.values()
    }
    shortages = check_stock(
        plan_order_deductions(snapshots, stock_units),
        stock_by_id,
    )
    if shortages:
        raise HTTPException(
            status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="out_of_stock",
        )

    discount_amount = Decimal("0")
    coupon: Coupon | None = None
    if body.coupon_code:
        coupon = await coupon_repo.get_by_code(body.coupon_code)
        if coupon is None:
            raise HTTPException(
                status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="coupon_not_found",
            )
        coupon_error = validate_coupon_for_cart(
            coupon, datetime.datetime.now(datetime.UTC)
        )
        if coupon_error is not None:
            raise HTTPException(
                status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=coupon_error,
            )
        subtotal = sum(
            (snapshot.rounded for snapshot in snapshots.values()),
            Decimal("0"),
        )
        final_total = round_to_step(
            subtotal - compute_discount(subtotal, coupon),
            business.round_step,
        )
        discount_amount = subtotal - final_total
        if discount_amount < 0:
            discount_amount = Decimal("0")

    try:
        new_order = Order.place_portal(
            customer_id=user.id,
            customer_name=user.email,
            customer_phone=body.phone,
            date=body.date,
            items=items,
            payment_method=payment_method,
            delivery_mode=delivery_mode,
            delivery_address=body.delivery_address,
            coupon_code=body.coupon_code,
        )
    except OrderValidationError as err:
        raise HTTPException(
            status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=err.code,
        ) from err
    new_order.snapshots = snapshots
    new_order.discount_amount = discount_amount if discount_amount else None
    # Claim the coupon last, in the same transaction as the order insert: a
    # request rejected above never consumes a use.
    if coupon is not None and not await coupon_repo.claim_use(coupon.id):
        raise HTTPException(
            status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="coupon_limit_reached",
        )
    created = await repo.add_with_idempotency(
        new_order,
        user_id=user.id,
        key=idempotency_key,
        body_hash=body_hash,
    )
    if created is None:
        # Request concurrente con la misma clave: devolver el pedido ganador.
        saved = await repo.find_order_idempotency(user.id, idempotency_key)
        result = await repo.get(saved.order_id) if saved is not None else None
    else:
        result = await repo.get(new_order.id)
    if result is None:
        raise HTTPException(
            status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="order_creation_failed",
        )

    return _order_detail_schema(result)


@router.get("/mine", response_model=OrderListSchema)
async def list_my_orders(
    page: int = 1,
    page_size: int = 20,
    user: User = Depends(get_current_user),
    repo: SQLOrderRepository = Depends(get_order_repository),
):
    orders, total = await repo.list_by_customer(
        user.id, page=page, page_size=page_size
    )
    return OrderListSchema(
        orders=[_order_detail_schema(o) for o in orders],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/mine/{code}", response_model=OrderDetailSchema)
async def get_my_order(
    code: str,
    user: User = Depends(get_current_user),
    repo: SQLOrderRepository = Depends(get_order_repository),
):
    order = await repo.get_by_code(code)
    if order is None or order.customer_id != user.id:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail="Order not found",
        )

    return _order_detail_schema(order)




def _iso(dt: Optional[datetime.datetime]) -> Optional[str]:
    return dt.isoformat() if dt is not None else None


def _iso_required(dt: Optional[datetime.datetime]) -> str:
    assert dt is not None
    return dt.isoformat()


def _fmt_money(value: Decimal) -> str:
    integer = value.quantize(Decimal("1"))
    return f"${integer:,}".replace(",", ".")


def _breakdown_response(snapshot: OrderItemSnapshot) -> OrderItemBreakdown:
    return OrderItemBreakdown(
        materials=snapshot.materials,
        waste=snapshot.waste,
        materials_con_merma=snapshot.materials_con_merma,
        labor=snapshot.labor,
        gas=snapshot.gas,
        base=snapshot.base,
        margin_pct=snapshot.margin_pct,
        final=snapshot.final,
        rounded=snapshot.rounded,
    )


def _lines_response(snapshot: OrderItemSnapshot) -> List[SnapshotLineResponse]:
    return [
        SnapshotLineResponse(
            ingredient_id=line.ingredient_id,
            ingredient_name=line.ingredient_name,
            qty=line.qty,
            unit=line.unit,
            cost=line.cost,
            is_missing=line.is_missing,
        )
        for line in snapshot.lines
    ]


def _item_response(item: P6OrderItem, snapshot: OrderItemSnapshot) -> OrderItemResponse:
    return OrderItemResponse(
        product_id=item.product_id,
        product_name=item.product_name,
        variant_id=item.variant_id,
        variant_name=item.variant_name,
        display_name=item.display_name,
        qty=item.qty,
        portions=item.portions,
        note=item.note,
        complete=snapshot.complete,
        missing_ingredients=list(snapshot.missing),
        price=_breakdown_response(snapshot),
        lines=_lines_response(snapshot),
        rounded=snapshot.rounded,
    )


def _detail_response(
    order: P6Order,
    whatsapp_sent_at: Optional[datetime.datetime],
    invoice: Invoice | None = None,
) -> OrderDetailResponse:
    return OrderDetailResponse(
        id=order.id or "",
        customer=OrderCustomerResponse(
            id=order.customer_id,
            name=order.customer_name or "",
            phone=order.customer_phone or "",
        ),
        date=order.date,
        status=cast(P6OrderStatus, order.status),
        margin_pct=order.margin_pct,
        items=[
            _item_response(item, order.snapshots[item.id or ""])
            for item in order.items
        ],
        total=order.total,
        paid=order.paid,
        payment_method=order.payment_method,
        whatsapp_sent_at=_iso(whatsapp_sent_at),
        created_at=order.created_at.isoformat(),
        updated_at=order.updated_at.isoformat(),
        invoice=(
            OrderInvoiceSummary(
                numero=invoice.numero,
                cae=invoice.cae,
                cae_vto=invoice.cae_vto.isoformat(),
                pdf_url=f"/api/v1/invoices/{invoice.id}/pdf",
            )
            if invoice is not None
            else None
        ),
        receipt_uploaded=order.receipt_file is not None,
        receipt_content_type=order.receipt_content_type,
        receipt_uploaded_at=_iso(order.receipt_uploaded_at),
        receipt_viewed_at=_iso(order.receipt_viewed_at),
    )


async def _load_products(
    repo: ProductRepository, product_ids: List[str]
) -> Dict[str, Product]:
    by_id: Dict[str, Product] = {}
    for product_id in dict.fromkeys(product_ids):
        product = await repo.get(product_id)
        if product is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Producto desconocido o eliminado: {product_id}",
            )
        by_id[product_id] = product
    return by_id


async def _load_ingredients(repo: SQLIngredientRepository) -> Dict[str, Ingredient]:
    by_id: Dict[str, Ingredient] = {}
    page = 1
    while True:
        items, total = await repo.list(None, None, page, 100)
        for item in items:
            by_id[item.id] = item
        if not items or len(by_id) >= total:
            break
        page += 1
    return by_id


def _admin_variant_message(
    code: str, product: Product, variant_id: Optional[str]
) -> str:
    """Spanish 422 detail for the admin screens."""
    if code == "variant_required":
        return f"El producto {product.name} requiere elegir un sabor"
    if code == "variant_not_allowed":
        return f"El producto {product.name} no tiene sabores"
    variant = next((v for v in product.variants if v.id == variant_id), None)
    if code == "variant_not_available" and variant is not None:
        return f"El sabor {variant.name} de {product.name} no está disponible"
    return f"El sabor elegido no existe para {product.name}"


def _price_items(
    products: Dict[str, Product],
    ingredients_by_id: Dict[str, Ingredient],
    settings: BusinessSettings,
    inputs: List[OrderItemInput],
    margin_override: Optional[Decimal],
) -> Tuple[List[P6OrderItem], Dict[str, OrderItemSnapshot]]:
    items: List[P6OrderItem] = []
    snapshots: Dict[str, OrderItemSnapshot] = {}
    for entry in inputs:
        listed = products[entry.product_id]
        try:
            variant = resolve_variant(listed, entry.variant_id)
        except VariantError as error:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=_admin_variant_message(error.code, listed, entry.variant_id),
            ) from error
        # The snapshot keeps the effective recipe (base + extras).
        product = with_variant(listed, variant)
        portions = (
            entry.portions if entry.portions is not None else product.servings
        )
        snapshot = price_order_item(
            product,
            ingredients_by_id,
            settings,
            qty=entry.qty,
            portions=portions,
            margin_override=margin_override,
        )
        item = P6OrderItem(
            product_id=product.id or "",
            qty=entry.qty,
            portions=portions,
            note=entry.note,
            product_name=listed.name,
            variant_id=variant.id if variant else None,
            variant_name=variant.name if variant else None,
        )
        items.append(item)
        snapshots[item.id or ""] = snapshot
    return items, snapshots


def _whatsapp_message(order: P6Order) -> str:
    lines = [f"Hola {order.customer_name}:", ""]
    lines.append("Tu pedido:")
    for item in order.items:
        snapshot = order.snapshots[item.id or ""]
        lines.append(
            f"- {item.qty} x {item.display_name} "
            f"({item.portions} porciones) - {_fmt_money(snapshot.rounded)}"
        )
        if item.note:
            lines.append(f"  Nota: {item.note}")
    lines.append("")
    lines.append(f"Total: {_fmt_money(order.total)}")
    lines.append("")
    lines.append("Escribime para coordinar la entrega.")
    return "\n".join(lines)




@router.get("", response_model=OrderListResponse)
async def list_orders(
    status_: Optional[str] = Query(
        default=None, alias="status", pattern="^(new|confirmed|preparing|pending_delivery|delivered|cancelled)$"
    ),
    customer_id: Optional[str] = Query(default=None, min_length=1, max_length=36),
    q: Optional[str] = Query(default=None, min_length=1, max_length=120),
    date_from: Optional[datetime.date] = Query(default=None),
    date_to: Optional[datetime.date] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    paid: Optional[bool] = Query(default=None),
    repo: OrderRepository = Depends(get_order_repository),
    current_user: User = Depends(require_admin),
):
    orders, total = await repo.list_orders(
        status=status_,
        customer_id=customer_id,
        q=q,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
        paid=paid,
    )
    return OrderListResponse(
        items=[
            OrderListItem(
                id=o.id or "",
                customer_name=o.customer_name,
                customer_phone=o.customer_phone,
                date=o.date,
                status=cast(P6OrderStatus, o.status),
                item_count=len(o.items),
                total=o.total,
                paid=o.paid,
                payment_method=o.payment_method,
                created_at=_iso(o.created_at),
                receipt_uploaded=o.receipt_file is not None,
                receipt_content_type=o.receipt_content_type,
                receipt_uploaded_at=_iso(o.receipt_uploaded_at),
                receipt_viewed_at=_iso(o.receipt_viewed_at),
            )
            for o in orders
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "", response_model=OrderDetailResponse, status_code=status.HTTP_201_CREATED
)
async def create_order(
    payload: OrderCreate,
    order_repo: OrderRepository = Depends(get_order_repository),
    customer_repo: CustomerRepository = Depends(get_customer_repository),
    product_repo: ProductRepository = Depends(get_product_repository),
    ingredient_repo: SQLIngredientRepository = Depends(get_ingredient_repository),
    settings_repo: SettingsRepository = Depends(get_settings_repository),
    _admin: User = Depends(require_admin),
):
    customer = await customer_repo.get(payload.customer_id)
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Cliente no encontrado"
        )
    settings = await GetSettings(settings_repo).execute()
    try:
        products = await _load_products(
            product_repo, [i.product_id for i in payload.items]
        )
        ingredients_by_id = await _load_ingredients(ingredient_repo)
        items, snapshots = _price_items(
            products, ingredients_by_id, settings, payload.items, payload.margin_pct
        )
    except UnitConversionError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)
        )
    order = P6Order(
        customer_id=customer.id or "",
        customer_name=customer.name,
        customer_phone=customer.phone,
        date=payload.date,
        margin_pct=payload.margin_pct,
        items=tuple(items),
        snapshots=snapshots,
    )
    created = await order_repo.create_full(order)
    return _detail_response(created, None)


@router.post("/preview", response_model=OrderPreviewResponse)
async def preview_order(
    payload: OrderPreviewRequest,
    product_repo: ProductRepository = Depends(get_product_repository),
    ingredient_repo: SQLIngredientRepository = Depends(get_ingredient_repository),
    settings_repo: SettingsRepository = Depends(get_settings_repository),
    _admin: User = Depends(require_admin),
):
    settings = await GetSettings(settings_repo).execute()
    try:
        products = await _load_products(
            product_repo, [i.product_id for i in payload.items]
        )
        ingredients_by_id = await _load_ingredients(ingredient_repo)
        items, snapshots = _price_items(
            products, ingredients_by_id, settings, payload.items, payload.margin_pct
        )
    except UnitConversionError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)
        )
    applied = payload.margin_pct if payload.margin_pct is not None else settings.margin_pct
    total = sum((snapshots[item.id or ""].rounded for item in items), Decimal("0"))
    return OrderPreviewResponse(
        margin_pct=applied,
        tenant_margin_pct=settings.margin_pct,
        items=[
            OrderPreviewItemResponse(
                product_id=item.product_id,
                product_name=item.product_name,
                variant_id=item.variant_id,
                variant_name=item.variant_name,
                display_name=item.display_name,
                qty=item.qty,
                portions=item.portions,
                complete=snapshots[item.id or ""].complete,
                missing_ingredients=list(snapshots[item.id or ""].missing),
                price=_breakdown_response(snapshots[item.id or ""]),
                lines=_lines_response(snapshots[item.id or ""]),
                rounded=snapshots[item.id or ""].rounded,
            )
            for item in items
        ],
        total=total,
    )



_WEEK_ISO_RE = re.compile(r"^(\d{4})-W(\d{1,2})$")


def _parse_week(week: Optional[str]) -> Tuple[datetime.date, datetime.date]:
    if week is None or not week.strip():
        ref = datetime.date.today()
    else:
        w = week.strip().upper()
        m = _WEEK_ISO_RE.match(w)
        if m:
            try:
                ref = datetime.date.fromisocalendar(int(m.group(1)), int(m.group(2)), 1)
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="week invalida: usa AAAA-Wnn (ej. 2026-W44) o una fecha AAAA-MM-DD",
                )
        else:
            try:
                ref = datetime.date.fromisoformat(week.strip())
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="week invalida: usa AAAA-Wnn (ej. 2026-W44) o una fecha AAAA-MM-DD",
                )
    iso = ref.isocalendar()
    monday = datetime.date.fromisocalendar(iso[0], iso[1], 1)
    sunday = datetime.date.fromisocalendar(iso[0], iso[1], 7)
    return monday, sunday


async def _fetch_all_orders(
    repo: OrderRepository,
    status_: Optional[str],
    date_from: Optional[datetime.date],
    date_to: Optional[datetime.date],
    paid: Optional[bool],
) -> List[P6Order]:
    orders: List[P6Order] = []
    page = 1
    while True:
        batch, total = await repo.list_orders(
            status=status_,
            customer_id=None,
            q=None,
            date_from=date_from,
            date_to=date_to,
            page=page,
            page_size=100,
            paid=paid,
        )
        orders.extend(batch)
        if not batch or len(orders) >= total:
            break
        page += 1
    return orders


_ORDERS_CSV_HEADER = [
    "id",
    "cliente",
    "fecha",
    "estado",
    "pago",
    "metodo",
    "producto",
    "sabor",
    "cantidad",
    "precio_unitario",
    "subtotal",
    "total_pedido",
]


def _orders_csv_rows(orders: List[P6Order]) -> List[List[str]]:
    """One row per order item (PS3); an order without items keeps one row."""
    rows: List[List[str]] = [list(_ORDERS_CSV_HEADER)]
    for o in orders:
        order_cells = [
            csv_safe(o.id or ""),
            csv_safe(o.customer_name),
            o.date.isoformat(),
            csv_safe(o.status),
            "si" if o.paid else "no",
            csv_safe(o.payment_method),
        ]
        order_total = format_money_cents(decimal_to_cents(o.total))
        if not o.items:
            rows.append(order_cells + ["", "", "", "", "", order_total])
            continue
        for item in o.items:
            subtotal = o.snapshots[item.id or ""].rounded
            rows.append(
                order_cells
                + [
                    csv_safe(item.product_name),
                    csv_safe(item.variant_name or ""),
                    str(item.qty),
                    format_money_cents(decimal_to_cents(subtotal / item.qty)),
                    format_money_cents(decimal_to_cents(subtotal)),
                    order_total,
                ]
            )
    return rows


def _csv_response(rows: List[List[str]], filename: str) -> StreamingResponse:
    buf = io.StringIO()
    w = csv_writer(buf, lineterminator="\n")
    for row in rows:
        w.writerow(row)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


_WEEKLY_STATUSES = ("confirmed", "preparing", "pending_delivery", "delivered")


@router.get("/weekly", response_model=WeeklySummaryResponse)
async def weekly_summary(
    week: Optional[str] = Query(default=None, max_length=10),
    repo: OrderRepository = Depends(get_order_repository),
    _admin: User = Depends(require_admin),
):
    monday, sunday = _parse_week(week)
    orders: List[P6Order] = []
    for st in _WEEKLY_STATUSES:
        orders.extend(
            await _fetch_all_orders(repo, st, monday, sunday, None)
        )
    orders.sort(key=lambda o: (o.date, o.customer_name))
    total_amount = sum((o.total for o in orders), Decimal("0"))
    paid_amount = sum((o.total for o in orders if o.paid), Decimal("0"))
    product_totals = await repo.weekly_product_totals(
        monday, sunday, _WEEKLY_STATUSES
    )
    return WeeklySummaryResponse(
        week=WeeklyRange.model_validate({"from": monday, "to": sunday}),
        products=[
            WeeklyProductRow(
                product_id=total.product_id,
                product_name=total.product_name,
                variant_id=total.variant_id,
                variant_name=total.variant_name,
                display_name=total.display_name,
                qty=total.qty,
                orders=total.orders,
            )
            for total in product_totals
        ],
        items=[
            WeeklyItem(
                id=o.id or "",
                customer=o.customer_name,
                date=o.date,
                items_count=len(o.items),
                total=decimal_to_cents(o.total),
                paid=o.paid,
                payment_method=o.payment_method,
            )
            for o in orders
        ],
        totals=WeeklyTotals(
            amount=decimal_to_cents(total_amount),
            paid=decimal_to_cents(paid_amount),
            unpaid=decimal_to_cents(total_amount - paid_amount),
        ),
    )


@router.get("/weekly/pdf")
async def weekly_summary_pdf(
    week: Optional[str] = Query(default=None, max_length=10),
    repo: OrderRepository = Depends(get_order_repository),
    settings_repo: SettingsRepository = Depends(get_settings_repository),
    pdf: PdfClient = Depends(get_pdf_client),
    _admin: User = Depends(require_admin),
):
    monday, sunday = _parse_week(week)
    orders: List[P6Order] = []
    for st in ("confirmed", "preparing", "pending_delivery", "delivered"):
        orders.extend(await _fetch_all_orders(repo, st, monday, sunday, None))
    orders.sort(key=lambda o: (o.date, o.customer_name))

    total_cents = sum((decimal_to_cents(o.total) for o in orders), 0)
    paid_cents = sum((decimal_to_cents(o.total) for o in orders if o.paid), 0)
    settings = await GetSettings(settings_repo).execute()
    payload = {
        "monday": monday.isoformat(),
        "sunday": sunday.isoformat(),
        "orders": [
            {
                "fecha": o.date.isoformat(),
                "cliente": o.customer_name,
                "items": len(o.items),
                "total_cents": decimal_to_cents(o.total),
                "paid": o.paid,
                "metodo": o.payment_method,
            }
            for o in orders
        ],
        "total_cents": total_cents,
        "paid_cents": paid_cents,
        "business_name": settings.business_name or "",
        "footer_text": settings.footer_text or "",
    }
    pdf_bytes = await asyncio.to_thread(pdf.render_weekly, payload)
    iso_week = monday.isocalendar()
    filename = f"resumen_semanal_{iso_week[0]}-W{iso_week[1]:02d}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export")
async def export_orders(
    from_: Optional[datetime.date] = Query(default=None, alias="from"),
    to_: Optional[datetime.date] = Query(default=None, alias="to"),
    status_: Optional[str] = Query(
        default=None, alias="status", pattern="^(new|confirmed|preparing|pending_delivery|delivered|cancelled)$"
    ),
    paid: Optional[bool] = Query(default=None),
    fmt: Literal["csv", "pdf"] = Query(default="csv", alias="format"),
    repo: OrderRepository = Depends(get_order_repository),
    settings_repo: SettingsRepository = Depends(get_settings_repository),
    pdf: PdfClient = Depends(get_pdf_client),
    _admin: User = Depends(require_admin),
):
    orders = await _fetch_all_orders(repo, status_, from_, to_, paid)
    orders.sort(key=lambda o: (o.date, o.customer_name))
    if from_ and to_:
        period = f"{from_.isoformat()}_a_{to_.isoformat()}"
    else:
        period = "todos"
    if fmt == "csv":
        return _csv_response(_orders_csv_rows(orders), f"pedidos_{period}.csv")
    settings = await GetSettings(settings_repo).execute()
    payload = {
        "period_label": period,
        "business_name": settings.business_name or "",
        "footer_text": settings.footer_text or "",
        "orders": [
            {
                "id": o.id or "",
                "cliente": o.customer_name,
                "fecha": o.date.isoformat(),
                "items": len(o.items),
                "total_cents": decimal_to_cents(o.total),
                "estado": o.status,
                "paid": o.paid,
                "metodo": o.payment_method,
            }
            for o in orders
        ],
    }
    pdf_bytes = await asyncio.to_thread(pdf.render_orders_export, payload)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="pedidos_{period}.pdf"'},
    )


@router.get("/{order_id}", response_model=OrderDetailResponse)
async def get_order(
    order_id: str,
    repo: OrderRepository = Depends(get_order_repository),
    invoice_repo=Depends(get_invoice_repository),
    current_user: User = Depends(require_admin),
):
    order = await repo.get_full(order_id)
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Pedido no encontrado"
        )
    invoice = await invoice_repo.get_by_order(order.id)
    return _detail_response(order, order.whatsapp_sent_at, invoice)


@router.patch("/{order_id}", response_model=OrderDetailResponse)
async def update_order(
    order_id: str,
    payload: OrderUpdate,
    order_repo: OrderRepository = Depends(get_order_repository),
    customer_repo: CustomerRepository = Depends(get_customer_repository),
    product_repo: ProductRepository = Depends(get_product_repository),
    ingredient_repo: SQLIngredientRepository = Depends(get_ingredient_repository),
    settings_repo: SettingsRepository = Depends(get_settings_repository),
    _admin: User = Depends(require_admin),
):
    existing = await order_repo.get_full(order_id)
    if existing is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Pedido no encontrado"
        )
    if existing.status != OrderStatus.NEW:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Solo se puede editar un pedido en estado nuevo",
        )
    provided = payload.model_dump(exclude_unset=True)
    settings = await GetSettings(settings_repo).execute()
    try:
        ingredients_by_id = await _load_ingredients(ingredient_repo)
        customer_id = provided.get("customer_id", existing.customer_id)
        customer = await customer_repo.get(customer_id)
        if customer is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Cliente no encontrado"
            )
        margin = provided.get("margin_pct", existing.margin_pct)
        if "items" in provided:
            assert payload.items is not None
            products = await _load_products(
                product_repo, [i.product_id for i in payload.items]
            )
            items, snapshots = _price_items(
                products, ingredients_by_id, settings, payload.items, margin
            )
        elif "margin_pct" in provided:
            products = await _load_products(
                product_repo, [item.product_id for item in existing.items]
            )
            inputs = [
                OrderItemInput(
                    product_id=item.product_id,
                    variant_id=item.variant_id,
                    qty=item.qty,
                    portions=item.portions,
                    note=item.note,
                )
                for item in existing.items
            ]
            items, snapshots = _price_items(
                products, ingredients_by_id, settings, inputs, margin
            )
        else:
            items = list(existing.items)
            snapshots = dict(existing.snapshots)
    except UnitConversionError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)
        )

    order = P6Order(
        customer_id=customer.id or "",
        customer_name=customer.name,
        customer_phone=customer.phone,
        date=provided.get("date", existing.date),
        status=existing.status,
        margin_pct=margin,
        id=existing.id,
        created_at=existing.created_at,
        updated_at=existing.updated_at,
        whatsapp_sent_at=existing.whatsapp_sent_at,
        items=tuple(items),
        snapshots=snapshots,
    )
    try:
        saved = await order_repo.update_full(order)
    except OrderNotEditableError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
    if saved is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Pedido no encontrado"
        )
    return _detail_response(saved, saved.whatsapp_sent_at)


@router.patch("/{order_id}/status", response_model=OrderDetailResponse)
async def patch_order_status(
    order_id: str,
    payload: OrderStatusPatch,
    order_repo: SQLOrderRepository = Depends(get_order_repository),
    ingredient_repo: SQLIngredientRepository = Depends(get_ingredient_repository),
    _admin: User = Depends(require_admin),
):
    order = await order_repo.get_full(order_id)
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Pedido no encontrado"
        )
    try:
        return await _apply_status(order, payload.status, order_repo, ingredient_repo)
    except InvalidStatusTransitionError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e))


async def _apply_status(
    order: P6Order,
    target: str,
    order_repo: SQLOrderRepository,
    ingredient_repo: SQLIngredientRepository,
):
    try:
        updated = await TransitionOrderStatus(
            order_repo, SQLDeliveryLinkRepository(order_repo.session)
        ).execute(order.id, target)
    except InsufficientOrderStockError as e:
        return await _insufficient_stock_response(e, ingredient_repo)
    return _detail_response(updated, updated.whatsapp_sent_at)


async def _insufficient_stock_response(
    e: InsufficientOrderStockError,
    ingredient_repo: SQLIngredientRepository,
) -> JSONResponse:
    details: List[InsufficientStockItem] = []
    for ingredient_id, faltante in e.shortage.items():
        row = await ingredient_repo.get(ingredient_id)
        available = e.available.get(ingredient_id, Decimal("0"))
        required = e.required.get(ingredient_id, available + faltante)
        details.append(
            InsufficientStockItem(
                ingredient_id=ingredient_id,
                ingredient_name=(
                    row.name if row is not None else "insumo borrado"
                ),
                available=available,
                required=required,
            )
        )
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={
            "error": "Stock insuficiente para confirmar el pedido",
            "insufficient_stock": [
                {
                    "ingredient_id": d.ingredient_id,
                    "ingredient_name": d.ingredient_name,
                    "available": str(d.available),
                    "required": str(d.required),
                }
                for d in details
            ],
        },
    )


def _receipt_http_error(exc: ReceiptVerificationError) -> HTTPException:
    status_code = (
        http_status.HTTP_404_NOT_FOUND
        if exc.code == "receipt_not_found"
        else http_status.HTTP_409_CONFLICT
    )
    return HTTPException(status_code=status_code, detail=exc.code)


@router.post("/{order_id}/whatsapp-link", response_model=WhatsAppLinkResponse)
async def whatsapp_link(
    order_id: str,
    repo: OrderRepository = Depends(get_order_repository),
    _admin: User = Depends(require_admin),
):
    order = await repo.get_full(order_id)
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Pedido no encontrado"
        )
    message = _whatsapp_message(order)
    digits = "".join(ch for ch in (order.customer_phone or "") if ch.isdigit())
    if not digits:
        raise HTTPException(
            status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="phone_required",
        )
    url = f"https://wa.me/{digits}?text={quote(message)}"
    now = datetime.datetime.now(datetime.timezone.utc)
    await repo.mark_whatsapp_sent(order, now)
    return WhatsAppLinkResponse(url=url, message=message)


@router.post(
    "/{id}/receipt",
    response_model=OrderDetailSchema,
    status_code=status.HTTP_201_CREATED,
)
async def upload_order_receipt(
    id: str,
    file: UploadFile = File(...),
    repo: SQLOrderRepository = Depends(get_order_repository),
    user: User = Depends(get_current_user),
):
    order = await _get_own_order(repo, id, user)
    # Lectura acotada: se lee por chunks de 1MB y se corta al superar el cap.
    # Sin esto, `file.read()` descarga el archivo completo a memoria ANTES de
    # validar el tamaño, y un cliente podria agotar memoria con un upload
    # gigante (Starlette no limita el body por defecto).
    data = bytearray()
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        data.extend(chunk)
        if len(data) > MAX_RECEIPT_BYTES:
            break
    data = bytes(data)
    store = SQLReceiptVerificationStore(repo.session)
    try:
        updated = await UploadReceipt(
            store,
            validate=validate_receipt,
            write_file=write_receipt_file,
            delete_file=delete_receipt_file,
        ).execute(order, data)
    except ReceiptValidationError as exc:
        return JSONResponse(
            status_code=http_status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"code": exc.code, "detail": exc.detail},
        )
    except ReceiptVerificationError as exc:
        raise _receipt_http_error(exc)
    return _order_detail_schema(updated)


@router.get("/{id}/receipt")
async def download_order_receipt(
    id: str,
    repo: SQLOrderRepository = Depends(get_order_repository),
    user: User = Depends(get_current_user),
):
    order = await _get_own_order(repo, id, user)
    if order.receipt_file is None or order.receipt_deleted_at is not None:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail="receipt_not_found",
        )
    try:
        data = read_receipt_file(id, order.receipt_file)
    except (FileNotFoundError, ValueError):
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail="receipt_not_found",
        )
    if user.role == UserRole.ADMIN and order.receipt_viewed_at is None:
        await repo.mark_receipt_viewed(id, datetime.datetime.now(datetime.UTC))
    return Response(
        content=data,
        media_type=order.receipt_content_type or "application/octet-stream",
        headers={"Content-Disposition": "inline"},
    )


@router.post("/{order_id}/receipt/confirm", response_model=OrderDetailResponse)
async def confirm_order_receipt(
    order_id: str,
    order_repo: SQLOrderRepository = Depends(get_order_repository),
    ingredient_repo: SQLIngredientRepository = Depends(get_ingredient_repository),
    _admin: User = Depends(require_admin),
):
    store = SQLReceiptVerificationStore(order_repo.session)
    try:
        await ConfirmReceipt(store).execute(order_id)
    except ReceiptVerificationError as exc:
        raise _receipt_http_error(exc)
    except InsufficientOrderStockError as e:
        return await _insufficient_stock_response(e, ingredient_repo)
    order = await order_repo.get_full(order_id)
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Pedido no encontrado"
        )
    return _detail_response(order, order.whatsapp_sent_at)


@router.post("/{order_id}/receipt/reject", response_model=OrderDetailResponse)
async def reject_order_receipt(
    order_id: str,
    order_repo: SQLOrderRepository = Depends(get_order_repository),
    _admin: User = Depends(require_admin),
):
    store = SQLReceiptVerificationStore(order_repo.session)
    try:
        await RejectReceipt(
            store, SQLDeliveryLinkRepository(order_repo.session)
        ).execute(order_id)
    except ReceiptVerificationError as exc:
        raise _receipt_http_error(exc)
    order = await order_repo.get_full(order_id)
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Pedido no encontrado"
        )
    return _detail_response(order, order.whatsapp_sent_at)


@router.delete("/{order_id}/receipt", status_code=status.HTTP_204_NO_CONTENT)
async def delete_order_receipt(
    order_id: str,
    repo: SQLOrderRepository = Depends(get_order_repository),
    _admin: User = Depends(require_admin),
):
    order = await repo.get(order_id)
    if order is None:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail="receipt_not_found",
        )
    store = SQLReceiptVerificationStore(repo.session)
    try:
        await DeleteReceipt(store, delete_file=delete_receipt_file).execute(order)
    except ReceiptVerificationError as exc:
        raise _receipt_http_error(exc)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
