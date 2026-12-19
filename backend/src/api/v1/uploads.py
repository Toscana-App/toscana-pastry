"""Bounded reads of uploaded files (US-SEC-06).

``await file.read()`` loads the whole upload into memory before any size check.
``read_upload_capped`` reads in chunks and stops one byte past the cap, so the
caller can still tell "too large" apart without holding the rest.
"""

from typing import Protocol

UPLOAD_CHUNK_BYTES = 1024 * 1024


class AsyncReadable(Protocol):
    async def read(self, size: int = -1) -> bytes: ...


async def read_upload_capped(
    file: AsyncReadable,
    max_bytes: int,
    chunk_bytes: int = UPLOAD_CHUNK_BYTES,
) -> bytes:
    """Return the upload, or its first ``max_bytes + 1`` bytes when it is larger."""
    data = bytearray()
    while len(data) <= max_bytes:
        chunk = await file.read(chunk_bytes)
        if not chunk:
            break
        data.extend(chunk)
    return bytes(data[: max_bytes + 1])
