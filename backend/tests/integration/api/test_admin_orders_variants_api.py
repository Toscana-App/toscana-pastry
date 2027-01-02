"""US-SAB-05: admin orders with flavor, weekly summary by product and flavor, CSV per item."""

import csv
import datetime
import io
import uuid

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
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

ORDERS = "/api/v1/orders"
ADMIN = User(email="admin@example.com", role=UserRole.ADMIN)
MONDAY = datetime.date(2030, 1, 7)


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
                margin_pct="0",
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


def _item(product_id: str, variant_id: str | None, qty: int) -> dict:
    item = {"product_id": product_id, "qty": qty}
    if variant_id is not None:
        item["variant_id"] = variant_id
    return item


async def _create(client, *items: dict, date: datetime.date = MONDAY) -> dict:
    response = await client.post(
        ORDERS,
        json={"customer_id": "c1", "date": date.isoformat(), "items": list(items)},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _items_by_variant(order: dict) -> dict:
    return {item["variant_id"]: item for item in order["items"]}


class TestCreateAndEdit:
    async def test_admin_order_with_two_flavors(self, client):
        order = await _create(
            client, _item("budin", "v-choco", 2), _item("budin", "v-vainilla", 1)
        )
        items = _items_by_variant(order)
        choco = items["v-choco"]
        assert (choco["product_name"], choco["variant_name"]) == ("Budín", "Chocolate")
        assert choco["display_name"] == "Budín · Chocolate"
        assert choco["rounded"] == 2600
        assert {line["ingredient_id"] for line in choco["lines"]} == {"flour", "cocoa"}
        assert items["v-vainilla"]["rounded"] == 1000

    async def test_order_without_flavor_looks_like_today(self, client):
        order = await _create(client, _item("torta", None, 1))
        item = order["items"][0]
        assert (item["variant_id"], item["variant_name"], item["display_name"]) == (
            None,
            None,
            "Torta",
        )

    async def test_flavor_errors_are_spanish_422(self, client):
        cases = [
            (_item("budin", None, 1), "El producto Budín requiere elegir un sabor"),
            (_item("torta", "v-choco", 1), "El producto Torta no tiene sabores"),
            (_item("budin", "nope", 1), "El sabor elegido no existe para Budín"),
            (_item("budin", "v-off", 1), "El sabor Limón de Budín no está disponible"),
        ]
        for item, detail in cases:
            response = await client.post(
                ORDERS,
                json={"customer_id": "c1", "date": MONDAY.isoformat(), "items": [item]},
            )
            assert response.status_code == 422, (item, response.text)
            assert response.json()["detail"] == detail

    async def test_preview_prices_each_flavor(self, client):
        response = await client.post(
            f"{ORDERS}/preview",
            json={
                "items": [_item("budin", "v-choco", 1), _item("budin", "v-vainilla", 1)]
            },
        )
        assert response.status_code == 200, response.text
        items = _items_by_variant(response.json())
        assert items["v-choco"]["rounded"] == 1300
        assert items["v-choco"]["display_name"] == "Budín · Chocolate"
        assert response.json()["total"] == 2300

    async def test_edit_items_with_flavor(self, client):
        order = await _create(client, _item("budin", "v-vainilla", 1))
        response = await client.patch(
            f"{ORDERS}/{order['id']}", json={"items": [_item("budin", "v-choco", 3)]}
        )
        assert response.status_code == 200, response.text
        assert list(_items_by_variant(response.json())) == ["v-choco"]

    async def test_margin_only_edit_keeps_the_flavor(self, client):
        order = await _create(client, _item("budin", "v-choco", 1))
        response = await client.patch(
            f"{ORDERS}/{order['id']}", json={"margin_pct": "50"}
        )
        assert response.status_code == 200, response.text
        item = response.json()["items"][0]
        assert item["variant_id"] == "v-choco"
        assert item["rounded"] == 1950


async def _confirm(client, order_id: str) -> None:
    response = await client.patch(
        f"{ORDERS}/{order_id}/status", json={"status": "confirmed"}
    )
    assert response.status_code == 200, response.text


class TestWeeklyByFlavor:
    async def test_groups_by_product_and_flavor(self, client):
        first = await _create(
            client, _item("budin", "v-choco", 2), _item("budin", "v-vainilla", 1)
        )
        second = await _create(
            client, _item("budin", "v-choco", 3), _item("torta", None, 1)
        )
        cancelled = await _create(client, _item("budin", "v-choco", 10))
        not_confirmed = await _create(client, _item("budin", "v-vainilla", 5))
        next_week = await _create(
            client,
            _item("budin", "v-choco", 7),
            date=MONDAY + datetime.timedelta(days=7),
        )
        for order in (first, second, cancelled, next_week):
            await _confirm(client, order["id"])
        response = await client.patch(
            f"{ORDERS}/{cancelled['id']}/status", json={"status": "cancelled"}
        )
        assert response.status_code == 200, response.text
        assert not_confirmed["status"] == "new"

        response = await client.get(
            f"{ORDERS}/weekly", params={"week": MONDAY.isoformat()}
        )
        assert response.status_code == 200, response.text
        rows = [
            (row["display_name"], row["qty"], row["orders"])
            for row in response.json()["products"]
        ]
        assert rows == [
            ("Budín · Chocolate", 5, 2),
            ("Budín · Vainilla", 1, 1),
            ("Torta", 1, 1),
        ]
        assert len(response.json()["items"]) == 2

    async def test_empty_week(self, client):
        response = await client.get(
            f"{ORDERS}/weekly", params={"week": MONDAY.isoformat()}
        )
        assert response.status_code == 200, response.text
        assert response.json()["products"] == []


class TestCsvPerItem:
    async def test_one_row_per_item_with_flavor(self, client):
        order = await _create(
            client, _item("budin", "v-choco", 2), _item("torta", None, 1)
        )
        response = await client.get(f"{ORDERS}/export")
        assert response.status_code == 200, response.text
        rows = list(csv.reader(io.StringIO(response.text)))
        header, body = rows[0], rows[1:]
        assert header == [
            "id",
            "cliente",
            "fecha",
            "estado",
            "pago",
            "metodo",
            "producto",
            "sabor",
            "cantidad",
            "precio_unitario",
            "subtotal",
            "total_pedido",
        ]
        by_product = {row[6]: dict(zip(header, row, strict=True)) for row in body}
        assert set(by_product) == {"Budín", "Torta"}
        choco = by_product["Budín"]
        assert (choco["id"], choco["sabor"], choco["cantidad"]) == (
            order["id"],
            "Chocolate",
            "2",
        )
        assert choco["precio_unitario"] == "$13,00"
        assert choco["subtotal"] == "$26,00"
        assert choco["total_pedido"] == "$36,00"
        assert by_product["Torta"]["sabor"] == ""

    async def test_flavor_cell_is_neutralized(self, client, db_session):
        variant = await db_session.get(ProductVariantORM, "v-vainilla")
        variant.name = "=SUMA(A1)"
        await db_session.commit()
        await _create(client, _item("budin", "v-vainilla", 1))
        response = await client.get(f"{ORDERS}/export")
        header, row = list(csv.reader(io.StringIO(response.text)))[:2]
        assert dict(zip(header, row, strict=True))["sabor"] == "'=SUMA(A1)"


class TestMarkAdminOrderPaid:
    async def test_admin_order_without_unit_price_can_be_marked_paid(self, client):
        order = await _create(
            client, _item("budin", "v-choco", 2), _item("torta", None, 1)
        )

        response = await client.patch(f"{ORDERS}/{order['id']}/paid")

        assert response.status_code == 200, response.text
        assert response.json()["paid"] is True
        stored = (await client.get(f"{ORDERS}/{order['id']}")).json()
        assert stored["paid"] is True
        assert stored["total"] == order["total"]
