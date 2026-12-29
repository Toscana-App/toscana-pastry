"""US-SEC-09 S3: the daily WhatsApp limit holds under concurrent sends."""

import asyncio
import datetime

import pytest_asyncio
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from data.models import Base, BudgetEventORM, BudgetORM, CustomerORM
from data.repositories.sql_budget_repository import SQLBudgetRepository
from pg_support import make_test_engine

BUDGET_ID = "budget-1"
CONCURRENT_SENDS = 8


@pytest_asyncio.fixture
async def factory():
    engine = make_test_engine()
    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    yield async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    await engine.dispose()


async def _seed_budget(factory) -> None:
    now = datetime.datetime.now(datetime.UTC)
    async with factory() as session:
        session.add(
            CustomerORM(
                id="customer-1",
                name="Maria",
                phone="351000",
                name_norm="maria",
                phone_norm="351000",
                created_at=now,
            )
        )
        await session.flush()
        session.add(
            BudgetORM(
                id=BUDGET_ID,
                seq="P-0001",
                customer_id="customer-1",
                customer_name="Maria",
                customer_phone="351000",
                status="enviado",
                created_at=now,
                updated_at=now,
            )
        )
        await session.commit()


async def _send(factory, limit: int):
    since = datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=1)
    async with factory() as session:
        return await SQLBudgetRepository(session).record_whatsapp_sent_within_limit(
            BUDGET_ID, "+54***000", since, limit
        )


async def _sent_count(factory) -> int:
    async with factory() as session:
        return (
            await session.execute(
                select(func.count())
                .select_from(BudgetEventORM)
                .where(BudgetEventORM.type == "whatsapp_sent")
            )
        ).scalar_one()


async def test_concurrent_sends_never_exceed_the_daily_limit(factory):
    await _seed_budget(factory)

    results = await asyncio.gather(
        *(_send(factory, limit=1) for _ in range(CONCURRENT_SENDS))
    )

    assert sum(r is not None for r in results) == 1
    assert await _sent_count(factory) == 1


async def test_sends_below_the_limit_are_all_recorded(factory):
    await _seed_budget(factory)

    results = await asyncio.gather(*(_send(factory, limit=5) for _ in range(3)))

    assert all(r is not None for r in results)
    assert await _sent_count(factory) == 3
