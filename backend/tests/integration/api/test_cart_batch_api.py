"""US-SAB-03: the customer picks quantities per flavor and adds them in one go."""

import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from api.v1.auth.dependencies import get_user_repository
from api.v1.coupons.dependencies import get_coupon_repository
from api.v1.ingredients.dependencies import get_ingredient_repository
from api.v1.products.dependencies import get_product_repository
from api.v1.settings.dependencies import get_settings_repository
from data.db import get_db
from data.models import (
    BusinessSettingsORM,
    CartItemORM,
    IngredientORM,
    ProductORM,
    ProductVariantORM,
    RecipeItemORM,
    VariantRecipeItemORM,
)
from data.repositories.sql_coupon_repository import SQLCouponRepository
from data.repositories.sql_ingredient_repository import SQLIngredientRepository
from data.repositories.sql_product_repository import SQLProductRepository
from data.repositories.sql_settings_repository import SQLSettingsRepository
from data.repositories.sql_user_repository import SQLUserRepository
from domain.cart import MAX_CART_LINES
from domain.models import User, UserRole
from main import app
from session_support import login_as

CART = "/api/v1/cart"
BATCH = f"{CART}/items/batch"
EMAIL = "cliente@example.com"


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


def _variant(
    variant_id: str, name: str, *, available: bool = True, extra: str | None = None
):
    variant = ProductVariantORM(
        id=variant_id, product_id="budin", name=name, available=available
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
async def catalog(db_session):
    db_session.add_all(
        [
            IngredientORM(
                id="flour",
                name="Harina",
                unit="kg",
                price_per_unit="1000.00",
                stock_qty="1000",
            ),
            IngredientORM(
                id="cocoa",
                name="Cacao",
                unit="unidad",
                price_per_unit="300.00",
                stock_qty="1000",
            ),
            IngredientORM(
                id="essence",
                name="Esencia",
                unit="unidad",
                price_per_unit="0",
                stock_qty="1000",
            ),
        ]
    )
    await db_session.commit()
    db_session.add_all([_product("budin", "Budín"), _product("torta", "Torta")])
    await db_session.commit()
    db_session.add_all(
        [
            _variant("v-choco", "Chocolate", extra="cocoa"),
            _variant("v-vainilla", "Vainilla"),
            _variant("v-off", "Limón", available=False),
            _variant("v-unpriced", "Esencia", extra="essence"),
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
    await SQLUserRepository(db_session).save(User(email=EMAIL, role=UserRole.CUSTOMER))
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            tokens = await login_as(ac, email=EMAIL)
            ac.headers["Authorization"] = f"Bearer {tokens.access_token}"
            yield ac
    finally:
        app.dependency_overrides = {}


async def _stored(db_session) -> list[tuple[str, str | None, int]]:
    rows = (await db_session.execute(select(CartItemORM))).scalars().all()
    return sorted(
        ((row.product_id, row.variant_id, row.qty) for row in rows),
        key=lambda line: (line[0], line[1] or ""),
    )


def _batch(*lines: tuple[str | None, int], product_id: str = "budin") -> dict:
    return {
        "product_id": product_id,
        "lines": [{"variant_id": variant_id, "qty": qty} for variant_id, qty in lines],
    }


class TestBatch:
    async def test_adds_one_line_per_flavor(self, client, db_session):
        response = await client.post(
            BATCH, json=_batch(("v-choco", 2), ("v-vainilla", 3))
        )
        assert response.status_code == 200, response.text
        assert await _stored(db_session) == [
            ("budin", "v-choco", 2),
            ("budin", "v-vainilla", 3),
        ]
        assert len(response.json()["items"]) == 2

    async def test_same_flavor_adds_up(self, client, db_session):
        await client.post(BATCH, json=_batch(("v-choco", 2)))
        response = await client.post(
            BATCH, json=_batch(("v-choco", 3), ("v-vainilla", 1))
        )
        assert response.status_code == 200, response.text
        assert await _stored(db_session) == [
            ("budin", "v-choco", 5),
            ("budin", "v-vainilla", 1),
        ]

    async def test_product_without_flavors_takes_a_null_variant(
        self, client, db_session
    ):
        await client.post(BATCH, json=_batch((None, 1), product_id="torta"))
        response = await client.post(BATCH, json=_batch((None, 2), product_id="torta"))
        assert response.status_code == 200, response.text
        assert await _stored(db_session) == [("torta", None, 3)]

    async def test_sum_over_999_is_rejected_and_nothing_is_saved(
        self, client, db_session
    ):
        await client.post(BATCH, json=_batch(("v-choco", 998)))
        response = await client.post(
            BATCH, json=_batch(("v-vainilla", 1), ("v-choco", 2))
        )
        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "qty_limit_exceeded"
        assert response.json()["detail"]["variant_id"] == "v-choco"
        assert await _stored(db_session) == [("budin", "v-choco", 998)]

    @pytest.mark.parametrize(
        ("lines", "product_id", "code", "variant_id"),
        [
            ([("v-choco", 1), ("v-off", 1)], "budin", "variant_not_available", "v-off"),
            ([("v-unpriced", 1)], "budin", "variant_not_available", "v-unpriced"),
            ([("nope", 1)], "budin", "variant_not_found", "nope"),
            ([(None, 1)], "budin", "variant_required", None),
            ([("v-choco", 1)], "torta", "variant_not_allowed", "v-choco"),
        ],
    )
    async def test_a_bad_line_rejects_the_whole_batch(
        self, client, db_session, lines, product_id, code, variant_id
    ):
        response = await client.post(BATCH, json=_batch(*lines, product_id=product_id))
        assert response.status_code == 422
        assert response.json()["detail"] == {"code": code, "variant_id": variant_id}
        assert await _stored(db_session) == []

    async def test_repeated_flavor_in_one_batch_is_rejected(self, client):
        response = await client.post(BATCH, json=_batch(("v-choco", 1), ("v-choco", 2)))
        assert response.status_code == 422

    async def test_extra_fields_are_rejected(self, client):
        body = _batch(("v-choco", 1))
        body["price"] = "1"
        response = await client.post(BATCH, json=body)
        assert response.status_code == 422

    @pytest.mark.parametrize("count", [0, 11])
    async def test_one_to_ten_lines(self, client, count):
        body = {
            "product_id": "budin",
            "lines": [{"variant_id": f"v{n}", "qty": 1} for n in range(count)],
        }
        response = await client.post(BATCH, json=body)
        assert response.status_code == 422

    async def test_unknown_product_is_404(self, client):
        response = await client.post(
            BATCH, json=_batch((None, 1), product_id="missing")
        )
        assert response.status_code == 404

    async def test_line_limit_counts_lines_not_products(self, client, db_session):
        user = await SQLUserRepository(db_session).get_by_email(EMAIL)
        db_session.add_all(
            [
                CartItemORM(user_id=str(user.id), product_id=f"other-{n}", qty=1)
                for n in range(MAX_CART_LINES - 1)
            ]
        )
        await db_session.commit()
        response = await client.post(
            BATCH, json=_batch(("v-choco", 1), ("v-vainilla", 1))
        )
        assert response.status_code == 422
        assert len(await _stored(db_session)) == MAX_CART_LINES - 1


class TestSingleItem:
    async def test_variant_id_sets_the_quantity_of_that_line(self, client, db_session):
        await client.post(BATCH, json=_batch(("v-choco", 4)))
        response = await client.post(
            f"{CART}/items",
            json={"product_id": "budin", "variant_id": "v-choco", "qty": 2},
        )
        assert response.status_code == 200, response.text
        assert await _stored(db_session) == [("budin", "v-choco", 2)]

    async def test_without_variant_on_a_product_with_flavors_is_rejected(self, client):
        response = await client.post(
            f"{CART}/items", json={"product_id": "budin", "qty": 1}
        )
        assert response.status_code == 422
        assert response.json()["detail"] == {
            "code": "variant_required",
            "variant_id": None,
        }

    async def test_product_without_flavors_works_like_today(self, client, db_session):
        response = await client.post(
            f"{CART}/items", json={"product_id": "torta", "qty": 2}
        )
        assert response.status_code == 200, response.text
        assert await _stored(db_session) == [("torta", None, 2)]

    async def test_extra_fields_are_rejected(self, client):
        response = await client.post(
            f"{CART}/items", json={"product_id": "torta", "qty": 1, "price": "1"}
        )
        assert response.status_code == 422
