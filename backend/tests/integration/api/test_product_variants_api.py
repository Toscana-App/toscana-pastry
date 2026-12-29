"""US-SAB-01: admin loads variants ("sabores") on a product."""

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


async def _ingredient(client, headers, name: str, price: int = 280000) -> str:
    response = await client.post(
        "/api/v1/ingredients",
        json={
            "name": name,
            "unit": "kg",
            "price_per_unit": price,
            "stock_qty": 0,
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


class TestCreateWithVariants:
    async def test_product_without_variants_returns_empty_list(
        self, client, admin, ids
    ):
        product = await _create(client, admin, _payload(ids))

        assert product["variants"] == []
        assert product["price"]["rounded"] == 155000

    async def test_create_returns_each_variant_with_its_cost_and_prices(
        self, client, admin, ids
    ):
        product = await _create(
            client,
            admin,
            _payload(
                ids,
                variants=[
                    {"name": "Chocolate", "extras": [_line(ids["cocoa"])]},
                    {"name": "Vainilla", "available": False},
                    {"name": "Limón", "extras": [_line(ids["lemon"], 100)]},
                ],
            ),
        )

        chocolate, vanilla, lemon = product["variants"]
        assert [v["name"] for v in product["variants"]] == [
            "Chocolate",
            "Vainilla",
            "Limón",
        ]
        assert chocolate["id"]
        assert chocolate["available"] is True
        assert vanilla["available"] is False
        # base 250 g flour (70000) + 50 g cocoa (14000), labor 7500, margin 100 %
        assert chocolate["complete"] is True
        assert chocolate["price"]["materials"] == 84000
        assert chocolate["price"]["rounded"] == 183000
        assert chocolate["price_per_serving"] == 30500
        assert chocolate["prices"] == {
            "revendedores": 183000,
            "consumidor_final": 256200,
        }
        assert chocolate["extras"][0]["ingredient_name"] == "Cacao"
        assert chocolate["extras"][0]["line_cost"] == 14000
        assert vanilla["price"]["rounded"] == 155000
        assert vanilla["extras"] == []
        assert lemon["price"]["materials"] == 98000
        # the base price is unchanged by the variants
        assert product["price"]["rounded"] == 155000

    async def test_variant_with_unpriced_extra_is_incomplete(self, client, admin, ids):
        product = await _create(
            client,
            admin,
            _payload(
                ids,
                variants=[{"name": "Vainilla", "extras": [_line(ids["unpriced"])]}],
            ),
        )

        vanilla = product["variants"][0]
        assert vanilla["complete"] is False
        assert vanilla["missing_ingredients"] == ["Esencia"]
        assert vanilla["price"] is None
        assert vanilla["prices"] is None

    async def test_name_is_trimmed(self, client, admin, ids):
        product = await _create(
            client, admin, _payload(ids, variants=[{"name": "  Chocolate  "}])
        )

        assert product["variants"][0]["name"] == "Chocolate"

    async def test_eleven_variants_are_rejected(self, client, admin, ids):
        variants = [{"name": f"Sabor {n}"} for n in range(11)]

        response = await client.post(
            PRODUCTS, json=_payload(ids, variants=variants), headers=admin
        )

        assert response.status_code == 422

    @pytest.mark.parametrize("name", ["A", "x" * 41])
    async def test_name_length_is_validated(self, client, admin, ids, name):
        response = await client.post(
            PRODUCTS, json=_payload(ids, variants=[{"name": name}]), headers=admin
        )

        assert response.status_code == 422

    async def test_repeated_name_ignoring_case_is_rejected_in_spanish(
        self, client, admin, ids
    ):
        response = await client.post(
            PRODUCTS,
            json=_payload(ids, variants=[{"name": "Chocolate"}, {"name": "chocolate"}]),
            headers=admin,
        )

        assert response.status_code == 422
        assert "sabor repetido" in response.json()["detail"]

    async def test_extra_repeating_a_base_ingredient_is_rejected(
        self, client, admin, ids
    ):
        response = await client.post(
            PRODUCTS,
            json=_payload(
                ids,
                variants=[{"name": "Extra harina", "extras": [_line(ids["flour"])]}],
            ),
            headers=admin,
        )

        assert response.status_code == 422
        assert "receta base" in response.json()["detail"]

    async def test_unknown_extra_ingredient_is_rejected(self, client, admin, ids):
        response = await client.post(
            PRODUCTS,
            json=_payload(
                ids, variants=[{"name": "Chocolate", "extras": [_line("missing")]}]
            ),
            headers=admin,
        )

        assert response.status_code == 422
        assert "Insumo desconocido" in response.json()["detail"]

    async def test_unknown_field_is_rejected(self, client, admin, ids):
        response = await client.post(
            PRODUCTS,
            json=_payload(ids, variants=[{"name": "Chocolate", "price": 1}]),
            headers=admin,
        )

        assert response.status_code == 422

    async def test_variant_id_on_create_is_rejected(self, client, admin, ids):
        response = await client.post(
            PRODUCTS,
            json=_payload(
                ids, variants=[{"id": "chosen-by-client", "name": "Chocolate"}]
            ),
            headers=admin,
        )

        assert response.status_code == 422
        assert "Sabor desconocido" in response.json()["detail"]

    async def test_negocio_cannot_create(self, client, admin, ids):
        negocio = await _headers(client, "negocio@example.com")

        response = await client.post(
            PRODUCTS,
            json=_payload(ids, variants=[{"name": "Chocolate"}]),
            headers=negocio,
        )

        assert response.status_code == 403


class TestUpdateVariants:
    async def test_patch_adds_renames_and_removes_variants(self, client, admin, ids):
        product = await _create(
            client,
            admin,
            _payload(ids, variants=[{"name": "Chocolate"}, {"name": "Limón"}]),
        )
        chocolate, _lemon = product["variants"]

        response = await client.patch(
            f"{PRODUCTS}/{product['id']}",
            json={
                "variants": [
                    {
                        "id": chocolate["id"],
                        "name": "Chocolate amargo",
                        "extras": [_line(ids["cocoa"])],
                    },
                    {"name": "Nuez"},
                ]
            },
            headers=admin,
        )

        assert response.status_code == 200, response.text
        updated = response.json()["variants"]
        assert [v["name"] for v in updated] == ["Chocolate amargo", "Nuez"]
        assert updated[0]["id"] == chocolate["id"]
        detail = (await client.get(f"{PRODUCTS}/{product['id']}", headers=admin)).json()
        assert [v["name"] for v in detail["variants"]] == ["Chocolate amargo", "Nuez"]

    async def test_patch_without_variants_keeps_them(self, client, admin, ids):
        product = await _create(
            client, admin, _payload(ids, variants=[{"name": "Chocolate"}])
        )

        response = await client.patch(
            f"{PRODUCTS}/{product['id']}", json={"name": "Budín grande"}, headers=admin
        )

        assert [v["name"] for v in response.json()["variants"]] == ["Chocolate"]

    async def test_patch_with_variant_id_of_another_product_is_rejected(
        self, client, admin, ids
    ):
        other = await _create(
            client, admin, _payload(ids, name="Torta", variants=[{"name": "Chocolate"}])
        )
        product = await _create(client, admin, _payload(ids))

        response = await client.patch(
            f"{PRODUCTS}/{product['id']}",
            json={
                "variants": [{"id": other["variants"][0]["id"], "name": "Chocolate"}]
            },
            headers=admin,
        )

        assert response.status_code == 422
        assert "Sabor desconocido" in response.json()["detail"]

    async def test_publish_is_blocked_by_an_available_variant_without_price(
        self, client, admin, ids
    ):
        product = await _create(
            client,
            admin,
            _payload(
                ids,
                variants=[{"name": "Vainilla", "extras": [_line(ids["unpriced"])]}],
            ),
        )

        response = await client.patch(
            f"{PRODUCTS}/{product['id']}", json={"available": True}, headers=admin
        )

        assert response.status_code == 409
        assert response.json()["missing_ingredients"] == ["Esencia"]

    async def test_unavailable_variant_without_price_does_not_block_publish(
        self, client, admin, ids
    ):
        product = await _create(
            client,
            admin,
            _payload(
                ids,
                variants=[
                    {
                        "name": "Vainilla",
                        "available": False,
                        "extras": [_line(ids["unpriced"])],
                    }
                ],
            ),
        )

        response = await client.patch(
            f"{PRODUCTS}/{product['id']}", json={"available": True}, headers=admin
        )

        assert response.status_code == 200, response.text

    async def test_ingredient_used_only_by_a_variant_cannot_be_deleted(
        self, client, admin, ids
    ):
        await _create(
            client,
            admin,
            _payload(
                ids, variants=[{"name": "Chocolate", "extras": [_line(ids["cocoa"])]}]
            ),
        )

        response = await client.delete(
            f"/api/v1/ingredients/{ids['cocoa']}", headers=admin
        )

        assert response.status_code == 409


class TestListAndNames:
    async def test_admin_list_reports_variant_count(self, client, admin, ids):
        await _create(
            client,
            admin,
            _payload(ids, variants=[{"name": "Chocolate"}, {"name": "Limón"}]),
        )
        await _create(client, admin, _payload(ids, name="Torta"))

        items = (await client.get(PRODUCTS, headers=admin)).json()["items"]

        counts = {item["name"]: item["variant_count"] for item in items}
        assert counts == {"Budín mediano": 2, "Torta": 0}

    async def test_variant_names_lists_used_names_for_suggestions(
        self, client, admin, ids
    ):
        await _create(
            client,
            admin,
            _payload(ids, variants=[{"name": "Chocolate"}, {"name": "Limón"}]),
        )
        await _create(
            client, admin, _payload(ids, name="Torta", variants=[{"name": "chocolate"}])
        )

        response = await client.get(f"{PRODUCTS}/variants", headers=admin)

        assert response.status_code == 200
        names = [name.lower() for name in response.json()["names"]]
        assert names == ["chocolate", "limón"]

    async def test_variant_names_is_admin_only(self, client, admin, ids):
        negocio = await _headers(client, "negocio@example.com")
        customer = await _headers(client, "customer@example.com")

        assert (
            await client.get(f"{PRODUCTS}/variants", headers=negocio)
        ).status_code == 403
        assert (
            await client.get(f"{PRODUCTS}/variants", headers=customer)
        ).status_code == 403

    async def test_store_detail_does_not_expose_variant_costs(self, client, admin, ids):
        product = await _create(
            client,
            admin,
            _payload(
                ids, variants=[{"name": "Chocolate", "extras": [_line(ids["cocoa"])]}]
            ),
        )
        await client.patch(
            f"{PRODUCTS}/{product['id']}", json={"available": True}, headers=admin
        )
        negocio = await _headers(client, "negocio@example.com")

        response = await client.get(
            f"{PRODUCTS}/{product['id']}?audience=revendedores", headers=negocio
        )

        assert response.status_code == 200
        assert "extras" not in response.text
        assert "consumidor_final" not in response.text
