import datetime

from fastapi import APIRouter, Depends, HTTPException, status

from api.v1.cart.dependencies import get_cart_repository
from api.v1.cart.schemas import (
    CartBatchCreate,
    CartCouponOut,
    CartItemCreate,
    CartItemOut,
    CartResponse,
    CouponApply,
)
from api.v1.coupons.dependencies import get_coupon_repository
from api.v1.dependencies import require_role
from api.v1.ingredients.dependencies import get_ingredient_repository
from api.v1.money import money_str
from api.v1.products.dependencies import get_product_repository
from api.v1.settings.dependencies import get_settings_repository
from data.repositories.sql_cart_repository import CartLineRow, SQLCartRepository
from data.repositories.sql_coupon_repository import SQLCouponRepository
from domain.cart import (
    MAX_CART_LINES,
    MAX_QTY,
    CartLine,
    cart_totals,
    validate_coupon_for_cart,
)
from domain.coupon import Coupon
from domain.models import Product, User, UserRole
from domain.order_pricing import (
    check_stock,
    plan_order_deductions,
    price_order_item,
)
from domain.orders import OrderItemSnapshot
from domain.pricing_service import derive_audience_price, resolve_audience
from domain.product_price import derive_product_price
from domain.repositories import IngredientRepository, ProductRepository
from domain.use_cases import GetSettings
from domain.variants import VariantError, resolve_variant, with_variant

router = APIRouter(prefix="/cart", tags=["cart"])

_CART_GUARD = require_role(UserRole.CUSTOMER, UserRole.NEGOCIO)


def _flagged_item(
    line: CartLineRow, name: str, variant_name: str | None, issue: str
) -> CartItemOut:
    """Line shown but not chargeable: available=False, total 0."""
    return CartItemOut(
        line_id=line.line_id,
        product_id=line.product_id,
        variant_id=line.variant_id,
        variant_name=variant_name,
        name=name,
        unit_price="0",
        qty=line.qty,
        total="0",
        available=False,
        issue=issue,
    )


def _variant_name(product: Product, variant_id: str | None) -> str | None:
    """Name of the line's flavor, also when it is turned off; None if deleted."""
    return next(
        (variant.name for variant in product.variants if variant.id == variant_id),
        None,
    )


def _coupon_out(coupon: Coupon) -> CartCouponOut:
    return CartCouponOut(
        code=coupon.code,
        type=coupon.type,
        value=str(coupon.value),
    )


async def _ingredients_of(ingredient_repo, products) -> dict:
    ids = {i for product in products for i in product.ingredient_ids()}
    if not ids:
        return {}
    return {
        ingredient.id: ingredient
        for ingredient in await ingredient_repo.get_many(list(ids))
    }


async def _build_cart(
    cart_repo: SQLCartRepository,
    product_repo: ProductRepository,
    ingredient_repo: IngredientRepository,
    settings_repo,
    coupon_repo: SQLCouponRepository,
    user: User,
) -> CartResponse:
    audience = resolve_audience(user.role, None)
    settings = await GetSettings(settings_repo).execute()
    lines_state, coupon_code = await cart_repo.get_state(user.id)

    products: list[tuple] = []
    orphan_ids: list[str] = []
    for line in lines_state:
        product = await product_repo.get(line.product_id)
        if product is None:
            orphan_ids.append(line.product_id)
        else:
            products.append((product, line))
    await cart_repo.delete_lines(user.id, orphan_ids)

    ingredients_by_id = await _ingredients_of(
        ingredient_repo, [product for product, _ in products]
    )
    stock_by_id = {
        ingredient.id: ingredient.stock_qty for ingredient in ingredients_by_id.values()
    }
    stock_units = {
        ingredient.id: ingredient.unit for ingredient in ingredients_by_id.values()
    }

    items: list[CartItemOut] = []
    cart_lines: list[CartLine] = []
    # Stock is checked for all lines together, in cart order: a line that
    # would exceed what the earlier lines leave is marked out_of_stock.
    reserved: dict[str, OrderItemSnapshot] = {}
    for listed, line in products:
        variant_name = _variant_name(listed, line.variant_id)
        try:
            variant = resolve_variant(listed, line.variant_id)
        except VariantError:
            # Flavor deleted or turned off, or a flavor-less line of a product
            # that now has flavors: kept and shown, not chargeable (PS10).
            items.append(
                _flagged_item(line, listed.name, variant_name, "variant_not_available")
            )
            continue
        product = with_variant(listed, variant)
        price = derive_product_price(product, ingredients_by_id, settings)
        if not product.available or not price.complete or price.breakdown is None:
            issue = "variant_not_available" if variant else "product_not_available"
            items.append(_flagged_item(line, listed.name, variant_name, issue))
            continue
        snapshot = price_order_item(
            product,
            ingredients_by_id,
            settings,
            qty=line.qty,
            portions=product.servings,
        )
        with_line = {**reserved, line.line_id: snapshot}
        if check_stock(plan_order_deductions(with_line, stock_units), stock_by_id):
            items.append(_flagged_item(line, listed.name, variant_name, "out_of_stock"))
            continue
        reserved = with_line
        unit_price = derive_audience_price(
            price.breakdown.rounded,
            settings.consumer_markup_pct,
            audience,
        )
        cart_line = CartLine(
            product_id=listed.id,
            product_name=listed.name,
            unit_price=unit_price,
            qty=line.qty,
        )
        cart_lines.append(cart_line)
        items.append(
            CartItemOut(
                line_id=line.line_id,
                product_id=listed.id,
                variant_id=line.variant_id,
                variant_name=variant_name,
                name=listed.name,
                unit_price=money_str(unit_price),
                qty=line.qty,
                total=money_str(cart_line.total),
            )
        )

    coupon: Coupon | None = None
    if coupon_code is not None:
        coupon = await coupon_repo.get_by_code(coupon_code)
        if coupon is not None:
            error_code = validate_coupon_for_cart(
                coupon, datetime.datetime.now(datetime.UTC)
            )
            if error_code is not None:
                coupon = None
                await cart_repo.clear_coupon(user.id)
                await cart_repo.commit()

    totals = cart_totals(cart_lines, coupon, settings.round_step)

    return CartResponse(
        audience=audience,
        items=items,
        subtotal=str(totals.subtotal),
        total=str(totals.final),
        discount_amount=str(totals.discount_amount),
        coupon=_coupon_out(coupon) if coupon is not None else None,
    )


