"""Admin proxy to arca-processor: the ARCA token never reaches the browser.

The frontend calls ``/api/v1/admin/arca/*`` with its session cookie; the
backend checks the admin role and forwards to arca-processor with the
server-only ``ARCA_API_TOKEN``.
"""

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from api.v1.arca.dependencies import get_arca_processor_client
from api.v1.auth.dependencies import get_user_repository
from data.arca.processor_client import ArcaProcessorClient
from data.db import get_db
from data.models import Base
from data.repositories.sql_user_repository import SQLUserRepository
from domain.models import User, UserRole
from main import app
from session_support import login_as

PROCESSOR_BASE = "http://arca-processor.test/api"
SERVER_TOKEN = "server-only-token"
PREFIX = "/api/v1/admin/arca"


class ClosingTransport(httpx.MockTransport):
    """MockTransport that records whether the client closed it."""

    def __init__(self, handler) -> None:
        super().__init__(handler)
        self.closed = False

    async def aclose(self) -> None:
        self.closed = True


class TrackedStream(httpx.AsyncByteStream):
    """Response body that yields one chunk, then optionally fails mid-way."""

    def __init__(self, fail: bool) -> None:
        self.fail = fail
        self.closed = False

    async def __aiter__(self):
        yield b"%PDF-1.4 first chunk"
        if self.fail:
            raise httpx.ReadError("connection reset mid-download")
        yield b" last chunk"

    async def aclose(self) -> None:
        self.closed = True


