"""US-SAB-06: the cart reads lines per (product, variant) without changing its contract."""

import uuid

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from api.v1.auth.dependencies import get_user_repository
from api.v1.coupons.dependencies import get_coupon_repository
from api.v1.ingredients.dependencies import get_ingredient_repository
from api.v1.products.dependencies import get_product_repository
from api.v1.settings.dependencies import get_settings_repository
from data.db import get_db
from data.models import (
    BusinessSettingsORM,
    IngredientORM,
    ProductORM,
    ProductVariantORM,
    RecipeItemORM,
    VariantRecipeItemORM,
)
from data.repositories.sql_cart_repository import SQLCartRepository
from data.repositories.sql_coupon_repository import SQLCouponRepository
from data.repositories.sql_ingredient_repository import SQLIngredientRepository
from data.repositories.sql_product_repository import SQLProductRepository
from data.repositories.sql_settings_repository import SQLSettingsRepository
from data.repositories.sql_user_repository import SQLUserRepository
from domain.models import User, UserRole
from main import app
from session_support import login_as

CART = "/api/v1/cart"
EMAIL = "negocio@example.com"


def _recipe_line(product_id: str, ingredient_id: str, unit: str) -> RecipeItemORM:
    return RecipeItemORM(
        id=str(uuid.uuid4()),
        product_id=product_id,
        ingredient_id=ingredient_id,
        qty="1",
        unit=unit,
        position=0,
    )


def _product(product_id: str, name: str, *lines: RecipeItemORM) -> ProductORM:
    product = ProductORM(
        id=product_id,
        name=name,
        category="Budines",
        description="",
        prep_time_min=0,
        servings=1,
        difficulty="simple",
        available=True,
    )
    product.recipe_items = list(lines)
    return product


@pytest_asyncio.fixture
async def catalog(db_session):
    db_session.add_all(
        [
            IngredientORM(
                id="flour",
                name="Harina",
                unit="kg",
                price_per_unit="1000.00",
                stock_qty="100",
            ),
            IngredientORM(
                id="cocoa",
                name="Cacao",
                unit="unidad",
                price_per_unit="600.00",
                stock_qty="100",
            ),
        ]
    )
    await db_session.commit()
    db_session.add_all(
        [
            _product("budin", "Budín", _recipe_line("budin", "flour", "kg")),
            # Same recipe as the chocolate flavor: base plus the extra.
            _product(
                "budin-choco",
                "Budín choco",
                _recipe_line("budin-choco", "flour", "kg"),
                RecipeItemORM(
                    id=str(uuid.uuid4()),
                    product_id="budin-choco",
                    ingredient_id="cocoa",
                    qty="1",
                    unit="unidad",
                    position=1,
                ),
            ),
            _product("plain", "Torta", _recipe_line("plain", "flour", "kg")),
        ]
    )
    await db_session.commit()
    choco = ProductVariantORM(
        id="v-choco", product_id="budin", name="Chocolate", position=0
    )
    choco.extras = [
        VariantRecipeItemORM(
            id=str(uuid.uuid4()),
            ingredient_id="cocoa",
            qty="1",
            unit="unidad",
            position=0,
        )
    ]
    db_session.add_all(
        [
            choco,
            ProductVariantORM(
                id="v-off",
                product_id="budin",
                name="Limón",
                position=1,
                available=False,
            ),
        ]
    )
    await db_session.commit()


@pytest_asyncio.fixture
async def client(db_session, catalog):
    async def override_get_db():
        yield db_session

    async def override_user_repo():
        yield SQLUserRepository(db_session)

    async def override_settings_repo():
        yield SQLSettingsRepository(db_session)

    async def override_ingredient_repo():
        yield SQLIngredientRepository(db_session)

    async def override_product_repo():
        yield SQLProductRepository(db_session)

    async def override_coupon_repo():
        yield SQLCouponRepository(db_session)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_user_repository] = override_user_repo
    app.dependency_overrides[get_settings_repository] = override_settings_repo
    app.dependency_overrides[get_ingredient_repository] = override_ingredient_repo
    app.dependency_overrides[get_product_repository] = override_product_repo
    app.dependency_overrides[get_coupon_repository] = override_coupon_repo
    db_session.add(
        BusinessSettingsORM(
            hourly_rate="0.01",
            margin_pct="0",
            round_step="100",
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
    await db_session.commit()
    await SQLUserRepository(db_session).save(User(email=EMAIL, role=UserRole.NEGOCIO))
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            tokens = await login_as(ac, email=EMAIL)
            ac.headers["Authorization"] = f"Bearer {tokens.access_token}"
            yield ac
    finally:
        app.dependency_overrides = {}


async def _store_line(
    db_session, product_id: str, variant_id: str | None, qty: int = 1
):
    user = await SQLUserRepository(db_session).get_by_email(EMAIL)
    repo = SQLCartRepository(db_session)
    await repo.set_qty(str(user.id), product_id, variant_id, qty)
    await repo.commit()


def _items_by_product(cart: dict) -> dict:
    return {item["product_id"]: item for item in cart["items"]}


async def test_product_with_variants_cannot_be_added_without_one(client):
    response = await client.post(
        f"{CART}/items", json={"product_id": "budin", "qty": 1}
    )
    assert response.status_code == 422
    assert response.json()["detail"] == {"code": "variant_required", "variant_id": None}


async def test_product_without_variants_is_added_like_today(client):
    response = await client.post(
        f"{CART}/items", json={"product_id": "plain", "qty": 2}
    )
    assert response.status_code == 200, response.text
    item = _items_by_product(response.json())["plain"]
    assert (item["qty"], item.get("available", True)) == (2, True)


async def test_line_with_variant_is_priced_with_its_extras(client, db_session):
    await _store_line(db_session, "budin", "v-choco", 2)
    await _store_line(db_session, "budin-choco", None, 2)
    await _store_line(db_session, "plain", None, 2)
    response = await client.get(CART)
    assert response.status_code == 200, response.text
    items = _items_by_product(response.json())
    flavored = items["budin"]
    assert flavored["name"] == "Budín"
    assert flavored["unit_price"] == items["budin-choco"]["unit_price"]
    assert flavored["total"] == items["budin-choco"]["total"]
    assert flavored["unit_price"] != items["plain"]["unit_price"]


async def test_line_with_unavailable_variant_is_not_chargeable(client, db_session):
    await _store_line(db_session, "budin", "v-off")
    response = await client.get(CART)
    item = _items_by_product(response.json())["budin"]
    assert item["available"] is False
    assert item["issue"] == "variant_not_available"
    assert response.json()["total"] == "0"


async def test_line_without_variant_of_a_product_that_now_has_variants(
    client, db_session
):
    await _store_line(db_session, "budin", None)
    response = await client.get(CART)
    item = _items_by_product(response.json())["budin"]
    assert item["available"] is False
    assert item["issue"] == "variant_not_available"


async def test_delete_by_line_removes_only_that_line(client, db_session):
    await _store_line(db_session, "plain", None)
    await _store_line(db_session, "budin", "v-choco")
    cart = (await client.get(CART)).json()
    line_id = _items_by_product(cart)["plain"]["line_id"]
    response = await client.delete(f"{CART}/items/{line_id}")
    assert response.status_code == 200, response.text
    assert set(_items_by_product(response.json())) == {"budin"}


async def test_delete_by_product_id_is_404_since_lines_have_their_own_id(
    client, db_session
):
    await _store_line(db_session, "plain", None)
    response = await client.delete(f"{CART}/items/plain")
    assert response.status_code == 404
