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


# --- US-IMG-02 T3 (DI4, DI7): product image upload gets its own cap ----------

from api.v1.body_size import (  # noqa: E402
    IMAGE_TOO_LARGE_DETAIL,
    MAX_IMAGE_REQUEST_BYTES,
)
from api.v1.products.image_service import MAX_IMAGE_BYTES  # noqa: E402


def test_image_caps_are_15_mb_file_and_16_mib_request():
    assert MAX_IMAGE_BYTES == 15 * 1024 * 1024
    assert MAX_IMAGE_REQUEST_BYTES == 16 * 1024 * 1024


@pytest.mark.asyncio
async def test_product_image_route_is_cut_over_16_mib_with_its_own_detail():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="https://test"
    ) as client:
        response = await client.post(
            "/api/v1/products/p1/image",
            content=b"x" * (MAX_IMAGE_REQUEST_BYTES + 1),
            headers={"content-type": "multipart/form-data; boundary=x"},
        )

    assert response.status_code == 413
    assert response.json() == {"detail": IMAGE_TOO_LARGE_DETAIL}


@pytest.mark.asyncio
async def test_other_routes_keep_the_6_mib_cap_at_7_mib():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="https://test"
    ) as client:
        response = await client.post(
            "/api/v1/products/p1/recipe-import",
            content=b"x" * (7 * 1024 * 1024),
            headers={"content-type": "application/json"},
        )

    assert response.status_code == 413
    assert response.json() == {"detail": BODY_TOO_LARGE_DETAIL}
