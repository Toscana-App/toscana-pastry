"""Same contract for every ImageStorage adapter (US-IMG-01 T2)."""

import os

import anyio
import pytest

from data.storage import local_image_storage as local_module
from data.storage.local_image_storage import LocalImageStorage
from image_storage_fakes import InMemoryImageStorage

BASE_URL = "https://img.example.com/media"
KEY = "products/p1/0123456789abcdef.png"


@pytest.fixture(params=["memory", "local"])
def storage(request, tmp_path):
    if request.param == "memory":
        return InMemoryImageStorage(BASE_URL)
    return LocalImageStorage(tmp_path / "media", BASE_URL)


async def _read(storage, key: str) -> bytes:
    if isinstance(storage, LocalImageStorage):
        return (storage.root / key).read_bytes()
    return await storage.read(key)


async def test_put_then_read_returns_same_bytes(storage):
    await storage.put(KEY, b"\x89PNG-bytes", "image/png")
    assert await _read(storage, KEY) == b"\x89PNG-bytes"


async def test_delete_is_idempotent(storage):
    await storage.put(KEY, b"data", "image/png")
    await storage.delete(KEY)
    await storage.delete(KEY)


async def test_delete_of_missing_key_is_noop(storage):
    await storage.delete(KEY)


@pytest.mark.parametrize("key", ["../escape.png", "/abs/x.png", "products\\x.png", "products/../../x.png", ""])
async def test_unsafe_key_is_rejected_without_touching_disk(storage, key, tmp_path):
    before = sorted(p for p in tmp_path.rglob("*"))
    with pytest.raises(ValueError):
        await storage.put(key, b"data", "image/png")
    with pytest.raises(ValueError):
        await storage.delete(key)
    assert sorted(p for p in tmp_path.rglob("*")) == before


def test_public_url_is_base_slash_key(storage):
    assert storage.public_url(KEY) == f"{BASE_URL}/{KEY}"


def test_public_url_tolerates_trailing_slash_in_base(tmp_path):
    for adapter in (InMemoryImageStorage(BASE_URL + "/"), LocalImageStorage(tmp_path, BASE_URL + "/")):
        assert adapter.public_url(KEY) == f"{BASE_URL}/{KEY}"


async def test_local_put_creates_missing_directories(tmp_path):
    storage = LocalImageStorage(tmp_path / "media", BASE_URL)
    await storage.put("products/new/aaaaaaaaaaaaaaaa.webp", b"x", "image/webp")
    assert (tmp_path / "media" / "products" / "new" / "aaaaaaaaaaaaaaaa.webp").read_bytes() == b"x"


async def test_local_failed_replace_leaves_no_partial_file(tmp_path, monkeypatch):
    storage = LocalImageStorage(tmp_path / "media", BASE_URL)

    def broken_replace(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(local_module.os, "replace", broken_replace)
    with pytest.raises(OSError):
        await storage.put(KEY, b"data", "image/png")
    assert [p for p in (tmp_path / "media").rglob("*") if p.is_file()] == []


async def test_local_io_runs_in_worker_thread(tmp_path, monkeypatch):
    storage = LocalImageStorage(tmp_path / "media", BASE_URL)
    calls: list[str] = []
    original = anyio.to_thread.run_sync

    async def recording_run_sync(func, *args, **kwargs):
        calls.append(getattr(func, "__name__", repr(func)))
        return await original(func, *args, **kwargs)

    monkeypatch.setattr(local_module.anyio.to_thread, "run_sync", recording_run_sync)
    await storage.put(KEY, b"data", "image/png")
    await storage.delete(KEY)
    assert len(calls) == 2


async def test_local_put_never_overwrites_partially_on_success(tmp_path):
    storage = LocalImageStorage(tmp_path / "media", BASE_URL)
    await storage.put(KEY, b"first", "image/png")
    await storage.put(KEY, b"second", "image/png")
    files = [p for p in (tmp_path / "media").rglob("*") if p.is_file()]
    assert files == [tmp_path / "media" / KEY]
    assert files[0].read_bytes() == b"second"
    assert os.path.exists(tmp_path / "media" / KEY)


async def test_local_put_leaves_file_world_readable(tmp_path):
    # mkstemp creates 0600; a web server running as another user (Caddy) must read it.
    storage = LocalImageStorage(tmp_path / "media", BASE_URL)
    await storage.put(KEY, b"data", "image/png")
    mode = (tmp_path / "media" / KEY).stat().st_mode & 0o777
    assert mode == 0o644
