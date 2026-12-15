"""ImageStorage on an S3 compatible bucket: Garage in production (US-IMG-04).

The client is a boto3 S3 client (or anything with the same ``put_object``
and ``delete_object``). boto3 is synchronous, so every call runs in a worker
thread. Garage implements no ACLs, so none are sent: access is per key and
bucket, and the public reads photos through Garage's web endpoint, whose
host is ``public_base_url``.
"""

from functools import partial
from typing import Any

import anyio
import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from domain.image_storage import ImageStorageUnavailable, validate_storage_key

# Keys are content-hashed (US-IMG-01), so an object never changes.
IMMUTABLE_CACHE_CONTROL = "public, max-age=31536000, immutable"

# botocore defaults are 60 s per timeout; a hung Garage would hold an upload
# (and a worker thread) for minutes. Retries use the standard backoff mode.
S3_CONNECT_TIMEOUT_SECONDS = 5
S3_READ_TIMEOUT_SECONDS = 30
S3_MAX_ATTEMPTS = 3
S3_RETRY_MODE = "standard"

_S3_ERRORS = (BotoCoreError, ClientError)


class S3ImageStorage:
    def __init__(self, client: Any, bucket: str, public_base_url: str) -> None:
        self.client = client
        self.bucket = bucket
        self.public_base_url = public_base_url.rstrip("/")

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        call = partial(
            self.client.put_object,
            Bucket=self.bucket,
            Key=validate_storage_key(key),
            Body=data,
            ContentType=content_type,
            CacheControl=IMMUTABLE_CACHE_CONTROL,
        )
        await _run(call)

    async def delete(self, key: str) -> None:
        # S3 answers 204 for a missing key, so this is idempotent.
        call = partial(
            self.client.delete_object, Bucket=self.bucket, Key=validate_storage_key(key)
        )
        await _run(call)

    def public_url(self, key: str) -> str:
        return f"{self.public_base_url}/{validate_storage_key(key)}"


async def _run(call: Any) -> None:
    try:
        await anyio.to_thread.run_sync(call)
    except _S3_ERRORS as error:
        raise ImageStorageUnavailable(type(error).__name__) from error


def build_s3_client(
    *,
    endpoint_url: str,
    region: str,
    access_key_id: str,
    secret_access_key: str,
    addressing_style: str,
) -> Any:
    """A boto3 S3 client for Garage: signature v4, the configured addressing,
    short timeouts and bounded retries."""
    return boto3.client(
        "s3",
        endpoint_url=endpoint_url,
        region_name=region,
        aws_access_key_id=access_key_id,
        aws_secret_access_key=secret_access_key,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": addressing_style},
            connect_timeout=S3_CONNECT_TIMEOUT_SECONDS,
            read_timeout=S3_READ_TIMEOUT_SECONDS,
            retries={"max_attempts": S3_MAX_ATTEMPTS, "mode": S3_RETRY_MODE},
        ),
    )
