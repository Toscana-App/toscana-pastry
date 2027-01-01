"""US-RES-01 T3-T5: allergens in the store, the exclusion filter and the admin."""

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


async def _product(db_session, name, allergens, reviewed=True, tags=()) -> str:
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
        allergens=list(allergens),
        allergens_reviewed=reviewed,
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


@pytest_asyncio.fixture
async def catalog(db_session):
    return {
        "alfajor": await _product(db_session, "Alfajor", ["tree_nuts"]),
        "budin": await _product(db_session, "Budín", ["tree_nuts", "egg"]),
        "torta": await _product(db_session, "Torta", ["tree_nuts", "milk"]),
        "galleta": await _product(db_session, "Galleta", ["tree_nuts"], reviewed=False),
    }


async def _store(client, headers, audience="consumidor_final", **params):
    response = await client.get(
        "/api/v1/products", params={"audience": audience, **params}, headers=headers
    )
    assert response.status_code == 200, response.text
    return {row["name"]: row for row in response.json()["products"]}


@pytest.mark.asyncio
async def test_without_a_filter_every_product_shows(client, catalog):
    rows = await _store(client, await _auth(client, "cliente@example.com"))
    assert set(rows) == {"Alfajor", "Budín", "Torta", "Galleta"}
    assert rows["Budín"]["allergens"] == ["tree_nuts", "egg"]
    assert rows["Budín"]["allergens_reviewed"] is True
    assert rows["Galleta"]["allergens_reviewed"] is False


@pytest.mark.asyncio
async def test_hiding_egg_leaves_reviewed_products_without_egg(client, catalog):
    rows = await _store(
        client, await _auth(client, "cliente@example.com"), exclude_allergens="egg"
    )
    assert set(rows) == {"Alfajor", "Torta"}


@pytest.mark.asyncio
async def test_hiding_several_combines_with_the_search(client, catalog):
    headers = await _auth(client, "cliente@example.com")
    assert set(await _store(client, headers, exclude_allergens="egg,milk")) == {
        "Alfajor"
    }
    assert set(await _store(client, headers, exclude_allergens="egg", q="alfa")) == {
        "Alfajor"
    }
    assert (
        set(await _store(client, headers, exclude_allergens="egg", q="budin")) == set()
    )


@pytest.mark.asyncio
async def test_hiding_tree_nuts_hides_everything(client, catalog):
    headers = await _auth(client, "cliente@example.com")
    assert await _store(client, headers, exclude_allergens="tree_nuts") == {}


@pytest.mark.asyncio
async def test_the_filter_combines_with_tags(client, db_session, catalog):
    await _product(db_session, "Keto", [], tags=["Keto"])
    headers = await _auth(client, "cliente@example.com")
    rows = await _store(client, headers, exclude_allergens="tree_nuts", tags="Keto")
    assert set(rows) == {"Keto"}


