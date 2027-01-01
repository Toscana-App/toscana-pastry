"""US-ENT-01 T3: storefront settings repository (Postgres)."""

import asyncio
import datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from data.repositories.sql_storefront_settings_repository import (
    SQLStorefrontSettingsRepository,
)
from data.repositories.sql_user_repository import SQLUserRepository
from domain.models import User, UserRole
from domain.storefront import StorefrontSettings
from pg_support import make_test_engine

NOW = datetime.datetime(2027, 1, 1, 10, 0, tzinfo=datetime.UTC)


@pytest.fixture
async def admin(db_session) -> User:
    return await SQLUserRepository(db_session).save(
        User(email="admin@example.com", role=UserRole.ADMIN)
    )


def _settings(address="San Martín 123", hours="Lun a vie 9 a 18"):
    return StorefrontSettings.create(pickup_address=address, pickup_hours=hours)


async def test_get_without_row_is_none(db_session):
    assert await SQLStorefrontSettingsRepository(db_session).get() is None


async def test_save_then_update(db_session, admin):
    repo = SQLStorefrontSettingsRepository(db_session)

    first = await repo.save(_settings(), user_id=admin.id, now=NOW)
    later = NOW + datetime.timedelta(hours=1)
    second = await repo.save(_settings(hours="Sáb 9 a 13"), user_id=admin.id, now=later)

    assert first.settings.pickup_address == "San Martín 123"
    assert first.updated_by_email == "admin@example.com"
    assert second.settings.pickup_hours == "Sáb 9 a 13"
    assert second.updated_at == later


async def test_concurrent_first_saves_both_succeed(admin):
    engine = make_test_engine()
    try:

        async def save(hours: str):
            async with AsyncSession(engine, expire_on_commit=False) as session:
                return await SQLStorefrontSettingsRepository(session).save(
                    _settings(hours=hours), user_id=admin.id, now=NOW
                )

        results = await asyncio.gather(save("A"), save("B"))
        async with AsyncSession(engine) as session:
            stored = await SQLStorefrontSettingsRepository(session).get()
    finally:
        await engine.dispose()
    assert stored is not None
    assert stored.settings.pickup_hours in {r.settings.pickup_hours for r in results}
