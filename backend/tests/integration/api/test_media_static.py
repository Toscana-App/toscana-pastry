"""Static product media: immutable caching and nosniff (US-IMG-01 T8)."""

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.applications import Starlette
from starlette.routing import Mount

from api.v1.media import MediaStaticFiles
from main import app as main_app

KEY = "products/p1/0123456789abcdef.png"


@pytest.fixture
def media_app(tmp_path):
    target = tmp_path / KEY
    target.parent.mkdir(parents=True)
    target.write_bytes(b"\x89PNG\r\n\x1a\nfake")
    return Starlette(routes=[Mount("/media", app=MediaStaticFiles(directory=tmp_path))])


async def _get(app, path):
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        return await client.get(path)


async def test_stored_image_is_served_immutable_and_nosniff(media_app):
    response = await _get(media_app, f"/media/{KEY}")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert response.headers["x-content-type-options"] == "nosniff"


async def test_directory_is_not_listed(media_app):
    assert (await _get(media_app, "/media/products/")).status_code == 404
    assert (await _get(media_app, "/media/products/p1/")).status_code == 404


async def test_missing_file_is_404_without_cache_header(media_app):
    response = await _get(media_app, "/media/products/p1/ffffffffffffffff.png")
    assert response.status_code == 404
    assert "immutable" not in response.headers.get("cache-control", "")


def test_main_app_serves_media_with_media_static_files():
    [mount] = [
        route for route in main_app.routes if getattr(route, "path", None) == "/media"
    ]
    assert isinstance(mount.app, MediaStaticFiles)
