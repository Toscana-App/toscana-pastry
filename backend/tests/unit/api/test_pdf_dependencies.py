"""One shared httpx.AsyncClient per process for the PDF service (US-SEC-10 T3)."""

import httpx
import pytest

from api.v1.invoicing.dependencies import get_invoice_pdf_renderer
from api.v1.pdf import dependencies as pdf_dependencies
from api.v1.pdf.dependencies import (
    close_pdf_http_client,
    get_pdf_client,
    pdf_http_client,
)


@pytest.fixture(autouse=True)
async def _fresh_client():
    await close_pdf_http_client()
    yield
    await close_pdf_http_client()


@pytest.mark.asyncio
async def test_every_pdf_client_shares_one_http_client():
    first = await get_pdf_client()
    second = await get_pdf_client()
    invoices = await get_invoice_pdf_renderer()

    shared = pdf_http_client()
    assert isinstance(shared, httpx.AsyncClient)
    assert first._http is shared
    assert second._http is shared
    assert invoices._http is shared


@pytest.mark.asyncio
async def test_close_releases_the_client_and_the_next_call_opens_a_new_one():
    before = pdf_http_client()
    await close_pdf_http_client()

    assert before.is_closed
    assert pdf_dependencies._pdf_http is None
    assert pdf_http_client() is not before
