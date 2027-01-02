import pytest
import pytest_asyncio
from sqlalchemy import text

from api.v1.auth.dependencies import get_password_recovery_session_factory
from api.v1.auth.google import (
    google_link_limiter,
    google_nonce_limiter,
    google_signin_limiter,
)
from api.v1.auth.router import (
    login_limiter,
    password_recovery_limiter,
    password_reset_limiter,
    register_limiter,
)
from api.v1.invoicing.dependencies import get_invoice_pdf_renderer
from api.v1.leads.router import public_lead_limiter
from api.v1.order_emails.router import unsubscribe_ip_limiter, unsubscribe_limiter
from api.v1.pdf.dependencies import get_pdf_client
from data.models import Base
from data.pdf.client import budget_pdf_payload
from main import app
from pg_support import make_test_engine

_PER_IP_LIMITERS = (
    google_nonce_limiter,
    google_signin_limiter,
    google_link_limiter,
    login_limiter,
    register_limiter,
    password_recovery_limiter,
    password_reset_limiter,
    public_lead_limiter,
    unsubscribe_limiter,
    unsubscribe_ip_limiter,
)


@pytest.fixture(autouse=True)
def _reset_rate_limiters():
    for limiter in _PER_IP_LIMITERS:
        limiter.reset()
    yield
    for limiter in _PER_IP_LIMITERS:
        limiter.reset()


@pytest_asyncio.fixture(autouse=True)
async def _clean_db():
    engine = make_test_engine()
    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    await engine.dispose()


class _FakePdfClient:
    def __init__(self) -> None:
        self.last_budget_payload: dict | None = None
        self.calls: list[tuple[str, object]] = []

    async def render(self, budget, business_name: str, footer_text: str) -> bytes:
        self.last_budget_payload = budget_pdf_payload(
            budget, business_name, footer_text
        )
        self.calls.append(("render", self.last_budget_payload))
        return b"%PDF-1.4\n%fake pdfgenerator\n%%EOF\n"

    async def render_weekly(self, payload: dict) -> bytes:
        self.calls.append(("render_weekly", payload))
        return b"%PDF-1.4\n%fake\n%%EOF\n"

    async def render_orders_export(self, payload: dict) -> bytes:
        self.calls.append(("render_orders_export", payload))
        return b"%PDF-1.4\n%fake\n%%EOF\n"

    async def render_budgets_export(self, payload: dict) -> bytes:
        self.calls.append(("render_budgets_export", payload))
        return b"%PDF-1.4\n%fake\n%%EOF\n"

    async def render_pricelist(
        self,
        rows: list[dict],
        audience_label: str,
        business_name: str = "",
        footer_text: str = "",
    ) -> bytes:
        self.calls.append(("render_pricelist", (rows, audience_label)))
        return b"%PDF-1.4\n%fake\n%%EOF\n"

    async def render_invoice_arca(self, payload: dict) -> bytes:
        self.calls.append(("render_invoice_arca", payload))
        return b"%PDF-1.4\n%fake invoice\n%%EOF\n"


@pytest_asyncio.fixture(autouse=True)
async def _password_recovery_factory():
    """Background recovery delivery must use the test DB, not AsyncSessionLocal."""
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    engine = make_test_engine()
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    app.dependency_overrides[get_password_recovery_session_factory] = lambda: factory
    yield factory
    app.dependency_overrides.pop(get_password_recovery_session_factory, None)
    await engine.dispose()


@pytest_asyncio.fixture(autouse=True)
async def pdf_fake():
    fake = _FakePdfClient()
    app.dependency_overrides[get_pdf_client] = lambda: fake
    app.dependency_overrides[get_invoice_pdf_renderer] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_pdf_client, None)
    app.dependency_overrides.pop(get_invoice_pdf_renderer, None)
