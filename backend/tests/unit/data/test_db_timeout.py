import importlib

import pytest
from sqlalchemy import event

from core.config import Settings
from data.db import (
    DatabaseQueryTimeoutError,
    db_connect_args,
    engine,
    translate_query_timeout,
)


def test_statement_timeout_defaults_to_15_seconds(monkeypatch):
    monkeypatch.delenv("DB_STATEMENT_TIMEOUT_MS", raising=False)
    import core.config as cfg

    assert importlib.reload(cfg).Settings.DB_STATEMENT_TIMEOUT_MS == 15_000


def test_statement_timeout_reads_env(monkeypatch):
    monkeypatch.setenv("DB_STATEMENT_TIMEOUT_MS", "3000")
    import core.config as cfg

    try:
        assert importlib.reload(cfg).Settings.DB_STATEMENT_TIMEOUT_MS == 3000
    finally:
        monkeypatch.delenv("DB_STATEMENT_TIMEOUT_MS")
        importlib.reload(cfg)


@pytest.mark.parametrize("value", [0, -1])
def test_startup_refuses_disabled_statement_timeout(monkeypatch, value):
    monkeypatch.setattr(Settings, "ENVIRONMENT", "dev")
    monkeypatch.setattr(Settings, "DB_STATEMENT_TIMEOUT_MS", value)
    with pytest.raises(RuntimeError, match="DB_STATEMENT_TIMEOUT_MS"):
        Settings().validate_for_startup()


def test_connect_args_set_server_statement_timeout():
    assert db_connect_args(5000) == {"server_settings": {"statement_timeout": "5000"}}


def test_app_engine_translates_query_timeouts():
    assert event.contains(engine.sync_engine, "handle_error", translate_query_timeout)


class _Context:
    def __init__(self, original_exception: BaseException) -> None:
        self.original_exception = original_exception


class _PgError(Exception):
    def __init__(self, sqlstate: str) -> None:
        super().__init__("canceling statement due to statement timeout")
        self.sqlstate = sqlstate


def test_translate_maps_query_canceled_to_timeout_error():
    translated = translate_query_timeout(_Context(_PgError("57014")))
    assert isinstance(translated, DatabaseQueryTimeoutError)


def test_translate_leaves_other_errors_alone():
    assert translate_query_timeout(_Context(_PgError("23505"))) is None
    assert translate_query_timeout(_Context(ValueError("x"))) is None


async def test_api_answers_503_with_spanish_detail_on_query_timeout():
    import httpx

    from main import app

    async def _slow_route() -> None:
        raise DatabaseQueryTimeoutError("canceling statement due to statement timeout")

    app.add_api_route("/__test__/slow-query", _slow_route)
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            response = await client.get("/__test__/slow-query")
    finally:
        app.router.routes.pop()

    assert response.status_code == 503
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {
        "detail": "La base de datos tardó demasiado en responder. Reintentá en unos minutos."
    }
