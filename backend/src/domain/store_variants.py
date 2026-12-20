"""Flavors as the store shows them (US-SAB-02).

Each available flavor is priced on its effective recipe (base + extras) with
the audience's price list. A flavor whose price is incomplete is not sold, so
it is left out. Stock for one unit is computed only when asked (store detail).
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
    """Available flavors with a complete price, ordered by position."""
    rows: list[StoreVariant] = []
    for variant in sorted(product.variants, key=lambda v: v.position):
        if not variant.available:
            continue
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
                in_stock=(
                    _has_stock_for_one(effective, ingredients_by_id, settings)
                    if with_stock
                    else None
                ),
            )
        )
    return tuple(rows)


def cheapest(rows: tuple[StoreVariant, ...]) -> StoreVariant:
    """The "desde" flavor: lowest price, first by position on a tie."""
    return min(rows, key=lambda row: row.price)
