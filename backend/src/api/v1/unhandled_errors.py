"""Answer unhandled errors with a generic 500 and log the details (US-SEC-13).

Starlette's ``ServerErrorMiddleware`` sits outside every user middleware, so a
500 it builds never gets CORS headers and the browser reports a CORS error
instead. This ASGI middleware is added before ``CORSMiddleware`` (CORS wraps
it): it catches the exception, logs it with the traceback and an ``error_id``,
and answers ``{"detail": "<Spanish message>", "error_id": "<uuid4>"}``, the
shape ``frontend/src/lib/api.ts`` reads. Nothing about the exception reaches
the client.
"""

import json
import logging
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)

GENERIC_500_DETAIL = "Ocurrió un error inesperado. Probá de nuevo en unos minutos."

_STATUS_INTERNAL_ERROR = 500


async def _send_generic_500(send: Send, error_id: str) -> None:
    body = json.dumps(
        {"detail": GENERIC_500_DETAIL, "error_id": error_id}, ensure_ascii=False
    ).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": _STATUS_INTERNAL_ERROR,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode("ascii")),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


class UnhandledErrorMiddleware:
    """Turn any exception that escapes the app into a generic JSON 500."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def tracking_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception as exc:
            if response_started:
                # Part of the response is already out; let the server close it.
                raise
            error_id = str(uuid.uuid4())
            # Path only: the query string may carry personal data.
            logger.exception(
                "unhandled error error_id=%s method=%s path=%s error=%s",
                error_id,
                scope.get("method"),
                scope.get("path"),
                type(exc).__name__,
            )
            await _send_generic_500(send, error_id)
