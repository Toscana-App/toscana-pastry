"""Async PdfClient with a bounded response (US-SEC-10 T3)."""

import httpx
import pytest

from data.pdf.client import (
    MAX_PDF_RESPONSE_BYTES,
    PDF_REQUEST_TIMEOUT_SECONDS,
    PdfClient,
    PdfServiceError,
)

BASE_URL = "http://pdfgen.test"
PDF = b"%PDF-1.4\n%ok\n%%EOF\n"


def _client(handler, max_response_bytes: int = MAX_PDF_RESPONSE_BYTES) -> PdfClient:
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return PdfClient(BASE_URL, http, max_response_bytes=max_response_bytes)


def test_limits_are_named_constants():
    assert MAX_PDF_RESPONSE_BYTES == 20 * 1024 * 1024
    assert PDF_REQUEST_TIMEOUT_SECONDS == 30.0


@pytest.mark.asyncio
async def test_posts_the_payload_and_returns_the_pdf():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, content=PDF)

    pdf = await _client(handler).render_weekly({"monday": "2026-12-07"})

    assert pdf == PDF
    assert seen[0].method == "POST"
    assert str(seen[0].url) == f"{BASE_URL}/render/weekly"


@pytest.mark.asyncio
async def test_every_endpoint_is_awaitable():
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return httpx.Response(200, content=PDF)

    client = _client(handler)
    await client.render_orders_export({})
    await client.render_budgets_export({})
    await client.render_pricelist([], "Negocio")
    await client.render_invoice_arca({})

    assert paths == [
        "/render/orders-export",
        "/render/budgets-export",
        "/render/pricelist",
        "/render/invoice-arca",
    ]


@pytest.mark.asyncio
async def test_response_over_the_cap_is_a_service_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"x" * 101)

    with pytest.raises(PdfServiceError):
        await _client(handler, max_response_bytes=100).render_weekly({})


@pytest.mark.asyncio
async def test_streamed_response_over_the_cap_is_a_service_error():
    def handler(request: httpx.Request) -> httpx.Response:
        async def body():
            for _ in range(10):
                yield b"x" * 50

        return httpx.Response(200, content=body())

    with pytest.raises(PdfServiceError):
        await _client(handler, max_response_bytes=100).render_weekly({})


@pytest.mark.asyncio
async def test_response_at_the_cap_is_returned():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"x" * 100)

    pdf = await _client(handler, max_response_bytes=100).render_weekly({})
    assert len(pdf) == 100


@pytest.mark.asyncio
async def test_timeout_is_a_service_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(PdfServiceError):
        await _client(handler).render_weekly({})


@pytest.mark.asyncio
async def test_connection_error_is_a_service_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    with pytest.raises(PdfServiceError):
        await _client(handler).render_weekly({})


@pytest.mark.asyncio
async def test_non_200_is_a_service_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(502, content=b"bad gateway")

    with pytest.raises(PdfServiceError):
        await _client(handler).render_weekly({})
