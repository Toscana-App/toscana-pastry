"""CORS answers only the configured origins, verbs and headers (US-SEC-12)."""

import pytest
from httpx import ASGITransport, AsyncClient

from core.config import (
    CORS_ALLOWED_HEADERS,
    CORS_ALLOWED_METHODS,
    CORS_MAX_AGE_SECONDS,
)
from core.config import settings as app_settings
from main import app

ALLOWED_ORIGIN = app_settings.CORS_ORIGINS[0]
FOREIGN_ORIGIN = "https://evil.example"
PREFLIGHT_PATH = "/api/v1/cart/items"
SIMPLE_PATH = "/health"


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _preflight_headers(
    origin: str, method: str = "POST", headers: str = "content-type"
) -> dict[str, str]:
    return {
        "origin": origin,
        "access-control-request-method": method,
        "access-control-request-headers": headers,
    }


def _header_set(value: str) -> set[str]:
    return {item.strip().lower() for item in value.split(",") if item.strip()}


@pytest.mark.asyncio
async def test_preflight_from_allowed_origin_lists_exact_origin_and_credentials():
    async with _client() as ac:
        response = await ac.options(
            PREFLIGHT_PATH,
            headers=_preflight_headers(
                ALLOWED_ORIGIN, headers="content-type, idempotency-key"
            ),
        )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN
    assert response.headers["access-control-allow-credentials"] == "true"
    assert _header_set(response.headers["access-control-allow-methods"]) == {
        method.lower() for method in CORS_ALLOWED_METHODS
    }
    assert _header_set(response.headers["access-control-allow-headers"]) >= {
        header.lower() for header in CORS_ALLOWED_HEADERS
    }
    assert response.headers["access-control-max-age"] == str(CORS_MAX_AGE_SECONDS)


@pytest.mark.asyncio
async def test_preflight_from_foreign_origin_gets_no_cors_grant():
    async with _client() as ac:
        response = await ac.options(
            PREFLIGHT_PATH, headers=_preflight_headers(FOREIGN_ORIGIN)
        )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["OPTIONS", "TRACE"])
async def test_preflight_with_unlisted_method_is_rejected(method):
    async with _client() as ac:
        response = await ac.options(
            PREFLIGHT_PATH, headers=_preflight_headers(ALLOWED_ORIGIN, method=method)
        )

    assert response.status_code == 400
    assert method not in response.headers.get("access-control-allow-methods", "")


@pytest.mark.asyncio
async def test_preflight_with_unlisted_header_is_rejected():
    async with _client() as ac:
        response = await ac.options(
            PREFLIGHT_PATH,
            headers=_preflight_headers(ALLOWED_ORIGIN, headers="x-forwarded-host"),
        )

    assert response.status_code == 400


@pytest.mark.asyncio
async def test_simple_request_from_allowed_origin_exposes_content_disposition():
    async with _client() as ac:
        response = await ac.get(SIMPLE_PATH, headers={"origin": ALLOWED_ORIGIN})

    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN
    assert "content-disposition" in _header_set(
        response.headers["access-control-expose-headers"]
    )


@pytest.mark.asyncio
async def test_simple_request_from_foreign_origin_gets_no_cors_grant():
    async with _client() as ac:
        response = await ac.get(SIMPLE_PATH, headers={"origin": FOREIGN_ORIGIN})

    # Starlette still sends Access-Control-Allow-Credentials on every response
    # with an Origin; without Access-Control-Allow-Origin the browser blocks it.
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers
