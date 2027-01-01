from typing import Dict, List, Optional, Sequence

from domain.allergens import Allergen, ForbiddenTagError, is_forbidden_tag
from domain.models import BusinessSettings, Ingredient, Product, RecipeItem, Variant
from domain.pricing import calculate_price
from domain.variants import VariantDraft


class ProductValidationError(ValueError):
    pass


class ProductPublishBlockedError(ValueError):
    def __init__(self, missing: List[str]):
        self.missing = missing
        super().__init__("producto incompleto: no se puede publicar")


def assemble_product(
    name: Optional[str],
    category: Optional[str],
    description: Optional[str],
    prep_time_min: Optional[int],
    servings: Optional[int],
    difficulty: Optional[str],
    recipe: Optional[Sequence[RecipeItem]],
    existing: Optional[Product],
    settings: BusinessSettings,
    ingredients_by_id: Dict[str, Ingredient],
    available: Optional[bool] = None,
    image_key: Optional[str] = None,
    tags: Optional[Sequence[str]] = None,
    variants: Optional[Sequence[VariantDraft]] = None,
    allergens: Optional[Sequence[Allergen]] = None,
) -> Product:
    # Decision 8 (US-RES-01): new tags cannot promise absence. Only what is
    # being saved is checked, so a product the migration missed stays editable.
    if tags is not None and any(is_forbidden_tag(tag) for tag in tags):
        raise ProductValidationError(str(ForbiddenTagError()))
    if existing is None:
        name = name or ""
        category = category or ""
        description = description or ""
        prep_time_min = (
            settings.default_prep_minutes if prep_time_min is None else prep_time_min
        )
        servings = settings.default_servings if servings is None else servings
        difficulty = settings.default_difficulty if difficulty is None else difficulty
        available = False
        image_key = None
        image_placeholder = None
        resolved_tags: Sequence[str] = tags if tags is not None else ()
        # A new product starts unreviewed (S2): only the admin's save of the
        # allergen section marks it.
        resolved_allergens: Sequence[Allergen] = ()
        reviewed = False
    else:
        name = name if name is not None else existing.name
        category = category if category is not None else existing.category
        description = description if description is not None else existing.description
        prep_time_min = (
            prep_time_min if prep_time_min is not None else existing.prep_time_min
        )
        servings = servings if servings is not None else existing.servings
        difficulty = difficulty if difficulty is not None else existing.difficulty
        available = available if available is not None else existing.available
        image_key = image_key if image_key is not None else existing.image_key
        image_placeholder = existing.image_placeholder
        resolved_tags = tags if tags is not None else existing.tags
        resolved_allergens = allergens if allergens is not None else existing.allergens
        reviewed = allergens is not None or existing.allergens_reviewed

    if recipe is not None:
        recipe_items: List[RecipeItem] = list(recipe)
        line_items: List[tuple] = []
        for item in recipe_items:
            ingredient = ingredients_by_id.get(item.ingredient_id)
            if ingredient is None:
                raise ProductValidationError(
                    f"Insumo desconocido en la receta: {item.ingredient_id}"
                )
            line_items.append(
                (item.qty, item.unit, ingredient.price_per_unit, ingredient.unit)
            )
    else:
        recipe_items = list(existing.recipe) if existing is not None else []
        line_items = [
            (
                item.qty,
                item.unit,
                ingredients_by_id[item.ingredient_id].price_per_unit,
                ingredients_by_id[item.ingredient_id].unit,
            )
            for item in recipe_items
            if item.ingredient_id in ingredients_by_id
        ]

    if variants is not None:
        _check_variant_drafts(variants, existing, ingredients_by_id)

    try:
        resolved_variants = (
            _build_variants(variants)
            if variants is not None
            else (existing.variants if existing is not None else ())
        )
        product = Product(
            name=name,
            category=category,
            recipe=tuple(recipe_items),
            description=description,
            prep_time_min=prep_time_min,
            servings=servings,
            difficulty=difficulty,
            available=available,
            image_key=image_key,
            image_placeholder=image_placeholder,
            tags=tuple(resolved_tags),
            variants=resolved_variants,
            allergens=tuple(resolved_allergens),
            allergens_reviewed=reviewed,
            **(
                {"id": existing.id, "deleted_at": existing.deleted_at}
                if existing
                else {}
            ),
        )
        calculate_price(line_items, product.prep_time_min, settings.to_pricing())
        if variants is not None:
            for variant in product.variants:
                calculate_price(
                    line_items + _line_items(variant.extras, ingredients_by_id),
                    product.prep_time_min,
                    settings.to_pricing(),
                )
    except ValueError as e:
        raise ProductValidationError(str(e)) from e
    return product


def _line_items(
    items: Sequence[RecipeItem], ingredients_by_id: Dict[str, Ingredient]
) -> List[tuple]:
    return [
        (
            item.qty,
            item.unit,
            ingredients_by_id[item.ingredient_id].price_per_unit,
            ingredients_by_id[item.ingredient_id].unit,
        )
        for item in items
    ]


def _check_variant_drafts(
    drafts: Sequence[VariantDraft],
    existing: Optional[Product],
    ingredients_by_id: Dict[str, Ingredient],
) -> None:
    """Ids must name the product's own variants and extras known ingredients."""
    own_ids = {v.id for v in existing.variants} if existing is not None else set()
    seen_ids: set = set()
    for draft in drafts:
        if draft.id is not None:
            if draft.id not in own_ids:
                raise ProductValidationError(f"Sabor desconocido: {draft.id}")
            if draft.id in seen_ids:
                raise ProductValidationError(f"sabor repetido: {draft.id}")
            seen_ids.add(draft.id)
        for item in draft.extras:
            if item.ingredient_id not in ingredients_by_id:
                raise ProductValidationError(
                    f"Insumo desconocido en la receta: {item.ingredient_id}"
                )


def _build_variants(drafts: Sequence[VariantDraft]) -> tuple:
    return tuple(
        Variant(
            name=draft.name,
            extras=tuple(draft.extras),
            available=draft.available,
            position=position,
            **({"id": draft.id} if draft.id is not None else {}),
        )
        for position, draft in enumerate(drafts)
    )
