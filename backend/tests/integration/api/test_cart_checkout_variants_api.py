"""US-SAB-04: one cart line per flavor, delete by line, shared stock and portal orders with flavor."""

import json
import uuid
from decimal import Decimal

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from api.v1.auth.dependencies import get_user_repository
from api.v1.coupons.dependencies import get_coupon_repository
from api.v1.dependencies import get_current_user, require_admin
from api.v1.ingredients.dependencies import get_ingredient_repository
from api.v1.orders.dependencies import get_order_repository
from api.v1.products.dependencies import get_product_repository
from api.v1.settings.dependencies import get_settings_repository
from data.accent import accent_fold
from data.db import get_db
from data.models import (
    Base,
    BusinessSettingsORM,
    CartItemORM,
    IngredientORM,
    OrderItemORM,
    ProductORM,
    ProductVariantORM,
    RecipeItemORM,
    VariantRecipeItemORM,
)
from data.repositories.sql_coupon_repository import SQLCouponRepository
from data.repositories.sql_ingredient_repository import SQLIngredientRepository
from data.repositories.sql_order_repository import SQLOrderRepository
from data.repositories.sql_product_repository import SQLProductRepository
from data.repositories.sql_settings_repository import SQLSettingsRepository
from data.repositories.sql_user_repository import SQLUserRepository
from domain.models import User, UserRole
from main import app

CART = "/api/v1/cart"
ORDERS = "/api/v1/orders/"

CUSTOMER = User(email="cliente@example.com", role=UserRole.CUSTOMER)
NEGOCIO = User(email="negocio@example.com", role=UserRole.NEGOCIO)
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


