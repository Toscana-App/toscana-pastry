"""Storefront data: pickup address and hours (US-ENT-01, S5), trace notice (US-RES-01)."""

import datetime

from fastapi import APIRouter, Depends

from api.v1.dependencies import get_current_user, require_admin
from api.v1.rate_limit import SlidingWindowRateLimiter
from api.v1.storefront.dependencies import get_storefront_settings_repository
from api.v1.storefront.schemas import (
    StorefrontResponse,
    StorefrontSettingsAdmin,
    StorefrontSettingsInput,
    storefront_response,
)
from domain.models import User
from domain.repositories import StorefrontSettingsRepository
from domain.storefront import StoredStorefrontSettings, StorefrontSettings

router = APIRouter(tags=["storefront"])

# Per admin (user key): the form saves once per click; this only caps abuse.
STOREFRONT_ADMIN_MAX_REQUESTS = 30
STOREFRONT_ADMIN_WINDOW_SECONDS = 60
storefront_admin_limiter = SlidingWindowRateLimiter(
    max_requests=STOREFRONT_ADMIN_MAX_REQUESTS,
    window_seconds=STOREFRONT_ADMIN_WINDOW_SECONDS,
)


def _admin_schema(stored: StoredStorefrontSettings) -> StorefrontSettingsAdmin:
    return StorefrontSettingsAdmin(
        pickup_address=stored.settings.pickup_address,
        pickup_hours=stored.settings.pickup_hours,
        allergen_notice=stored.settings.allergen_notice,
        updated_at=stored.updated_at,
        updated_by=stored.updated_by_email,
    )


@router.get("/storefront", response_model=StorefrontResponse)
async def get_storefront(
    _user: User = Depends(get_current_user),
    repo: StorefrontSettingsRepository = Depends(get_storefront_settings_repository),
) -> StorefrontResponse:
    stored = await repo.get()
    return storefront_response(stored.settings if stored is not None else None)


@router.get(
    "/admin/storefront-settings",
    response_model=StorefrontSettingsAdmin | None,
    dependencies=[Depends(storefront_admin_limiter.dependency())],
)
async def get_storefront_settings(
    _admin: User = Depends(require_admin),
    repo: StorefrontSettingsRepository = Depends(get_storefront_settings_repository),
) -> StorefrontSettingsAdmin | None:
    stored = await repo.get()
    return _admin_schema(stored) if stored is not None else None


@router.put(
    "/admin/storefront-settings",
    response_model=StorefrontSettingsAdmin,
    dependencies=[Depends(storefront_admin_limiter.dependency())],
)
async def put_storefront_settings(
    payload: StorefrontSettingsInput,
    admin: User = Depends(require_admin),
    repo: StorefrontSettingsRepository = Depends(get_storefront_settings_repository),
) -> StorefrontSettingsAdmin:
    # The schema already validated each field with the same domain rules.
    values = payload.model_dump()
    if values["allergen_notice"] is None:
        current = await repo.get()
        if current is not None:
            values["allergen_notice"] = current.settings.allergen_notice
    settings = StorefrontSettings.create(**values)
    stored = await repo.save(
        settings, user_id=admin.id, now=datetime.datetime.now(datetime.UTC)
    )
    return _admin_schema(stored)