class Recorder:
    """Fake arca-processor: records the forwarded request, answers a canned response."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.bodies: list[bytes] = []
        self.response = httpx.Response(200, json={"success": True})
        self.error: Exception | None = None
        self.transport: ClosingTransport | None = None

    async def handler(self, request: httpx.Request) -> httpx.Response:
        self.bodies.append(await request.aread())
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return self.response


@pytest_asyncio.fixture
async def db_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
        engine, expire_on_commit=False, class_=AsyncSession
    )
    async with factory() as session:
        yield session
    await engine.dispose()


@pytest.fixture
def processor() -> Recorder:
    return Recorder()


def _client_for(recorder: Recorder, token: str = SERVER_TOKEN) -> ArcaProcessorClient:
    recorder.transport = ClosingTransport(recorder.handler)
    return ArcaProcessorClient(
        base_url=PROCESSOR_BASE,
        token=token,
        timeout_seconds=5.0,
        transport=recorder.transport,
    )


@pytest_asyncio.fixture
async def client(db_session, processor: Recorder):
    async def override_get_db():
        yield db_session

    async def override_get_user_repository():
        yield SQLUserRepository(db_session)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_user_repository] = override_get_user_repository
    app.dependency_overrides[get_arca_processor_client] = lambda: _client_for(processor)

    user_repo = SQLUserRepository(db_session)
    await user_repo.save(User(email="admin@example.com", role=UserRole.ADMIN))
    await user_repo.save(User(email="negocio@example.com", role=UserRole.NEGOCIO))
    await user_repo.save(User(email="customer@example.com", role=UserRole.CUSTOMER))

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as async_client:
            yield async_client
    finally:
        app.dependency_overrides = {}


async def _auth_for(client: AsyncClient, email: str) -> dict:
    tokens = await login_as(client, email=email)
    return {"Authorization": f"Bearer {tokens.access_token}"}


@pytest.mark.asyncio
async def test_anonymous_gets_401_and_nothing_is_forwarded(client, processor):
    response = await client.get(f"{PREFIX}/files/")

    assert response.status_code == 401
    assert processor.requests == []


@pytest.mark.asyncio
@pytest.mark.parametrize("email", ["negocio@example.com", "customer@example.com"])
async def test_non_admin_gets_403_and_nothing_is_forwarded(client, processor, email):
    headers = await _auth_for(client, email)

    response = await client.get(f"{PREFIX}/files/", headers=headers)

    assert response.status_code == 403
    assert processor.requests == []


@pytest.mark.asyncio
async def test_admin_get_is_forwarded_with_the_server_token(client, processor):
    headers = await _auth_for(client, "admin@example.com")
    processor.response = httpx.Response(200, json={"success": True, "invoices": []})

    response = await client.get(f"{PREFIX}/invoices/?fileId=7", headers=headers)

    assert response.status_code == 200
    assert response.json() == {"success": True, "invoices": []}
    forwarded = processor.requests[0]
    assert str(forwarded.url) == f"{PROCESSOR_BASE}/invoices/?fileId=7"
    assert forwarded.method == "GET"
    assert forwarded.headers["authorization"] == f"Bearer {SERVER_TOKEN}"


@pytest.mark.asyncio
async def test_user_credentials_are_not_forwarded(client, processor):
    headers = await _auth_for(client, "admin@example.com")
    client.cookies.set("auth_token", "session-cookie")

    await client.get(f"{PREFIX}/files/", headers=headers)

    forwarded = processor.requests[0]
    assert forwarded.headers["authorization"] == f"Bearer {SERVER_TOKEN}"
    assert "cookie" not in forwarded.headers


@pytest.mark.asyncio
async def test_json_body_and_method_are_forwarded(client, processor):
    headers = await _auth_for(client, "admin@example.com")

    response = await client.patch(
        f"{PREFIX}/invoices/12", headers=headers, json={"total": 1500}
    )

    assert response.status_code == 200
    forwarded = processor.requests[0]
    assert forwarded.method == "PATCH"
    assert forwarded.headers["content-type"] == "application/json"
    assert processor.bodies[0] == b'{"total":1500}'


@pytest.mark.asyncio
async def test_multipart_upload_is_forwarded_untouched(client, processor):
    headers = await _auth_for(client, "admin@example.com")

    response = await client.post(
        f"{PREFIX}/invoices/upload",
        headers=headers,
        files={"files": ("f.pdf", b"%PDF-1.4 fake", "application/pdf")},
    )

    assert response.status_code == 200
    forwarded = processor.requests[0]
    assert forwarded.headers["content-type"].startswith(
        "multipart/form-data; boundary="
    )
    assert b"%PDF-1.4 fake" in processor.bodies[0]
    assert b'filename="f.pdf"' in processor.bodies[0]


@pytest.mark.asyncio
async def test_encoded_path_segments_keep_their_encoding(client, processor):
    headers = await _auth_for(client, "admin@example.com")

    await client.get(f"{PREFIX}/files/2026%2F11%2Ffactura.pdf", headers=headers)

    assert processor.requests[0].url.raw_path == b"/api/files/2026%2F11%2Ffactura.pdf"


@pytest.mark.asyncio
async def test_binary_response_is_streamed_back_without_public_caching(
    client, processor
):
    headers = await _auth_for(client, "admin@example.com")
    processor.response = httpx.Response(
        200,
        content=b"%PDF-1.4 doc",
        headers={
            "content-type": "application/pdf",
            "content-disposition": 'inline; filename="factura.pdf"',
            "cache-control": "public, max-age=3600",
            "set-cookie": "processor=1",
        },
    )

    response = await client.get(
        f"{PREFIX}/comprobantes/factura:12/file", headers=headers
    )

    assert response.status_code == 200
    assert response.content == b"%PDF-1.4 doc"
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == 'inline; filename="factura.pdf"'
    assert response.headers["cache-control"] == "no-store"
    assert "set-cookie" not in response.headers


@pytest.mark.asyncio
async def test_processor_client_errors_pass_through(client, processor):
    headers = await _auth_for(client, "admin@example.com")
    processor.response = httpx.Response(
        400, json={"success": False, "error": "File not found"}
    )

    response = await client.get(f"{PREFIX}/files/99", headers=headers)

    assert response.status_code == 400
    assert response.json() == {"success": False, "error": "File not found"}


@pytest.mark.asyncio
@pytest.mark.parametrize("upstream_status", [401, 403])
async def test_processor_rejecting_the_server_token_is_a_502(
    client, processor, upstream_status
):
    """A 401 here would look like an expired session and log the admin out."""
    headers = await _auth_for(client, "admin@example.com")
    processor.response = httpx.Response(
        upstream_status, json={"success": False, "error": "Unauthorized"}
    )

    response = await client.get(f"{PREFIX}/files/", headers=headers)

    assert response.status_code == 502
    body = response.json()
    assert body["code"] == "arca_unauthorized"
    assert "ARCA" in body["detail"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error",
    [
        httpx.ConnectError("connection refused"),
        httpx.ReadTimeout("timed out"),
    ],
)
async def test_processor_down_or_slow_is_a_503(client, processor, error):
    headers = await _auth_for(client, "admin@example.com")
    processor.error = error

    response = await client.get(f"{PREFIX}/_hono/health", headers=headers)

    assert response.status_code == 503
    body = response.json()
    assert body["code"] == "arca_unavailable"
    assert body["detail"] == "El servicio de documentos ARCA no está disponible."


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "path",
    [
        "/files/..%2F..%2Fetc%2Fpasswd",
        "/files/%2e%2e/secret",
        "/files/a/%2E%2E/%2e%2e/secret",
        "/files/..%5C..%5Csecret",
        # Absolute paths: arca-processor would read any container file.
        "/files/%2Fproc/self/environ",
        "/files/%2Fproc%2Fself%2Fenviron",
        "/files/input//etc/passwd",
        # Double-encoded.
        "/files/%252Fproc/self/environ",
        "/files/input/%252e%252e/%252e%252e/server/.env",
        "/files/%25252Fetc/passwd",
        # NUL and home shortcuts.
        "/files/input/f%00.pdf",
        "/files/~/secret",
    ],
)
async def test_unsafe_paths_are_rejected(client, processor, path):
    headers = await _auth_for(client, "admin@example.com")

    response = await client.get(f"{PREFIX}{path}", headers=headers)

    assert response.status_code == 404
    assert processor.requests == []


@pytest.mark.asyncio
async def test_upload_route_accepts_bodies_over_the_global_cap(client, processor):
    """ARCA uploads take several 10 MB files: the 6 MB global cap is too small."""
    headers = await _auth_for(client, "admin@example.com")
    payload = b"x" * (7 * 1024 * 1024)

    response = await client.post(
        f"{PREFIX}/invoices/upload",
        headers=headers,
        files={"files": ("big.pdf", payload, "application/pdf")},
    )

    assert response.status_code == 200


@pytest.mark.asyncio
async def test_other_arca_routes_keep_the_global_cap(client, processor):
    headers = await _auth_for(client, "admin@example.com")
    payload = b"x" * (7 * 1024 * 1024)

    response = await client.post(
        f"{PREFIX}/invoices/process",
        headers={**headers, "content-type": "application/json"},
        content=payload,
    )

    assert response.status_code == 413
    assert processor.requests == []


@pytest.mark.asyncio
async def test_legit_nested_file_path_is_forwarded(client, processor):
    headers = await _auth_for(client, "admin@example.com")

    response = await client.get(
        f"{PREFIX}/files/finalized%2F2026-11%2F30-12345678-9_1.pdf", headers=headers
    )

    assert response.status_code == 200
    assert len(processor.requests) == 1


@pytest.mark.asyncio
async def test_finished_download_closes_the_upstream_client(client, processor):
    headers = await _auth_for(client, "admin@example.com")
    stream = TrackedStream(fail=False)
    processor.response = httpx.Response(
        200, stream=stream, headers={"content-type": "application/pdf"}
    )

    response = await client.get(
        f"{PREFIX}/comprobantes/factura:1/file", headers=headers
    )

    assert response.content == b"%PDF-1.4 first chunk last chunk"
    assert stream.closed
    assert processor.transport is not None and processor.transport.closed


@pytest.mark.asyncio
async def test_download_cut_mid_stream_still_closes_the_upstream_client(
    client, processor
):
    headers = await _auth_for(client, "admin@example.com")
    stream = TrackedStream(fail=True)
    processor.response = httpx.Response(
        200, stream=stream, headers={"content-type": "application/pdf"}
    )

    with pytest.raises(httpx.ReadError):
        await client.get(f"{PREFIX}/comprobantes/factura:1/file", headers=headers)

    assert stream.closed
    assert processor.transport is not None and processor.transport.closed


@pytest.mark.asyncio
async def test_client_disconnect_closes_the_upstream_client(processor):
    """The browser closing the tab stops the body generator: it must clean up."""
    from api.v1.arca.router import stream_and_close

    stream = TrackedStream(fail=False)
    processor.response = httpx.Response(200, stream=stream)
    upstream = await _client_for(processor).open(
        method="GET", raw_path="/files/x", raw_query="", headers={}, body=None
    )

    body = stream_and_close(upstream)
    assert await body.__anext__() == b"%PDF-1.4 first chunk"
    await body.aclose()  # what Starlette does when the client goes away

    assert stream.closed
    assert processor.transport is not None and processor.transport.closed
