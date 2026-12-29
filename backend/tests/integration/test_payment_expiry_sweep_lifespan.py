"""T4 — lifespan wiring + config switch (odd/tasks/payment-expiry-sweep.md).

Switch off -> no background task; switch on -> the loop task starts with the
configured interval and is cancelled on shutdown; a forced run expires a
stale pending order (acceptance criteria 1 and 5).
"""

import asyncio
import contextlib
import datetime
import importlib
import os
import uuid
from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

import pytest
import pytest_asyncio
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

import core.config as config_module
import main as main_module
from core.config import settings as app_settings
from data import payment_expiry_sweep as sweep_module
from data.accent import accent_fold
from data.models import Base, OrderORM
from data.payment_expiry_sweep import run_payment_expiry_sweep
from data.repositories.sql_order_repository import SQLOrderRepository
from domain.order import Order, OrderItem, OrderStatus, PaymentMethod, PaymentStatus

T0 = datetime.datetime(2026, 1, 1, 12, 0, tzinfo=datetime.UTC)


def test_sweep_switch_defaults_off():
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("PAYMENT_EXPIRY_SWEEP")
    }
    with mock.patch.dict(os.environ, env, clear=True):
        reloaded = importlib.reload(config_module)
        try:
            assert reloaded.Settings.PAYMENT_EXPIRY_SWEEP_ENABLED is False
            assert reloaded.Settings.PAYMENT_EXPIRY_SWEEP_INTERVAL_SECONDS == 300
        finally:
            importlib.reload(config_module)


def _patched_lifespan(monkeypatch, *, enabled, loop):
    async def _noop_init(base):
        pass

    monkeypatch.setattr(main_module, "init_db", _noop_init)
    monkeypatch.setattr(sweep_module, "payment_expiry_sweep_loop", loop)
    monkeypatch.setattr(app_settings, "ENVIRONMENT", "dev")
    monkeypatch.setattr(app_settings, "PAYMENT_EXPIRY_SWEEP_ENABLED", enabled)


@pytest.mark.asyncio
async def test_lifespan_starts_no_task_when_switch_off(monkeypatch):
    started = []

    async def _fake_loop(interval):
        started.append(interval)

    _patched_lifespan(monkeypatch, enabled=False, loop=_fake_loop)

    async with main_module.lifespan(main_module.app):
        pass

    assert started == []


@pytest.mark.asyncio
async def test_lifespan_starts_and_cancels_the_sweep_task_when_switch_on(monkeypatch):
    started = []
    task_holder = {}

    async def _fake_loop(interval):
        started.append(interval)
        task_holder["task"] = asyncio.current_task()
        await asyncio.Event().wait()  # blocks until the lifespan cancels it

    monkeypatch.setattr(app_settings, "PAYMENT_EXPIRY_SWEEP_INTERVAL_SECONDS", 300)
    _patched_lifespan(monkeypatch, enabled=True, loop=_fake_loop)

    async with main_module.lifespan(main_module.app):
        await asyncio.sleep(0.05)
        assert started == [300]

    assert task_holder["task"].cancelled()


@pytest.mark.asyncio
async def test_start_sweep_returns_none_when_disabled():
    settings = SimpleNamespace(
        PAYMENT_EXPIRY_SWEEP_ENABLED=False, PAYMENT_EXPIRY_SWEEP_INTERVAL_SECONDS=300
    )

    assert sweep_module.start_payment_expiry_sweep(settings) is None


@pytest.mark.asyncio
async def test_start_sweep_creates_the_task_when_enabled(monkeypatch):
    async def _fake_loop(interval):
        await asyncio.Event().wait()

    monkeypatch.setattr(sweep_module, "payment_expiry_sweep_loop", _fake_loop)
    settings = SimpleNamespace(
        PAYMENT_EXPIRY_SWEEP_ENABLED=True, PAYMENT_EXPIRY_SWEEP_INTERVAL_SECONDS=300
    )

    task = sweep_module.start_payment_expiry_sweep(settings)

    assert task is not None
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task


@pytest_asyncio.fixture
async def factory():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    @event.listens_for(engine.sync_engine, "connect")
    def _fns(dbapi_connection, connection_record):
        dbapi_connection.create_function(
            "accent_fold", 1, accent_fold, deterministic=True
        )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


@pytest.mark.asyncio
async def test_forced_run_expires_stale_pending_order(factory):
    order = Order(
        customer_id=str(uuid.uuid4()),
        date=T0,
        items=[OrderItem("p", "Torta", 1, Decimal(1000))],
        payment_method=PaymentMethod.MERCADOPAGO,
        payment_status=PaymentStatus.PENDING,
        created_at=T0,
    )
    async with factory() as session:
        await SQLOrderRepository(session).add(order)
    now = T0 + datetime.timedelta(hours=25)

    expired = await run_payment_expiry_sweep(now=now, session_factory=factory)

    assert expired == 1
    async with factory() as session:
        row = (
            await session.execute(select(OrderORM).where(OrderORM.id == order.id))
        ).scalar_one()
    assert row.status == OrderStatus.CANCELLED
    assert row.payment_status == PaymentStatus.FAILED
