from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional, Sequence, Tuple

from sqlalchemy import Numeric, and_, func, literal, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from data.accent import build_search_pattern
from data.models import (
    IngredientORM,
    ProductORM,
    ProductVariantORM,
    RecipeItemORM,
    StockMovementORM,
    VariantRecipeItemORM,
)
from domain.models import (
    Ingredient,
    IngredientInUseError,
    StockMovement,
    StockStatus,
)
from domain.stock import IntervalBound, stock_status_interval


def _to_domain(orm: IngredientORM) -> Ingredient:
    return Ingredient(
        name=orm.name,
        unit=orm.unit,
        price_per_unit=Decimal(orm.price_per_unit),
        stock_qty=Decimal(orm.stock_qty),
        low_stock_threshold=Decimal(orm.low_stock_threshold),
        id=orm.id,
        deleted_at=orm.deleted_at,
    )


def _movement_to_domain(orm: StockMovementORM) -> StockMovement:
    return StockMovement(
        qty_delta=Decimal(orm.qty_delta),
        reason=orm.reason,
        id=orm.id,
        ingredient_id=orm.ingredient_id,
        ref=orm.ref,
        created_at=orm.created_at,
    )


def _not_deleted():
    return [IngredientORM.deleted_at.is_(None)]


def _active_recipe_lines(ingredient_id: str):
    return (
        select(RecipeItemORM.id)
        .join(ProductORM, RecipeItemORM.product_id == ProductORM.id)
        .where(
            RecipeItemORM.ingredient_id == ingredient_id,
            ProductORM.deleted_at.is_(None),
        )
    )


def _active_variant_lines(ingredient_id: str):
    return (
        select(VariantRecipeItemORM.id)
        .join(
            ProductVariantORM,
            VariantRecipeItemORM.variant_id == ProductVariantORM.id,
        )
        .join(ProductORM, ProductVariantORM.product_id == ProductORM.id)
        .where(
            VariantRecipeItemORM.ingredient_id == ingredient_id,
            ProductVariantORM.deleted_at.is_(None),
            ProductORM.deleted_at.is_(None),
        )
    )


def _active_recipe_exists(ingredient_id: str):
    """Base recipes and variant extras of live products."""
    return or_(
        _active_recipe_lines(ingredient_id).exists(),
        _active_variant_lines(ingredient_id).exists(),
    )


_NUMERIC = Numeric(38, 18)


def _bound_expression(bound: IntervalBound):
    """Translate a domain interval bound into a SQL expression.

    Threshold bounds read the row's low_stock_threshold column; literal
    bounds become exact Numeric literals. Unbounded ends return None.
    """
    if bound.is_threshold:
        return func.cast(IngredientORM.low_stock_threshold, _NUMERIC)
    if bound.value is None:
        return None
    return literal(bound.value, _NUMERIC)


def _status_filter(status: StockStatus):
    """Persistence predicate for a StockStatus, translated from the domain
    interval (domain.stock.stock_status_interval) -- the rule is never
    re-declared here. Decimal strings are compared as Numeric, never float.
    """
    interval = stock_status_interval(status)
    qty = func.cast(IngredientORM.stock_qty, _NUMERIC)
    conditions = []
    lower = _bound_expression(interval.lower)
    if lower is not None:
        conditions.append(qty >= lower if interval.lower.inclusive else qty > lower)
    upper = _bound_expression(interval.upper)
    if upper is not None:
        conditions.append(qty <= upper if interval.upper.inclusive else qty < upper)
    return conditions[0] if len(conditions) == 1 else and_(*conditions)


class SQLIngredientRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def list(
        self,
        q: Optional[str],
        status: Optional[StockStatus],
        page: int,
        page_size: int,
    ) -> Tuple[List[Ingredient], int]:
        filters = _not_deleted()
        if q is not None:
            filters.append(
                func.accent_fold(IngredientORM.name).like(
                    build_search_pattern(q), escape="\\"
                )
            )
        if status is not None:
            filters.append(_status_filter(status))
        total = (
            await self.session.execute(
                select(func.count()).select_from(IngredientORM).where(*filters)
            )
        ).scalar_one()
        rows = (
            (
                await self.session.execute(
                    select(IngredientORM)
                    .where(*filters)
                    .order_by(func.lower(IngredientORM.name))
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            )
            .scalars()
            .all()
        )
        return [_to_domain(orm) for orm in rows], total

    async def get(self, ingredient_id: str) -> Optional[Ingredient]:
        result = await self.session.execute(
            select(IngredientORM).where(
                IngredientORM.id == ingredient_id,
                *(_not_deleted()),
            )
        )
        orm = result.scalars().first()
        return _to_domain(orm) if orm else None

    async def get_for_update(self, ingredient_id: str) -> Optional[Ingredient]:
        result = await self.session.execute(
            select(IngredientORM)
            .where(IngredientORM.id == ingredient_id, *(_not_deleted()))
            .with_for_update()
        )
        orm = result.scalars().first()
        return _to_domain(orm) if orm else None

    async def get_many(self, ingredient_ids: Sequence[str]) -> List[Ingredient]:
        if not ingredient_ids:
            return []
        result = await self.session.execute(
            select(IngredientORM).where(
                IngredientORM.id.in_(set(ingredient_ids)),
                *(_not_deleted()),
            )
        )
        return [_to_domain(orm) for orm in result.scalars().all()]

    async def create(
        self,
        ingredient: Ingredient,
        initial_movement: Optional[StockMovement] = None,
    ) -> Ingredient:
        self.session.add(
            IngredientORM(
                id=ingredient.id,
                name=ingredient.name,
                unit=ingredient.unit,
                price_per_unit=str(ingredient.price_per_unit),
                stock_qty=str(ingredient.stock_qty),
                low_stock_threshold=str(ingredient.low_stock_threshold),
            )
        )
        if initial_movement is not None:
            self.session.add(self._movement_orm(ingredient.id, initial_movement))
        await self.session.commit()
        return ingredient

    async def update(self, ingredient: Ingredient) -> Optional[Ingredient]:
        result = await self.session.execute(
            select(IngredientORM).where(
                IngredientORM.id == ingredient.id,
                *(_not_deleted()),
            )
        )
        orm = result.scalars().first()
        if orm is None:
            return None
        orm.name = ingredient.name
        orm.unit = ingredient.unit
        orm.price_per_unit = str(ingredient.price_per_unit)
        orm.low_stock_threshold = str(ingredient.low_stock_threshold)
        await self.session.commit()
        return ingredient

    async def soft_delete(self, ingredient_id: str) -> Optional[Ingredient]:
        try:
            # Locking the row first makes the delete wait for any product write
            # that holds it FOR SHARE (see SQLProductRepository), so the recipe
            # check below runs on a snapshot that already includes that recipe.
            locked = (
                await self.session.execute(
                    select(IngredientORM.id)
                    .where(IngredientORM.id == ingredient_id, *(_not_deleted()))
                    .with_for_update()
                )
            ).scalar_one_or_none()
            if locked is None:
                await self.session.rollback()
                return None
            deleted = (
                (
                    await self.session.execute(
                        update(IngredientORM)
                        .where(
                            IngredientORM.id == ingredient_id,
                            *(_not_deleted()),
                            ~_active_recipe_exists(ingredient_id),
                        )
                        .values(deleted_at=datetime.now(timezone.utc))
                        .returning(IngredientORM)
                        .execution_options(populate_existing=True)
                    )
                )
                .scalars()
                .first()
            )
            if deleted is None:
                impacted = await self.count_active_recipes(ingredient_id)
                await self.session.rollback()
                raise IngredientInUseError(impacted)
            await self.session.commit()
            return _to_domain(deleted)
        except IngredientInUseError:
            raise
        except Exception:
            await self.session.rollback()
            raise

    async def count_active_recipes(self, ingredient_id: str) -> int:
        lines = 0
        for query in (
            _active_recipe_lines(ingredient_id),
            _active_variant_lines(ingredient_id),
        ):
            lines += (
                await self.session.execute(
                    select(func.count()).select_from(query.subquery())
                )
            ).scalar_one()
        return lines

    def _movement_orm(self, ingredient_id: str, movement: StockMovement):
        return StockMovementORM(
            id=movement.id,
            ingredient_id=ingredient_id,
            qty_delta=str(movement.qty_delta),
            reason=movement.reason,
            ref=movement.ref,
            created_at=movement.created_at,
        )

    async def add_movement(
        self,
        ingredient_id: str,
        movement: StockMovement,
        new_stock_qty: Decimal,
    ) -> Optional[StockMovement]:
        result = await self.session.execute(
            select(IngredientORM).where(
                IngredientORM.id == ingredient_id,
                *(_not_deleted()),
            )
        )
        orm = result.scalars().first()
        if orm is None:
            return None
        orm.stock_qty = str(new_stock_qty)
        self.session.add(self._movement_orm(ingredient_id, movement))
        await self.session.commit()
        return movement

    async def list_movements(
        self, ingredient_id: str, page: int, page_size: int
    ) -> Tuple[List[StockMovement], int]:
        total = (
            await self.session.execute(
                select(func.count())
                .select_from(StockMovementORM)
                .where(StockMovementORM.ingredient_id == ingredient_id)
            )
        ).scalar_one()
        rows = (
            (
                await self.session.execute(
                    select(StockMovementORM)
                    .where(StockMovementORM.ingredient_id == ingredient_id)
                    .order_by(
                        StockMovementORM.created_at.desc(),
                        StockMovementORM.id.desc(),
                    )
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            )
            .scalars()
            .all()
        )
        return [_movement_to_domain(orm) for orm in rows], total
