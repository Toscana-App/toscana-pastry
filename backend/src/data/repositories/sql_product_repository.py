from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from data.accent import build_search_pattern
from data.models import (
    IngredientORM,
    ProductORM,
    ProductVariantORM,
    RecipeItemORM,
    VariantRecipeItemORM,
)
from domain.allergens import Allergen
from domain.models import Product, RecipeItem, Variant
from domain.repositories import ProductRepository
from domain.use_cases.product_assembly import ProductValidationError


def _item_to_domain(orm: RecipeItemORM) -> RecipeItem:
    return RecipeItem(
        ingredient_id=orm.ingredient_id,
        qty=Decimal(orm.qty),
        unit=orm.unit,
        id=orm.id,
    )


def _variant_to_domain(orm: ProductVariantORM) -> Variant:
    return Variant(
        name=orm.name,
        extras=tuple(_item_to_domain(item) for item in orm.extras),
        available=orm.available,
        position=orm.position,
        id=orm.id,
    )


def _extras_orm(variant: Variant) -> list[VariantRecipeItemORM]:
    return [
        VariantRecipeItemORM(
            id=item.id,
            ingredient_id=item.ingredient_id,
            qty=str(item.qty),
            unit=item.unit,
            position=index,
        )
        for index, item in enumerate(variant.extras)
    ]


def _recipe_orm(product: Product) -> list[RecipeItemORM]:
    return [
        RecipeItemORM(
            id=item.id,
            ingredient_id=item.ingredient_id,
            qty=str(item.qty),
            unit=item.unit,
            position=index,
        )
        for index, item in enumerate(product.recipe)
    ]


def _tags_from() -> Any:
    return func.jsonb_array_elements_text(ProductORM.tags).table_valued("value")


def _tag_match(tag: str) -> Any:
    column = _tags_from()
    return (
        select(1)
        .select_from(column)
        .where(func.lower(column.c.value) == tag.strip().lower())
        .correlate(ProductORM)
        .exists()
    )


def _allergen_exclusion(allergens: Sequence[Allergen]) -> list:
    """Reviewed products that contain none of ``allergens`` (S3, decision 3).

    An unreviewed product is hidden under any allergen filter: nobody has
    confirmed what it lacks.
    """
    column = func.jsonb_array_elements_text(ProductORM.allergens).table_valued("value")
    contains = (
        select(1)
        .select_from(column)
        .where(column.c.value.in_([allergen.value for allergen in allergens]))
        .correlate(ProductORM)
        .exists()
    )
    return [ProductORM.allergens_reviewed.is_(True), ~contains]


def _to_domain(orm: ProductORM) -> Product:
    return Product(
        name=orm.name,
        category=orm.category,
        recipe=tuple(_item_to_domain(item) for item in orm.recipe_items),
        description=orm.description,
        prep_time_min=orm.prep_time_min,
        servings=orm.servings,
        difficulty=orm.difficulty,
        available=orm.available,
        image_key=orm.image_key,
        image_placeholder=orm.image_placeholder,
        tags=tuple(orm.tags),
        allergens=tuple(orm.allergens or ()),
        allergens_reviewed=bool(orm.allergens_reviewed),
        id=orm.id,
        deleted_at=orm.deleted_at,
        variants=tuple(_variant_to_domain(variant) for variant in orm.variants),
    )


def _not_deleted():
    return [ProductORM.deleted_at.is_(None)]


def _listed(published_only: bool) -> list:
    filters: list = _not_deleted()
    if published_only:
        filters.append(ProductORM.available.is_(True))
    return filters


