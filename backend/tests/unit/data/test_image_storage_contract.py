"""Same contract for every ImageStorage adapter (US-IMG-01 T2)."""

import os
import socket
import uuid

import anyio
import pytest
from moto.server import ThreadedMotoServer

from data.storage import local_image_storage as local_module
from data.storage.local_image_storage import LocalImageStorage
from data.storage.s3_image_storage import (
    IMMUTABLE_CACHE_CONTROL,
    S3ImageStorage,
    build_s3_client,
)
from domain.image_storage import ImageStorageUnavailable
from image_storage_fakes import InMemoryImageStorage

BASE_URL = "https://img.example.com/media"
KEY = "products/p1/0123456789abcdef.png"


S3_REGION = "garage"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="module")
def s3_endpoint():
    """A real HTTP S3 endpoint (moto in server mode), like Garage's S3 API."""
    port = _free_port()
    server = ThreadedMotoServer(ip_address="127.0.0.1", port=port, verbose=False)
    server.start()
    yield f"http://127.0.0.1:{port}"
    server.stop()


def _s3_client(endpoint: str):
    # Same factory production uses: path-style addressing and signature v4.
    return build_s3_client(
        endpoint_url=endpoint,
        region=S3_REGION,
        access_key_id="test-key",
        secret_access_key="test-secret",
        addressing_style="path",
    )


@pytest.fixture
def s3_storage(s3_endpoint):
    client = _s3_client(s3_endpoint)
    bucket = f"fotos-{uuid.uuid4().hex[:12]}"
    client.create_bucket(
        Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": S3_REGION}
    )
    return S3ImageStorage(client, bucket, BASE_URL)


@pytest.fixture(params=["memory", "local", "s3"])
def storage(request, tmp_path):
    if request.param == "memory":
        return InMemoryImageStorage(BASE_URL)
    if request.param == "s3":
        return request.getfixturevalue("s3_storage")
    return LocalImageStorage(tmp_path / "media", BASE_URL)


def _bucket_keys(storage: S3ImageStorage) -> list[str]:
    listing = storage.client.list_objects_v2(Bucket=storage.bucket)
    return [item["Key"] for item in listing.get("Contents", [])]


async def _read(storage, key: str) -> bytes:
    if isinstance(storage, LocalImageStorage):
        return (storage.root / key).read_bytes()
    if isinstance(storage, S3ImageStorage):
        return storage.client.get_object(Bucket=storage.bucket, Key=key)["Body"].read()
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


@pytest.mark.parametrize(
    "key",
    ["../escape.png", "/abs/x.png", "products\\x.png", "products/../../x.png", ""],
)
async def test_unsafe_key_is_rejected_without_touching_disk(storage, key, tmp_path):
    before = sorted(p for p in tmp_path.rglob("*"))
    with pytest.raises(ValueError):
        await storage.put(key, b"data", "image/png")
    with pytest.raises(ValueError):
        await storage.delete(key)
    assert sorted(p for p in tmp_path.rglob("*")) == before
    if isinstance(storage, S3ImageStorage):
        assert _bucket_keys(storage) == []


def test_public_url_is_base_slash_key(storage):
    assert storage.public_url(KEY) == f"{BASE_URL}/{KEY}"


def test_public_url_tolerates_trailing_slash_in_base(tmp_path):
    adapters = (
        InMemoryImageStorage(BASE_URL + "/"),
        LocalImageStorage(tmp_path, BASE_URL + "/"),
        S3ImageStorage(object(), "fotos", BASE_URL + "/"),
    )
    for adapter in adapters:
        assert adapter.public_url(KEY) == f"{BASE_URL}/{KEY}"


async def test_local_put_creates_missing_directories(tmp_path):
    storage = LocalImageStorage(tmp_path / "media", BASE_URL)
    await storage.put("products/new/aaaaaaaaaaaaaaaa.webp", b"x", "image/webp")
    assert (
        tmp_path / "media" / "products" / "new" / "aaaaaaaaaaaaaaaa.webp"
    ).read_bytes() == b"x"


async def test_local_failed_replace_leaves_no_partial_file(tmp_path, monkeypatch):
    storage = LocalImageStorage(tmp_path / "media", BASE_URL)

    def broken_replace(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(local_module.os, "replace", broken_replace)
    with pytest.raises(ImageStorageUnavailable) as failure:
        await storage.put(KEY, b"data", "image/png")
    assert isinstance(failure.value.__cause__, OSError)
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
    assert os.path.exists(tmp_path / "media" / KEY)  # noqa: ASYNC240 - test assert


async def test_local_put_leaves_file_world_readable(tmp_path):
    # mkstemp creates 0600; a web server running as another user (Caddy) must read it.
    storage = LocalImageStorage(tmp_path / "media", BASE_URL)
    await storage.put(KEY, b"data", "image/png")
    mode = (tmp_path / "media" / KEY).stat().st_mode & 0o777
    assert mode == 0o644


async def test_delete_removes_the_object(storage):
    await storage.put(KEY, b"data", "image/png")
    await storage.delete(KEY)
    if isinstance(storage, S3ImageStorage):
        assert _bucket_keys(storage) == []
    elif isinstance(storage, LocalImageStorage):
        assert not (storage.root / KEY).exists()
    else:
        assert KEY not in storage.objects


# --- S3 over HTTP (moto server mode), what Garage will see -------------------


async def test_s3_object_keeps_content_type_and_immutable_cache(s3_storage):
    await s3_storage.put(KEY, b"RIFF-webp", "image/webp")
    head = s3_storage.client.head_object(Bucket=s3_storage.bucket, Key=KEY)
    assert head["ContentType"] == "image/webp"
    assert head["CacheControl"] == IMMUTABLE_CACHE_CONTROL


async def test_s3_object_is_not_made_public_with_an_acl(s3_storage):
    # Garage has no ACLs: the public reads through its web endpoint instead.
    await s3_storage.put(KEY, b"data", "image/webp")
    acl = s3_storage.client.get_object_acl(Bucket=s3_storage.bucket, Key=KEY)
    grantees = [grant["Grantee"].get("URI", "") for grant in acl["Grants"]]
    assert not any(uri.endswith("/global/AllUsers") for uri in grantees)


async def test_s3_requests_use_path_style_and_sigv4(s3_endpoint, s3_storage):
    seen = []

    def capture(request, **_):
        seen.append((request.url, request.headers.get("Authorization", b"")))

    s3_storage.client.meta.events.register("before-send.s3.PutObject", capture)
    await s3_storage.put(KEY, b"data", "image/webp")

    [(url, authorization)] = seen
    assert url == f"{s3_endpoint}/{s3_storage.bucket}/{KEY}"
    if isinstance(authorization, bytes):
        authorization = authorization.decode()
    assert authorization.startswith("AWS4-HMAC-SHA256 ")
    assert f"/{S3_REGION}/s3/aws4_request" in authorization


def test_build_s3_client_uses_the_configured_endpoint_and_region(s3_endpoint):
    client = _s3_client(s3_endpoint)
    assert client.meta.endpoint_url == s3_endpoint
    assert client.meta.region_name == S3_REGION
    assert client.meta.config.s3["addressing_style"] == "path"
    assert client.meta.config.signature_version == "s3v4"


def test_build_s3_client_fails_fast_with_bounded_retries(s3_endpoint):
    # A hung Garage must not hold an upload for botocore's 60 s defaults.
    config = _s3_client(s3_endpoint).meta.config
    assert config.connect_timeout == 5
    assert config.read_timeout == 30
    # botocore stores max_attempts=3 (retries) as 4 attempts in total.
    assert config.retries == {"mode": "standard", "total_max_attempts": 4}


async def test_s3_put_to_a_missing_bucket_is_storage_unavailable(s3_endpoint):
    storage = S3ImageStorage(_s3_client(s3_endpoint), "no-such-bucket", BASE_URL)
    with pytest.raises(ImageStorageUnavailable):
        await storage.put(KEY, b"data", "image/png")
