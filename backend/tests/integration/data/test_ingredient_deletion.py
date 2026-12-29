"""US-SEC-09 S2: an ingredient used by an active recipe is never soft-deleted.

The races are forced deterministically with cursor hooks, so each test shows
one interleaving instead of relying on timing.
"""

import asyncio
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import event, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.util import await_only

from data.models import Base, IngredientORM, ProductORM, RecipeItemORM
from data.repositories.sql_ingredient_repository import SQLIngredientRepository
from data.repositories.sql_product_repository import SQLProductRepository
from domain.models import Ingredient, IngredientInUseError, Product, RecipeItem
from domain.use_cases.product_assembly import ProductValidationError
from pg_support import make_test_engine

FLOUR_ID = "flour"
SUGAR_ID = "sugar"
# Time the hooked transaction stays open so the other one reaches its lock.
LOCK_WAIT_S = 0.3


@pytest_asyncio.fixture
async def engine():
    engine = make_test_engine()
    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def factory(engine):
    return async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


@pytest_asyncio.fixture
async def ingredients(factory):
    async with factory() as session:
        repo = SQLIngredientRepository(session)
        for ingredient_id, name in ((FLOUR_ID, "Harina"), (SUGAR_ID, "Azucar")):
            await repo.create(
                Ingredient(
                    name=name,
                    unit="kg",
                    price_per_unit=Decimal(1000),
                    id=ingredient_id,
                )
            )


def _cake(*ingredient_ids: str, product_id: str = "cake") -> Product:
    return Product(
        name="Torta",
        category="Tortas",
        recipe=tuple(
            RecipeItem(ingredient_id=i, qty=Decimal(250), unit="g")
            for i in ingredient_ids
        ),
        id=product_id,
    )


async def _delete(factory, ingredient_id: str = FLOUR_ID):
    async with factory() as session:
        return await SQLIngredientRepository(session).soft_delete(ingredient_id)


async def _active_recipes_on_deleted_ingredients(factory) -> int:
    async with factory() as session:
        return (
            await session.execute(
                select(func.count())
                .select_from(RecipeItemORM)
                .join(ProductORM, RecipeItemORM.product_id == ProductORM.id)
                .join(IngredientORM, RecipeItemORM.ingredient_id == IngredientORM.id)
                .where(
                    ProductORM.deleted_at.is_(None),
                    IngredientORM.deleted_at.is_not(None),
                )
            )
        ).scalar_one()


async def _is_deleted(factory, ingredient_id: str) -> bool:
    async with factory() as session:
        orm = await session.get(IngredientORM, ingredient_id)
        return orm is not None and orm.deleted_at is not None


@pytest.mark.usefixtures("ingredients")
async def test_unused_ingredient_is_soft_deleted(factory):
    deleted = await _delete(factory)

    assert deleted is not None and deleted.id == FLOUR_ID
    assert await _is_deleted(factory, FLOUR_ID)


@pytest.mark.usefixtures("ingredients")
async def test_missing_or_already_deleted_ingredient_returns_none(factory):
    assert await _delete(factory, "unknown") is None
    await _delete(factory)
    assert await _delete(factory) is None


@pytest.mark.usefixtures("ingredients")
async def test_ingredient_in_an_active_recipe_reports_the_impacted_recipes(factory):
    async with factory() as session:
        await SQLProductRepository(session).create(_cake(FLOUR_ID))

    with pytest.raises(IngredientInUseError) as raised:
        await _delete(factory)

    assert raised.value.impacted_recipes == 1
    assert not await _is_deleted(factory, FLOUR_ID)


@pytest.mark.usefixtures("ingredients")
async def test_recipe_committed_before_the_delete_writes_blocks_the_delete(
    engine, factory
):
    other = make_test_engine()
    fired = False

    def commit_recipe_first(conn, cursor, statement, *args):
        nonlocal fired
        if fired or not statement.lstrip().upper().startswith("UPDATE INGREDIENTS"):
            return
        fired = True

        async def _save_recipe():
            async with async_sessionmaker(other, class_=AsyncSession)() as session:
                session.add(ProductORM(id="cake", name="Torta", category="Tortas"))
                await session.flush()
                session.add(
                    RecipeItemORM(
                        id="line-1",
                        product_id="cake",
                        ingredient_id=FLOUR_ID,
                        qty="250",
                        unit="g",
                        position=0,
                    )
                )
                await session.commit()

        await_only(_save_recipe())

    event.listen(engine.sync_engine, "before_cursor_execute", commit_recipe_first)
    try:
        with pytest.raises(IngredientInUseError):
            await _delete(factory)
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", commit_recipe_first)
        await other.dispose()

    assert fired
    assert await _active_recipes_on_deleted_ingredients(factory) == 0


@pytest.mark.usefixtures("ingredients")
async def test_delete_waits_for_a_recipe_write_still_in_progress(engine, factory):
    other = make_test_engine()
    other_factory = async_sessionmaker(
        other, expire_on_commit=False, class_=AsyncSession
    )
    pending: list[asyncio.Task] = []

    def start_delete_mid_write(conn, cursor, statement, *args):
        if pending or not statement.lstrip().upper().startswith(
            "INSERT INTO RECIPE_ITEMS"
        ):
            return
        pending.append(asyncio.ensure_future(_delete(factory)))
        await_only(asyncio.sleep(LOCK_WAIT_S))

    event.listen(other.sync_engine, "after_cursor_execute", start_delete_mid_write)
    try:
        async with other_factory() as session:
            await SQLProductRepository(session).create(_cake(FLOUR_ID))
        assert pending
        with pytest.raises(IngredientInUseError):
            await pending[0]
    finally:
        event.remove(other.sync_engine, "after_cursor_execute", start_delete_mid_write)
        await other.dispose()

    assert await _active_recipes_on_deleted_ingredients(factory) == 0


@pytest.mark.usefixtures("ingredients")
async def test_product_create_rejects_an_ingredient_deleted_after_it_was_read(
    factory,
):
    cake = _cake(FLOUR_ID)
    await _delete(factory)

    async with factory() as session:
        with pytest.raises(ProductValidationError, match=FLOUR_ID):
            await SQLProductRepository(session).create(cake)

    async with factory() as session:
        assert await session.get(ProductORM, "cake") is None


@pytest.mark.usefixtures("ingredients")
async def test_product_update_rejects_a_newly_added_deleted_ingredient(factory):
    async with factory() as session:
        await SQLProductRepository(session).create(_cake(FLOUR_ID))
    await _delete(factory, SUGAR_ID)

    async with factory() as session:
        with pytest.raises(ProductValidationError, match=SUGAR_ID):
            await SQLProductRepository(session).update(_cake(FLOUR_ID, SUGAR_ID))

    assert await _active_recipes_on_deleted_ingredients(factory) == 0


@pytest.mark.usefixtures("ingredients")
async def test_product_update_keeps_a_recipe_line_whose_ingredient_was_deleted(
    factory,
):
    async with factory() as session:
        await SQLProductRepository(session).create(_cake(FLOUR_ID))
        # Legacy data: an ingredient deleted before this guard existed.
        await session.execute(
            text("UPDATE ingredients SET deleted_at = now() WHERE id = :id"),
            {"id": FLOUR_ID},
        )
        await session.commit()

    async with factory() as session:
        saved = await SQLProductRepository(session).update(_cake(FLOUR_ID))

    assert saved is not None
