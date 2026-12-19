"""US-SEC-09 S1: an import is confirmed once, even with concurrent requests.

Each request gets its own database session, like in production, so the two
confirms really overlap instead of sharing one transaction.
"""

import asyncio

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from pg_support import make_test_engine
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from api.v1.dependencies import require_admin
from data.db import get_db
from data.models import Base, ImportSessionORM, IngredientORM
from domain.models import User, UserRole
from main import app

INGREDIENTS_CSV = (
    "nombre,cantidad,unidad,precio\n"
    "Harina 000,10,kg,1200\n"
    "Aceite,1,L,300\n"
)
ADMIN = User(email="admin@example.com", role=UserRole.ADMIN)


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


async def _staged_import(client: AsyncClient) -> str:
    response = await client.post(
        "/api/v1/imports",
        files={"file": ("upload.csv", INGREDIENTS_CSV.encode(), "text/csv")},
        data={"entity": "ingredients"},
    )
    assert response.status_code in (200, 201), response.text
    return response.json()["import_id"]


async def _count(factory, model) -> int:
    async with factory() as session:
        return (
            await session.execute(select(func.count()).select_from(model))
        ).scalar_one()


async def test_concurrent_confirms_insert_the_rows_once(client, factory):
    import_id = await _staged_import(client)

    responses = await asyncio.gather(
        client.post(f"/api/v1/imports/{import_id}/confirm"),
        client.post(f"/api/v1/imports/{import_id}/confirm"),
    )

    assert sorted(r.status_code for r in responses) == [200, 409]
    conflict = next(r for r in responses if r.status_code == 409)
    assert conflict.json()["detail"] == "La importación ya fue confirmada."
    assert await _count(factory, IngredientORM) == 2


async def test_confirm_and_discard_at_once_leave_one_outcome(client, factory):
    import_id = await _staged_import(client)

    confirm, discard = await asyncio.gather(
        client.post(f"/api/v1/imports/{import_id}/confirm"),
        client.delete(f"/api/v1/imports/{import_id}"),
    )

    assert sorted((confirm.status_code, discard.status_code)) == [200, 409]
    async with factory() as session:
        stored = await session.get(ImportSessionORM, import_id)
    ingredients = await _count(factory, IngredientORM)
    if confirm.status_code == 200:
        assert stored is not None and stored.status == "confirmed"
        assert ingredients == 2
    else:
        assert stored is not None and stored.status == "discarded"
        assert ingredients == 0
