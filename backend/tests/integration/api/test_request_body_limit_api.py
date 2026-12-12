"""The real app rejects oversized bodies before any route runs (US-SEC-06 T1)."""

import pytest
from httpx import ASGITransport, AsyncClient

from api.v1.body_size import BODY_TOO_LARGE_DETAIL, MAX_REQUEST_BYTES
from core.config import settings as app_settings
from main import app


@pytest.mark.asyncio
async def test_public_route_rejects_a_body_over_the_limit_with_413():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="https://test"
    ) as client:
        response = await client.post(
            "/api/v1/leads",
            content=b"x" * (MAX_REQUEST_BYTES + 1),
            headers={"content-type": "application/json"},
        )

    assert response.status_code == 413
    assert response.json() == {"detail": BODY_TOO_LARGE_DETAIL}


@pytest.mark.asyncio
async def test_413_keeps_cors_headers_so_the_browser_can_read_it():
    origin = app_settings.CORS_ORIGINS[0]
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="https://test"
    ) as client:
        response = await client.post(
            "/api/v1/leads",
            content=b"x" * (MAX_REQUEST_BYTES + 1),
            headers={"content-type": "application/json", "origin": origin},
        )

    assert response.status_code == 413
    assert response.headers["access-control-allow-origin"] == origin
