"""S3ImageStorage against a recording client (US-IMG-04 T2).

The S3 contract against moto lives in test_image_storage_contract.py; these
tests pin down exactly what reaches the client, with no network.
"""

import threading

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError, ReadTimeoutError

from data.storage.s3_image_storage import IMMUTABLE_CACHE_CONTROL, S3ImageStorage
from domain.image_storage import ImageStorageUnavailable

BUCKET = "fotos.tienda.example.com"
BASE_URL = "https://fotos.tienda.example.com"
KEY = "products/p1/0123456789abcdef.webp"


class RecordingClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.threads: list[int] = []

    def put_object(self, **kwargs):
        self.calls.append(("put_object", kwargs))
        self.threads.append(threading.get_ident())
        return {}

    def delete_object(self, **kwargs):
        self.calls.append(("delete_object", kwargs))
        self.threads.append(threading.get_ident())
        return {}


@pytest.fixture
def client():
    return RecordingClient()


@pytest.fixture
def storage(client):
    return S3ImageStorage(client, BUCKET, BASE_URL)


async def test_put_sends_content_type_and_immutable_cache_control_without_acl(
    storage, client
):
    await storage.put(KEY, b"RIFF....WEBP", "image/webp")

    assert client.calls == [
        (
            "put_object",
            {
                "Bucket": BUCKET,
                "Key": KEY,
                "Body": b"RIFF....WEBP",
                "ContentType": "image/webp",
                "CacheControl": IMMUTABLE_CACHE_CONTROL,
            },
        )
    ]
    assert IMMUTABLE_CACHE_CONTROL == "public, max-age=31536000, immutable"
    assert not any("ACL" in name for _, kwargs in client.calls for name in kwargs)


async def test_delete_sends_bucket_and_key(storage, client):
    await storage.delete(KEY)
    assert client.calls == [("delete_object", {"Bucket": BUCKET, "Key": KEY})]


async def test_client_calls_run_off_the_event_loop_thread(storage, client):
    loop_thread = threading.get_ident()
    await storage.put(KEY, b"x", "image/webp")
    await storage.delete(KEY)
    assert client.threads and all(t != loop_thread for t in client.threads)


@pytest.mark.parametrize(
    "key", ["../escape.webp", "/abs/x.webp", "products\\x.webp", ""]
)
async def test_unsafe_key_never_reaches_the_client(storage, client, key):
    with pytest.raises(ValueError):
        await storage.put(key, b"x", "image/webp")
    with pytest.raises(ValueError):
        await storage.delete(key)
    with pytest.raises(ValueError):
        storage.public_url(key)
    assert client.calls == []


def test_public_url_uses_the_public_photo_domain(client):
    storage = S3ImageStorage(client, BUCKET, BASE_URL + "/")
    assert storage.public_url(KEY) == f"{BASE_URL}/{KEY}"


async def test_client_errors_propagate(storage):
    class Failing(RecordingClient):
        def put_object(self, **kwargs):
            raise RuntimeError("503 from Garage")

    with pytest.raises(RuntimeError, match="503"):
        await S3ImageStorage(Failing(), BUCKET, BASE_URL).put(KEY, b"x", "image/webp")


def _no_such_bucket() -> ClientError:
    return ClientError({"Error": {"Code": "NoSuchBucket", "Message": "x"}}, "PutObject")


@pytest.mark.parametrize(
    "error",
    [
        EndpointConnectionError(endpoint_url="http://garage:3900"),
        ReadTimeoutError(endpoint_url="http://garage:3900"),
        _no_such_bucket(),
    ],
    ids=["unreachable", "timeout", "client-error"],
)
async def test_storage_failures_become_image_storage_unavailable(error):
    class Failing(RecordingClient):
        def put_object(self, **kwargs):
            raise error

        def delete_object(self, **kwargs):
            raise error

    storage = S3ImageStorage(Failing(), BUCKET, BASE_URL)
    with pytest.raises(ImageStorageUnavailable) as put_failure:
        await storage.put(KEY, b"x", "image/webp")
    assert put_failure.value.__cause__ is error
    with pytest.raises(ImageStorageUnavailable):
        await storage.delete(KEY)
