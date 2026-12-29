"""US-SEC-05 S3: converting a budget creates the order and links it atomically."""

import asyncio
import datetime
from decimal import Decimal

import pytest
import pytest_asyncio
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from data.models import Base, BudgetORM, CustomerORM, OrderORM
from data.repositories.sql_budget_repository import SQLBudgetRepository
from data.repositories.sql_order_repository import SQLOrderRepository
from domain.budgets import Budget, BudgetAlreadyConvertedError, BudgetItem
from domain.models import BusinessSettings, Ingredient, Product, RecipeItem
from domain.use_cases import ConvertBudgetToOrder
from pg_support import make_test_engine

CUSTOMER_ID = "customer-1"
PRODUCT_ID = "torta"


class _Products:
    async def get(self, product_id):
        return Product(
            name="Torta",
            category="Tortas",
            recipe=(RecipeItem(ingredient_id="flour", qty=Decimal(250), unit="g"),),
            prep_time_min=30,
            servings=6,
            id=PRODUCT_ID,
        )


class _Ingredients:
    async def list(self, q, category, page, page_size):
        flour = Ingredient(
            name="Harina",
            unit="kg",
            price_per_unit=Decimal(2800),
            stock_qty=Decimal(10),
            id="flour",
        )
        return ([flour], 1) if page == 1 else ([], 1)


class _Settings:
    async def get(self):
        return BusinessSettings(
            hourly_rate=Decimal(150),
            margin_pct=Decimal(100),
            round_step=Decimal(5),
        )


@pytest_asyncio.fixture
async def factory():
    engine = make_test_engine()
    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    yield async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    await engine.dispose()


async def _seed_sent_budget(factory) -> str:
    async with factory() as session:
        session.add(
            CustomerORM(
                id=CUSTOMER_ID,
                name="Maria",
                phone="351000",
                name_norm="maria",
                phone_norm="351000",
                created_at=datetime.datetime.now(datetime.UTC),
            )
        )
        await session.commit()
        budget = await SQLBudgetRepository(session).create(
            Budget(
                customer_id=CUSTOMER_ID,
                customer_name="Maria",
                customer_phone="351000",
                items=(
                    BudgetItem(
                        product_id=PRODUCT_ID,
                        product_name="Torta",
                        qty=2,
                        unit_cost=Decimal(775),
                        unit_selling=Decimal(1550),
                    ),
                ),
                margin_pct=None,
                status="enviado",
            )
        )
        return budget.id or ""


async def _convert(factory, budget_id: str):
    async with factory() as session:
        use_case = ConvertBudgetToOrder(
            SQLBudgetRepository(session),
            SQLOrderRepository(session),
            _Products(),
            _Ingredients(),
            _Settings(),
        )
        return await use_case.execute(budget_id)


async def _order_count(factory) -> int:
    async with factory() as session:
        return (
            await session.execute(select(func.count()).select_from(OrderORM))
        ).scalar_one()


async def test_conversion_links_the_budget_to_the_new_order(factory):
    budget_id = await _seed_sent_budget(factory)
    result = await _convert(factory, budget_id)
    async with factory() as session:
        stored = await session.get(BudgetORM, budget_id)
    assert stored is not None and stored.order_id == result.order_id
    assert await _order_count(factory) == 1


async def test_linking_an_already_converted_budget_leaves_no_order(factory):
    budget_id = await _seed_sent_budget(factory)
    first = await _convert(factory, budget_id)
    async with factory() as session:
        repo = SQLOrderRepository(session)
        order = await repo.get_full(first.order_id)
        assert order is not None
        orphan = order.__class__(
            customer_id=order.customer_id,
            customer_name=order.customer_name,
            customer_phone=order.customer_phone,
            date=order.date,
            margin_pct=order.margin_pct,
            items=(),
            snapshots={},
        )
        with pytest.raises(BudgetAlreadyConvertedError):
            await repo.create_full_from_budget(orphan, budget_id)
    assert await _order_count(factory) == 1


async def test_concurrent_conversions_create_a_single_order(factory):
    budget_id = await _seed_sent_budget(factory)
    outcomes = await asyncio.gather(
        _convert(factory, budget_id),
        _convert(factory, budget_id),
        return_exceptions=True,
    )
    failures = [o for o in outcomes if isinstance(o, BaseException)]
    successes = [o for o in outcomes if not isinstance(o, BaseException)]
    assert len(successes) == 1
    assert len(failures) == 1 and isinstance(failures[0], BudgetAlreadyConvertedError)
    assert await _order_count(factory) == 1
    async with factory() as session:
        stored = await session.get(BudgetORM, budget_id)
    assert stored is not None and stored.order_id == successes[0].order_id
