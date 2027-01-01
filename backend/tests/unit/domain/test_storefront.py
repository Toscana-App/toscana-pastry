"""US-ENT-01 T3: shop data shown at checkout (pure domain)."""

import dataclasses

import pytest

from domain.storefront import (
    MAX_PICKUP_ADDRESS_LENGTH,
    MAX_PICKUP_HOURS_LENGTH,
    StorefrontSettings,
    StorefrontValidationError,
)


def test_create_strips_the_values():
    settings = StorefrontSettings.create(
        pickup_address="  San Martín 123, Río Tercero ",
        pickup_hours=" Lun a vie 9 a 18 ",
    )
    assert settings.pickup_address == "San Martín 123, Río Tercero"
    assert settings.pickup_hours == "Lun a vie 9 a 18"


@pytest.mark.parametrize("field", ["pickup_address", "pickup_hours"])
def test_blank_values_are_rejected(field):
    values = {"pickup_address": "San Martín 123", "pickup_hours": "Lun a vie"}
    values[field] = "   "
    with pytest.raises(StorefrontValidationError) as exc:
        StorefrontSettings.create(**values)
    assert exc.value.field == field
    assert str(exc.value).startswith("Completá")


@pytest.mark.parametrize(
    ("field", "cap"),
    [
        ("pickup_address", MAX_PICKUP_ADDRESS_LENGTH),
        ("pickup_hours", MAX_PICKUP_HOURS_LENGTH),
    ],
)
def test_values_over_the_cap_are_rejected(field, cap):
    values = {"pickup_address": "San Martín 123", "pickup_hours": "Lun a vie"}
    values[field] = "x" * (cap + 1)
    with pytest.raises(StorefrontValidationError) as exc:
        StorefrontSettings.create(**values)
    assert exc.value.field == field


def test_values_at_the_cap_pass():
    settings = StorefrontSettings.create(
        pickup_address="x" * MAX_PICKUP_ADDRESS_LENGTH,
        pickup_hours="y" * MAX_PICKUP_HOURS_LENGTH,
    )
    assert len(settings.pickup_address) == MAX_PICKUP_ADDRESS_LENGTH


def test_settings_are_immutable():
    settings = StorefrontSettings.create(pickup_address="a", pickup_hours="b")
    with pytest.raises(dataclasses.FrozenInstanceError):
        settings.pickup_hours = "c"  # type: ignore[misc]


def test_the_notice_errors_say_aviso_de_trazas():
    import pytest as _pytest

    from domain.storefront import StorefrontValidationError, validate_allergen_notice

    with _pytest.raises(StorefrontValidationError) as exc:
        validate_allergen_notice("  ")
    assert str(exc.value) == "Completá el aviso de trazas"
    with _pytest.raises(StorefrontValidationError) as exc:
        validate_allergen_notice("x" * 501)
    assert str(exc.value) == "El aviso de trazas admite hasta 500 caracteres"
