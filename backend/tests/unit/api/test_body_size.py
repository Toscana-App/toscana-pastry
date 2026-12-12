"""Request body size middleware (US-SEC-06 T1)."""

from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI, File, Request, UploadFile
from httpx import ASGITransport, AsyncClient

from api.v1.body_size import (
    BODY_TOO_LARGE_DETAIL,
    MAX_REQUEST_BYTES,
    MaxBodySizeMiddleware,
)

LIMIT = 1024


def _app(max_bytes: int = LIMIT) -> FastAPI:
    app = FastAPI()
    app.add_middleware(MaxBodySizeMiddleware, max_bytes=max_bytes)

    @app.post("/echo")
    async def echo(request: Request) -> dict[str, int]:
        return {"size": len(await request.body())}

    @app.post("/json")
    async def echo_json(payload: dict) -> dict[str, int]:
        return {"keys": len(payload)}

    @app.post("/upload")
    async def upload(file: UploadFile = File(...)) -> dict[str, int]:
        return {"size": len(await file.read())}

    @app.get("/ping")
    async def ping() -> dict[str, bool]:
        return {"ok": True}

    return app


def _client(app: FastAPI) -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _chunks(total: int, size: int = 256) -> AsyncIterator[bytes]:
    sent = 0
    while sent < total:
        part = min(size, total - sent)
        sent += part
        yield b"x" * part


def test_default_limit_is_6_mib():
    assert MAX_REQUEST_BYTES == 6 * 1024 * 1024


def test_detail_is_spanish():
    assert BODY_TOO_LARGE_DETAIL.startswith("El pedido supera")


@pytest.mark.asyncio
async def test_small_body_passes():
    async with _client(_app()) as client:
        response = await client.post("/echo", content=b"x" * LIMIT)

    assert response.status_code == 200
    assert response.json() == {"size": LIMIT}


@pytest.mark.asyncio
async def test_content_length_over_the_limit_is_413_before_the_route():
    async with _client(_app()) as client:
        response = await client.post("/echo", content=b"x" * (LIMIT + 1))

    assert response.status_code == 413
    assert response.json() == {"detail": BODY_TOO_LARGE_DETAIL}


@pytest.mark.asyncio
async def test_chunked_body_over_the_limit_is_413():
    async with _client(_app()) as client:
        response = await client.post("/echo", content=_chunks(LIMIT * 4))

    assert response.status_code == 413
    assert response.json() == {"detail": BODY_TOO_LARGE_DETAIL}


@pytest.mark.asyncio
async def test_chunked_body_under_the_limit_passes():
    async with _client(_app()) as client:
        response = await client.post("/echo", content=_chunks(LIMIT))

    assert response.status_code == 200
    assert response.json() == {"size": LIMIT}


@pytest.mark.asyncio
async def test_chunked_json_over_the_limit_is_413_not_400():
    async def body() -> AsyncIterator[bytes]:
        yield b'{"a": "'
        async for chunk in _chunks(LIMIT * 2):
            yield chunk
        yield b'"}'

    async with _client(_app()) as client:
        response = await client.post(
            "/json", content=body(), headers={"content-type": "application/json"}
        )

    assert response.status_code == 413
    assert response.json() == {"detail": BODY_TOO_LARGE_DETAIL}


@pytest.mark.asyncio
async def test_multipart_upload_over_the_limit_is_413():
    async with _client(_app()) as client:
        response = await client.post(
            "/upload", files={"file": ("a.bin", b"x" * (LIMIT * 2))}
        )

    assert response.status_code == 413
    assert response.json() == {"detail": BODY_TOO_LARGE_DETAIL}


@pytest.mark.asyncio
async def test_request_without_body_passes():
    async with _client(_app()) as client:
        response = await client.get("/ping")

    assert response.status_code == 200


def test_invalid_limit_is_rejected():
    with pytest.raises(ValueError):
        MaxBodySizeMiddleware(_app(), max_bytes=0)