class SQLProductRepository(ProductRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def list(
        self,
        q: str | None,
        category: str | None,
        page: int,
        page_size: int,
        tags: list[str] | None = None,
        exclude_allergens: Sequence[Allergen] = (),
    ) -> tuple[list[Product], int]:
        filters: list = _not_deleted()
        if q is not None:
            filters.append(
                func.accent_fold(ProductORM.name).like(
                    build_search_pattern(q), escape="\\"
                )
            )
        if category:
            filters.append(ProductORM.category == category)
        if tags:
            for tag in tags:
                filters.append(_tag_match(tag))
        if exclude_allergens:
            filters.extend(_allergen_exclusion(exclude_allergens))
        total = (
            await self.session.execute(
                select(func.count()).select_from(ProductORM).where(*filters)
            )
        ).scalar_one()
        rows = (
            (
                await self.session.execute(
                    select(ProductORM)
                    .where(*filters)
                    .order_by(func.lower(ProductORM.name))
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            )
            .scalars()
            .all()
        )
        return [_to_domain(orm) for orm in rows], total

    async def get(self, product_id: str) -> Product | None:
        result = await self.session.execute(
            select(ProductORM).where(
                ProductORM.id == product_id,
                *(_not_deleted()),
            )
        )
        orm = result.scalars().first()
        return _to_domain(orm) if orm else None

    async def _lock_live_ingredients(self, ingredient_ids: set[str]) -> None:
        """Hold the recipe's ingredients FOR SHARE until this transaction ends.

        A concurrent ingredient delete locks the row FOR UPDATE, so it either
        waits for this write and then sees the recipe, or commits first and
        the ingredient is missing here.
        """
        if not ingredient_ids:
            return
        live = set(
            (
                await self.session.execute(
                    select(IngredientORM.id)
                    .where(
                        IngredientORM.id.in_(ingredient_ids),
                        IngredientORM.deleted_at.is_(None),
                    )
                    .order_by(IngredientORM.id)
                    .with_for_update(read=True)
                )
            ).scalars()
        )
        missing = sorted(ingredient_ids - live)
        if missing:
            raise ProductValidationError(
                f"Insumo desconocido en la receta: {missing[0]}"
            )

    async def create(self, product: Product) -> Product:
        orm = ProductORM(
            id=product.id,
            name=product.name,
            category=product.category,
            description=product.description,
            prep_time_min=product.prep_time_min,
            servings=product.servings,
            difficulty=product.difficulty,
            available=product.available,
            image_key=product.image_key,
            image_placeholder=product.image_placeholder,
            tags=list(product.tags),
            allergens=[a.value for a in product.allergens],
            allergens_reviewed=product.allergens_reviewed,
        )
        orm.recipe_items = _recipe_orm(product)
        try:
            await self._lock_live_ingredients(product.ingredient_ids())
            self.session.add(orm)
            await self.session.flush()
            await self._save_variants(orm, product, live=[])
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return product

    async def update(self, product: Product) -> Product | None:
        result = await self.session.execute(
            select(ProductORM).where(
                ProductORM.id == product.id,
                *(_not_deleted()),
            )
        )
        orm = result.scalars().first()
        if orm is None:
            return None
        live = list(orm.variants)
        # Lines already in the recipe keep working even if their ingredient was
        # deleted before this guard existed; only new ingredients must be live.
        kept = {item.ingredient_id for item in orm.recipe_items}
        for variant in live:
            kept.update(item.ingredient_id for item in variant.extras)
        try:
            await self._lock_live_ingredients(product.ingredient_ids() - kept)
            orm.name = product.name
            orm.category = product.category
            orm.description = product.description
            orm.prep_time_min = product.prep_time_min
            orm.servings = product.servings
            orm.difficulty = product.difficulty
            orm.available = product.available
            orm.image_key = product.image_key
            orm.image_placeholder = product.image_placeholder
            orm.tags = list(product.tags)
            orm.allergens = [a.value for a in product.allergens]
            orm.allergens_reviewed = product.allergens_reviewed
            orm.recipe_items = _recipe_orm(product)
            await self._save_variants(orm, product, live=live)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return product

    async def _save_variants(
        self,
        product_orm: ProductORM,
        product: Product,
        live: list[ProductVariantORM],
    ) -> None:
        """Make the product's live variants match ``product.variants``.

        Variants missing from the product are soft-deleted (orders and budgets
        keep their copied name), the rest are upserted by id and their extras
        replaced. Deletes and temporary names are flushed first so a save that
        swaps two names never trips the unique live-name index.
        """
        wanted = {variant.id: variant for variant in product.variants}
        current = {orm.id: orm for orm in live}
        now = datetime.now(UTC)
        for orm in live:
            if orm.id not in wanted:
                orm.deleted_at = now
        renamed = [
            orm for orm in live if orm.id in wanted and orm.name != wanted[orm.id].name
        ]
        for orm in renamed:
            orm.name = f"~{orm.id}"[:40]
        await self.session.flush()
        for position, variant in enumerate(product.variants):
            orm = current.get(variant.id)
            if orm is None:
                orm = ProductVariantORM(id=variant.id, product_id=product.id)
                self.session.add(orm)
            orm.name = variant.name
            orm.available = variant.available
            orm.position = position
            orm.extras = _extras_orm(variant)
        await self.session.flush()
        self.session.expire(product_orm, ["variants"])

    async def soft_delete(self, product_id: str) -> Product | None:
        result = await self.session.execute(
            select(ProductORM).where(
                ProductORM.id == product_id,
                *(_not_deleted()),
            )
        )
        orm = result.scalars().first()
        if orm is None:
            return None
        orm.deleted_at = datetime.now(UTC)
        await self.session.commit()
        return _to_domain(orm)

    async def count_orders(self, product_id: str) -> int:
        return 0

    async def variant_names(self) -> list[str]:
        result = await self.session.execute(
            select(func.min(ProductVariantORM.name))
            .join(ProductORM, ProductVariantORM.product_id == ProductORM.id)
            .where(
                ProductVariantORM.deleted_at.is_(None),
                *_not_deleted(),
            )
            .group_by(func.lower(ProductVariantORM.name))
            .order_by(func.lower(ProductVariantORM.name))
        )
        return [row[0] for row in result.all()]

    async def distinct_categories(self) -> list[str]:
        result = await self.session.execute(
            select(ProductORM.category)
            .where(*_not_deleted())
            .group_by(ProductORM.category)
            .order_by(func.lower(ProductORM.category))
        )
        return [row[0] for row in result.all()]

    async def category_counts(
        self, published_only: bool = False
    ) -> list[tuple[str, int]]:
        result = await self.session.execute(
            select(ProductORM.category, func.count())
            .where(*_listed(published_only))
            .group_by(ProductORM.category)
            .order_by(func.lower(ProductORM.category))
        )
        return [(row[0], row[1]) for row in result.all()]

    async def tag_counts(self, published_only: bool = False) -> list[tuple[str, int]]:
        # The tag filter ignores case (_tag_match), so "Vegano" and "vegano"
        # are one tag: one row for all its spellings, counting each product once.
        column = _tags_from()
        key = func.lower(column.c.value)
        result = await self.session.execute(
            select(
                func.min(column.c.value),
                func.count(func.distinct(ProductORM.id)),
            )
            .select_from(ProductORM)
            .join(column, true())
            .where(*_listed(published_only))
            .group_by(key)
        )
        return [(row[0], row[1]) for row in result.all()]
