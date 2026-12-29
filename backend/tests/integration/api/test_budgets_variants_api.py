"""US-SAB-07: budgets with flavor, from the draft to the order."""

import datetime
import uuid

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from api.v1.dependencies import require_admin
from data.accent import accent_fold
from data.db import get_db
from data.models import (
    Base,
    BusinessSettingsORM,
    CustomerORM,
    IngredientORM,
    ProductORM,
    ProductVariantORM,
    RecipeItemORM,
    VariantRecipeItemORM,
)
from domain.models import User, UserRole
from main import app

BUDGETS = "/api/v1/budgets"
ORDERS = "/api/v1/orders"
ADMIN = User(email="admin@example.com", role=UserRole.ADMIN)


@pytest_asyncio.fixture
async def db_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    @event.listens_for(engine.sync_engine, "connect")
    def _register_functions(dbapi_connection, connection_record):
        dbapi_connection.create_function(
            "accent_fold", 1, accent_fold, deterministic=True
        )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as session:
        yield session
    await engine.dispose()


def _product(product_id: str, name: str) -> ProductORM:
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
    product.recipe_items = [
        RecipeItemORM(
            id=str(uuid.uuid4()),
            product_id=product_id,
            ingredient_id="flour",
            qty="1",
            unit="kg",
            position=0,
        )
    ]
    return product


def _variant(variant_id: str, name: str, position: int, *, available=True, extra=None):
    variant = ProductVariantORM(
        id=variant_id,
        product_id="budin",
        name=name,
        available=available,
        position=position,
    )
    if extra:
        variant.extras = [
            VariantRecipeItemORM(
                id=str(uuid.uuid4()),
                ingredient_id=extra,
                qty="1",
                unit="unidad",
                position=0,
            )
        ]
    return variant


@pytest_asyncio.fixture
async def client(db_session):
    db_session.add_all(
        [
            IngredientORM(
                id="flour",
                name="Harina",
                unit="kg",
                price_per_unit="10.00",
                stock_qty="100",
            ),
            IngredientORM(
                id="cocoa",
                name="Cacao",
                unit="unidad",
                price_per_unit="3.00",
                stock_qty="100",
            ),
            CustomerORM(
                id="c1",
                name="Ana",
                phone="+5493541000001",
                name_norm="ana",
                phone_norm="5493541000001",
                created_at=datetime.datetime.now(datetime.UTC),
            ),
            BusinessSettingsORM(
                hourly_rate="0.01",
                margin_pct="100",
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
            ),
        ]
    )
    await db_session.commit()
    db_session.add_all([_product("budin", "Budín"), _product("torta", "Torta")])
    await db_session.commit()
    db_session.add_all(
        [
            _variant("v-choco", "Chocolate", 0, extra="cocoa"),
            _variant("v-vainilla", "Vainilla", 1),
            _variant("v-off", "Limón", 2, available=False),
        ]
    )
    await db_session.commit()

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[require_admin] = lambda: ADMIN
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac
    finally:
        app.dependency_overrides.clear()


def _item(product_id: str, variant_id: str | None, qty: int, **extra) -> dict:
    item = {"product_id": product_id, "qty": qty, **extra}
    if variant_id is not None:
        item["variant_id"] = variant_id
    return item


