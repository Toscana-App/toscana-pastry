"""US-SAB-02: the store and the price list show flavors with the audience's price."""

import json

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from api.v1.auth.dependencies import get_user_repository
from api.v1.ingredients.dependencies import get_ingredient_repository
from api.v1.products.dependencies import get_product_repository
from api.v1.settings.dependencies import get_settings_repository
from data.db import get_db
from data.repositories.sql_ingredient_repository import SQLIngredientRepository
from data.repositories.sql_product_repository import SQLProductRepository
from data.repositories.sql_settings_repository import SQLSettingsRepository
from data.repositories.sql_user_repository import SQLUserRepository
from domain.models import User, UserRole
from main import app
from session_support import login_as

PRODUCTS = "/api/v1/products"


@pytest_asyncio.fixture
async def client(db_session):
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

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_user_repository] = override_user_repo
    app.dependency_overrides[get_settings_repository] = override_settings_repo
    app.dependency_overrides[get_ingredient_repository] = override_ingredient_repo
    app.dependency_overrides[get_product_repository] = override_product_repo
    users = SQLUserRepository(db_session)
    await users.save(User(email="admin@example.com", role=UserRole.ADMIN))
    await users.save(User(email="negocio@example.com", role=UserRole.NEGOCIO))
    await users.save(User(email="cliente@example.com", role=UserRole.CUSTOMER))
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac
    finally:
        app.dependency_overrides = {}


async def _headers(client: AsyncClient, email: str) -> dict:
    tokens = await login_as(client, email=email)
    return {"Authorization": f"Bearer {tokens.access_token}"}


@pytest_asyncio.fixture
async def admin(client):
    headers = await _headers(client, "admin@example.com")
    response = await client.put(
        "/api/v1/tenant/settings",
        json={
            "hourly_rate": 15000,
            "margin_pct": "100",
            "round_step": 500,
            "include_labor": True,
            "include_gas": False,
            "gas_pct": "0",
            "include_waste": False,
            "waste_pct": "0",
            "urgent_surcharge_pct": "20",
            "consumer_markup_pct": "40",
            "default_prep_minutes": 30,
            "default_servings": 6,
            "default_difficulty": "simple",
        },
        headers=headers,
    )
    assert response.status_code == 200, response.text
    return headers


