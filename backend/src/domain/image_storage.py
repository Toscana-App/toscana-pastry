"""Port for storing product images and the versioned key builder (US-IMG-01).

Keys are relative POSIX paths such as ``products/<product_id>/<hash>.<ext>``.
A key is derived from the bytes it stores, so a key never changes content and
public URLs can be cached forever.
"""

import hashlib
import re
from typing import Protocol

PRODUCT_IMAGE_PREFIX = "products"
KEY_HASH_HEX_CHARS = 16

_SAFE_SEGMENT = re.compile(r"^[A-Za-z0-9_.-]+$")
_SAFE_EXTENSION = re.compile(r"^[a-z0-9]+$")


class ImageStorageUnavailable(Exception):
    """The store could not take the write or delete right now; a retry may work.

    Adapters raise it for I/O failures (disk, network, S3 errors) so callers
    can answer 503 without knowing which backend is configured. Programming
    errors, such as an unsafe key, still raise their own exceptions.
    """


class ImageStorage(Protocol):
    """Puts and deletes raise ImageStorageUnavailable when the store fails."""

    async def put(self, key: str, data: bytes, content_type: str) -> None: ...

    async def delete(self, key: str) -> None: ...

    def public_url(self, key: str) -> str: ...


def _check_segment(segment: str, what: str) -> None:
    if segment in ("", ".", "..") or not _SAFE_SEGMENT.match(segment):
        raise ValueError(f"unsafe {what}: {segment!r}")


def validate_storage_key(key: str) -> str:
    """Return ``key`` when it is a relative path that stays under the root."""
    if not key or key.startswith("/") or "\\" in key:
        raise ValueError(f"unsafe storage key: {key!r}")
    for segment in key.split("/"):
        _check_segment(segment, "storage key segment")
    return key


def product_image_key(product_id: str, data: bytes, ext: str) -> str:
    _check_segment(product_id, "product id")
    if not _SAFE_EXTENSION.match(ext):
        raise ValueError(f"unsafe image extension: {ext!r}")
    digest = hashlib.sha256(data).hexdigest()[:KEY_HASH_HEX_CHARS]
    return f"{PRODUCT_IMAGE_PREFIX}/{product_id}/{digest}.{ext}"
