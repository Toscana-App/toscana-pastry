"""An unhandled error answers a generic 500 and keeps the details in the log (US-SEC-13)."""

import logging
import uuid
from collections.abc import Iterator

import pytest
from fastapi.routing import APIRoute
from httpx import ASGITransport, AsyncClient

from api.v1.unhandled_errors import GENERIC_500_DETAIL
from core.config import settings as app_settings
from main import app

BOOM_PATH = "/__test__/boom"
SECRET_MESSAGE = "secreto interno: tabla users columna password"


async def _boom() -> None:
    raise RuntimeError(SECRET_MESSAGE)


@pytest.fixture
def boom_route() -> Iterator[None]:
    app.router.add_api_route(BOOM_PATH, _boom, methods=["GET"])
    try:
        yield
    finally:
        app.router.routes[:] = [
            route
            for route in app.router.routes
            if not (isinstance(route, APIRoute) and route.path == BOOM_PATH)
        ]


def _client() -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    )


@pytest.mark.asyncio
async def test_unhandled_error_returns_generic_json_500(boom_route):
    async with _client() as ac:
        response = await ac.get(BOOM_PATH)

    assert response.status_code == 500
    body = response.json()
    assert body["detail"] == GENERIC_500_DETAIL
    assert str(uuid.UUID(body["error_id"])) == body["error_id"]
    for leak in (SECRET_MESSAGE, "RuntimeError", "Traceback", "users"):
        assert leak not in response.text


@pytest.mark.asyncio
async def test_unhandled_error_is_logged_with_its_error_id(boom_route, caplog):
    with caplog.at_level(logging.ERROR, logger="api.v1.unhandled_errors"):
        async with _client() as ac:
            response = await ac.get(BOOM_PATH)

    error_id = response.json()["error_id"]
    records = [r for r in caplog.records if error_id in r.getMessage()]
    assert len(records) == 1
    record = records[0]
    assert "GET" in record.getMessage()
    assert BOOM_PATH in record.getMessage()
    assert "RuntimeError" in record.getMessage()
    assert record.exc_info is not None
    assert SECRET_MESSAGE in str(record.exc_info[1])


@pytest.mark.asyncio
async def test_unhandled_error_keeps_cors_headers_for_allowed_origin(boom_route):
    origin = app_settings.CORS_ORIGINS[0]
    async with _client() as ac:
        response = await ac.get(BOOM_PATH, headers={"origin": origin})

    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == origin


@pytest.mark.asyncio
async def test_each_unhandled_error_gets_its_own_error_id(boom_route):
    async with _client() as ac:
        first = await ac.get(BOOM_PATH)
        second = await ac.get(BOOM_PATH)

    assert first.json()["error_id"] != second.json()["error_id"]
