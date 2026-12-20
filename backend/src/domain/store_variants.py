"""Flavors as the store shows them (US-SAB-02).

Each available flavor is priced on its effective recipe (base + extras) with
the audience's price list. A flavor whose price is incomplete is not sold, so
it is left out. Stock for one unit is computed only when asked (store detail).

When no turned-on flavor has a complete price, the turned-off flavors that do
are shown instead, as not sellable, so the store lists the product as
"Sin stock" (PS4). With none of those either, there are no rows.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from domain.models import BusinessSettings, Ingredient, Product, Variant
from domain.order_pricing import check_stock, plan_order_deductions, price_order_item
from domain.pricing_service import derive_audience_price
from domain.product_price import ProductPrice, derive_product_price
from domain.variants import with_variant


@dataclass(frozen=True)
class StoreVariant:
    variant: Variant
    price: Decimal
    product_price: ProductPrice
    in_stock: bool | None = None
    sellable: bool = True


def _has_stock_for_one(
    effective: Product,
    ingredients_by_id: dict[str, Ingredient],
    settings: BusinessSettings,
) -> bool:
    snapshot = price_order_item(
        effective,
        ingredients_by_id,
        settings,
        qty=1,
        portions=effective.servings,
    )
    units = {i.id: i.unit for i in ingredients_by_id.values()}
    stock = {i.id: i.stock_qty for i in ingredients_by_id.values()}
    return not check_stock(plan_order_deductions({effective.id: snapshot}, units), stock)


def price_store_variants(
    product: Product,
    ingredients_by_id: dict[str, Ingredient],
    settings: BusinessSettings,
    audience: str,
    *,
    with_stock: bool = False,
) -> tuple[StoreVariant, ...]:
    """Flavors the store shows, with a complete price, ordered by position.

    The turned-on ones; or, when none of those has a complete price, the
    turned-off ones as not sellable (PS4).
    """
    ordered = sorted(product.variants, key=lambda v: v.position)
    on_sale = _priced(
        [v for v in ordered if v.available],
        product,
        ingredients_by_id,
        settings,
        audience,
        with_stock=with_stock,
    )
    if on_sale:
        return on_sale
    return _priced(
        [v for v in ordered if not v.available],
        product,
        ingredients_by_id,
        settings,
        audience,
        with_stock=with_stock,
    )


def _priced(
    variants: list[Variant],
    product: Product,
    ingredients_by_id: dict[str, Ingredient],
    settings: BusinessSettings,
    audience: str,
    *,
    with_stock: bool,
) -> tuple[StoreVariant, ...]:
    rows: list[StoreVariant] = []
    for variant in variants:
        effective = with_variant(product, variant)
        price = derive_product_price(effective, ingredients_by_id, settings)
        if not price.complete or price.breakdown is None:
            continue
        rows.append(
            StoreVariant(
                variant=variant,
                price=derive_audience_price(
                    price.breakdown.rounded, settings.consumer_markup_pct, audience
                ),
                product_price=price,
                in_stock=_in_stock(
                    variant, effective, ingredients_by_id, settings, with_stock
                ),
                sellable=variant.available,
            )
        )
    return tuple(rows)


def _in_stock(
    variant: Variant,
    effective: Product,
    ingredients_by_id: dict[str, Ingredient],
    settings: BusinessSettings,
    with_stock: bool,
) -> bool | None:
    if not with_stock:
        return None
    if not variant.available:
        return False
    return _has_stock_for_one(effective, ingredients_by_id, settings)


def cheapest(rows: tuple[StoreVariant, ...]) -> StoreVariant:
    """The "desde" flavor: lowest price, first by position on a tie."""
    return min(rows, key=lambda row: row.price)
