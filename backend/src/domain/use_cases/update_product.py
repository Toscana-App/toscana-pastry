from typing import Optional, Sequence

from domain.allergens import Allergen
from domain.models import Product, RecipeItem
from domain.product_price import derive_product_price
from domain.repositories import (
    IngredientRepository,
    ProductRepository,
    SettingsRepository,
)
from domain.use_cases.get_settings import GetSettings
from domain.use_cases.product_assembly import (
    ProductPublishBlockedError,
    assemble_product,
)
from domain.variants import VariantDraft, with_variant


class UpdateProduct:
    def __init__(
        self,
        products: ProductRepository,
        ingredients: IngredientRepository,
        settings: SettingsRepository,
    ):
        self._products = products
        self._ingredients = ingredients
        self._settings = settings

    async def execute(
        self,
        product_id: str,
        name: Optional[str] = None,
        category: Optional[str] = None,
        description: Optional[str] = None,
        prep_time_min: Optional[int] = None,
        servings: Optional[int] = None,
        difficulty: Optional[str] = None,
        recipe: Optional[Sequence[RecipeItem]] = None,
        available: Optional[bool] = None,
        tags: Optional[Sequence[str]] = None,
        variants: Optional[Sequence[VariantDraft]] = None,
        allergens: Optional[Sequence[Allergen]] = None,
    ) -> Optional[Product]:
        existing = await self._products.get(product_id)
        if existing is None:
            return None
        settings = await GetSettings(self._settings).execute()
        items = recipe if recipe is not None else existing.recipe
        ids = {item.ingredient_id for item in items}
        for extras in (
            [draft.extras for draft in variants]
            if variants is not None
            else [variant.extras for variant in existing.variants]
        ):
            ids.update(item.ingredient_id for item in extras)
        ingredients = await self._ingredients.get_many(list(ids))
        product = assemble_product(
            name=name,
            category=category,
            description=description,
            prep_time_min=prep_time_min,
            servings=servings,
            difficulty=difficulty,
            recipe=recipe,
            existing=existing,
            settings=settings,
            ingredients_by_id={i.id: i for i in ingredients},
            available=available,
            tags=tags,
            variants=variants,
            allergens=allergens,
        )
        if available is True:
            missing = _missing_prices(product, {i.id: i for i in ingredients}, settings)
            if missing:
                raise ProductPublishBlockedError(missing)
        return await self._products.update(product)


def _missing_prices(product: Product, ingredients_by_id: dict, settings) -> list:
    """Unpriced ingredients of the base recipe and of every available variant."""
    sold = [product] + [
        with_variant(product, variant)
        for variant in product.variants
        if variant.available
    ]
    missing: list = []
    for recipe in sold:
        for name in derive_product_price(recipe, ingredients_by_id, settings).missing:
            if name not in missing:
                missing.append(name)
    return missing