@pytest.mark.asyncio
@pytest.mark.parametrize("value", ["lactosa", "egg,xyz", "EGG"])
async def test_an_unknown_allergen_is_a_422(client, catalog, value):
    headers = await _auth(client, "cliente@example.com")
    response = await client.get(
        "/api/v1/products",
        params={"audience": "consumidor_final", "exclude_allergens": value},
        headers=headers,
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_a_too_long_filter_is_a_422(client, catalog):
    headers = await _auth(client, "cliente@example.com")
    response = await client.get(
        "/api/v1/products",
        params={"audience": "consumidor_final", "exclude_allergens": "egg," * 40},
        headers=headers,
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_negocio_and_cliente_see_the_same_allergens(client, catalog):
    cliente = await _store(
        client, await _auth(client, "cliente@example.com"), exclude_allergens="egg"
    )
    negocio = await _store(
        client,
        await _auth(client, "negocio@example.com"),
        audience="revendedores",
        exclude_allergens="egg",
    )
    assert {n: r["allergens"] for n, r in cliente.items()} == {
        n: r["allergens"] for n, r in negocio.items()
    }


@pytest.mark.asyncio
async def test_the_store_detail_carries_the_allergens(client, catalog):
    headers = await _auth(client, "cliente@example.com")
    body = (
        await client.get(
            f"/api/v1/products/{catalog['budin']}",
            params={"audience": "consumidor_final"},
            headers=headers,
        )
    ).json()
    assert body["allergens"] == ["tree_nuts", "egg"]
    assert body["allergens_reviewed"] is True


@pytest.mark.asyncio
async def test_the_store_never_shows_a_forbidden_tag(client, db_session):
    product_id = await _product(
        db_session, "Vieja", ["tree_nuts"], tags=["Sin TACC", "Vegano"]
    )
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
async def test_the_admin_list_filters_and_carries_the_review_flag(client, catalog):
    headers = await _auth(client, "admin@example.com")
    response = await client.get(
        "/api/v1/products", params={"exclude_allergens": "egg"}, headers=headers
    )
    items = {item["name"]: item for item in response.json()["items"]}
    assert set(items) == {"Alfajor", "Torta"}
    everything = await client.get("/api/v1/products", headers=headers)
    flags = {i["name"]: i["allergens_reviewed"] for i in everything.json()["items"]}
    assert flags["Galleta"] is False


# T5: the admin saves the allergens.


@pytest.mark.asyncio
async def test_saving_the_allergens_marks_the_product_reviewed(client, catalog):
    headers = await _auth(client, "admin@example.com")
    response = await client.patch(
        f"/api/v1/products/{catalog['galleta']}",
        json={"allergens": ["egg", "tree_nuts"]},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["allergens"] == ["tree_nuts", "egg"]
    assert body["allergens_reviewed"] is True
    again = (
        await client.get(f"/api/v1/products/{catalog['galleta']}", headers=headers)
    ).json()
    assert (again["allergens"], again["allergens_reviewed"]) == (
        ["tree_nuts", "egg"],
        True,
    )


@pytest.mark.asyncio
async def test_other_edits_keep_the_allergens(client, catalog):
    headers = await _auth(client, "admin@example.com")
    response = await client.patch(
        f"/api/v1/products/{catalog['budin']}",
        json={"name": "Budín de limón"},
        headers=headers,
    )
    body = response.json()
    assert (body["allergens"], body["allergens_reviewed"]) == (
        ["tree_nuts", "egg"],
        True,
    )


@pytest.mark.asyncio
async def test_an_unknown_allergen_in_the_save_is_a_422(client, catalog):
    headers = await _auth(client, "admin@example.com")
    response = await client.patch(
        f"/api/v1/products/{catalog['budin']}",
        json={"allergens": ["lactosa"]},
        headers=headers,
    )
    assert response.status_code == 422


@pytest.mark.asyncio
@pytest.mark.parametrize("tag", ["Sin TACC", "sin-gluten", "SIN GLUTEN"])
async def test_a_forbidden_tag_is_a_422_tag_not_allowed(client, catalog, tag):
    headers = await _auth(client, "admin@example.com")
    patch = await client.patch(
        f"/api/v1/products/{catalog['budin']}",
        json={"tags": ["Vegano", tag]},
        headers=headers,
    )
    assert patch.status_code == 422
    assert patch.json()["detail"] == "tag_not_allowed"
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
    assert create.json()["detail"] == "tag_not_allowed"


@pytest.mark.asyncio
async def test_a_new_product_starts_unreviewed(client):
    headers = await _auth(client, "admin@example.com")
    response = await client.post(
        "/api/v1/products",
        json={
            "name": "Nueva",
            "category": "Tortas",
            "recipe": [{"ingredient_id": FLOUR, "qty": "1", "unit": "kg"}],
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    assert (response.json()["allergens"], response.json()["allergens_reviewed"]) == (
        [],
        False,
    )


@pytest.mark.asyncio
async def test_allergens_cannot_be_sent_on_create(client):
    headers = await _auth(client, "admin@example.com")
    response = await client.post(
        "/api/v1/products",
        json={
            "name": "Nueva",
            "category": "Tortas",
            "allergens": ["egg"],
            "recipe": [{"ingredient_id": FLOUR, "qty": "1", "unit": "kg"}],
        },
        headers=headers,
    )
    assert response.status_code == 422


@pytest.mark.asyncio
@pytest.mark.parametrize("email", ["negocio@example.com", "cliente@example.com"])
async def test_only_the_admin_saves_allergens(client, catalog, email):
    response = await client.patch(
        f"/api/v1/products/{catalog['budin']}",
        json={"allergens": []},
        headers=await _auth(client, email),
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_a_leftover_forbidden_tag_is_no_filter_chip(client, db_session):
    await _product(db_session, "Vieja", ["tree_nuts"], tags=["Sin TACC", "Vegano"])
    for email, params in (
        ("cliente@example.com", {"audience": "consumidor_final"}),
        ("admin@example.com", {}),
    ):
        response = await client.get(
            "/api/v1/products/tags", params=params, headers=await _auth(client, email)
        )
        assert response.status_code == 200, response.text
        assert [tag["name"] for tag in response.json()["tags"]] == ["Vegano"]
