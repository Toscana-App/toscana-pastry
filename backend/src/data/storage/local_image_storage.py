"""ImageStorage on the local disk under MEDIA_ROOT (US-IMG-01).

Writes are atomic (temporary file in the target directory, then
``os.replace``) and every filesystem call runs in a worker thread so the
event loop never blocks.
"""

import os
import tempfile
from pathlib import Path

import anyio

from domain.image_storage import ImageStorageUnavailable, validate_storage_key

# mkstemp creates files as 0600; photos are public, and in production a web
# server running as another user (Caddy) may serve MEDIA_ROOT directly.
PUBLIC_FILE_MODE = 0o644


class LocalImageStorage:
    def __init__(self, root: Path, public_base_url: str) -> None:
        self.root = Path(root)
        self.public_base_url = public_base_url.rstrip("/")

    def _path(self, key: str) -> Path:
        return self.root.joinpath(*validate_storage_key(key).split("/"))

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        target = self._path(key)
        await _run(_write_atomically, target, data)

    async def delete(self, key: str) -> None:
        target = self._path(key)
        await _run(_unlink_if_present, target)

    def public_url(self, key: str) -> str:
        return f"{self.public_base_url}/{validate_storage_key(key)}"


async def _run(func, *args) -> None:
    try:
        await anyio.to_thread.run_sync(func, *args)
    except OSError as error:
        raise ImageStorageUnavailable(type(error).__name__) from error


def _write_atomically(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=".upload-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as tmp:
            os.fchmod(tmp.fileno(), PUBLIC_FILE_MODE)
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_name, target)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def _unlink_if_present(target: Path) -> None:
    target.unlink(missing_ok=True)
