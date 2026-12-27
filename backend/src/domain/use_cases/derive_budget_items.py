from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

from domain.budget_pricing import unit_product_cost
from domain.budgets import BudgetItemInput, CalculationMode, derive_budget_items
from domain.models import BusinessSettings, Ingredient, Product, Variant
from domain.repositories import IngredientRepository, ProductRepository
from domain.variants import (
    VariantError,
    resolve_variant,
    variant_error_message,
    with_variant,
)


class UnknownProductError(LookupError):

    def __init__(self, product_id: str):
        super().__init__(f"Producto desconocido o eliminado: {product_id}")
        self.product_id = product_id


class BudgetVariantError(ValueError):
    """A budget line asks for a flavor the product can't sell; Spanish message."""


def resolve_budget_variant(
    product: Product, variant_id: Optional[str]
) -> Optional[Variant]:
    try:
        return resolve_variant(product, variant_id)
    except VariantError as error:
        raise BudgetVariantError(
            variant_error_message(error.code, product, variant_id)
        ) from error


@dataclass(frozen=True)
class BudgetItemDraft:

    product_id: str
    qty: int
    price_override: Optional[Decimal] = None
    variant_id: Optional[str] = None


async def load_products(
    repo: ProductRepository, product_ids: List[str]
) -> Dict[str, Product]:
    by_id: Dict[str, Product] = {}
    for product_id in dict.fromkeys(product_ids):
        product = await repo.get(product_id)
        if product is None:
            raise UnknownProductError(product_id)
        by_id[product_id] = product
    return by_id


async def load_ingredients(repo: IngredientRepository) -> Dict[str, Ingredient]:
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


class DeriveBudgetItems:

    def __init__(
        self, product_repo: ProductRepository, ingredient_repo: IngredientRepository
    ):
        self._product_repo = product_repo
        self._ingredient_repo = ingredient_repo

    async def execute(
        self,
        settings: BusinessSettings,
        drafts: List[BudgetItemDraft],
        margin_override: Optional[Decimal],
        mode: CalculationMode,
    ) -> Tuple[list, Decimal]:
        products = await load_products(
            self._product_repo, [d.product_id for d in drafts]
        )
        ingredients_by_id = await load_ingredients(self._ingredient_repo)
        margin_applied = (
            margin_override if margin_override is not None else settings.margin_pct
        )
        inputs = []
        for entry in drafts:
            listed = products[entry.product_id]
            variant = resolve_budget_variant(listed, entry.variant_id)
            unit_cost = unit_product_cost(
                with_variant(listed, variant), ingredients_by_id, settings
            )
            override = (
                entry.price_override
                if entry.price_override is not None and mode == CalculationMode.MANUAL
                else None
            )
            inputs.append(
                BudgetItemInput(
                    product_id=entry.product_id,
                    product_name=listed.name,
                    qty=entry.qty,
                    unit_cost=unit_cost,
                    price_override=override,
                    tags=tuple(listed.tags),
                    variant_id=variant.id if variant else None,
                    variant_name=variant.name if variant else None,
                )
            )
        items, _totals = derive_budget_items(tuple(inputs), margin_applied)
        return list(items), margin_applied
