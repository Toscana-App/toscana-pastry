
from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from data.accent import build_search_pattern
from data.models import IngredientORM, ProductORM, RecipeItemORM
from domain.models import Product, RecipeItem
from domain.repositories import ProductRepository
from domain.use_cases.product_assembly import ProductValidationError


def _item_to_domain(orm: RecipeItemORM) -> RecipeItem:
    return RecipeItem(
        ingredient_id=orm.ingredient_id,
        qty=Decimal(orm.qty),
        unit=orm.unit,
        id=orm.id,
    )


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
        image_url=orm.image_url,
        tags=tuple(orm.tags),
        id=orm.id,
        deleted_at=orm.deleted_at,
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
        total = (
            await self.session.execute(
                select(func.count())
                .select_from(ProductORM)
                .where(*filters)
            )
        ).scalar_one()
        rows = (
            await self.session.execute(
                select(ProductORM)
                .where(*filters)
                .order_by(func.lower(ProductORM.name))
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).scalars().all()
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
            image_url=product.image_url,
            tags=list(product.tags),
        )
        orm.recipe_items = [
            RecipeItemORM(
                id=item.id,
                ingredient_id=item.ingredient_id,
                qty=str(item.qty),
                unit=item.unit,
                position=index,
            )
            for index, item in enumerate(product.recipe)
        ]
        try:
            await self._lock_live_ingredients(
                {item.ingredient_id for item in product.recipe}
            )
            self.session.add(orm)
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
        # Lines already in the recipe keep working even if their ingredient was
        # deleted before this guard existed; only new ingredients must be live.
        kept = {item.ingredient_id for item in orm.recipe_items}
        try:
            await self._lock_live_ingredients(
                {item.ingredient_id for item in product.recipe} - kept
            )
        except Exception:
            await self.session.rollback()
            raise
        orm.name = product.name
        orm.category = product.category
        orm.description = product.description
        orm.prep_time_min = product.prep_time_min
        orm.servings = product.servings
        orm.difficulty = product.difficulty
        orm.available = product.available
        orm.image_url = product.image_url
        orm.tags = list(product.tags)
        orm.recipe_items = [
            RecipeItemORM(
                id=item.id,
                ingredient_id=item.ingredient_id,
                qty=str(item.qty),
                unit=item.unit,
                position=index,
            )
            for index, item in enumerate(product.recipe)
        ]
        await self.session.commit()
        return product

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

    async def tag_counts(
        self, published_only: bool = False
    ) -> list[tuple[str, int]]:
        column = _tags_from()
        result = await self.session.execute(
            select(column.c.value, func.count())
            .select_from(ProductORM)
            .join(column, true())
            .where(*_listed(published_only))
            .group_by(column.c.value)
        )
        return [(row[0], row[1]) for row in result.all()]
