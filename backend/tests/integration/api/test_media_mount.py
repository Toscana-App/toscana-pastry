"""/media is served by the API only when photos live on the local disk (US-IMG-04)."""

from types import SimpleNamespace

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from api.v1.media import mount_local_media
from core.config import IMAGE_STORAGE_LOCAL, IMAGE_STORAGE_S3

KEY = "products/p1/0123456789abcdef.png"


def _settings(storage: str, root) -> SimpleNamespace:
    return SimpleNamespace(IMAGE_STORAGE=storage, MEDIA_ROOT=str(root))


async def _status(app: FastAPI, path: str) -> int:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        return (await client.get(path)).status_code


async def test_local_storage_mounts_media_and_creates_the_root(tmp_path):
    root = tmp_path / "media"
    app = FastAPI()

    assert mount_local_media(app, _settings(IMAGE_STORAGE_LOCAL, root)) is True

    assert root.is_dir()
    (root / "products" / "p1").mkdir(parents=True)
    (root / KEY).write_bytes(b"\x89PNG\r\n\x1a\nfake")
    assert await _status(app, f"/media/{KEY}") == 200


async def test_s3_storage_does_not_mount_media_or_touch_the_disk(tmp_path):
    root = tmp_path / "media"
    app = FastAPI()

    assert mount_local_media(app, _settings(IMAGE_STORAGE_S3, root)) is False

    assert not root.exists()
    assert all(getattr(route, "path", "") != "/media" for route in app.routes)
    assert await _status(app, f"/media/{KEY}") == 404
