"""Bounded upload reads (US-SEC-06 T5-T6)."""

import pytest

from api.v1.uploads import UPLOAD_CHUNK_BYTES, read_upload_capped


class _SpyUpload:
    def __init__(self, data: bytes) -> None:
        self._data = data
        self._offset = 0
        self.bytes_read = 0
        self.calls = 0

    async def read(self, size: int = -1) -> bytes:
        self.calls += 1
        if size < 0:
            size = len(self._data) - self._offset
        chunk = self._data[self._offset : self._offset + size]
        self._offset += len(chunk)
        self.bytes_read += len(chunk)
        return chunk


def test_chunk_is_1_mib():
    assert UPLOAD_CHUNK_BYTES == 1024 * 1024


@pytest.mark.asyncio
async def test_returns_the_whole_file_when_under_the_cap():
    upload = _SpyUpload(b"abc" * 10)
    data = await read_upload_capped(upload, max_bytes=100, chunk_bytes=8)
    assert data == b"abc" * 10


@pytest.mark.asyncio
async def test_returns_the_whole_file_at_the_cap():
    upload = _SpyUpload(b"x" * 100)
    data = await read_upload_capped(upload, max_bytes=100, chunk_bytes=8)
    assert len(data) == 100


@pytest.mark.asyncio
async def test_stops_reading_once_over_the_cap():
    upload = _SpyUpload(b"x" * 10_000)
    data = await read_upload_capped(upload, max_bytes=100, chunk_bytes=8)
    assert len(data) == 101
    assert upload.bytes_read <= 100 + 8
    assert upload.calls <= 13


@pytest.mark.asyncio
async def test_empty_file_returns_empty_bytes():
    assert await read_upload_capped(_SpyUpload(b""), max_bytes=100) == b""
