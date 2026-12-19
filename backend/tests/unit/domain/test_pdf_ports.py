"""PDF render ports are async (US-SEC-10 T2)."""

import inspect

from domain.pdf import InvoicePdfRenderer, PdfRenderer


def test_budget_renderer_port_is_async():
    assert inspect.iscoroutinefunction(PdfRenderer.render)


def test_invoice_renderer_port_is_async():
    assert inspect.iscoroutinefunction(InvoicePdfRenderer.render_invoice_arca)
