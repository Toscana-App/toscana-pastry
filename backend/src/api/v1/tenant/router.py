from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from api.v1.dependencies import get_current_user
from api.v1.tenant.schemas import TenantCreate, TenantResponse, TenantUpdate
from data.db import get_db
from data.repositories.sql_tenant_repository import SQLTenantRepository
from domain.models import Tenant, User
from domain.repositories import TenantRepository
from domain.use_cases import (
    CreateTenant,
    GetTenantByUser,
    TenantAlreadyExistsError,
    TenantNotFoundError,
    UpdateTenant,
)

router = APIRouter(prefix="/tenant", tags=["tenant"])


def get_tenant_repository(db: AsyncSession = Depends(get_db)) -> TenantRepository:
    return SQLTenantRepository(db)


def _response(tenant: Tenant) -> TenantResponse:
    return TenantResponse(
        tenant={
            "id": tenant.id,
            "user_id": tenant.user_id,
            "name": tenant.name,
            "currency": tenant.currency,
            "city": tenant.city,
        }
    )


@router.get("", response_model=TenantResponse)
async def get_tenant(
    tenant_repo: TenantRepository = Depends(get_tenant_repository),
    current_user: User = Depends(get_current_user),
):
    tenant = await GetTenantByUser(tenant_repo).execute(current_user.id)
    if tenant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Todavía no configuraste tu negocio",
        )
    return _response(tenant)


@router.post("", response_model=TenantResponse, status_code=status.HTTP_201_CREATED)
async def create_tenant(
    payload: TenantCreate,
    tenant_repo: TenantRepository = Depends(get_tenant_repository),
    current_user: User = Depends(get_current_user),
):
    try:
        tenant = await CreateTenant(tenant_repo).execute(
            current_user.id,
            name=payload.name,
            currency=payload.currency,
            city=payload.city,
        )
    except TenantAlreadyExistsError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya configuraste tu negocio",
        ) from exc
    return _response(tenant)


@router.put("", response_model=TenantResponse)
async def update_tenant(
    payload: TenantUpdate,
    tenant_repo: TenantRepository = Depends(get_tenant_repository),
    current_user: User = Depends(get_current_user),
):
    try:
        tenant = await UpdateTenant(tenant_repo).execute(
            current_user.id, **payload.model_dump(exclude_unset=True)
        )
    except TenantNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Todavía no configuraste tu negocio",
        ) from exc
    return _response(tenant)
