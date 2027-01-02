"""An application decided by another transaction cannot be decided again.

Each request gets its own database session, like in production. Another
transaction (a second admin, or a second tab) rejects the application while
an approval runs; when it commits, the approval must see the application as
already decided and answer 409, not overwrite the rejection and make the
applicant a reseller.
"""

import asyncio
import uuid

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from api.v1.dependencies import require_admin
from data.db import get_db
from data.models import Base, BusinessApplicationORM, UserORM
from data.repositories.sql_business_application_repository import (
    SQLBusinessApplicationRepository,
)
from data.repositories.sql_user_repository import SQLUserRepository
from domain.business_application import (
    BusinessApplication,
    BusinessApplicationStatus,
)
from domain.models import User, UserRole
from main import app
from pg_support import make_test_engine

ADMIN = User(email="admin@example.com", role=UserRole.ADMIN)
WAIT_FOR_LOCK_SECONDS = 10
POLL_SECONDS = 0.05
DECISIONS_PATH = "/api/v1/admin/business-applications"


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


async def _pending_application(factory) -> BusinessApplication:
    applicant = User(email="applicant@example.com", role=UserRole.CUSTOMER)
    application = BusinessApplication(
        id=str(uuid.uuid4()),
        user_id=applicant.id,
        first_name="María",
        last_name="González",
        dni="35161234",
        street_line_1="San Martín 123",
        city="Córdoba",
        status=BusinessApplicationStatus.PENDING,
    )
    async with factory() as session:
        await SQLUserRepository(session).save(applicant)
        await SQLBusinessApplicationRepository(session).save(application)
    return application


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
    raise AssertionError("the approval never waited on the application row")


async def test_approval_does_not_overwrite_a_concurrent_rejection(client, factory):
    application = await _pending_application(factory)

    async with factory() as other:
        row = (
            await other.execute(
                select(BusinessApplicationORM)
                .where(BusinessApplicationORM.id == application.id)
                .with_for_update()
            )
        ).scalar_one()

        approval = asyncio.create_task(
            client.post(f"{DECISIONS_PATH}/{application.id}/approve")
        )
        await _wait_until_a_query_waits_on_a_lock(factory)

        row.status = BusinessApplicationStatus.REJECTED.value
        await other.commit()

    response = await approval

    assert response.status_code == 409, response.text
    async with factory() as session:
        stored = await session.get(BusinessApplicationORM, application.id)
        applicant = await session.get(UserORM, application.user_id)
    assert stored.status == BusinessApplicationStatus.REJECTED.value
    assert applicant.role == UserRole.CUSTOMER
