"""US-MAIL-01 T7: the dispatcher starts in the lifespan only when switched on."""

import asyncio
import importlib
import os
from unittest import mock

import pytest

import core.config as config_module
import main as main_module
from core.config import settings as app_settings
from data import order_notification_dispatcher as dispatcher_module


def test_switch_defaults_off_and_runs_every_minute():
    env = {k: v for k, v in os.environ.items() if not k.startswith("ORDER_EMAILS")}
    with mock.patch.dict(os.environ, env, clear=True):
        reloaded = importlib.reload(config_module)
        try:
            assert reloaded.Settings.ORDER_EMAILS_ENABLED is False
            assert reloaded.Settings.ORDER_EMAILS_INTERVAL_SECONDS == 60
        finally:
            importlib.reload(config_module)


def _patched(monkeypatch, *, enabled, loop):
    async def _noop_init(base):
        pass

    monkeypatch.setattr(main_module, "init_db", _noop_init)
    monkeypatch.setattr(dispatcher_module, "order_notification_dispatch_loop", loop)
    monkeypatch.setattr(app_settings, "ENVIRONMENT", "dev")
    monkeypatch.setattr(app_settings, "PAYMENT_EXPIRY_SWEEP_ENABLED", False)
    monkeypatch.setattr(app_settings, "ORDER_EMAILS_ENABLED", enabled)
    monkeypatch.setattr(app_settings, "ORDER_EMAILS_INTERVAL_SECONDS", 60)


@pytest.mark.asyncio
async def test_switched_off_no_task_starts(monkeypatch):
    started = []

    async def _loop(interval):
        started.append(interval)

    _patched(monkeypatch, enabled=False, loop=_loop)
    async with main_module.lifespan(main_module.app):
        await asyncio.sleep(0.01)
    assert started == []


@pytest.mark.asyncio
async def test_switched_on_it_starts_and_is_cancelled_on_shutdown(monkeypatch):
    holder = {}

    async def _loop(interval):
        holder["interval"] = interval
        holder["task"] = asyncio.current_task()
        await asyncio.Event().wait()

    _patched(monkeypatch, enabled=True, loop=_loop)
    async with main_module.lifespan(main_module.app):
        await asyncio.sleep(0.05)
        assert holder["interval"] == 60
    assert holder["task"].cancelled()
