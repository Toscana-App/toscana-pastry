"""Each domain answers 422 to an unknown field and to text or lists over the cap (US-SEC-14)."""

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from api.v1.auth.schemas import MAX_GOOGLE_CREDENTIAL_LENGTH
from api.v1.business_applications.schemas import MAX_DNI_INPUT_LENGTH
from api.v1.ingredients.schemas import MAX_IMPORT_LINE_LENGTH
from api.v1.pricing.schemas import MAX_UNIT_LENGTH
from api.v1.profile.schemas import MAX_BIRTHDATE_LENGTH, MAX_PHONE_INPUT_LENGTH
from api.v1.request_limits import MAX_ADMIN_LIST_ITEMS, MAX_EMAIL_LENGTH, MAX_ID_LENGTH
from data.db import get_db
from data.repositories.sql_user_repository import SQLUserRepository
from domain.business_application import (
    MAX_CITY_LENGTH,
    MAX_FIRST_NAME_LENGTH,
    MAX_LAST_NAME_LENGTH,
    MAX_STREET_LINE_1_LENGTH,
)
from domain.coupon import MAX_COUPON_CODE
from domain.models import User, UserRole
from domain.profile import MAX_NAME_LENGTH
from main import app
from session_support import login_as

API = "/api/v1"
TOO_LONG_ID = "x" * (MAX_ID_LENGTH + 1)


@pytest_asyncio.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    users = SQLUserRepository(db_session)
    await users.save(User(email="admin@example.com", role=UserRole.ADMIN))
    await users.save(User(email="cliente@example.com", role=UserRole.CUSTOMER))
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="https://test"
        ) as ac:
            yield ac
    finally:
        app.dependency_overrides = {}


async def _as_admin(client: AsyncClient) -> AsyncClient:
    await login_as(client, email="admin@example.com")
    return client


async def _as_customer(client: AsyncClient) -> AsyncClient:
    await login_as(client, email="cliente@example.com")
    return client


def _assert_rejected(response, loc: tuple, error_type: str) -> None:
    assert response.status_code == 422, response.text
    errors = response.json()["detail"]
    found = [(tuple(e["loc"]), e["type"]) for e in errors]
    assert (("body", *loc), error_type) in found, found


# --- Carrito y cupón (T2) ---


@pytest.mark.asyncio
async def test_cart_item_rejects_ids_longer_than_an_id(client):
    await _as_customer(client)
    response = await client.post(
        f"{API}/cart/items",
        json={"product_id": TOO_LONG_ID, "variant_id": TOO_LONG_ID, "qty": 1},
    )
    _assert_rejected(response, ("product_id",), "string_too_long")
    _assert_rejected(response, ("variant_id",), "string_too_long")


@pytest.mark.asyncio
async def test_cart_batch_rejects_ids_longer_than_an_id(client):
    await _as_customer(client)
    response = await client.post(
        f"{API}/cart/items/batch",
        json={
            "product_id": TOO_LONG_ID,
            "lines": [{"variant_id": TOO_LONG_ID, "qty": 1}],
        },
    )
    _assert_rejected(response, ("product_id",), "string_too_long")
    _assert_rejected(response, ("lines", 0, "variant_id"), "string_too_long")


@pytest.mark.asyncio
async def test_coupon_apply_rejects_extra_fields_and_long_codes(client):
    await _as_customer(client)
    extra = await client.post(
        f"{API}/cart/coupon", json={"code": "HOLA", "discount": 100}
    )
    _assert_rejected(extra, ("discount",), "extra_forbidden")

    long_code = await client.post(
        f"{API}/cart/coupon", json={"code": "C" * (MAX_COUPON_CODE + 1)}
    )
    _assert_rejected(long_code, ("code",), "string_too_long")


@pytest.mark.asyncio
async def test_portal_order_rejects_a_variant_id_longer_than_an_id(client):
    await _as_customer(client)
    response = await client.post(
        f"{API}/orders/",
        json={
            "items": [{"product_id": "p", "variant_id": TOO_LONG_ID, "quantity": 1}],
            "payment_method": "cash",
            "delivery_mode": "pickup",
        },
    )
    _assert_rejected(response, ("items", 0, "variant_id"), "string_too_long")


