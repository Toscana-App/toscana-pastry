from typing import Dict, List, Optional, Sequence

from domain.models import BusinessSettings, Ingredient, Product, RecipeItem, Variant
from domain.pricing import calculate_price
from domain.tags import (
    FORBIDDEN_CATEGORY_MESSAGE,
    FORBIDDEN_DESCRIPTION_MESSAGE,
    FORBIDDEN_NAME_MESSAGE,
    FORBIDDEN_TAG_MESSAGE,
    FORBIDDEN_VARIANT_NAME_MESSAGE,
    is_new_forbidden_text,
    new_forbidden_tags,
)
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
) -> Product:
    _check_gluten_free_claims(name, description, tags, category, variants, existing)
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


def _check_gluten_free_claims(
    name: Optional[str],
    description: Optional[str],
    tags: Optional[Sequence[str]],
    category: Optional[str],
    variants: Optional[Sequence[VariantDraft]],
    existing: Optional[Product],
) -> None:
    """Toscana has no "Sin TACC" certification: nothing new may promise it.

    What was saved before this rule stays (tags are hidden in the store), so
    the product can still be edited.
    """
    if tags is not None and new_forbidden_tags(
        tags, existing.tags if existing is not None else ()
    ):
        raise ProductValidationError(FORBIDDEN_TAG_MESSAGE)
    if is_new_forbidden_text(name, existing.name if existing is not None else None):
        raise ProductValidationError(FORBIDDEN_NAME_MESSAGE)
    if is_new_forbidden_text(
        description, existing.description if existing is not None else None
    ):
        raise ProductValidationError(FORBIDDEN_DESCRIPTION_MESSAGE)
    if is_new_forbidden_text(
        category, existing.category if existing is not None else None
    ):
        raise ProductValidationError(FORBIDDEN_CATEGORY_MESSAGE)
    if variants is not None:
        old_names = (
            {v.id: v.name for v in existing.variants} if existing is not None else {}
        )
        for draft in variants:
            if is_new_forbidden_text(draft.name, old_names.get(draft.id)):
                raise ProductValidationError(FORBIDDEN_VARIANT_NAME_MESSAGE)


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
