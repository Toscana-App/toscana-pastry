from __future__ import annotations

import httpx

from domain.allergens import BudgetAllergens, visible_tags
from domain.budgets import IVA_PCT, Budget
from domain.pdf import InvoicePdfRenderer, PdfRenderer

PDF_REQUEST_TIMEOUT_SECONDS = 30.0
# Upper bound on a rendered PDF held in memory (US-SEC-10, P12). The largest
# documents today are the orders and budgets exports, text-only tables that stay
# in the low megabytes; 20 MiB leaves about 10x headroom and still caps what a
# faulty or hostile pdfgenerator can make the API buffer per request.
MAX_PDF_RESPONSE_BYTES = 20 * 1024 * 1024


def build_pdf_http_client() -> httpx.AsyncClient:
    """The one ``httpx.AsyncClient`` the process uses to reach pdfgenerator."""
    return httpx.AsyncClient(timeout=PDF_REQUEST_TIMEOUT_SECONDS)


class PdfServiceError(RuntimeError):
    pass


def budget_pdf_payload(
    budget: Budget,
    business_name: str,
    footer_text: str,
    allergens: BudgetAllergens | None = None,
) -> dict:
    totals = budget.totals
    allergens = allergens or BudgetAllergens()
    return {
        "seq": str(budget.seq),
        "version": budget.version,
        "created_at": budget.created_at.isoformat() if budget.created_at else None,
        "customer_name": budget.customer_name,
        "customer_phone": budget.customer_phone,
        "delivery_address": budget.delivery_address,
        "items": [
            {
                "product_name": it.display_name,
                "qty": it.qty,
                # An old budget may keep "Sin TACC" in its copy (decision 8).
                "tags": visible_tags(it.tags),
                "contains": allergens.line_for(it.product_id),
                "unit_selling": str(it.unit_selling),
                "line_selling": str(it.line_selling),
            }
            for it in budget.items
        ],
        "subtotal": str(totals.subtotal),
        "iva": str(totals.iva),
        "total": str(totals.total_venta),
        "iva_pct": str(IVA_PCT),
        "business_name": business_name,
        "footer_text": footer_text,
        "allergen_notice": allergens.notice,
    }


class PdfClient(PdfRenderer, InvoicePdfRenderer):
    def __init__(
        self,
        base_url: str,
        http: httpx.AsyncClient,
        max_response_bytes: int = MAX_PDF_RESPONSE_BYTES,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._http = http
        self._max_response_bytes = max_response_bytes

    async def _post(self, path: str, payload: dict) -> bytes:
        try:
            async with self._http.stream(
                "POST", f"{self._base_url}{path}", json=payload
            ) as resp:
                if resp.status_code != 200:
                    raise PdfServiceError(
                        f"pdfgenerator devolvió HTTP {resp.status_code}"
                    )
                body = bytearray()
                async for chunk in resp.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > self._max_response_bytes:
                        raise PdfServiceError(
                            "pdfgenerator devolvió un PDF mayor al máximo permitido"
                        )
        except httpx.HTTPError as exc:
            raise PdfServiceError(f"pdfgenerator no responde: {exc}") from exc
        return bytes(body)

    async def render(
        self,
        budget: Budget,
        business_name: str,
        footer_text: str,
        allergens: BudgetAllergens | None = None,
    ) -> bytes:
        return await self._post(
            "/render/budget",
            budget_pdf_payload(budget, business_name, footer_text, allergens),
        )

    async def render_weekly(self, payload: dict) -> bytes:
        return await self._post("/render/weekly", payload)

    async def render_orders_export(self, payload: dict) -> bytes:
        return await self._post("/render/orders-export", payload)

    async def render_budgets_export(self, payload: dict) -> bytes:
        return await self._post("/render/budgets-export", payload)

    async def render_pricelist(
        self,
        rows: list[dict],
        audience_label: str,
        business_name: str = "",
        footer_text: str = "",
    ) -> bytes:
        return await self._post(
            "/render/pricelist",
            {
                "audience_label": audience_label,
                "rows": rows,
                "business_name": business_name,
                "footer_text": footer_text,
            },
        )

    async def render_invoice_arca(self, payload: dict) -> bytes:
        return await self._post("/render/invoice-arca", payload)
