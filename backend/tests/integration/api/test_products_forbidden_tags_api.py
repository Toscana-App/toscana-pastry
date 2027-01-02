"""Tags, categories and flavor names that promise absence of gluten are refused."""

import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from api.v1.auth.dependencies import get_user_repository
from api.v1.ingredients.dependencies import get_ingredient_repository
from api.v1.products.dependencies import get_product_repository
from api.v1.settings.dependencies import get_settings_repository
from data.db import get_db
from data.models import BusinessSettingsORM, IngredientORM, ProductORM, RecipeItemORM
from data.repositories.sql_ingredient_repository import SQLIngredientRepository
from data.repositories.sql_product_repository import SQLProductRepository
from data.repositories.sql_settings_repository import SQLSettingsRepository
from data.repositories.sql_user_repository import SQLUserRepository
from domain.models import User, UserRole
from domain.tags import (
    FORBIDDEN_CATEGORY_MESSAGE,
    FORBIDDEN_DESCRIPTION_MESSAGE,
    FORBIDDEN_NAME_MESSAGE,
    FORBIDDEN_TAG_MESSAGE,
    FORBIDDEN_VARIANT_NAME_MESSAGE,
)
from main import app
from session_support import login_as

FLOUR = str(uuid.uuid4())


@pytest_asyncio.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session

    overrides = {
        get_db: override_get_db,
        get_user_repository: lambda: SQLUserRepository(db_session),
        get_settings_repository: lambda: SQLSettingsRepository(db_session),
        get_ingredient_repository: lambda: SQLIngredientRepository(db_session),
        get_product_repository: lambda: SQLProductRepository(db_session),
    }
    app.dependency_overrides.update(overrides)
    users = SQLUserRepository(db_session)
    for email, role in (
        ("admin@example.com", UserRole.ADMIN),
        ("negocio@example.com", UserRole.NEGOCIO),
        ("cliente@example.com", UserRole.CUSTOMER),
    ):
        await users.save(User(email=email, role=role))
    db_session.add(
        BusinessSettingsORM(
            hourly_rate="0.01",
            margin_pct="25",
            round_step="0.01",
            gas_pct="0",
            waste_pct="0",
            consumer_markup_pct="40",
            include_labor=False,
            include_gas=False,
            include_waste=False,
            default_prep_minutes=0,
            default_servings=1,
            default_difficulty="simple",
            business_name="",
            footer_text="",
        )
    )
    db_session.add(
        IngredientORM(
            id=FLOUR,
            name="Harina de almendras",
            unit="kg",
            price_per_unit="10.00",
            stock_qty="10",
        )
    )
    await db_session.commit()
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac
    finally:
        app.dependency_overrides = {}


async def _product(db_session, name, tags=()) -> str:
    product = ProductORM(
        id=str(uuid.uuid4()),
        name=name,
        category="Tortas",
        description="",
        prep_time_min=0,
        servings=1,
        difficulty="simple",
        available=True,
        tags=list(tags),
    )
    product.recipe_items = [
        RecipeItemORM(
            id=str(uuid.uuid4()),
            product_id=product.id,
            ingredient_id=FLOUR,
            qty="1",
            unit="kg",
            position=0,
        )
    ]
    db_session.add(product)
    await db_session.commit()
    return product.id


async def _auth(client, email):
    tokens = await login_as(client, email=email)
    return {"Authorization": f"Bearer {tokens.access_token}"}


async def _store(client, headers, audience="consumidor_final", **params):
    response = await client.get(
        "/api/v1/products", params={"audience": audience, **params}, headers=headers
    )
    assert response.status_code == 200, response.text
    return {row["name"]: row for row in response.json()["products"]}


@pytest.mark.asyncio
async def test_the_store_never_shows_a_forbidden_tag(client, db_session):
    product_id = await _product(db_session, "Vieja", tags=["Sin TACC", "Vegano"])
    headers = await _auth(client, "cliente@example.com")
    rows = await _store(client, headers)
    assert rows["Vieja"]["tags"] == ["Vegano"]
    detail = (
        await client.get(
            f"/api/v1/products/{product_id}",
            params={"audience": "consumidor_final"},
            headers=headers,
        )
    ).json()
    assert detail["tags"] == ["Vegano"]


@pytest.mark.asyncio
async def test_a_leftover_forbidden_tag_is_no_filter_chip(client, db_session):
    await _product(db_session, "Vieja", tags=["Sin TACC", "Vegano"])
    for email, params in (
        ("cliente@example.com", {"audience": "consumidor_final"}),
        ("admin@example.com", {}),
    ):
        response = await client.get(
            "/api/v1/products/tags", params=params, headers=await _auth(client, email)
        )
        assert response.status_code == 200, response.text
        assert [tag["name"] for tag in response.json()["tags"]] == ["Vegano"]


