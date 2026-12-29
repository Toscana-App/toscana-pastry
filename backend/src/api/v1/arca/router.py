"""Admin-only proxy to arca-processor (ARCA documents module).

The admin panel calls ``/api/v1/admin/arca/<path>`` with its session; this
route checks the admin role and forwards the call to arca-processor with the
server-only ``ARCA_API_TOKEN``. The token never reaches the browser.
"""

import logging
from collections.abc import AsyncIterator
from urllib.parse import unquote

import httpx
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from api.v1.arca.dependencies import get_arca_processor_client
from api.v1.dependencies import require_admin
from data.arca.processor_client import (
    ArcaProcessorClient,
    ArcaProcessorStream,
    ArcaProcessorUnavailableError,
)
from domain.models import User

logger = logging.getLogger(__name__)

ARCA_PROXY_PREFIX = "/admin/arca"
API_PREFIX = "/api/v1"
PROXY_ROOT = f"{API_PREFIX}{ARCA_PROXY_PREFIX}"
PROXIED_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]

# A path is decoded until it stops changing (double encoding hides `%2F`);
# one that still changes after this many rounds is rejected.
MAX_DECODE_ROUNDS = 5
UNSAFE_SEGMENTS = (".", "..")
# Backslashes, NUL bytes and home shortcuts never appear in a legit path.
UNSAFE_CHARACTERS = ("\\", "\x00", "~")

# Response headers worth passing back. Cookies and caching rules from the
# processor stay out: these are private documents behind an admin session.
FORWARDED_RESPONSE_HEADERS = ("content-type", "content-disposition")
NO_STORE = "no-store"

# The processor rejecting our own token is a server problem, not an expired
# session: a 401 would make the frontend log the admin out.
UPSTREAM_AUTH_STATUSES = (401, 403)

UNAVAILABLE_DETAIL = "El servicio de documentos ARCA no está disponible."
UNAUTHORIZED_DETAIL = (
    "El servicio de documentos ARCA rechazó la credencial del servidor. "
    "Revisá ARCA_API_TOKEN en el backend."
)
NOT_FOUND_DETAIL = "Ruta de ARCA inválida."

router = APIRouter(prefix=ARCA_PROXY_PREFIX, tags=["arca"])


def _problem(status: int, code: str, title: str, detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        media_type="application/problem+json",
        content={
            "type": f"https://toscana.app/problems/{code.replace('_', '-')}",
            "title": title,
            "status": status,
            "detail": detail,
            "code": code,
        },
        headers={"cache-control": NO_STORE},
    )


def _upstream_path(request: Request) -> str | None:
    """The path after the proxy prefix, percent-encoding untouched; None if off-prefix."""
    raw = request.scope.get("raw_path", b"").split(b"?", 1)[0].decode("latin-1")
    if raw == PROXY_ROOT:
        return "/"
    if not raw.startswith(f"{PROXY_ROOT}/"):
        return None
    return raw[len(PROXY_ROOT) :]


def _fully_decoded(path: str) -> str | None:
    for _ in range(MAX_DECODE_ROUNDS):
        decoded = unquote(path)
        if decoded == path:
            return decoded
        path = decoded
    return None


def _is_safe(upstream_path: str) -> bool:
    """Only plain relative segments: no absolute, parent, empty or encoded tricks.

    arca-processor serves absolute file paths, so a decoded `//proc/...` or a
    `%2F` at the start of a segment would read any file in its container.
    """
    decoded = _fully_decoded(upstream_path)
    if decoded is None or not decoded.startswith("/"):
        return False
    if any(char in decoded for char in UNSAFE_CHARACTERS):
        return False
    segments = decoded[1:].split("/")
    # The last segment may be empty: listing routes end in a slash (`/files/`).
    if any(segment == "" for segment in segments[:-1]):
        return False
    return all(segment not in UNSAFE_SEGMENTS for segment in segments)


def _has_body(request: Request) -> bool:
    return "content-length" in request.headers or "transfer-encoding" in request.headers


@router.api_route("/{path:path}", methods=PROXIED_METHODS, include_in_schema=False)
async def proxy_to_arca_processor(
    request: Request,
    _admin: User = Depends(require_admin),
    client: ArcaProcessorClient = Depends(get_arca_processor_client),
) -> Response:
    upstream_path = _upstream_path(request)
    if upstream_path is None or not _is_safe(upstream_path):
        return _problem(404, "arca_invalid_path", "Ruta inválida", NOT_FOUND_DETAIL)

    try:
        upstream = await client.open(
            method=request.method,
            raw_path=upstream_path,
            raw_query=request.url.query,
            headers=request.headers,
            body=request.stream() if _has_body(request) else None,
        )
    except ArcaProcessorUnavailableError:
        return _problem(
            503, "arca_unavailable", "Servicio ARCA no disponible", UNAVAILABLE_DETAIL
        )

    if upstream.response.status_code in UPSTREAM_AUTH_STATUSES:
        await upstream.aclose()
        return _problem(
            502,
            "arca_unauthorized",
            "Credencial de ARCA rechazada",
            UNAUTHORIZED_DETAIL,
        )

    headers = {
        name: upstream.response.headers[name]
        for name in FORWARDED_RESPONSE_HEADERS
        if name in upstream.response.headers
    }
    headers["cache-control"] = NO_STORE
    return StreamingResponse(
        stream_and_close(upstream),
        status_code=upstream.response.status_code,
        headers=headers,
    )


async def stream_and_close(upstream: ArcaProcessorStream) -> AsyncIterator[bytes]:
    """Yield the upstream body and always release the connection.

    A background task would only run after a complete response; the finally
    block also runs when the download is cut or the browser disconnects.
    """
    try:
        async for chunk in upstream.response.aiter_bytes():
            yield chunk
    except httpx.HTTPError as exc:
        logger.warning("arca-processor response cut mid-stream: %s", type(exc).__name__)
        raise
    finally:
        await upstream.aclose()
