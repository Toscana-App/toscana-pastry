"""Static serving of public product media (US-IMG-01).

Product image keys are versioned by content hash, so a URL never changes
content: responses are cacheable forever. Directory listing stays off.
"""

from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from core.config import IMAGE_STORAGE_LOCAL

IMMUTABLE_CACHE_CONTROL = "public, max-age=31536000, immutable"


class MediaStaticFiles(StaticFiles):
    def __init__(self, *args, **kwargs) -> None:
        kwargs.setdefault("html", False)
        super().__init__(*args, **kwargs)

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        response.headers["X-Content-Type-Options"] = "nosniff"
        if response.status_code in (200, 304):
            response.headers["Cache-Control"] = IMMUTABLE_CACHE_CONTROL
        return response


def mount_local_media(app: Starlette, settings: Any) -> bool:
    """Serve MEDIA_ROOT at /media only when photos live on the local disk.

    With S3 the public reads photos from the bucket's web endpoint, so the API
    neither creates MEDIA_ROOT nor exposes whatever an old deploy left there.
    """
    if settings.IMAGE_STORAGE != IMAGE_STORAGE_LOCAL:
        return False
    media_dir = Path(settings.MEDIA_ROOT)
    media_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/media", MediaStaticFiles(directory=media_dir), name="media")
    return True