@pytest.mark.asyncio
@pytest.mark.parametrize("tag", ["Sin TACC", "sin-gluten", "SIN GLUTEN"])
async def test_a_new_forbidden_tag_is_a_422_in_spanish(client, db_session, tag):
    product_id = await _product(db_session, "Budín", tags=["Vegano"])
    headers = await _auth(client, "admin@example.com")
    patch = await client.patch(
        f"/api/v1/products/{product_id}",
        json={"tags": ["Vegano", tag]},
        headers=headers,
    )
    assert patch.status_code == 422
    assert patch.json()["detail"] == FORBIDDEN_TAG_MESSAGE
    create = await client.post(
        "/api/v1/products",
        json={
            "name": "Nueva",
            "category": "Tortas",
            "tags": [tag],
            "recipe": [{"ingredient_id": FLOUR, "qty": "1", "unit": "kg"}],
        },
        headers=headers,
    )
    assert create.status_code == 422
    assert create.json()["detail"] == FORBIDDEN_TAG_MESSAGE


@pytest.mark.asyncio
async def test_a_product_with_a_leftover_tag_stays_editable(client, db_session):
    product_id = await _product(db_session, "Vieja", tags=["Sin TACC", "Vegano"])
    headers = await _auth(client, "admin@example.com")
    patch = await client.patch(
        f"/api/v1/products/{product_id}",
        json={"name": "Vieja renovada", "tags": ["Sin TACC", "Vegano", "Keto"]},
        headers=headers,
    )
    assert patch.status_code == 200, patch.text
    # The admin still sees it, so it can be removed by hand.
    assert patch.json()["tags"] == ["Sin TACC", "Vegano", "Keto"]
    removed = await client.patch(
        f"/api/v1/products/{product_id}", json={"tags": ["Vegano"]}, headers=headers
    )
    assert removed.status_code == 200
    assert removed.json()["tags"] == ["Vegano"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "category", ["Sin TACC", "Tortas libres de gluten", "Apto celíacos"]
)
async def test_a_forbidden_category_is_a_422_in_spanish(client, db_session, category):
    product_id = await _product(db_session, "Budín")
    headers = await _auth(client, "admin@example.com")
    patch = await client.patch(
        f"/api/v1/products/{product_id}", json={"category": category}, headers=headers
    )
    assert patch.status_code == 422
    assert patch.json()["detail"] == FORBIDDEN_CATEGORY_MESSAGE
    create = await client.post(
        "/api/v1/products",
        json={
            "name": "Nueva",
            "category": category,
            "recipe": [{"ingredient_id": FLOUR, "qty": "1", "unit": "kg"}],
        },
        headers=headers,
    )
    assert create.status_code == 422
    assert create.json()["detail"] == FORBIDDEN_CATEGORY_MESSAGE


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "name", ["Sin TACC", "Chocolate sin gluten", "Limón (apto celíacos)"]
)
async def test_a_forbidden_flavor_name_is_a_422_in_spanish(client, db_session, name):
    product_id = await _product(db_session, "Budín")
    headers = await _auth(client, "admin@example.com")
    patch = await client.patch(
        f"/api/v1/products/{product_id}",
        json={"variants": [{"name": "Vainilla"}, {"name": name}]},
        headers=headers,
    )
    assert patch.status_code == 422
    assert patch.json()["detail"] == FORBIDDEN_VARIANT_NAME_MESSAGE


@pytest.mark.asyncio
async def test_other_categories_and_flavors_are_fine(client, db_session):
    product_id = await _product(db_session, "Budín")
    headers = await _auth(client, "admin@example.com")
    patch = await client.patch(
        f"/api/v1/products/{product_id}",
        json={"category": "Budines", "variants": [{"name": "Con gluten"}]},
        headers=headers,
    )
    assert patch.status_code == 200, patch.text
    assert patch.json()["category"] == "Budines"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("name", "Torta Sin TACC", FORBIDDEN_NAME_MESSAGE),
        ("name", "Budín s/gluten", FORBIDDEN_NAME_MESSAGE),
        ("description", "Húmedo y apto celíacos.", FORBIDDEN_DESCRIPTION_MESSAGE),
        ("description", "Ideal para celíacos", FORBIDDEN_DESCRIPTION_MESSAGE),
    ],
)
async def test_a_forbidden_name_or_description_is_a_422_in_spanish(
    client, db_session, field, value, message
):
    product_id = await _product(db_session, "Budín")
    headers = await _auth(client, "admin@example.com")
    patch = await client.patch(
        f"/api/v1/products/{product_id}", json={field: value}, headers=headers
    )
    assert patch.status_code == 422
    assert patch.json()["detail"] == message
    create = await client.post(
        "/api/v1/products",
        json={
            "name": "Nueva",
            "category": "Tortas",
            field: value,
            "recipe": [{"ingredient_id": FLOUR, "qty": "1", "unit": "kg"}],
        },
        headers=headers,
    )
    assert create.status_code == 422
    assert create.json()["detail"] == message


@pytest.mark.asyncio
async def test_a_warning_is_fine_everywhere_and_shows_in_the_store(client, db_session):
    product_id = await _product(db_session, "Budín")
    headers = await _auth(client, "admin@example.com")
    patch = await client.patch(
        f"/api/v1/products/{product_id}",
        json={
            "name": "Budín clásico",
            "description": "Contiene gluten, no apto celíacos.",
            "tags": ["No apto celíacos"],
        },
        headers=headers,
    )
    assert patch.status_code == 200, patch.text
    rows = await _store(client, await _auth(client, "cliente@example.com"))
    assert rows["Budín clásico"]["tags"] == ["No apto celíacos"]
