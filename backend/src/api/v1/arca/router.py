"""Admin-only proxy to arca-processor (ARCA documents module).

The admin panel calls ``/api/v1/admin/arca/<path>`` with its session; this
route checks the admin role and forwards the call to arca-processor with the
server-only ``ARCA_API_TOKEN``. The token never reaches the browser.
"""

from urllib.parse import unquote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from starlette.background import BackgroundTask

from api.v1.arca.dependencies import get_arca_processor_client
from api.v1.dependencies import require_admin
from data.arca.processor_client import ArcaProcessorClient, ArcaProcessorUnavailableError
from domain.models import User

ARCA_PROXY_PREFIX = "/admin/arca"
API_PREFIX = "/api/v1"
PROXIED_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]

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


def _upstream_path(request: Request, path: str) -> str:
    """The path after the proxy prefix, with its percent-encoding untouched."""
    raw = request.scope.get("raw_path", b"").split(b"?", 1)[0].decode("latin-1")
    marker = f"{API_PREFIX}{ARCA_PROXY_PREFIX}"
    index = raw.find(marker)
    if index == -1:
        return f"/{path}"
    return raw[index + len(marker):] or "/"


def _is_safe(upstream_path: str) -> bool:
    decoded = unquote(upstream_path).replace("\\", "/")
    return all(segment not in (".", "..") for segment in decoded.split("/"))


def _has_body(request: Request) -> bool:
    return "content-length" in request.headers or "transfer-encoding" in request.headers


@router.api_route("/{path:path}", methods=PROXIED_METHODS, include_in_schema=False)
async def proxy_to_arca_processor(
    path: str,
    request: Request,
    _admin: User = Depends(require_admin),
    client: ArcaProcessorClient = Depends(get_arca_processor_client),
) -> Response:
    upstream_path = _upstream_path(request, path)
    if not _is_safe(upstream_path):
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
            502, "arca_unauthorized", "Credencial de ARCA rechazada", UNAUTHORIZED_DETAIL
        )

    headers = {
        name: upstream.response.headers[name]
        for name in FORWARDED_RESPONSE_HEADERS
        if name in upstream.response.headers
    }
    headers["cache-control"] = NO_STORE
    return StreamingResponse(
        upstream.response.aiter_bytes(),
        status_code=upstream.response.status_code,
        headers=headers,
        background=BackgroundTask(upstream.aclose),
    )