async def _ingredient(
    client, headers, name: str, price: int = 280000, stock: int = 10
) -> str:
    response = await client.post(
        "/api/v1/ingredients",
        json={
            "name": name,
            "unit": "kg",
            "price_per_unit": price,
            "stock_qty": stock,
            "low_stock_threshold": 0,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest_asyncio.fixture
async def ids(client, admin):
    return {
        "flour": await _ingredient(client, admin, "Harina"),
        "cocoa": await _ingredient(client, admin, "Cacao"),
        "lemon": await _ingredient(client, admin, "Limón"),
        "unpriced": await _ingredient(client, admin, "Esencia", price=0),
        "no_stock": await _ingredient(client, admin, "Almendras", stock=0),
    }


def _line(ingredient_id: str, qty: int = 50) -> dict:
    return {"ingredient_id": ingredient_id, "qty": qty, "unit": "g"}


def _payload(ids: dict, **extra) -> dict:
    payload = {
        "name": "Budín mediano",
        "category": "Budines",
        "recipe": [_line(ids["flour"], 250)],
    }
    payload.update(extra)
    return payload


async def _create(client, headers, payload: dict) -> dict:
    response = await client.post(PRODUCTS, json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


STORE_ROLES = {
    "negocio@example.com": "revendedores",
    "cliente@example.com": "consumidor_final",
}
# Store prices are pesos (the admin detail uses cents).
# base 250 g flour: 1550 for revendedores, +40 % for consumidor_final.
BASE = {"revendedores": 1550, "consumidor_final": 2170}
# base + 50 g cocoa
CHOCOLATE = {"revendedores": 1830, "consumidor_final": 2562}


async def _published(client, admin, payload: dict) -> dict:
    product = await _create(client, admin, payload)
    response = await client.patch(
        f"{PRODUCTS}/{product['id']}", json={"available": True}, headers=admin
    )
    assert response.status_code == 200, response.text
    return response.json()


@pytest_asyncio.fixture
async def budin(client, admin, ids):
    return await _published(
        client,
        admin,
        _payload(
            ids,
            variants=[
                {"name": "Chocolate", "extras": [_line(ids["cocoa"])]},
                {"name": "Vainilla"},
                {"name": "Limón", "available": False, "extras": [_line(ids["lemon"])]},
            ],
        ),
    )


async def _as(client, email: str) -> tuple[dict, str]:
    return await _headers(client, email), STORE_ROLES[email]


def _money(value: str) -> float:
    return float(value)


@pytest.mark.parametrize("email", list(STORE_ROLES))
class TestStoreDetail:
    async def test_lists_available_flavors_with_the_role_price(
        self, client, budin, email
    ):
        headers, audience = await _as(client, email)
        response = await client.get(
            f"{PRODUCTS}/{budin['id']}", params={"audience": audience}, headers=headers
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert [
            (v["name"], _money(v["price"]), v["available"]) for v in body["variants"]
        ] == [
            ("Chocolate", CHOCOLATE[audience], True),
            ("Vainilla", BASE[audience], True),
        ]
        assert _money(body["price"]) == BASE[audience]

    async def test_flavor_payload_exposes_nothing_but_its_own_price(
        self, client, budin, email
    ):
        headers, audience = await _as(client, email)
        body = (
            await client.get(
                f"{PRODUCTS}/{budin['id']}",
                params={"audience": audience},
                headers=headers,
            )
        ).json()
        assert {key for v in body["variants"] for key in v} == {
            "id",
            "name",
            "price",
            "available",
        }
        other = CHOCOLATE[
            "consumidor_final" if audience == "revendedores" else "revendedores"
        ]
        assert f"{other}.00" not in json.dumps(body)

    async def test_product_without_flavors_has_an_empty_list(
        self, client, admin, ids, email
    ):
        product = await _published(client, admin, _payload(ids, name="Torta"))
        headers, audience = await _as(client, email)
        body = (
            await client.get(
                f"{PRODUCTS}/{product['id']}",
                params={"audience": audience},
                headers=headers,
            )
        ).json()
        assert body["variants"] == []
        assert _money(body["price"]) == BASE[audience]


class TestStoreStock:
    async def test_flavor_whose_extra_has_no_stock_is_shown_unavailable(
        self, client, admin, ids
    ):
        product = await _published(
            client,
            admin,
            _payload(
                ids,
                variants=[
                    {"name": "Almendras", "extras": [_line(ids["no_stock"])]},
                    {"name": "Vainilla"},
                ],
            ),
        )
        headers, audience = await _as(client, "cliente@example.com")
        body = (
            await client.get(
                f"{PRODUCTS}/{product['id']}",
                params={"audience": audience},
                headers=headers,
            )
        ).json()
        assert [(v["name"], v["available"]) for v in body["variants"]] == [
            ("Almendras", False),
            ("Vainilla", True),
        ]


class TestHiddenProducts:
    async def test_product_whose_flavors_all_lack_a_price_is_hidden(
        self, client, admin, ids
    ):
        created = await _create(
            client,
            admin,
            _payload(
                ids,
                name="Budín esencia",
                variants=[{"name": "Vainilla", "extras": [_line(ids["unpriced"])]}],
            ),
        )
        headers, audience = await _as(client, "negocio@example.com")
        detail = await client.get(
            f"{PRODUCTS}/{created['id']}",
            params={"audience": audience},
            headers=headers,
        )
        assert detail.status_code == 404
        listing = (
            await client.get(PRODUCTS, params={"audience": audience}, headers=headers)
        ).json()
        assert created["id"] not in {p["id"] for p in listing["products"]}


@pytest.mark.parametrize("email", list(STORE_ROLES))
class TestStoreListing:
    async def test_price_is_the_cheapest_flavor_and_counts_flavors(
        self, client, admin, ids, budin, email
    ):
        plain = await _published(client, admin, _payload(ids, name="Torta"))
        headers, audience = await _as(client, email)
        listing = (
            await client.get(PRODUCTS, params={"audience": audience}, headers=headers)
        ).json()
        products = {p["id"]: p for p in listing["products"]}
        assert _money(products[budin["id"]]["price"]) == BASE[audience]
        assert products[budin["id"]]["variant_count"] == 2
        assert products[plain["id"]]["variant_count"] == 0
        assert _money(products[plain["id"]]["price"]) == BASE[audience]


class TestPriceList:
    async def test_csv_has_one_row_per_flavor(self, client, admin, ids, budin):
        await _published(client, admin, _payload(ids, name="Torta"))
        headers, audience = await _as(client, "cliente@example.com")
        response = await client.get(
            f"{PRODUCTS}/pricelist/csv", params={"audience": audience}, headers=headers
        )
        assert response.status_code == 200, response.text
        lines = response.text.strip().splitlines()
        names = [line.split(",")[0] for line in lines[1:]]
        assert "Budín mediano · Chocolate" in names
        assert "Budín mediano · Vainilla" in names
        assert "Budín mediano" not in names
        assert "Budín mediano · Limón" not in names
        assert "Torta" in names
        chocolate = next(line for line in lines if "Chocolate" in line)
        assert chocolate.endswith(f"${CHOCOLATE[audience]}.00")


@pytest_asyncio.fixture
async def sold_out(client, admin, ids):
    """Every flavor turned off; two of them with a complete price (PS4)."""
    return await _published(
        client,
        admin,
        _payload(
            ids,
            name="Budín agotado",
            variants=[
                {
                    "name": "Chocolate",
                    "available": False,
                    "extras": [_line(ids["cocoa"])],
                },
                {"name": "Vainilla", "available": False},
                {
                    "name": "Esencia",
                    "available": False,
                    "extras": [_line(ids["unpriced"])],
                },
            ],
        ),
    )


@pytest.mark.parametrize("email", list(STORE_ROLES))
class TestEveryFlavorTurnedOff:
    async def test_detail_shows_the_priced_flavors_as_unavailable(
        self, client, sold_out, email
    ):
        headers, audience = await _as(client, email)
        response = await client.get(
            f"{PRODUCTS}/{sold_out['id']}",
            params={"audience": audience},
            headers=headers,
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert [
            (v["name"], _money(v["price"]), v["available"]) for v in body["variants"]
        ] == [
            ("Chocolate", CHOCOLATE[audience], False),
            ("Vainilla", BASE[audience], False),
        ]
        assert _money(body["price"]) == BASE[audience]

    async def test_listing_keeps_the_product_with_its_from_price(
        self, client, sold_out, email
    ):
        headers, audience = await _as(client, email)
        listing = (
            await client.get(PRODUCTS, params={"audience": audience}, headers=headers)
        ).json()
        products = {p["id"]: p for p in listing["products"]}
        assert sold_out["id"] in products
        assert _money(products[sold_out["id"]]["price"]) == BASE[audience]
        assert products[sold_out["id"]]["variant_count"] == 2
        assert products[sold_out["id"]]["sellable"] is False

    async def test_listing_marks_products_on_sale_as_sellable(
        self, client, sold_out, budin, email
    ):
        headers, audience = await _as(client, email)
        listing = (
            await client.get(PRODUCTS, params={"audience": audience}, headers=headers)
        ).json()
        products = {p["id"]: p for p in listing["products"]}
        assert products[budin["id"]]["sellable"] is True

    async def test_its_category_alone_is_not_a_filter(
        self, client, admin, ids, budin, email
    ):
        seasonal = await _published(
            client,
            admin,
            _payload(
                ids,
                name="Budín de temporada",
                category="Temporada",
                variants=[{"name": "Vainilla", "available": False}],
            ),
        )
        headers, audience = await _as(client, email)
        listing = (
            await client.get(PRODUCTS, params={"audience": audience}, headers=headers)
        ).json()
        assert seasonal["id"] in {p["id"] for p in listing["products"]}
        assert "Temporada" not in listing["categories"]
        assert "Budines" in listing["categories"]

    async def test_price_list_leaves_out_flavors_that_are_not_sold(
        self, client, sold_out, budin, email
    ):
        headers, audience = await _as(client, email)
        response = await client.get(
            f"{PRODUCTS}/pricelist/csv", params={"audience": audience}, headers=headers
        )
        assert response.status_code == 200, response.text
        names = [line.split(",")[0] for line in response.text.strip().splitlines()[1:]]
        assert not [name for name in names if name.startswith("Budín agotado")]
        assert "Budín mediano · Chocolate" in names


class TestEveryFlavorTurnedOffWithoutPrice:
    async def test_product_is_still_hidden(self, client, admin, ids):
        product = await _published(
            client,
            admin,
            _payload(
                ids,
                name="Budín sin precio",
                variants=[
                    {
                        "name": "Esencia",
                        "available": False,
                        "extras": [_line(ids["unpriced"])],
                    },
                ],
            ),
        )
        headers, audience = await _as(client, "negocio@example.com")
        detail = await client.get(
            f"{PRODUCTS}/{product['id']}",
            params={"audience": audience},
            headers=headers,
        )
        assert detail.status_code == 404
        listing = (
            await client.get(PRODUCTS, params={"audience": audience}, headers=headers)
        ).json()
        assert product["id"] not in {p["id"] for p in listing["products"]}


class TestTurnedOnFlavorWithoutPrice:
    """Only every flavor off is "Sin stock": a missing price keeps it hidden."""

    async def test_product_is_hidden_even_with_a_priced_flavor_turned_off(
        self, client, admin, ids
    ):
        product = await _published(
            client,
            admin,
            _payload(
                ids,
                name="Budín de pistacho",
                variants=[
                    {"name": "Pistacho", "extras": [_line(ids["cocoa"])]},
                    {"name": "Limón", "available": False},
                ],
            ),
        )
        # The turned-on flavor loses its price after being published.
        response = await client.patch(
            f"/api/v1/ingredients/{ids['cocoa']}",
            json={"price_per_unit": 0},
            headers=admin,
        )
        assert response.status_code == 200, response.text

        headers, audience = await _as(client, "negocio@example.com")
        detail = await client.get(
            f"{PRODUCTS}/{product['id']}",
            params={"audience": audience},
            headers=headers,
        )
        assert detail.status_code == 404
        listing = (
            await client.get(PRODUCTS, params={"audience": audience}, headers=headers)
        ).json()
        assert product["id"] not in {p["id"] for p in listing["products"]}
