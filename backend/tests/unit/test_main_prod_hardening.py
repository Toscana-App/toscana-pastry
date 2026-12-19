import importlib
from collections.abc import Iterator
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import FastAPI

import core.config as cfg
import main
from core.config import Settings


def _settings(environment: str) -> Settings:
    s = Settings()
    s.ENVIRONMENT = environment
    s.validate_for_startup = lambda: None  # type: ignore[method-assign]
    return s


@pytest.fixture
def startup_spies(monkeypatch) -> tuple[AsyncMock, AsyncMock]:
    init_db = AsyncMock()
    assert_role = AsyncMock()
    monkeypatch.setattr(main, "init_db", init_db)
    monkeypatch.setattr(main, "assert_restricted_role", assert_role)
    monkeypatch.setattr(main, "assert_schema_ready", AsyncMock())
    return init_db, assert_role


async def _run_lifespan() -> None:
    async with main.lifespan(FastAPI()):
        pass


async def test_prod_startup_skips_init_db(monkeypatch, startup_spies):
    init_db, _ = startup_spies
    monkeypatch.setattr(main, "app_settings", _settings("prod"))
    await _run_lifespan()
    init_db.assert_not_awaited()


async def test_prod_startup_checks_the_database_role(monkeypatch, startup_spies):
    _, assert_role = startup_spies
    monkeypatch.setattr(main, "app_settings", _settings("prod"))
    await _run_lifespan()
    assert_role.assert_awaited_once_with(main.engine)


async def test_prod_startup_checks_the_schema_exists(monkeypatch, startup_spies):
    schema_check = AsyncMock()
    monkeypatch.setattr(main, "assert_schema_ready", schema_check)
    monkeypatch.setattr(main, "app_settings", _settings("prod"))
    await _run_lifespan()
    schema_check.assert_awaited_once_with(main.Base, main.engine)


async def test_dev_startup_builds_the_schema_without_role_check(
    monkeypatch, startup_spies
):
    init_db, assert_role = startup_spies
    monkeypatch.setattr(main, "app_settings", _settings("dev"))
    await _run_lifespan()
    init_db.assert_awaited_once()
    assert_role.assert_not_awaited()


@pytest.fixture
def app_built_for(monkeypatch) -> Iterator:
    """Rebuild main.app under a given ENVIRONMENT, then restore the module."""

    def _build(environment: str) -> FastAPI:
        # Look settings up now: other tests may have reloaded core.config.
        monkeypatch.setattr(cfg.settings, "ENVIRONMENT", environment)
        return importlib.reload(main).app

    yield _build
    monkeypatch.undo()
    importlib.reload(main)


async def _get(app: FastAPI, path: str) -> int:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return (await client.get(path)).status_code


@pytest.mark.parametrize("path", ["/openapi.json", "/docs", "/redoc"])
async def test_prod_hides_api_docs(app_built_for, path):
    assert await _get(app_built_for("prod"), path) == 404


@pytest.mark.parametrize("path", ["/openapi.json", "/docs", "/redoc"])
async def test_dev_serves_api_docs(app_built_for, path):
    assert await _get(app_built_for("dev"), path) == 200
