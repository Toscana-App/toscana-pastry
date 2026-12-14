"""Reject request bodies over a fixed size before they reach a route (US-SEC-06).

Starlette does not cap the body: a client could stream gigabytes into
``request.body()``, a JSON parse or a multipart spool. This ASGI middleware
answers 413 when ``Content-Length`` is over the cap and, when the header is
missing (chunked upload), counts the bytes as they arrive and stops at the cap.

The 413 body is ``{"detail": "<Spanish message>"}``, the shape
``frontend/src/lib/api.ts`` reads.
"""

import json

from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# 5 MiB is the largest upload the API accepts (imports, product images,
# receipts); the extra MiB leaves room for the multipart envelope.
MAX_REQUEST_BYTES = 6 * 1024 * 1024

BODY_TOO_LARGE_DETAIL = (
    "El pedido supera el tamaño máximo permitido (6 MB). Enviá un archivo más chico."
)

_STATUS_TOO_LARGE = 413


class BodyTooLargeError(HTTPException):
    """Raised from ``receive`` once the streamed body passes the cap.

    It is an ``HTTPException`` so FastAPI re-raises it from body parsing instead
    of turning it into a generic 400, and its handler answers 413.
    """

    def __init__(self) -> None:
        super().__init__(status_code=_STATUS_TOO_LARGE, detail=BODY_TOO_LARGE_DETAIL)


def _declared_length(scope: Scope) -> int | None:
    for name, value in scope.get("headers", []):
        if name == b"content-length":
            try:
                return int(value)
            except ValueError:
                return None
    return None


async def _send_too_large(send: Send) -> None:
    body = json.dumps({"detail": BODY_TOO_LARGE_DETAIL}).encode("utf-8")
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
    def __init__(self, app: ASGIApp, max_bytes: int = MAX_REQUEST_BYTES) -> None:
        if max_bytes < 1:
            raise ValueError("max_bytes must be at least 1")
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        declared = _declared_length(scope)
        if declared is not None and declared > self.max_bytes:
            await _send_too_large(send)
            return

        received = 0
        response_started = False

        async def counting_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise BodyTooLargeError()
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
            await _send_too_large(send)
