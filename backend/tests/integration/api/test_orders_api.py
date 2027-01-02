from decimal import Decimal

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import update

from api.v1.auth.dependencies import get_user_repository
from api.v1.ingredients.dependencies import get_ingredient_repository
from api.v1.orders.dependencies import (
    get_customer_repository,
    get_order_repository,
)
from api.v1.products.dependencies import get_product_repository
from api.v1.settings.dependencies import get_settings_repository
from data.db import get_db
from data.models import OrderORM
from data.repositories.sql_customer_repository import SQLCustomerRepository
from data.repositories.sql_ingredient_repository import SQLIngredientRepository
from data.repositories.sql_order_repository import SQLOrderRepository
from data.repositories.sql_product_repository import SQLProductRepository
from data.repositories.sql_settings_repository import SQLSettingsRepository
from data.repositories.sql_user_repository import SQLUserRepository
from domain.models import User, UserRole
from domain.order_states import InvalidStatusTransitionError
from domain.orders import OrderNotEditableError
from main import app
from session_support import login_as


@pytest_asyncio.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session

    async def override_get_user_repository():
        yield SQLUserRepository(db_session)

    async def override_get_settings_repository():
        yield SQLSettingsRepository(db_session)

    async def override_get_ingredient_repository():
        yield SQLIngredientRepository(db_session)

    async def override_get_product_repository():
        yield SQLProductRepository(db_session)

    async def override_get_customer_repository():
        yield SQLCustomerRepository(db_session)

    async def override_get_order_repository():
        yield SQLOrderRepository(db_session)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_user_repository] = override_get_user_repository
    app.dependency_overrides[get_settings_repository] = override_get_settings_repository
    app.dependency_overrides[get_ingredient_repository] = (
        override_get_ingredient_repository
    )
    app.dependency_overrides[get_product_repository] = override_get_product_repository
    app.dependency_overrides[get_customer_repository] = override_get_customer_repository
    app.dependency_overrides[get_order_repository] = override_get_order_repository
    await SQLUserRepository(db_session).save(
        User(email="admin@example.com", role=UserRole.ADMIN)
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac
    finally:
        app.dependency_overrides = {}


async def _admin_token(client: AsyncClient) -> str:
    tokens = await login_as(client, email="admin@example.com")
    return tokens.access_token


async def _customer_token(client: AsyncClient) -> str:
    tokens = await login_as(client, email="customer@example.com")
    return tokens.access_token


async def _set_settings(client: AsyncClient, token: str) -> None:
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
            "urgent_surcharge_pct": "0",
            "default_prep_minutes": 30,
            "default_servings": 6,
            "default_difficulty": "simple",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200, response.text


async def _make_customer(client: AsyncClient, token: str, name: str, phone: str) -> str:
    response = await client.post(
        "/api/v1/customers",
        json={"name": name, "phone": phone},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _make_flour(client: AsyncClient, token: str, price: int = 280000) -> str:
    response = await client.post(
        "/api/v1/ingredients",
        json={
            "name": "Harina",
            "unit": "kg",
            "price_per_unit": price,
            "stock_qty": 0,
            "low_stock_threshold": 0,
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _set_stock(
    client: AsyncClient, token: str, ingredient_id: str, delta: str
) -> None:
    response = await client.post(
        f"/api/v1/ingredients/{ingredient_id}/stock",
        json={"delta": delta, "reason": "compra"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200


async def _stock_qty(client: AsyncClient, token: str, ingredient_id: str) -> str:
    response = await client.get(
        f"/api/v1/ingredients/{ingredient_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    return response.json()["ingredient"]["stock_qty"]


async def _movements(client: AsyncClient, token: str, ingredient_id: str) -> list:
    response = await client.get(
        f"/api/v1/ingredients/{ingredient_id}/movements",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    return response.json()["items"]


async def _make_torta(client: AsyncClient, token: str, flour_id: str) -> str:
    response = await client.post(
        "/api/v1/products",
        json={
            "name": "Torta de Limón",
            "category": "Tortas",
            "description": "Torta clásica",
            "recipe": [{"ingredient_id": flour_id, "qty": "250", "unit": "g"}],
            "prep_time_min": 30,
            "servings": 6,
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 201
    return response.json()["id"]


async def _setup(client: AsyncClient):
    token = await _admin_token(client)
    await _set_settings(client, token)
    flour_id = await _make_flour(client, token)
    await _set_stock(client, token, flour_id, "10000")
    torta_id = await _make_torta(client, token, flour_id)
    customer_id = await _make_customer(client, token, "María", "+357 555-1234")
    return token, flour_id, torta_id, customer_id


async def _create_order(
    client: AsyncClient,
    token: str,
    customer_id: str,
    torta_id: str,
    qty: int = 1,
    portions: int | None = None,
    date: str = "2026-10-20",
    margin_pct: str | None = None,
) -> dict:
    item: dict = {"product_id": torta_id, "qty": qty}
    if portions is not None:
        item["portions"] = portions
    body: dict = {"customer_id": customer_id, "date": date, "items": [item]}
    if margin_pct is not None:
        body["margin_pct"] = margin_pct
    response = await client.post(
        "/api/v1/orders",
        json=body,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 201, response.text
    return response.json()


class TestCustomers:
    async def test_create_and_list(self, client: AsyncClient):
        token = await _admin_token(client)
        customer_id = await _make_customer(client, token, "María", "+357 555-1234")
        assert customer_id

        response = await client.get(
            "/api/v1/customers",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["total"] == 1
        assert body["items"][0]["name"] == "María"
        assert body["items"][0]["phone"] == "3575551234"

    async def test_duplicado_devuelve_409_con_id_existente(self, client):
        token = await _admin_token(client)
        first = await _make_customer(client, token, "María", "+357 555-1234")
        response = await client.post(
            "/api/v1/customers",
            json={"name": "  maria ", "phone": "3575551234"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 409
        assert response.headers.get("X-Customer-Id") == first

    async def test_telefono_con_pocos_digitos_da_422(self, client: AsyncClient):
        token = await _admin_token(client)
        response = await client.post(
            "/api/v1/customers",
            json={"name": "María", "phone": "+-- 1 2 3"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 422
        assert response.json()["detail"] == (
            "El telefono debe tener entre 5 y 20 digitos"
        )

    async def test_busqueda_sin_acentos(self, client: AsyncClient):
        token = await _admin_token(client)
        await _make_customer(client, token, "González", "3575550001")
        await _make_customer(client, token, "María", "3575550002")

        response = await client.get(
            "/api/v1/customers",
            params={"q": "gonzalez"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["total"] == 1
        assert body["items"][0]["name"] == "González"

    async def test_alta_requiere_admin(self, client: AsyncClient):
        token = await _customer_token(client)
        response = await client.post(
            "/api/v1/customers",
            json={"name": "María", "phone": "3575550003"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 403

    async def test_list_forbidden_for_customer(self, client: AsyncClient):
        token = await _customer_token(client)
        response = await client.get(
            "/api/v1/customers",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 403

    async def test_alta_con_direccion_de_entrega(self, client: AsyncClient):
        token = await _admin_token(client)
        response = await client.post(
            "/api/v1/customers",
            json={
                "name": "Marta Envios",
                "phone": "11 3000 4000",
                "delivery_address": "Av. Rivadavia 1234, CABA",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 201, response.text
        assert response.json()["delivery_address"] == "Av. Rivadavia 1234, CABA"

        listing = await client.get(
            "/api/v1/customers",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert listing.status_code == 200
        items = listing.json()["items"]
        assert any(i["delivery_address"] == "Av. Rivadavia 1234, CABA" for i in items)

    async def test_alta_sin_direccion_da_null(self, client: AsyncClient):
        token = await _admin_token(client)
        response = await client.post(
            "/api/v1/customers",
            json={"name": "Sin Direccion", "phone": "11 3000 4001"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 201
        assert response.json()["delivery_address"] is None

    async def test_patch_direccion_de_entrega(self, client: AsyncClient):
        token = await _admin_token(client)
        customer_id = await _make_customer(client, token, "María", "+357 555-1234")
        response = await client.patch(
            f"/api/v1/customers/{customer_id}",
            json={"delivery_address": "Calle 10 100, San Francisco"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["delivery_address"] == "Calle 10 100, San Francisco"
        assert body["name"] == "María"
        assert body["phone"] == "3575551234"

        cleared = await client.patch(
            f"/api/v1/customers/{customer_id}",
            json={"delivery_address": ""},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert cleared.status_code == 200
        assert cleared.json()["delivery_address"] is None

    async def test_patch_sin_campos_da_422(self, client: AsyncClient):
        token = await _admin_token(client)
        customer_id = await _make_customer(client, token, "María", "+357 555-1234")
        response = await client.patch(
            f"/api/v1/customers/{customer_id}",
            json={},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 422

    async def test_patch_cliente_inexistente_da_404(self, client: AsyncClient):
        token = await _admin_token(client)
        response = await client.patch(
            "/api/v1/customers/no-existe",
            json={"delivery_address": "Cualquiera 1"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 404

    async def test_patch_requiere_admin(self, client: AsyncClient):
        token = await _admin_token(client)
        customer_id = await _make_customer(client, token, "María", "+357 555-1234")
        customer_token = await _customer_token(client)
        response = await client.patch(
            f"/api/v1/customers/{customer_id}",
            json={"delivery_address": "Avenida 1"},
            headers={"Authorization": f"Bearer {customer_token}"},
        )
        assert response.status_code == 403

    async def test_duplicado_incluye_cliente_existente(self, client: AsyncClient):
        token = await _admin_token(client)
        first = await _make_customer(client, token, "María", "+357 555-1234")
        patched = await client.patch(
            f"/api/v1/customers/{first}",
            json={"delivery_address": "Calle 10 100, San Francisco"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert patched.status_code == 200

        response = await client.post(
            "/api/v1/customers",
            json={"name": "  maria ", "phone": "3575551234"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 409
        assert response.headers.get("X-Customer-Id") == first
        existing = response.json()["existing"]
        assert existing["id"] == first
        assert existing["name"] == "María"
        assert existing["delivery_address"] == "Calle 10 100, San Francisco"


class TestOrderCreate:
    async def test_crea_con_snapshot_congelado(self, client: AsyncClient):
        token, _, torta_id, customer_id = await _setup(client)
        order = await _create_order(client, token, customer_id, torta_id, qty=2)

        assert order["status"] == "new"
        assert order["customer"]["name"] == "María"
        assert order["customer"]["phone"] == "3575551234"
        assert order["date"] == "2026-10-20"
        assert order["margin_pct"] is None
        assert order["total"] == 310000
        assert order["whatsapp_sent_at"] is None

        item = order["items"][0]
        assert item["product_name"] == "Torta de Limón"
        assert item["qty"] == 2
        assert item["portions"] == 6
        assert item["complete"] is True
        assert item["missing_ingredients"] == []
        assert item["price"]["materials"] == 140000
        assert item["price"]["labor"] == 15000
        assert item["price"]["base"] == 155000
        assert item["price"]["margin_pct"] == "100"
        assert item["price"]["final"] == 310000
        assert item["price"]["rounded"] == 310000
        assert item["rounded"] == 310000

        line = item["lines"][0]
        assert line["ingredient_name"] == "Harina"
        assert line["qty"] == "500"
        assert line["unit"] == "g"
        assert line["cost"] == 140000
        assert line["is_missing"] is False

    async def test_porciones_12_doblan_el_precio(self, client: AsyncClient):
        token, _, torta_id, customer_id = await _setup(client)
        order = await _create_order(
            client, token, customer_id, torta_id, qty=1, portions=12
        )
        item = order["items"][0]
        assert item["portions"] == 12
        assert item["price"]["materials"] == 140000
        assert item["price"]["labor"] == 15000
        assert item["rounded"] == 310000
        assert order["total"] == 310000
        assert item["lines"][0]["qty"] == "500"

    async def test_margin_override_reemplaza_al_tenant(self, client: AsyncClient):
        token, _, torta_id, customer_id = await _setup(client)
        order = await _create_order(
            client, token, customer_id, torta_id, qty=1, margin_pct="200"
        )
        assert order["margin_pct"] == "200"
        item = order["items"][0]
        assert item["price"]["margin_pct"] == "200"
        assert item["price"]["base"] == 77500
        assert item["rounded"] == 232500
        assert order["total"] == 232500

    async def test_productos_incompletos_entran_con_desglose_parcial(
        self, client: AsyncClient
    ):
        token, flour_id, torta_id, customer_id = await _setup(client)
        response = await client.patch(
            f"/api/v1/ingredients/{flour_id}",
            json={"price_per_unit": 0},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200

        order = await _create_order(client, token, customer_id, torta_id, qty=1)
        item = order["items"][0]
        assert item["complete"] is False
        assert "Harina" in item["missing_ingredients"]
        assert item["lines"][0]["is_missing"] is True
        assert item["lines"][0]["cost"] == 0
        assert item["price"]["materials"] == 0
        assert item["rounded"] == 15000
        assert order["total"] == 15000

    async def test_cliente_desconocido_da_404(self, client: AsyncClient):
        token, _, torta_id, _ = await _setup(client)
        response = await client.post(
            "/api/v1/orders",
            json={
                "customer_id": "no-existe",
                "date": "2026-10-20",
                "items": [{"product_id": torta_id, "qty": 1}],
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 404

    async def test_producto_desconocido_da_422(self, client: AsyncClient):
        token, _, _, customer_id = await _setup(client)
        response = await client.post(
            "/api/v1/orders",
            json={
                "customer_id": customer_id,
                "date": "2026-10-20",
                "items": [{"product_id": "no-existe", "qty": 1}],
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 422

    async def test_preview_no_persiste(self, client: AsyncClient):
        token, _, torta_id, _ = await _setup(client)
        response = await client.post(
            "/api/v1/orders/preview",
            json={"items": [{"product_id": torta_id, "qty": 2}]},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["margin_pct"] == "100"
        assert body["tenant_margin_pct"] == "100"
        assert body["total"] == 310000
        assert body["items"][0]["rounded"] == 310000

        listing = await client.get(
            "/api/v1/orders",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert listing.json()["total"] == 0

    async def test_preview_con_margin_override(self, client: AsyncClient):
        token, _, torta_id, _ = await _setup(client)
        response = await client.post(
            "/api/v1/orders/preview",
            json={
                "margin_pct": "200",
                "items": [{"product_id": torta_id, "qty": 1}],
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["margin_pct"] == "200"
        assert body["tenant_margin_pct"] == "100"
        assert body["total"] == 232500

    async def test_crear_requiere_admin(self, client: AsyncClient):
        _, _, torta_id, _ = await _setup(client)
        token = await _customer_token(client)
        response = await client.post(
            "/api/v1/orders",
            json={
                "customer_id": "x",
                "date": "2026-10-20",
                "items": [{"product_id": torta_id, "qty": 1}],
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 403

    async def test_snapshot_sobrevive_a_cambios_de_catalogo(self, client: AsyncClient):
        token, flour_id, torta_id, customer_id = await _setup(client)
        order = await _create_order(client, token, customer_id, torta_id, qty=1)
        order_id = order["id"]

        await client.patch(
            f"/api/v1/ingredients/{flour_id}",
            json={"price_per_unit": 999900},
            headers={"Authorization": f"Bearer {token}"},
        )
        await client.patch(
            f"/api/v1/products/{torta_id}",
            json={"recipe": [{"ingredient_id": flour_id, "qty": "999", "unit": "g"}]},
            headers={"Authorization": f"Bearer {token}"},
        )

        response = await client.get(
            f"/api/v1/orders/{order_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["total"] == 155000
        assert body["items"][0]["lines"][0]["qty"] == "250"
        assert body["items"][0]["lines"][0]["cost"] == 70000


class TestOrderStatus:
    async def test_flujo_completo_con_descuento_y_movimiento(self, client):
        token, flour_id, torta_id, customer_id = await _setup(client)
        order = await _create_order(client, token, customer_id, torta_id, qty=2)
        order_id = order["id"]

        response = await client.patch(
            f"/api/v1/orders/{order_id}/status",
            json={"status": "confirmed"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        assert response.json()["status"] == "confirmed"
        assert Decimal(await _stock_qty(client, token, flour_id)) == Decimal("9999.5")
        reasons = [m["reason"] for m in await _movements(client, token, flour_id)]
        assert "pedido" in reasons

        for next_status in ("preparing", "pending_delivery", "delivered"):
            response = await client.patch(
                f"/api/v1/orders/{order_id}/status",
                json={"status": next_status},
                headers={"Authorization": f"Bearer {token}"},
            )
            assert response.status_code == 200
            assert response.json()["status"] == next_status

    async def test_stock_insuficiente_da_409_y_no_descuenta(self, client: AsyncClient):
        token, flour_id, torta_id, customer_id = await _setup(client)
        await _set_stock(client, token, flour_id, "-9999.6")
        order = await _create_order(
            client, token, customer_id, torta_id, qty=1, portions=12
        )
        order_id = order["id"]

        response = await client.patch(
            f"/api/v1/orders/{order_id}/status",
            json={"status": "confirmed"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 409
        body = response.json()
        assert body["error"] == "Stock insuficiente para confirmar el pedido"
        assert len(body["insufficient_stock"]) == 1
        assert body["insufficient_stock"][0]["ingredient_name"] == "Harina"
        assert Decimal(body["insufficient_stock"][0]["available"]) == Decimal("0.4")
        assert Decimal(body["insufficient_stock"][0]["required"]) == Decimal("0.5")

        detail = await client.get(
            f"/api/v1/orders/{order_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert detail.json()["status"] == "new"
        assert Decimal(await _stock_qty(client, token, flour_id)) == Decimal("0.4")

    async def test_cancelar_desde_confirmado_repone_stock(self, client):
        token, flour_id, torta_id, customer_id = await _setup(client)
        order = await _create_order(client, token, customer_id, torta_id, qty=2)
        order_id = order["id"]
        await client.patch(
            f"/api/v1/orders/{order_id}/status",
            json={"status": "confirmed"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert Decimal(await _stock_qty(client, token, flour_id)) == Decimal("9999.5")

        response = await client.patch(
            f"/api/v1/orders/{order_id}/status",
            json={"status": "cancelled"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        assert response.json()["status"] == "cancelled"
        assert Decimal(await _stock_qty(client, token, flour_id)) == Decimal("10000")
        reasons = [m["reason"] for m in await _movements(client, token, flour_id)]
        assert "anulacion" in reasons

    async def test_segundo_confirm_con_orden_vieja_es_rechazado(
        self, client: AsyncClient, db_session
    ):
        token, flour_id, torta_id, customer_id = await _setup(client)
        order = await _create_order(client, token, customer_id, torta_id, qty=2)
        repo = SQLOrderRepository(db_session)
        stale = await repo.get_full(order["id"])

        confirmed = await repo.confirm(stale)
        assert confirmed.status == "confirmed"
        with pytest.raises(InvalidStatusTransitionError):
            await repo.confirm(stale)

        assert Decimal(await _stock_qty(client, token, flour_id)) == Decimal("9999.5")
        movements = await _movements(client, token, flour_id)
        assert [m["reason"] for m in movements].count("pedido") == 1

    async def test_segundo_cancel_con_orden_vieja_es_rechazado(
        self, client: AsyncClient, db_session
    ):
        token, flour_id, torta_id, customer_id = await _setup(client)
        order = await _create_order(client, token, customer_id, torta_id, qty=2)
        repo = SQLOrderRepository(db_session)
        confirmed = await repo.confirm(await repo.get_full(order["id"]))

        await repo.cancel(confirmed)
        with pytest.raises(InvalidStatusTransitionError):
            await repo.cancel(confirmed)
        with pytest.raises(InvalidStatusTransitionError):
            await repo.mark_delivered(confirmed)

        assert Decimal(await _stock_qty(client, token, flour_id)) == Decimal("10000")
        movements = await _movements(client, token, flour_id)
        assert [m["reason"] for m in movements].count("anulacion") == 1

    async def test_update_sobre_pedido_confirmado_es_rechazado(
        self, client: AsyncClient, db_session
    ):
        token, flour_id, torta_id, customer_id = await _setup(client)
        order = await _create_order(client, token, customer_id, torta_id, qty=2)
        repo = SQLOrderRepository(db_session)
        stale = await repo.get_full(order["id"])
        await repo.confirm(stale)

        with pytest.raises(OrderNotEditableError):
            await repo.update_full(stale)

    async def test_incompleto_no_desuenta_stock(self, client: AsyncClient):
        token, flour_id, torta_id, customer_id = await _setup(client)
        await client.patch(
            f"/api/v1/ingredients/{flour_id}",
            json={"price_per_unit": 0},
            headers={"Authorization": f"Bearer {token}"},
        )
        order = await _create_order(client, token, customer_id, torta_id, qty=1)
        order_id = order["id"]
        response = await client.patch(
            f"/api/v1/orders/{order_id}/status",
            json={"status": "confirmed"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        assert await _stock_qty(client, token, flour_id) == "10000"

    async def test_transiciones_invalidas_da_422(self, client: AsyncClient):
        token, _, torta_id, customer_id = await _setup(client)
        order = await _create_order(client, token, customer_id, torta_id)
        order_id = order["id"]

        response = await client.patch(
            f"/api/v1/orders/{order_id}/status",
            json={"status": "delivered"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 422

        # new -> cancelled es valida desde O5/S4 (se cubre en
        # test_transition_order_status.py); queda new -> delivered invalida.

        for next_status in ("confirmed", "preparing", "pending_delivery"):
            response = await client.patch(
                f"/api/v1/orders/{order_id}/status",
                json={"status": next_status},
                headers={"Authorization": f"Bearer {token}"},
            )
            assert response.status_code == 200

        # pending_delivery -> cancelled: invalida (el pedido ya esta hecho)
        response = await client.patch(
            f"/api/v1/orders/{order_id}/status",
            json={"status": "cancelled"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 422

        response = await client.patch(
            f"/api/v1/orders/{order_id}/status",
            json={"status": "delivered"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200

        for target in (
            "new",
            "confirmed",
            "preparing",
            "pending_delivery",
            "delivered",
            "cancelled",
        ):
            response = await client.patch(
                f"/api/v1/orders/{order_id}/status",
                json={"status": target},
                headers={"Authorization": f"Bearer {token}"},
            )
            assert response.status_code == 422

    async def test_editar_solo_estado_nuevo(self, client: AsyncClient):
        token, _, torta_id, customer_id = await _setup(client)
        order = await _create_order(client, token, customer_id, torta_id)
        order_id = order["id"]
        await client.patch(
            f"/api/v1/orders/{order_id}/status",
            json={"status": "confirmed"},
            headers={"Authorization": f"Bearer {token}"},
        )
        response = await client.patch(
            f"/api/v1/orders/{order_id}",
            json={"date": "2026-10-25"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 409

    async def test_editar_items_reccongela_snapshots(self, client: AsyncClient):
        token, _, torta_id, customer_id = await _setup(client)
        order = await _create_order(client, token, customer_id, torta_id, qty=1)
        order_id = order["id"]
        assert order["total"] == 155000

        response = await client.patch(
            f"/api/v1/orders/{order_id}",
            json={"items": [{"product_id": torta_id, "qty": 2}]},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["total"] == 310000
        assert body["items"][0]["qty"] == 2
        assert body["items"][0]["lines"][0]["qty"] == "500"

    async def test_editar_margin_recongela_con_items_existentes(
        self, client: AsyncClient
    ):
        token, _, torta_id, customer_id = await _setup(client)
        order = await _create_order(client, token, customer_id, torta_id, qty=1)
        order_id = order["id"]

        response = await client.patch(
            f"/api/v1/orders/{order_id}",
            json={"margin_pct": "200"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["margin_pct"] == "200"
        assert body["items"][0]["price"]["margin_pct"] == "200"
        assert body["total"] == 232500

    async def test_cambiar_cliente_en_edicion(self, client: AsyncClient):
        token, _, torta_id, customer_id = await _setup(client)
        otro = await _make_customer(client, token, "José", "3575559999")
        order = await _create_order(client, token, customer_id, torta_id)
        order_id = order["id"]

        response = await client.patch(
            f"/api/v1/orders/{order_id}",
            json={"customer_id": otro},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        assert response.json()["customer"]["name"] == "José"

    @pytest.mark.parametrize("field", ["date", "customer_id", "items"])
    async def test_editar_con_campo_obligatorio_en_null_da_422(
        self, client: AsyncClient, field: str
    ):
        token, _, torta_id, customer_id = await _setup(client)
        order = await _create_order(client, token, customer_id, torta_id)

        response = await client.patch(
            f"/api/v1/orders/{order['id']}",
            json={field: None},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 422, response.text
        stored = await client.get(
            f"/api/v1/orders/{order['id']}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert stored.json()["date"] == order["date"]
        assert stored.json()["customer"]["id"] == customer_id

    async def test_editar_margin_null_vuelve_al_margen_del_negocio(
        self, client: AsyncClient
    ):
        token, _, torta_id, customer_id = await _setup(client)
        order = await _create_order(
            client, token, customer_id, torta_id, margin_pct="200"
        )

        response = await client.patch(
            f"/api/v1/orders/{order['id']}",
            json={"margin_pct": None},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200, response.text
        assert response.json()["margin_pct"] is None
        assert response.json()["total"] == 155000


class TestOrderFilters:
    async def test_busqueda_toma_comodines_literalmente(self, client):
        token, _, torta_id, customer_id = await _setup(client)
        jorge = await _make_customer(client, token, "Jorge", "3575557777")
        await _create_order(client, token, jorge, torta_id, date="2026-10-01")

        async def _total(q: str) -> int:
            response = await client.get(
                "/api/v1/orders",
                params={"q": q},
                headers={"Authorization": f"Bearer {token}"},
            )
            assert response.status_code == 200
            return response.json()["total"]

        assert await _total("jorge") == 1
        assert await _total("_") == 0
        assert await _total("%") == 0
        assert await _total("jo_ge") == 0

    async def test_filtro_por_estado_cliente_y_fechas(self, client):
        token, _, torta_id, customer_id = await _setup(client)
        jorge = await _make_customer(client, token, "Jorge", "3575557777")

        await _create_order(client, token, customer_id, torta_id, date="2026-10-01")
        o2 = await _create_order(client, token, jorge, torta_id, date="2026-10-15")
        await client.patch(
            f"/api/v1/orders/{o2['id']}/status",
            json={"status": "confirmed"},
            headers={"Authorization": f"Bearer {token}"},
        )

        async def _list(**params):
            response = await client.get(
                "/api/v1/orders",
                params=params,
                headers={"Authorization": f"Bearer {token}"},
            )
            assert response.status_code == 200
            return response.json()

        assert (await _list())["total"] == 2
        assert (await _list(status="confirmed"))["total"] == 1
        assert (await _list(status="new"))["total"] == 1
        assert (await _list(customer_id=jorge))["total"] == 1
        assert (await _list(q="jorge"))["total"] == 1
        assert (await _list(q="JORG"))["total"] == 1
        assert (await _list(q="zorg"))["total"] == 0
        assert (await _list(date_from="2026-10-10", date_to="2026-10-31"))["total"] == 1
        assert (await _list(date_from="2026-10-01", date_to="2026-10-31"))["total"] == 2
        assert (await _list(date_from="2026-11-01"))["total"] == 0
        response = await client.get(
            "/api/v1/orders",
            params={"status": "vuelto"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 422


class TestWhatsApp:
    async def test_link_wa_me_y_auditoria(self, client: AsyncClient):
        token, _, torta_id, customer_id = await _setup(client)
        order = await _create_order(client, token, customer_id, torta_id, qty=1)
        order_id = order["id"]

        response = await client.post(
            f"/api/v1/orders/{order_id}/whatsapp-link",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["url"].startswith("https://wa.me/3575551234?text=")
        assert "Hola María:" in body["message"]
        assert "Torta de Limón" in body["message"]
        assert "$1.550" in body["message"]

        detail = await client.get(
            f"/api/v1/orders/{order_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert detail.json()["whatsapp_sent_at"]

    async def test_link_pedido_sin_nombre_de_cliente_no_muestra_none(
        self, client: AsyncClient, db_session
    ):
        token, _, torta_id, customer_id = await _setup(client)
        order = await _create_order(client, token, customer_id, torta_id, qty=1)
        await db_session.execute(
            update(OrderORM)
            .where(OrderORM.id == order["id"])
            .values(customer_name=None)
        )
        await db_session.commit()

        response = await client.post(
            f"/api/v1/orders/{order['id']}/whatsapp-link",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200, response.text
        message = response.json()["message"]
        assert "None" not in message
        assert message.startswith("Hola:\n")
        assert "Torta de Limón" in message

    async def test_link_requiere_admin(self, client: AsyncClient):
        token, _, torta_id, customer_id = await _setup(client)
        order = await _create_order(client, token, customer_id, torta_id)
        customer_token = await _customer_token(client)
        response = await client.post(
            f"/api/v1/orders/{order['id']}/whatsapp-link",
            headers={"Authorization": f"Bearer {customer_token}"},
        )
        assert response.status_code == 403
