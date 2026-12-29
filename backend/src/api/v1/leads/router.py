import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status

from api.v1.dependencies import require_admin
from api.v1.leads.dependencies import get_lead_repository
from api.v1.leads.schemas import (
    LeadCreateRequest,
    LeadListResponse,
    LeadReadAllResponse,
    LeadReadPatch,
    LeadResponse,
)
from api.v1.rate_limit import SlidingWindowRateLimiter, client_ip_key
from data.repositories.sql_lead_repository import SQLLeadRepository
from domain.lead import Lead
from domain.models import User

router = APIRouter(prefix="/leads", tags=["leads"])

ONE_HOUR_SECONDS = 3600
# Budget from docs/specs/security.md §11, per client IP.
LEADS_MAX_PER_HOUR = 5
LEAD_NOT_FOUND_DETAIL = "Consulta no encontrada"

public_lead_limiter = SlidingWindowRateLimiter(
    max_requests=LEADS_MAX_PER_HOUR,
    window_seconds=ONE_HOUR_SECONDS,
    key_func=client_ip_key,
)


def _response(lead: Lead) -> LeadResponse:
    return LeadResponse(
        id=lead.id,
        name=lead.name,
        email=lead.email,
        customer_type=lead.customer_type,
        message=lead.message,
        phone=lead.phone,
        business_name=lead.business_name,
        location=lead.location,
        read=lead.read,
    )


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(public_lead_limiter.dependency())],
)
async def create_lead(
    body: LeadCreateRequest,
    repo: SQLLeadRepository = Depends(get_lead_repository),
):
    if body.website and body.website.strip():
        # Same answer as a real lead so a bot cannot tell it was dropped.
        return {"id": str(uuid.uuid4())}

    lead = Lead(
        name=body.name.strip(),
        email=body.email.strip(),
        customer_type=body.customer_type,
        message=body.message.strip(),
        phone=body.phone,
        business_name=body.business_name,
        location=body.location,
    )

    created = await repo.create(lead)
    return {"id": created.id}


@router.get("", response_model=LeadListResponse)
async def list_leads(
    q: str | None = Query(default=None, min_length=1, max_length=120),
    read: bool | None = Query(default=None),
    customer_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    repo: SQLLeadRepository = Depends(get_lead_repository),
    _admin: User = Depends(require_admin),
):
    items, total = await repo.list(q, read, customer_type, page, page_size)
    return LeadListResponse(
        items=[_response(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.patch("/{id}/read", response_model=LeadResponse)
async def patch_lead_read(
    id: str,
    body: LeadReadPatch,
    repo: SQLLeadRepository = Depends(get_lead_repository),
    _admin: User = Depends(require_admin),
):
    lead = await repo.get(id)
    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=LEAD_NOT_FOUND_DETAIL,
        )

    updated = await repo.set_read(id, body.read)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="lead no encontrado"
        )
    return _response(updated)


@router.post("/read-all", response_model=LeadReadAllResponse)
async def mark_all_read(
    repo: SQLLeadRepository = Depends(get_lead_repository),
    _admin: User = Depends(require_admin),
):
    count = await repo.mark_all_read()
    return LeadReadAllResponse(updated=count)