@pytest.mark.asyncio
async def test_empty_variant_ids_are_rejected_like_in_orders_and_budgets(client):
    await _as_customer(client)
    item = await client.post(
        f"{API}/cart/items", json={"product_id": "p", "variant_id": "", "qty": 1}
    )
    _assert_rejected(item, ("variant_id",), "string_too_short")

    batch = await client.post(
        f"{API}/cart/items/batch",
        json={"product_id": "p", "lines": [{"variant_id": "", "qty": 1}]},
    )
    _assert_rejected(batch, ("lines", 0, "variant_id"), "string_too_short")

    order = await client.post(
        f"{API}/orders/",
        json={
            "items": [{"product_id": "p", "variant_id": "", "quantity": 1}],
            "payment_method": "cash",
            "delivery_mode": "pickup",
        },
    )
    _assert_rejected(order, ("items", 0, "variant_id"), "string_too_short")


# --- Solicitud de negocio y perfil (T3) ---

_APPLICATION = {
    "first_name": "N" * MAX_FIRST_NAME_LENGTH,
    "last_name": "A" * MAX_LAST_NAME_LENGTH,
    "dni": "12.345.678",
    "street_line_1": "C" * MAX_STREET_LINE_1_LENGTH,
    "city": "B" * MAX_CITY_LENGTH,
}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("field", "cap"),
    [
        ("first_name", MAX_FIRST_NAME_LENGTH),
        ("last_name", MAX_LAST_NAME_LENGTH),
        ("dni", MAX_DNI_INPUT_LENGTH),
        ("street_line_1", MAX_STREET_LINE_1_LENGTH),
        ("city", MAX_CITY_LENGTH),
    ],
)
async def test_business_application_rejects_each_field_one_over_its_cap(
    client, field, cap
):
    await _as_customer(client)
    response = await client.post(
        f"{API}/business-applications", json={**_APPLICATION, field: "9" * (cap + 1)}
    )
    _assert_rejected(response, (field,), "string_too_long")


@pytest.mark.asyncio
async def test_business_application_accepts_every_field_at_its_cap(client):
    await _as_customer(client)
    response = await client.post(f"{API}/business-applications", json=_APPLICATION)
    assert response.status_code == 201, response.text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("field", "cap"),
    [
        ("first_name", MAX_NAME_LENGTH),
        ("last_name", MAX_NAME_LENGTH),
        ("birthdate", MAX_BIRTHDATE_LENGTH),
        ("phone", MAX_PHONE_INPUT_LENGTH),
    ],
)
async def test_profile_rejects_each_field_one_over_its_cap(client, field, cap):
    await _as_customer(client)
    response = await client.patch(f"{API}/profile", json={field: "1" * (cap + 1)})
    _assert_rejected(response, (field,), "string_too_long")


@pytest.mark.asyncio
async def test_profile_accepts_names_at_their_cap(client):
    await _as_customer(client)
    response = await client.patch(
        f"{API}/profile",
        json={"first_name": "N" * MAX_NAME_LENGTH, "last_name": "A" * MAX_NAME_LENGTH},
    )
    assert response.status_code == 200, response.text


# --- Login con Google ---


@pytest.mark.asyncio
async def test_google_signin_rejects_extra_fields_and_oversized_credentials(client):
    extra = await client.post(
        f"{API}/auth/google/signin", json={"credential": "x", "role": "admin"}
    )
    _assert_rejected(extra, ("role",), "extra_forbidden")

    huge = await client.post(
        f"{API}/auth/google/signin",
        json={"credential": "x" * (MAX_GOOGLE_CREDENTIAL_LENGTH + 1)},
    )
    _assert_rejected(huge, ("credential",), "string_too_long")


# --- Login con email y contraseña (#170) ---

LONG_EMAIL = "a" * (MAX_EMAIL_LENGTH - len("@example.com") + 1) + "@example.com"
EMAIL_BODIES = [
    ("/auth/login", {"email": "a@example.com", "password": "secreta-larga-1"}),
    ("/auth/register", {"email": "a@example.com", "password": "secreta-larga-1"}),
    ("/auth/password-recovery", {"email": "a@example.com"}),
]


@pytest.mark.asyncio
@pytest.mark.parametrize("path,body", EMAIL_BODIES)
async def test_email_auth_rejects_extra_fields(client, path, body):
    response = await client.post(f"{API}{path}", json={**body, "role": "admin"})
    _assert_rejected(response, ("role",), "extra_forbidden")


@pytest.mark.asyncio
@pytest.mark.parametrize("path,body", EMAIL_BODIES)
async def test_email_auth_rejects_emails_over_the_rfc_cap(client, path, body):
    assert len(LONG_EMAIL) == MAX_EMAIL_LENGTH + 1
    response = await client.post(f"{API}{path}", json={**body, "email": LONG_EMAIL})
    # The email validator may refuse it before the length cap does.
    assert response.status_code == 422, response.text
    locs = [tuple(e["loc"]) for e in response.json()["detail"]]
    assert ("body", "email") in locs, locs


