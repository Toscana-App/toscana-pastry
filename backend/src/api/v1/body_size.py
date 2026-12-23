"""Reject request bodies over a fixed size before they reach a route (US-SEC-06).

Starlette does not cap the body: a client could stream gigabytes into
``request.body()``, a JSON parse or a multipart spool. This ASGI middleware
answers 413 when ``Content-Length`` is over the cap and, when the header is
missing (chunked upload), counts the bytes as they arrive and stops at the cap.

The 413 body is ``{"detail": "<Spanish message>"}``, the shape
``frontend/src/lib/api.ts`` reads.
"""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass

from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# 5 MiB is the largest upload the API accepts (imports, product images,
# receipts); the extra MiB leaves room for the multipart envelope.
MAX_REQUEST_BYTES = 6 * 1024 * 1024

BODY_TOO_LARGE_DETAIL = (
    "El pedido supera el tamaño máximo permitido (6 MB). Enviá un archivo más chico."
)

# Product image upload (US-IMG-02, DI4 + DI7): files up to 15 MB are accepted
# because they are re-encoded; the extra MiB covers the multipart envelope.
# Only this route gets the larger cap.
MAX_IMAGE_REQUEST_BYTES = 16 * 1024 * 1024
IMAGE_TOO_LARGE_DETAIL = (
    "La imagen supera el tamaño máximo permitido (15 MB). Subí un archivo más chico."
)
PRODUCT_IMAGE_UPLOAD_PATH = re.compile(r"^/api/v1/products/[^/]+/image$")

# ARCA document uploads (admin only, forwarded to arca-processor): several
# files of up to 10 MB each in one request.
MAX_ARCA_UPLOAD_REQUEST_BYTES = 50 * 1024 * 1024
ARCA_UPLOAD_TOO_LARGE_DETAIL = (
    "Los archivos superan el tamaño máximo permitido por envío (50 MB). "
    "Subilos en tandas más chicas."
)
ARCA_UPLOAD_PATH = re.compile(
    r"^/api/v1/admin/arca/(?:invoices/upload|expected-invoices/import)$"
)

_STATUS_TOO_LARGE = 413


@dataclass(frozen=True)
class RouteBodyLimit:
    """A cap that replaces the global one for one method and path pattern."""

    method: str
    path: re.Pattern[str]
    max_bytes: int
    detail: str

    def __post_init__(self) -> None:
        if self.max_bytes < 1:
            raise ValueError("max_bytes must be at least 1")

    def matches(self, scope: Scope) -> bool:
        return scope.get("method") == self.method and bool(
            self.path.fullmatch(scope.get("path", ""))
        )


PRODUCT_IMAGE_UPLOAD_LIMIT = RouteBodyLimit(
    method="POST",
    path=PRODUCT_IMAGE_UPLOAD_PATH,
    max_bytes=MAX_IMAGE_REQUEST_BYTES,
    detail=IMAGE_TOO_LARGE_DETAIL,
)


ARCA_UPLOAD_LIMIT = RouteBodyLimit(
    method="POST",
    path=ARCA_UPLOAD_PATH,
    max_bytes=MAX_ARCA_UPLOAD_REQUEST_BYTES,
    detail=ARCA_UPLOAD_TOO_LARGE_DETAIL,
)


class BodyTooLargeError(HTTPException):
    """Raised from ``receive`` once the streamed body passes the cap.

    It is an ``HTTPException`` so FastAPI re-raises it from body parsing instead
    of turning it into a generic 400, and its handler answers 413.
    """

    def __init__(self, detail: str = BODY_TOO_LARGE_DETAIL) -> None:
        super().__init__(status_code=_STATUS_TOO_LARGE, detail=detail)


def _declared_length(scope: Scope) -> int | None:
    for name, value in scope.get("headers", []):
        if name == b"content-length":
            try:
                return int(value)
            except ValueError:
                return None
    return None


async def _send_too_large(send: Send, detail: str) -> None:
    body = json.dumps({"detail": detail}).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": _STATUS_TOO_LARGE,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode("ascii")),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


class MaxBodySizeMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        max_bytes: int = MAX_REQUEST_BYTES,
        route_limits: Sequence[RouteBodyLimit] = (),
    ) -> None:
        if max_bytes < 1:
            raise ValueError("max_bytes must be at least 1")
        self.app = app
        self.max_bytes = max_bytes
        self.route_limits = tuple(route_limits)

    def _limit_for(self, scope: Scope) -> tuple[int, str]:
        for limit in self.route_limits:
            if limit.matches(scope):
                return limit.max_bytes, limit.detail
        return self.max_bytes, BODY_TOO_LARGE_DETAIL

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        max_bytes, detail = self._limit_for(scope)
        declared = _declared_length(scope)
        if declared is not None and declared > max_bytes:
            await _send_too_large(send, detail)
            return

        received = 0
        response_started = False

        async def counting_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > max_bytes:
                    raise BodyTooLargeError(detail)
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, counting_receive, tracking_send)
        except BodyTooLargeError:
            # Raised outside a route (where no exception handler runs).
            if response_started:
                raise
            await _send_too_large(send, detail)
