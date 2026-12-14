"""Static serving of public product media (US-IMG-01).

Product image keys are versioned by content hash, so a URL never changes
content: responses are cacheable forever. Directory listing stays off.
"""

from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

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