@router.get("", response_model=CartResponse)
async def get_cart(
    cart_repo: SQLCartRepository = Depends(get_cart_repository),
    product_repo: ProductRepository = Depends(get_product_repository),
    ingredient_repo: IngredientRepository = Depends(get_ingredient_repository),
    settings_repo=Depends(get_settings_repository),
    coupon_repo: SQLCouponRepository = Depends(get_coupon_repository),
    current_user: User = Depends(_CART_GUARD),
):
    return await _build_cart(
        cart_repo,
        product_repo,
        ingredient_repo,
        settings_repo,
        coupon_repo,
        current_user,
    )


def _line_error(code: str, variant_id: str | None) -> HTTPException:
    """Portal error for one cart line: the frontend shows which flavor failed."""
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail={"code": code, "variant_id": variant_id},
    )


async def _checked_product(product_repo: ProductRepository, product_id: str) -> Product:
    product = await product_repo.get(product_id)
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Producto no encontrado",
        )
    if not product.available:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="product_not_available",
        )
    return product


def _check_sellable(
    product: Product, variant_id: str | None, ingredients_by_id: dict, settings
) -> None:
    """Raises 422 unless this product + flavor can be charged today."""
    try:
        variant = resolve_variant(product, variant_id)
    except VariantError as error:
        raise _line_error(error.code, variant_id) from error
    price = derive_product_price(
        with_variant(product, variant), ingredients_by_id, settings
    )
    if not price.complete or price.breakdown is None:
        if variant is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="product_not_available",
            )
        raise _line_error("variant_not_available", variant_id)


async def _check_line_limit(
    cart_repo: SQLCartRepository, user_id: str, new_lines: int
) -> None:
    """MAX_CART_LINES counts lines (product + flavor), not products (PS7)."""
    if new_lines and await cart_repo.count_items(user_id) + new_lines > MAX_CART_LINES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Maximo {MAX_CART_LINES} lineas en el carrito",
        )


@router.post("/items", response_model=CartResponse)
async def add_cart_item(
    payload: CartItemCreate,
    cart_repo: SQLCartRepository = Depends(get_cart_repository),
    product_repo: ProductRepository = Depends(get_product_repository),
    ingredient_repo: IngredientRepository = Depends(get_ingredient_repository),
    settings_repo=Depends(get_settings_repository),
    coupon_repo: SQLCouponRepository = Depends(get_coupon_repository),
    current_user: User = Depends(_CART_GUARD),
):
    """Sets the quantity of one line (replaces it, does not add)."""
    product = await _checked_product(product_repo, payload.product_id)
    settings = await GetSettings(settings_repo).execute()
    ingredients_by_id = await _ingredients_of(ingredient_repo, [product])
    _check_sellable(product, payload.variant_id, ingredients_by_id, settings)

    existing = await cart_repo.get_line(
        current_user.id, payload.product_id, payload.variant_id
    )
    await _check_line_limit(cart_repo, current_user.id, 0 if existing else 1)

    await cart_repo.set_qty(
        current_user.id, payload.product_id, payload.variant_id, payload.qty
    )
    await cart_repo.commit()
    return await _build_cart(
        cart_repo,
        product_repo,
        ingredient_repo,
        settings_repo,
        coupon_repo,
        current_user,
    )


