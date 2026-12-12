import httpx
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from data.db import get_db
from data.pdf.client import PdfClient, build_pdf_http_client
from data.repositories.sql_document_repository import SQLDocumentRepository
from core.config import settings as app_settings


def get_document_repository(
    db: AsyncSession = Depends(get_db),
) -> SQLDocumentRepository:
    return SQLDocumentRepository(db)


# One connection pool per process, opened on first use and closed by the
# app lifespan (main.py).
_pdf_http: httpx.AsyncClient | None = None


def pdf_http_client() -> httpx.AsyncClient:
    global _pdf_http
    if _pdf_http is None or _pdf_http.is_closed:
        _pdf_http = build_pdf_http_client()
    return _pdf_http


async def close_pdf_http_client() -> None:
    global _pdf_http
    if _pdf_http is not None:
        await _pdf_http.aclose()
        _pdf_http = None


async def get_pdf_client() -> PdfClient:
    return PdfClient(app_settings.PDFGEN_URL, pdf_http_client())