async def _create(client, *items: dict) -> dict:
    response = await client.post(
        BUDGETS, json={"customer_id": "c1", "items": list(items)}
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _send(client, budget_id: str) -> None:
    response = await client.post(f"{BUDGETS}/{budget_id}/send")
    assert response.status_code == 200, response.text


def _by_variant(budget: dict) -> dict:
    return {item["variant_id"]: item for item in budget["items"]}


class TestCreateAndEdit:
    async def test_two_flavors_of_the_same_product(self, client):
        budget = await _create(
            client, _item("budin", "v-choco", 2), _item("budin", "v-vainilla", 1)
        )
        items = _by_variant(budget)
        choco = items["v-choco"]
        assert (choco["product_name"], choco["variant_name"]) == ("Budín", "Chocolate")
        assert choco["display_name"] == "Budín · Chocolate"
        assert (choco["unit_cost"], choco["unit_selling"]) == (1300, 2600)
        assert (
            items["v-vainilla"]["unit_cost"],
            items["v-vainilla"]["unit_selling"],
        ) == (
            1000,
            2000,
        )

    async def test_item_without_flavor_looks_like_today(self, client):
        budget = await _create(client, _item("torta", None, 1))
        item = budget["items"][0]
        assert (item["variant_id"], item["variant_name"], item["display_name"]) == (
            None,
            None,
            "Torta",
        )

    async def test_price_override_on_a_flavored_item_is_kept(self, client):
        response = await client.post(
            BUDGETS,
            json={
                "customer_id": "c1",
                "calculation_mode": "manual",
                "items": [_item("budin", "v-choco", 1, price_override=5000)],
            },
        )
        assert response.status_code == 201, response.text
        item = response.json()["items"][0]
        assert (item["unit_selling"], item["price_overridden"]) == (5000, True)

    async def test_editing_items_changes_the_flavor(self, client):
        budget = await _create(client, _item("budin", "v-choco", 1))
        response = await client.patch(
            f"{BUDGETS}/{budget['id']}/items",
            json={"items": [_item("budin", "v-vainilla", 3)]},
        )
        assert response.status_code == 200, response.text
        item = response.json()["items"][0]
        assert (item["variant_name"], item["qty"], item["unit_selling"]) == (
            "Vainilla",
            3,
            2000,
        )
        detail = (await client.get(f"{BUDGETS}/{budget['id']}")).json()
        assert detail["items"][0]["display_name"] == "Budín · Vainilla"

    async def test_flavor_errors_are_spanish_422(self, client):
        cases = [
            (_item("budin", None, 1), "El producto Budín requiere elegir un sabor"),
            (_item("torta", "v-choco", 1), "El producto Torta no tiene sabores"),
            (_item("budin", "nope", 1), "El sabor elegido no existe para Budín"),
            (_item("budin", "v-off", 1), "El sabor Limón de Budín no está disponible"),
        ]
        for item, detail in cases:
            response = await client.post(
                BUDGETS, json={"customer_id": "c1", "items": [item]}
            )
            assert response.status_code == 422, (item, response.text)
            assert response.json()["detail"] == detail


class TestConvert:
    async def test_flavor_and_effective_recipe_reach_the_order(self, client):
        budget = await _create(
            client, _item("budin", "v-choco", 2), _item("budin", "v-vainilla", 1)
        )
        await _send(client, budget["id"])
        response = await client.post(f"{BUDGETS}/{budget['id']}/convert-to-order")
        assert response.status_code == 201, response.text
        order = (await client.get(f"{ORDERS}/{response.json()['order_id']}")).json()
        items = _by_variant(order)
        choco = items["v-choco"]
        assert (choco["variant_name"], choco["display_name"], choco["qty"]) == (
            "Chocolate",
            "Budín · Chocolate",
            2,
        )
        assert {line["ingredient_id"] for line in choco["lines"]} == {"flour", "cocoa"}
        assert {line["ingredient_id"] for line in items["v-vainilla"]["lines"]} == {
            "flour"
        }

    async def test_deleted_flavor_blocks_the_conversion(self, client, db_session):
        budget = await _create(client, _item("budin", "v-choco", 1))
        await _send(client, budget["id"])
        await db_session.execute(
            update(ProductVariantORM)
            .where(ProductVariantORM.id == "v-choco")
            .values(deleted_at=datetime.datetime.now(datetime.UTC))
        )
        await db_session.commit()
        db_session.expire_all()

        response = await client.post(f"{BUDGETS}/{budget['id']}/convert-to-order")
        assert response.status_code == 422, response.text
        assert response.json()["detail"] == "El sabor elegido no existe para Budín"
        orders = (await client.get(ORDERS)).json()
        assert orders["total"] == 0
        detail = (await client.get(f"{BUDGETS}/{budget['id']}")).json()
        assert detail["items"][0]["display_name"] == "Budín · Chocolate"


class TestRecomputeKeepsFlavor:
    """PUT sin items y /recalculate rearman las líneas del presupuesto guardado."""

    async def test_changing_only_the_margin_keeps_each_flavor(self, client):
        budget = await _create(
            client, _item("budin", "v-choco", 2), _item("budin", "v-vainilla", 1)
        )
        response = await client.put(
            f"{BUDGETS}/{budget['id']}", json={"margin_pct": 50}
        )
        assert response.status_code == 200, response.text
        items = _by_variant(response.json())
        assert set(items) == {"v-choco", "v-vainilla"}
        assert (items["v-choco"]["display_name"], items["v-choco"]["unit_selling"]) == (
            "Budín · Chocolate",
            1950,
        )
        assert items["v-vainilla"]["unit_selling"] == 1500

    async def test_manual_override_on_a_flavored_item_survives_a_put(self, client):
        response = await client.post(
            BUDGETS,
            json={
                "customer_id": "c1",
                "calculation_mode": "manual",
                "items": [_item("budin", "v-choco", 1, price_override=5000)],
            },
        )
        assert response.status_code == 201, response.text
        budget = response.json()
        response = await client.put(
            f"{BUDGETS}/{budget['id']}", json={"delivery_address": "Calle 1"}
        )
        assert response.status_code == 200, response.text
        item = response.json()["items"][0]
        assert (item["variant_id"], item["unit_selling"], item["price_overridden"]) == (
            "v-choco",
            5000,
            True,
        )

    async def test_recalculate_keeps_each_flavor(self, client):
        budget = await _create(
            client, _item("budin", "v-choco", 2), _item("budin", "v-vainilla", 1)
        )
        response = await client.post(f"{BUDGETS}/{budget['id']}/recalculate")
        assert response.status_code == 200, response.text
        detail = (await client.get(f"{BUDGETS}/{budget['id']}")).json()
        items = _by_variant(detail)
        assert set(items) == {"v-choco", "v-vainilla"}
        assert items["v-choco"]["unit_selling"] == 2600
