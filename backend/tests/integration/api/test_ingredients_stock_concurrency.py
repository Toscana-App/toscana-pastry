"""A manual stock adjustment adds its delta to the stock as it is when it
writes, not to a stale read.

Each request gets its own database session, like in production. Another
transaction (a confirmed order, or another adjustment) holds the ingredient
row while the adjustment runs; when it commits, the adjustment must start
from the stock it left, not from the value read before.
"""

import asyncio
from decimal import Decimal

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from api.v1.dependencies import require_admin
from data.db import get_db
from data.models import Base, IngredientORM
from data.repositories.sql_ingredient_repository import SQLIngredientRepository
from domain.models import Ingredient, User, UserRole
from main import app
from pg_support import make_test_engine

ADMIN = User(email="admin@example.com", role=UserRole.ADMIN)
WAIT_FOR_LOCK_SECONDS = 10
POLL_SECONDS = 0.05


@pytest_asyncio.fixture
async def factory():
    engine = make_test_engine()
    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    yield async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    await engine.dispose()


@pytest_asyncio.fixture
async def client(factory):
    async def session_per_request():
        async with factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = session_per_request
    app.dependency_overrides[require_admin] = lambda: ADMIN
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac
    finally:
        app.dependency_overrides = {}


async def _wait_until_a_query_waits_on_a_lock(factory) -> None:
    async with factory() as session:
        for _ in range(int(WAIT_FOR_LOCK_SECONDS / POLL_SECONDS)):
            waiting = (
                await session.execute(
                    text(
                        "SELECT count(*) FROM pg_stat_activity "
                        "WHERE datname = current_database() "
                        "AND wait_event_type = 'Lock'"
                    )
                )
            ).scalar_one()
            if waiting:
                return
            await session.rollback()
            await asyncio.sleep(POLL_SECONDS)
    raise AssertionError("the adjustment never waited on the ingredient row")


async def test_adjustment_adds_to_the_stock_left_by_a_concurrent_writer(
    client, factory
):
    async with factory() as session:
        ingredient = await SQLIngredientRepository(session).create(
            Ingredient(
                name="Harina de almendras",
                unit="kg",
                price_per_unit=Decimal("1000"),
                stock_qty=Decimal("10"),
            )
        )

    async with factory() as other:
        row = (
            await other.execute(
                select(IngredientORM)
                .where(IngredientORM.id == ingredient.id)
                .with_for_update()
            )
        ).scalar_one()

        adjustment = asyncio.create_task(
            client.post(
                f"/api/v1/ingredients/{ingredient.id}/stock",
                json={"delta": "5", "reason": "compra"},
            )
        )
        await _wait_until_a_query_waits_on_a_lock(factory)

        row.stock_qty = "20"
        await other.commit()

    response = await adjustment

    assert response.status_code == 200, response.text
    assert Decimal(response.json()["stock_qty"]) == Decimal("25")
    async with factory() as session:
        stored = await session.get(IngredientORM, ingredient.id)
    assert Decimal(stored.stock_qty) == Decimal("25")