@pytest.mark.asyncio
async def test_password_reset_rejects_extra_fields(client):
    response = await client.post(
        f"{API}/auth/reset-password",
        json={"token": "t" * 20, "new_password": "secreta-larga-1", "role": "admin"},
    )
    _assert_rejected(response, ("role",), "extra_forbidden")


# --- Admin y catálogo (T4) ---


@pytest.mark.asyncio
async def test_pricing_preview_rejects_extra_fields_long_units_and_too_many_lines(
    client,
):
    await _as_admin(client)
    line = {
        "qty": "1",
        "unit": "kg",
        "price_per_purchase_unit": 100,
        "purchase_unit": "kg",
    }
    extra = await client.post(
        f"{API}/pricing/preview",
        json={"line_items": [{**line, "cost": 0}], "prep_minutes": 0, "total": 1},
    )
    _assert_rejected(extra, ("line_items", 0, "cost"), "extra_forbidden")
    _assert_rejected(extra, ("total",), "extra_forbidden")

    long_unit = await client.post(
        f"{API}/pricing/preview",
        json={
            "line_items": [{**line, "unit": "k" * (MAX_UNIT_LENGTH + 1)}],
            "prep_minutes": 0,
        },
    )
    _assert_rejected(long_unit, ("line_items", 0, "unit"), "string_too_long")

    many = await client.post(
        f"{API}/pricing/preview",
        json={"line_items": [line] * (MAX_ADMIN_LIST_ITEMS + 1), "prep_minutes": 0},
    )
    _assert_rejected(many, ("line_items",), "too_long")


@pytest.mark.asyncio
async def test_ingredient_import_rejects_extra_fields_and_long_lines(client):
    await _as_admin(client)
    extra = await client.post(
        f"{API}/ingredients/import", json={"lines": ["Harina;kg;100"], "replace": True}
    )
    _assert_rejected(extra, ("replace",), "extra_forbidden")

    long_line = await client.post(
        f"{API}/ingredients/import",
        json={"lines": ["x" * (MAX_IMPORT_LINE_LENGTH + 1)]},
    )
    _assert_rejected(long_line, ("lines", 0), "string_too_long")


@pytest.mark.asyncio
async def test_lead_read_patch_rejects_extra_fields(client):
    await _as_admin(client)
    response = await client.patch(
        f"{API}/leads/some-id/read", json={"read": True, "message": "x"}
    )
    _assert_rejected(response, ("message",), "extra_forbidden")


@pytest.mark.asyncio
async def test_lead_customer_type_is_a_closed_value(client):
    response = await client.post(
        f"{API}/leads",
        json={
            "name": "Ana",
            "email": "ana@example.com",
            "customer_type": "x" * 500,
            "message": "hola",
        },
    )
    _assert_rejected(response, ("customer_type",), "literal_error")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("path", "items_field"),
    [
        ("/orders", "items"),
        ("/orders/preview", "items"),
        ("/budgets", "items"),
        ("/invoices", "items"),
    ],
)
async def test_admin_documents_reject_more_lines_than_the_cap(
    client, path, items_field
):
    await _as_admin(client)
    response = await client.post(
        f"{API}{path}", json={items_field: [{}] * (MAX_ADMIN_LIST_ITEMS + 1)}
    )
    _assert_rejected(response, (items_field,), "too_long")


@pytest.mark.asyncio
async def test_calc_material_rejects_ids_longer_than_an_id(client):
    await _as_admin(client)
    response = await client.post(
        f"{API}/calc/materials",
        json={"name": "Harina", "category_id": TOO_LONG_ID, "supplier_id": TOO_LONG_ID},
    )
    _assert_rejected(response, ("category_id",), "string_too_long")
    _assert_rejected(response, ("supplier_id",), "string_too_long")


@pytest.mark.asyncio
@pytest.mark.parametrize("lines_field", ["materials", "labor", "extra_costs"])
async def test_calc_product_rejects_more_lines_than_the_cap(client, lines_field):
    await _as_admin(client)
    response = await client.post(
        f"{API}/calc/products",
        json={
            "name": "Torta",
            "category_id": TOO_LONG_ID,
            lines_field: [{}] * (MAX_ADMIN_LIST_ITEMS + 1),
        },
    )
    _assert_rejected(response, ("category_id",), "string_too_long")
    _assert_rejected(response, (lines_field,), "too_long")


@pytest.mark.asyncio
async def test_invoicing_settings_reject_a_cuit_longer_than_eleven_digits(client):
    await _as_admin(client)
    response = await client.put(
        f"{API}/invoicing/settings", json={"cuit": "1" * 12, "punto_venta": 1}
    )
    _assert_rejected(response, ("cuit",), "string_too_long")
