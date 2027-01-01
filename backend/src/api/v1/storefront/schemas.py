"""Schemas of the storefront settings (US-ENT-01)."""

import datetime
from collections.abc import Callable

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic_core import PydanticCustomError

from domain.allergens import DEFAULT_ALLERGEN_NOTICE, MAX_ALLERGEN_NOTICE_LENGTH
from domain.storefront import (
    MAX_PICKUP_ADDRESS_LENGTH,
    MAX_PICKUP_HOURS_LENGTH,
    StorefrontSettings,
    StorefrontValidationError,
    validate_allergen_notice,
    validate_pickup_address,
    validate_pickup_hours,
)

# Slack for surrounding spaces; the domain strips them and applies the cap.
_INPUT_SLACK = 20


def _domain_check(check: Callable[[str], str], value: str) -> str:
    try:
        return check(value)
    except StorefrontValidationError as exc:
        # No "Value error, " prefix in the message lib/api.ts shows.
        raise PydanticCustomError("storefront", str(exc)) from exc


class StorefrontSettingsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pickup_address: str = Field(max_length=MAX_PICKUP_ADDRESS_LENGTH + _INPUT_SLACK)
    pickup_hours: str = Field(max_length=MAX_PICKUP_HOURS_LENGTH + _INPUT_SLACK)
    # US-RES-01 S6: omitted keeps the notice already saved.
    allergen_notice: str | None = Field(
        default=None, max_length=MAX_ALLERGEN_NOTICE_LENGTH + _INPUT_SLACK
    )

    @field_validator("pickup_address")
    @classmethod
    def _pickup_address(cls, value: str) -> str:
        return _domain_check(validate_pickup_address, value)

    @field_validator("pickup_hours")
    @classmethod
    def _pickup_hours(cls, value: str) -> str:
        return _domain_check(validate_pickup_hours, value)

    @field_validator("allergen_notice")
    @classmethod
    def _allergen_notice(cls, value: str | None) -> str | None:
        return None if value is None else _domain_check(validate_allergen_notice, value)


class StorefrontResponse(BaseModel):
    """What the portal reads. Fields are null until the admin loads them."""

    pickup_address: str | None = None
    pickup_hours: str | None = None
    # Never missing: the trace notice is a safety text (US-RES-01 S6).
    allergen_notice: str = DEFAULT_ALLERGEN_NOTICE


class StorefrontSettingsAdmin(BaseModel):
    pickup_address: str
    pickup_hours: str
    allergen_notice: str
    updated_at: datetime.datetime
    updated_by: str | None = None


def storefront_response(settings: StorefrontSettings | None) -> StorefrontResponse:
    if settings is None:
        return StorefrontResponse()
    return StorefrontResponse(
        pickup_address=settings.pickup_address,
        pickup_hours=settings.pickup_hours,
        allergen_notice=settings.allergen_notice,
    )
