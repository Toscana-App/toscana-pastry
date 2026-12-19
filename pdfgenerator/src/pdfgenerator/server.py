"""App FastAPI del binario pdfgenerator + entrypoint.

Cada endpoint de ``/render/*`` recibe un DTO plano (JSON) y devuelve bytes de
PDF (``application/pdf``). El render es CPU-bound (PyMuPDF/ReportLab/
WeasyPrint) y corre en el threadpool para no bloquear el event loop.
"""
from __future__ import annotations

import asyncio
import os

from fastapi import FastAPI
from fastapi.responses import Response

from . import __version__
from .body_size import MaxBodySizeMiddleware
from .renderers import (
    build_budget_pdf,
    render_budgets_export_pdf,
    render_orders_export_pdf,
    render_pricelist,
    render_weekly_pdf,
)
from .renderers.invoice_arca import InvoiceArcaRequest, render_invoice_arca_pdf
from .schemas import (
    BudgetPdfRequest,
    BudgetsExportRequest,
    OrdersExportRequest,
    PricelistRequest,
    WeeklyRequest,
)

PDF_RESPONSE = "application/pdf"

# The API sends flat JSON DTOs (rows of text, no images); the biggest real
# payloads are the orders and budgets exports, far below 1 MiB. 6 MiB matches the
# API's own request cap (US-SEC-06) so nothing the API accepts can be refused here.
PDFGEN_MAX_REQUEST_BYTES = 6 * 1024 * 1024

# Renders are CPU-bound and run in the threadpool; past this many open requests
# uvicorn answers 503 at once instead of queueing work without bound (US-SEC-10,
# P12). 8 covers the API's realistic burst (a few admins exporting at once) and
# keeps memory bounded on a small VPS, where each render can take tens of MB.
PDFGEN_LIMIT_CONCURRENCY = 8


def create_app() -> FastAPI:
    app = FastAPI(title="pdfgenerator", version=__version__)
    app.add_middleware(MaxBodySizeMiddleware, max_bytes=PDFGEN_MAX_REQUEST_BYTES)

    @app.get("/healthz")
    async def healthz() -> dict:
        return {"status": "ok", "service": "pdfgenerator", "version": __version__}

    @app.post("/render/pricelist")
    async def render_pricelist_endpoint(req: PricelistRequest) -> Response:
        pdf = await asyncio.to_thread(
            render_pricelist,
            req.rows,
            req.audience_label,
            req.business_name,
            req.footer_text,
        )
        return Response(content=pdf, media_type=PDF_RESPONSE)

    @app.post("/render/weekly")
    async def render_weekly_endpoint(req: WeeklyRequest) -> Response:
        orders = [
            (o.fecha, o.cliente, o.items, o.total_cents, o.paid, o.metodo)
            for o in req.orders
        ]
        pdf = await asyncio.to_thread(
            render_weekly_pdf,
            req.monday,
            req.sunday,
            orders,
            req.total_cents,
            req.paid_cents,
            req.business_name,
            req.footer_text,
        )
        return Response(content=pdf, media_type=PDF_RESPONSE)

    @app.post("/render/orders-export")
    async def render_orders_export_endpoint(req: OrdersExportRequest) -> Response:
        orders = [
            (o.id, o.cliente, o.fecha, o.items, o.total_cents, o.estado, o.paid, o.metodo)
            for o in req.orders
        ]
        pdf = await asyncio.to_thread(
            render_orders_export_pdf,
            req.period_label,
            orders,
            req.business_name,
            req.footer_text,
        )
        return Response(content=pdf, media_type=PDF_RESPONSE)

    @app.post("/render/budgets-export")
    async def render_budgets_export_endpoint(req: BudgetsExportRequest) -> Response:
        budgets = [
            (b.seq, b.cliente, b.telefono, b.fecha, b.enviado, b.estado, b.total_cents, b.iva_cents)
            for b in req.budgets
        ]
        pdf = await asyncio.to_thread(
            render_budgets_export_pdf,
            req.period_label,
            budgets,
            req.business_name,
            req.footer_text,
        )
        return Response(content=pdf, media_type=PDF_RESPONSE)

    @app.post("/render/budget")
    async def render_budget_endpoint(req: BudgetPdfRequest) -> Response:
        pdf = await asyncio.to_thread(build_budget_pdf, req)
        return Response(content=pdf, media_type=PDF_RESPONSE)

    @app.post("/render/invoice-arca")
    async def render_invoice_arca_endpoint(req: InvoiceArcaRequest) -> Response:
        pdf = await asyncio.to_thread(render_invoice_arca_pdf, req)
        filename = (
            f"FACTURA_{req.comprobante.punto_venta}-"
            f"{req.comprobante.numero:08d}.pdf"
        )
        return Response(
            content=pdf,
            media_type=PDF_RESPONSE,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    return app


app = create_app()


def run() -> None:
    """Entrypoint del binario ``pdfgenerator`` (``[project.scripts]``)."""
    import uvicorn

    host = os.environ.get("PDFGEN_HOST", "127.0.0.1")
    port = int(os.environ.get("PDFGEN_PORT", "8100"))
    uvicorn.run(
        app,
        host=host,
        port=port,
        log_level="info",
        limit_concurrency=PDFGEN_LIMIT_CONCURRENCY,
    )