async def _seed(db_session, flour_stock: str = "100") -> None:
    db_session.add_all(
        [
            IngredientORM(
                id="flour",
                name="Harina",
                unit="kg",
                price_per_unit="10.00",
                stock_qty=flour_stock,
            ),
            IngredientORM(
                id="cocoa",
                name="Cacao",
                unit="unidad",
                price_per_unit="3.00",
                stock_qty="100",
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


@pytest_asyncio.fixture
async def client(db_session):
    repos = {
        get_user_repository: SQLUserRepository,
        get_settings_repository: SQLSettingsRepository,
        get_ingredient_repository: SQLIngredientRepository,
        get_product_repository: SQLProductRepository,
        get_coupon_repository: SQLCouponRepository,
        get_order_repository: SQLOrderRepository,
    }

    async def override_get_db():
        yield db_session

    def _override(repo_class):
        async def dependency():
            yield repo_class(db_session)

        return dependency

    app.dependency_overrides[get_db] = override_get_db
    for dependency, repo_class in repos.items():
        app.dependency_overrides[dependency] = _override(repo_class)
    app.dependency_overrides[require_admin] = lambda: ADMIN

    db_session.add(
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
        )
    )
    await db_session.commit()

    def as_user(user: User) -> None:
        app.dependency_overrides[get_current_user] = lambda: user

    as_user(CUSTOMER)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            ac.as_user = as_user
            yield ac
    finally:
        app.dependency_overrides.clear()


async def _add(client, product_id: str, *lines: tuple[str | None, int]) -> dict:
    response = await client.post(
        f"{CART}/items/batch",
        json={
            "product_id": product_id,
            "lines": [
                {"variant_id": variant_id, "qty": qty} for variant_id, qty in lines
            ],
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def _by_variant(cart: dict) -> dict:
    return {(item["product_id"], item["variant_id"]): item for item in cart["items"]}


def _headers(key: str | None = None) -> dict[str, str]:
    return {"Idempotency-Key": key or str(uuid.uuid4())}


def _order_body(*items: tuple[str, str | None, int]) -> dict:
    lines = []
    for product_id, variant_id, quantity in items:
        line = {"product_id": product_id, "quantity": quantity}
        if variant_id is not None:
            line["variant_id"] = variant_id
        lines.append(line)
    return {
        "items": lines,
        "date": "2030-01-02T12:00:00",
        "delivery_mode": "pickup",
        "payment_method": "cash",
        "phone": "+5493541000001",
    }


async def _stock_of(db_session, ingredient_id: str) -> Decimal:
    orm = (
        await db_session.execute(
            select(IngredientORM).where(IngredientORM.id == ingredient_id)
        )
    ).scalar_one()
    await db_session.refresh(orm)
    return Decimal(orm.stock_qty)


class TestCartLines:
    async def test_two_flavors_are_two_lines_with_their_own_price(
        self, client, db_session
    ):
        await _seed(db_session)
        cart = await _add(client, "budin", ("v-choco", 2), ("v-vainilla", 1))
        items = _by_variant(cart)
        choco = items[("budin", "v-choco")]
        vainilla = items[("budin", "v-vainilla")]
        assert (choco["name"], choco["variant_name"]) == ("Budín", "Chocolate")
        assert vainilla["variant_name"] == "Vainilla"
        assert choco["line_id"] and choco["line_id"] != vainilla["line_id"]
        assert Decimal(choco["unit_price"]) == Decimal("18.20")
        assert Decimal(vainilla["unit_price"]) == Decimal("14.00")
        assert Decimal(cart["subtotal"]) == Decimal("50.40")

    async def test_business_customer_gets_the_base_price_per_flavor(
        self, client, db_session
    ):
        await _seed(db_session)
        client.as_user(NEGOCIO)
        items = _by_variant(
            await _add(client, "budin", ("v-choco", 1), ("v-vainilla", 1))
        )
        assert Decimal(items[("budin", "v-choco")]["unit_price"]) == Decimal("13.00")
        assert Decimal(items[("budin", "v-vainilla")]["unit_price"]) == Decimal("10.00")

    async def test_line_without_flavor_has_null_variant_fields(
        self, client, db_session
    ):
        await _seed(db_session)
        item = _by_variant(await _add(client, "torta", (None, 1)))[("torta", None)]
        assert (item["variant_id"], item["variant_name"]) == (None, None)
        assert item["line_id"]

    async def test_delete_by_line_keeps_the_other_flavor(self, client, db_session):
        await _seed(db_session)
        cart = await _add(client, "budin", ("v-choco", 2), ("v-vainilla", 1))
        line_id = _by_variant(cart)[("budin", "v-choco")]["line_id"]
        response = await client.delete(f"{CART}/items/{line_id}")
        assert response.status_code == 200, response.text
        assert list(_by_variant(response.json())) == [("budin", "v-vainilla")]

    async def test_delete_of_another_users_line_is_404(self, client, db_session):
        await _seed(db_session)
        foreign = CartItemORM(user_id=str(NEGOCIO.id), product_id="torta", qty=1)
        db_session.add(foreign)
        await db_session.commit()
        response = await client.delete(f"{CART}/items/{foreign.id}")
        assert response.status_code == 404
        assert (await db_session.get(CartItemORM, foreign.id)) is not None

    async def test_delete_of_an_unknown_line_is_404(self, client, db_session):
        await _seed(db_session)
        response = await client.delete(f"{CART}/items/{uuid.uuid4()}")
        assert response.status_code == 404

    async def test_stock_is_summed_across_lines_of_the_same_product(
        self, client, db_session
    ):
        await _seed(db_session, flour_stock="3")
        await _add(client, "budin", ("v-choco", 2))
        cart = await _add(client, "budin", ("v-vainilla", 2))
        items = _by_variant(cart)
        assert items[("budin", "v-choco")]["available"] is True
        assert items[("budin", "v-vainilla")]["issue"] == "out_of_stock"
        assert Decimal(cart["subtotal"]) == Decimal("36.40")

    async def test_stock_is_summed_across_products(self, client, db_session):
        await _seed(db_session, flour_stock="3")
        await _add(client, "budin", ("v-choco", 2))
        cart = await _add(client, "torta", (None, 2))
        assert _by_variant(cart)[("torta", None)]["issue"] == "out_of_stock"

    async def test_turned_off_flavor_is_marked_and_kept(self, client, db_session):
        await _seed(db_session)
        await _add(client, "budin", ("v-choco", 1))
        variant = await db_session.get(ProductVariantORM, "v-choco")
        variant.available = False
        await db_session.commit()
        response = await client.get(CART)
        item = _by_variant(response.json())[("budin", "v-choco")]
        assert item["available"] is False
        assert item["issue"] == "variant_not_available"
        assert item["variant_name"] == "Chocolate"
        assert Decimal(response.json()["total"]) == 0


class TestPortalOrder:
    async def test_order_with_two_flavors_keeps_flavor_and_effective_recipe(
        self, client, db_session
    ):
        await _seed(db_session)
        response = await client.post(
            ORDERS,
            json=_order_body(("budin", "v-choco", 2), ("budin", "v-vainilla", 1)),
            headers=_headers(),
        )
        assert response.status_code == 200, response.text
        items = {item["variant_id"]: item for item in response.json()["items"]}
        assert items["v-choco"]["variant_name"] == "Chocolate"
        assert items["v-choco"]["display_name"] == "Budín · Chocolate"
        assert items["v-choco"]["product_name"] == "Budín"
        assert Decimal(items["v-choco"]["unit_price"]) == Decimal("18.20")
        assert Decimal(items["v-vainilla"]["unit_price"]) == Decimal("14.00")

        rows = (
            (
                await db_session.execute(
                    select(OrderItemORM).where(
                        OrderItemORM.order_id == response.json()["id"]
                    )
                )
            )
            .scalars()
            .all()
        )
        choco = next(row for row in rows if row.variant_id == "v-choco")
        assert choco.variant_name == "Chocolate"
        ingredients = {
            line["ingredient_id"] for line in json.loads(choco.snapshot)["lines"]
        }
        assert ingredients == {"flour", "cocoa"}

    async def test_order_without_flavors_looks_like_today(self, client, db_session):
        await _seed(db_session)
        response = await client.post(
            ORDERS, json=_order_body(("torta", None, 1)), headers=_headers()
        )
        assert response.status_code == 200, response.text
        item = response.json()["items"][0]
        assert (item["variant_id"], item["variant_name"]) == (None, None)
        assert item["display_name"] == "Torta"

    async def test_product_with_every_flavor_off_cannot_be_bought(
        self, client, db_session
    ):
        """PS4: the store shows it as "Sin stock"; cart and order still refuse it."""
        await _seed(db_session)
        for variant_id in ("v-choco", "v-vainilla"):
            variant = await db_session.get(ProductVariantORM, variant_id)
            variant.available = False
        await db_session.commit()
        cart = await client.post(
            f"{CART}/items/batch",
            json={
                "product_id": "budin",
                "lines": [{"variant_id": "v-vainilla", "qty": 1}],
            },
        )
        assert cart.status_code == 422, cart.text
        assert cart.json()["detail"] == {
            "code": "variant_not_available",
            "variant_id": "v-vainilla",
        }
        order = await client.post(
            ORDERS, json=_order_body(("budin", "v-vainilla", 1)), headers=_headers()
        )
        assert order.status_code == 422, order.text
        assert order.json()["detail"] == {
            "code": "variant_not_available",
            "variant_id": "v-vainilla",
        }

    async def test_flavor_errors(self, client, db_session):
        await _seed(db_session)
        cases = [
            (("budin", None, 1), "variant_required", None),
            (("torta", "v-choco", 1), "variant_not_allowed", "v-choco"),
            (("budin", "nope", 1), "variant_not_found", "nope"),
            (("budin", "v-off", 1), "variant_not_available", "v-off"),
        ]
        for item, code, variant_id in cases:
            response = await client.post(
                ORDERS, json=_order_body(item), headers=_headers()
            )
            assert response.status_code == 422, (item, response.text)
            assert response.json()["detail"] == {"code": code, "variant_id": variant_id}

    async def test_retry_with_same_key_returns_the_same_order(self, client, db_session):
        await _seed(db_session)
        body = _order_body(("budin", "v-choco", 1), ("budin", "v-vainilla", 1))
        first = await client.post(ORDERS, json=body, headers=_headers("key-1"))
        second = await client.post(ORDERS, json=body, headers=_headers("key-1"))
        assert first.status_code == second.status_code == 200
        assert first.json()["id"] == second.json()["id"]
        assert {item["variant_id"] for item in second.json()["items"]} == {
            "v-choco",
            "v-vainilla",
        }

    async def test_stock_of_all_flavors_is_checked_together(self, client, db_session):
        await _seed(db_session, flour_stock="3")
        response = await client.post(
            ORDERS,
            json=_order_body(("budin", "v-choco", 2), ("budin", "v-vainilla", 2)),
            headers=_headers(),
        )
        assert response.status_code == 422
        assert response.json()["detail"] == "out_of_stock"

    async def test_confirm_and_cancel_move_the_flavor_extras(self, client, db_session):
        await _seed(db_session)
        response = await client.post(
            ORDERS, json=_order_body(("budin", "v-choco", 2)), headers=_headers()
        )
        order_id = response.json()["id"]
        confirmed = await client.patch(
            f"{ORDERS}{order_id}/status", json={"status": "confirmed"}
        )
        assert confirmed.status_code == 200, confirmed.text
        assert await _stock_of(db_session, "cocoa") == Decimal("98")
        cancelled = await client.patch(
            f"{ORDERS}{order_id}/status", json={"status": "cancelled"}
        )
        assert cancelled.status_code == 200, cancelled.text
        assert await _stock_of(db_session, "cocoa") == Decimal("100")
