import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exception_handlers import http_exception_handler
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from api.v1.admin.router import router as admin_router
from api.v1.arca.router import router as arca_router
from api.v1.auth.google import router as auth_google_router
from api.v1.auth.router import router as auth_router
from api.v1.body_size import (
    ARCA_UPLOAD_LIMIT,
    MAX_REQUEST_BYTES,
    PRODUCT_IMAGE_UPLOAD_LIMIT,
    MaxBodySizeMiddleware,
)
from api.v1.budgets.router import router as budgets_router
from api.v1.business_applications.router import (
    router as business_applications_router,
)
from api.v1.calc.router import router as calc_router
from api.v1.cart.router import router as cart_router
from api.v1.coupons.router import router as coupons_router
from api.v1.customers.router import router as customers_router
from api.v1.dashboard.router import router as dashboard_router
from api.v1.delivery.router import public_router as delivery_public_router
from api.v1.delivery.router import router as delivery_router
from api.v1.imports.router import router as imports_router
from api.v1.ingredients.router import router as ingredients_router
from api.v1.invoicing.router import router as invoicing_router
from api.v1.leads.router import router as leads_router
from api.v1.media import mount_local_media
from api.v1.order_emails.router import router as order_emails_router
from api.v1.order_window.router import router as order_window_router
from api.v1.orders.router import router as orders_router
from api.v1.payment_methods.router import router as payment_methods_router
from api.v1.pdf.dependencies import close_pdf_http_client
from api.v1.pdf.router import router as pdf_router
from api.v1.pricing.router import router as pricing_router
from api.v1.products.router import router as products_router
from api.v1.profile.router import router as profile_router
from api.v1.settings.router import router as settings_router
from api.v1.storefront.router import router as storefront_router
from api.v1.tenant.router import router as tenant_router
from api.v1.unhandled_errors import UnhandledErrorMiddleware
from api.v1.webhooks.router import router as webhooks_router
from api.v1.whatsapp.router import router as whatsapp_router
from core.config import (
    CORS_ALLOWED_HEADERS,
    CORS_ALLOWED_METHODS,
    CORS_EXPOSED_HEADERS,
    CORS_MAX_AGE_SECONDS,
)
from core.config import settings as app_settings
from data.accent import SearchQueryError
from data.db import (
    DatabaseQueryTimeoutError,
    assert_restricted_role,
    assert_schema_ready,
    engine,
    init_db,
)
from data.models import Base
from data.order_notification_dispatcher import start_order_notification_dispatcher
from data.payment_expiry_sweep import start_payment_expiry_sweep
from data.pdf.client import PdfServiceError
from domain.dashboard import InvalidDashboardPeriodError, InvalidTopProductsLimitError


@asynccontextmanager
async def lifespan(app: FastAPI):
    app_settings.validate_for_startup()
    if app_settings.ENVIRONMENT == "prod":
        # In prod the schema is built once by scripts/init_schema.py (as the
        # owner) plus the migrations; the API's role can't create tables.
        await assert_restricted_role(engine)
        await assert_schema_ready(Base, engine)
    else:
        await init_db(Base)
    # payment-expiry-sweep (odd/tasks/payment-expiry-sweep.md): the task
    # starts only when the config switch is on; None keeps the shutdown a
    # no-op when it is off.
    sweep_task = start_payment_expiry_sweep(app_settings)
    # US-MAIL-01 (ADR 0009): order status emails, same on/off pattern.
    mail_task = start_order_notification_dispatcher(app_settings)
    yield
    for task in (sweep_task, mail_task):
        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
    await close_pdf_http_client()


def _api_docs_urls(environment: str) -> dict[str, "str | None"]:
    """Interactive docs and the OpenAPI schema are dev-only."""
    if environment == "prod":
        return {"docs_url": None, "redoc_url": None, "openapi_url": None}
    return {"docs_url": "/docs", "redoc_url": "/redoc", "openapi_url": "/openapi.json"}


DATABASE_TIMEOUT_DETAIL = (
    "La base de datos tardó demasiado en responder. Reintentá en unos minutos."
)

app = FastAPI(
    title="Toscana Pastry API",
    lifespan=lifespan,
    **_api_docs_urls(app_settings.ENVIRONMENT),
)