@router.post("/items/batch", response_model=CartResponse)
async def add_cart_items_batch(
    payload: CartBatchCreate,
    cart_repo: SQLCartRepository = Depends(get_cart_repository),
    product_repo: ProductRepository = Depends(get_product_repository),
    ingredient_repo: IngredientRepository = Depends(get_ingredient_repository),
    settings_repo=Depends(get_settings_repository),
    coupon_repo: SQLCouponRepository = Depends(get_coupon_repository),
    current_user: User = Depends(_CART_GUARD),
):
    """Adds quantities per flavor of one product (US-SAB-03).

    Same product and flavor adds up; another flavor is another line (PS1).
    All or nothing: every line is checked before anything is written.
    """
    product = await _checked_product(product_repo, payload.product_id)
    settings = await GetSettings(settings_repo).execute()
    ingredients_by_id = await _ingredients_of(ingredient_repo, [product])

    new_lines = 0
    for line in payload.lines:
        _check_sellable(product, line.variant_id, ingredients_by_id, settings)
        existing = await cart_repo.get_line(
            current_user.id, product.id, line.variant_id
        )
        current = existing.qty if existing is not None else 0
        if current + line.qty > MAX_QTY:
            raise _line_error("qty_limit_exceeded", line.variant_id)
        if existing is None:
            new_lines += 1
    await _check_line_limit(cart_repo, current_user.id, new_lines)

    for line in payload.lines:
        await cart_repo.add_qty(current_user.id, product.id, line.variant_id, line.qty)
    await cart_repo.commit()
    return await _build_cart(
        cart_repo,
        product_repo,
        ingredient_repo,
        settings_repo,
        coupon_repo,
        current_user,
    )


@router.delete("/items/{line_id}", response_model=CartResponse)
async def remove_cart_item(
    line_id: str,
    cart_repo: SQLCartRepository = Depends(get_cart_repository),
    product_repo: ProductRepository = Depends(get_product_repository),
    ingredient_repo: IngredientRepository = Depends(get_ingredient_repository),
    settings_repo=Depends(get_settings_repository),
    coupon_repo: SQLCouponRepository = Depends(get_coupon_repository),
    current_user: User = Depends(_CART_GUARD),
):
    """Removes one line (product + flavor). Another user's line is a 404."""
    if not await cart_repo.remove_line(current_user.id, line_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Linea no encontrada en el carrito",
        )
    await cart_repo.commit()
    return await _build_cart(
        cart_repo,
        product_repo,
        ingredient_repo,
        settings_repo,
        coupon_repo,
        current_user,
    )


@router.post("/coupon", response_model=CartResponse)
async def apply_coupon(
    payload: CouponApply,
    cart_repo: SQLCartRepository = Depends(get_cart_repository),
    product_repo: ProductRepository = Depends(get_product_repository),
    ingredient_repo: IngredientRepository = Depends(get_ingredient_repository),
    settings_repo=Depends(get_settings_repository),
    coupon_repo: SQLCouponRepository = Depends(get_coupon_repository),
    current_user: User = Depends(_CART_GUARD),
):
    coupon = await coupon_repo.get_by_code(payload.code)
    if coupon is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="coupon_not_found",
        )
    error_code = validate_coupon_for_cart(coupon, datetime.datetime.now(datetime.UTC))
    if error_code is not None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=error_code,
        )
    await cart_repo.set_coupon_code(current_user.id, coupon.code)
    await cart_repo.commit()
    return await _build_cart(
        cart_repo,
        product_repo,
        ingredient_repo,
        settings_repo,
        coupon_repo,
        current_user,
    )


@router.delete("/coupon", response_model=CartResponse)
async def remove_coupon(
    cart_repo: SQLCartRepository = Depends(get_cart_repository),
    product_repo: ProductRepository = Depends(get_product_repository),
    ingredient_repo: IngredientRepository = Depends(get_ingredient_repository),
    settings_repo=Depends(get_settings_repository),
    coupon_repo: SQLCouponRepository = Depends(get_coupon_repository),
    current_user: User = Depends(_CART_GUARD),
):
    await cart_repo.clear_coupon(current_user.id)
    await cart_repo.commit()
    return await _build_cart(
        cart_repo,
        product_repo,
        ingredient_repo,
        settings_repo,
        coupon_repo,
        current_user,
    )
