"""Shop data the storefront shows customers (US-ENT-01).

Where and when a pickup order is collected. Loaded by the admin; only in the
database.
"""

import datetime
from dataclasses import dataclass

MAX_PICKUP_ADDRESS_LENGTH = 200
MAX_PICKUP_HOURS_LENGTH = 200


class StorefrontValidationError(ValueError):
    """A storefront field is invalid; the message is Spanish."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


def validate_text(field: str, label: str, value: str, max_length: int) -> str:
    text = (value or "").strip()
    if not text:
        raise StorefrontValidationError(field, f"Completá {label}")
    if len(text) > max_length:
        raise StorefrontValidationError(
            field, f"{label.capitalize()} admite hasta {max_length} caracteres"
        )
    return text


def validate_pickup_address(value: str) -> str:
    return validate_text(
        "pickup_address",
        "la dirección de retiro",
        value,
        MAX_PICKUP_ADDRESS_LENGTH,
    )


def validate_pickup_hours(value: str) -> str:
    return validate_text(
        "pickup_hours", "el horario de retiro", value, MAX_PICKUP_HOURS_LENGTH
    )


@dataclass(frozen=True)
class StorefrontSettings:
    pickup_address: str
    pickup_hours: str

    @classmethod
    def create(cls, *, pickup_address: str, pickup_hours: str) -> "StorefrontSettings":
        return cls(
            pickup_address=validate_pickup_address(pickup_address),
            pickup_hours=validate_pickup_hours(pickup_hours),
        )


@dataclass(frozen=True)
class StoredStorefrontSettings:
    settings: StorefrontSettings
    updated_at: datetime.datetime
    updated_by_email: str | None