# Added before CORS so CORS stays outermost and the 413 and the generic 500
# keep their CORS headers.
app.add_middleware(UnhandledErrorMiddleware)
app.add_middleware(
    MaxBodySizeMiddleware,
    max_bytes=MAX_REQUEST_BYTES,
    route_limits=(PRODUCT_IMAGE_UPLOAD_LIMIT, ARCA_UPLOAD_LIMIT),
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=app_settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=CORS_ALLOWED_METHODS,
    allow_headers=CORS_ALLOWED_HEADERS,
    expose_headers=CORS_EXPOSED_HEADERS,
    max_age=CORS_MAX_AGE_SECONDS,
)

app.include_router(auth_router, prefix="/api/v1")
app.include_router(auth_google_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")
app.include_router(arca_router, prefix="/api/v1")
app.include_router(settings_router, prefix="/api/v1")
app.include_router(tenant_router, prefix="/api/v1")
app.include_router(profile_router, prefix="/api/v1")
app.include_router(business_applications_router, prefix="/api/v1")
app.include_router(pricing_router, prefix="/api/v1")
app.include_router(ingredients_router, prefix="/api/v1")
app.include_router(products_router, prefix="/api/v1")
app.include_router(customers_router, prefix="/api/v1")
app.include_router(imports_router, prefix="/api/v1")
app.include_router(cart_router, prefix="/api/v1")
app.include_router(coupons_router, prefix="/api/v1")
app.include_router(leads_router, prefix="/api/v1")
app.include_router(orders_router, prefix="/api/v1")
app.include_router(payment_methods_router, prefix="/api/v1")
app.include_router(order_window_router, prefix="/api/v1")
app.include_router(webhooks_router, prefix="/api/v1")
app.include_router(whatsapp_router, prefix="/api/v1")
app.include_router(invoicing_router, prefix="/api/v1")

app.include_router(budgets_router, prefix="/api/v1")
app.include_router(pdf_router, prefix="/api/v1")

app.include_router(calc_router, prefix="/api/v1")
app.include_router(dashboard_router, prefix="/api/v1")
app.include_router(delivery_router, prefix="/api/v1")
app.include_router(delivery_public_router, prefix="/api/v1")
app.include_router(storefront_router, prefix="/api/v1")
app.include_router(order_emails_router, prefix="/api/v1")

mount_local_media(app, app_settings)


@app.exception_handler(PdfServiceError)
async def pdf_service_error_handler(request: Request, exc: PdfServiceError):
    return JSONResponse(
        status_code=503,
        media_type="application/problem+json",
        content={
            "type": "https://toscana.app/problems/pdf-service-unavailable",
            "title": "El servicio de PDF no está disponible",
            "status": 503,
            "detail": "El render de PDF está temporalmente caído. Reintentá en unos minutos.",
        },
    )


@app.exception_handler(DatabaseQueryTimeoutError)
async def database_timeout_handler(request: Request, exc: DatabaseQueryTimeoutError):
    return await http_exception_handler(
        request,
        HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=DATABASE_TIMEOUT_DETAIL,
        ),
    )


@app.exception_handler(SearchQueryError)
async def search_query_error_handler(request: Request, exc: SearchQueryError):
    return JSONResponse(status_code=422, content={"detail": str(exc)})


def _problem_422(title: str, code: str, detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        media_type="application/problem+json",
        content={
            "type": f"https://toscana.app/problems/{code.replace('_', '-')}",
            "title": title,
            "status": 422,
            "detail": detail,
            "code": code,
        },
    )


@app.exception_handler(InvalidDashboardPeriodError)
async def invalid_dashboard_period_handler(
    request: Request, exc: InvalidDashboardPeriodError
):
    return _problem_422("Periodo invalido", exc.code, str(exc))


@app.exception_handler(InvalidTopProductsLimitError)
async def invalid_top_products_limit_handler(
    request: Request, exc: InvalidTopProductsLimitError
):
    return _problem_422(
        "Limite invalido", "invalid_limit", "limit debe estar entre 1 y 20"
    )


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.get("/ready")
async def ready():
    try:
        # statement_timeout only bounds statements on an established
        # connection, not connecting or waiting on the pool: bound the
        # whole probe so a hung DB still answers 503 in bounded time.
        async with asyncio.timeout(3):
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001 - any probe failure means not ready
        logging.getLogger(__name__).exception("readiness probe failed")
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "not_ready", "db": False},
        )
    return {"status": "ready", "db": True}
