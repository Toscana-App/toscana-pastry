import datetime
import uuid
from decimal import Decimal

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, event, update
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from api.v1.auth.dependencies import get_user_repository
from api.v1.dependencies import get_current_user, require_admin
from api.v1.orders.schemas import (
    MAX_COUPON_CODE_LENGTH,
    MAX_DELIVERY_ADDRESS_LENGTH,
    MAX_ITEM_QUANTITY,
    MAX_PORTAL_ORDER_ITEMS,
    MAX_PORTION_NOTE_LENGTH,
)
from api.v1.products.dependencies import get_product_repository
from data.db import get_db
from data.models import (
    Base,
    IngredientORM,
    OrderIdempotencyKeyORM,
    ProductORM,
    RecipeItemORM,
    TransferAccountORM,
)
from data.repositories.sql_order_repository import SQLOrderRepository
from data.repositories.sql_product_repository import SQLProductRepository
from data.repositories.sql_user_repository import SQLUserRepository
from domain.models import User, UserRole
from domain.order_window import OrderWindow
from main import app
from transfer_account_support import seed_transfer_account

ORDERS = "/api/v1/orders/"
CUSTOMER = User(email="cliente@example.com", role=UserRole.CUSTOMER)
ADMIN = User(email="admin@example.com", role=UserRole.ADMIN)


@pytest_asyncio.fixture
async def db_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    @event.listens_for(engine.sync_engine, "connect")
    def _register_functions(dbapi_connection, connection_record):
        dbapi_connection.create_function(
            "accent_fold", 1, lambda x: x, deterministic=True
        )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
        engine, expire_on_commit=False, class_=AsyncSession
    )
    async with factory() as session:
        yield session


@pytest_asyncio.fixture(autouse=True)
async def transfer_account(db_session):
    """Most tests pay by transfer; US-TRA-01 needs a loaded account for it."""
    return await seed_transfer_account(db_session)


@pytest_asyncio.fixture
async def product_id(db_session):
    ingredient = IngredientORM(
        id=str(uuid.uuid4()),
        name="Insumo Torta",
        unit="kg",
        price_per_unit="1000.00",
        stock_qty="10",
    )
    db_session.add(ingredient)
    await db_session.commit()
    product_id = str(uuid.uuid4())
    product = ProductORM(
        id=product_id,
        name="Torta",
        category="General",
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
            ingredient_id=ingredient.id,
            qty="1",
            unit="kg",
            position=0,
        )
    ]
    db_session.add(product)
    await db_session.commit()
    return product_id


@pytest_asyncio.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session

    async def override_get_user_repository():
        yield SQLUserRepository(db_session)

    async def _customer():
        return CUSTOMER

    async def _admin():
        return ADMIN

    async def override_get_product_repository():
        yield SQLProductRepository(db_session)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_user_repository] = override_get_user_repository
    app.dependency_overrides[get_product_repository] = override_get_product_repository
    app.dependency_overrides[get_current_user] = _customer
    app.dependency_overrides[require_admin] = _admin
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac
    finally:
        app.dependency_overrides.clear()


def _body(product_id: str, **overrides) -> dict:
    body = {
        "items": [{"product_id": product_id, "quantity": 2}],
        "date": (
            datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=2)
        ).isoformat(),
        "delivery_mode": "pickup",
        "payment_method": "cash",
        "phone": "+5493541000001",
    }
    body.update(overrides)
    return body


def _h(key: str | None = None) -> dict[str, str]:
    return {"Idempotency-Key": key or str(uuid.uuid4())}


class TestPortalOrderPricing:
    async def test_prices_and_names_come_from_the_catalog(self, client, product_id):
        body = _body(product_id)
        response = await client.post(ORDERS, json=body, headers=_h())
        assert response.status_code == 200, response.text
        data = response.json()
        [item] = data["items"]
        assert item["product_name"] == "Torta"
        assert Decimal(item["unit_price"]) >= Decimal("1000.00")
        assert Decimal(data["total"]) == Decimal(item["unit_price"]) * 2

    async def test_unknown_product_is_rejected(self, client):
        response = await client.post(
            ORDERS, json=_body("no-such-product"), headers=_h()
        )
        assert response.status_code == 422
        assert response.json()["detail"] == "product_not_found"

    async def test_non_positive_quantity_is_rejected(self, client, product_id):
        for qty in (0, -3):
            body = _body(product_id)
            body["items"][0]["quantity"] = qty
            response = await client.post(ORDERS, json=body, headers=_h())
            assert response.status_code == 422, qty


class TestPortalOrderDomainRules:
    async def test_delivery_requires_address(self, client, product_id):
        response = await client.post(
            ORDERS,
            json=_body(product_id, delivery_mode="delivery", delivery_address="  "),
            headers=_h(),
        )
        assert response.status_code == 422
        assert response.json()["detail"] == "delivery_requires_address"

    async def test_past_date_is_rejected(self, client, product_id):
        past = (
            datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=3)
        ).isoformat()
        response = await client.post(
            ORDERS, json=_body(product_id, date=past), headers=_h()
        )
        assert response.status_code == 422
        assert response.json()["detail"] == "date_must_be_today_or_later"

    async def test_invalid_payment_method_is_rejected(self, client, product_id):
        response = await client.post(
            ORDERS, json=_body(product_id, payment_method="bitcoin"), headers=_h()
        )
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "payment_method"]

    @pytest.mark.parametrize(
        "phone",
        ["hola", "+", "123456789", "351 4567 890", "+549351456789012345"],
    )
    async def test_phone_outside_e164_shape_is_rejected(
        self, client, product_id, phone
    ):
        response = await client.post(
            ORDERS, json=_body(product_id, phone=phone), headers=_h()
        )
        assert response.status_code == 422, phone

    async def test_phone_digits_without_plus_is_accepted(self, client, product_id):
        response = await client.post(
            ORDERS, json=_body(product_id, phone="54935145670002"), headers=_h()
        )
        assert response.status_code == 200, response.text

    async def test_order_is_persisted_for_the_caller(
        self, client, db_session, product_id
    ):
        response = await client.post(ORDERS, json=_body(product_id), headers=_h())
        assert response.status_code == 200
        stored = await SQLOrderRepository(db_session).get(response.json()["id"])
        assert stored is not None
        assert stored.customer_id == CUSTOMER.id
        assert len(stored.items) == 1


class TestOrderWindowRetryAfter:
    async def test_closed_window_sends_retry_after_http_date(
        self, client, db_session, product_id
    ):
        reopens = datetime.datetime(2030, 1, 2, 3, 4, 5, tzinfo=datetime.UTC)
        await SQLOrderRepository(db_session).update_order_window(
            OrderWindow(open=False, reopens_at=reopens, message="closed")
        )
        response = await client.post(ORDERS, json=_body(product_id), headers=_h())
        assert response.status_code == 409
        assert response.json()["detail"] == "order_window_closed"
        assert response.headers["retry-after"] == "Wed, 02 Jan 2030 03:04:05 GMT"
        assert "reafter" not in response.headers


class TestPortalOrderIdempotency:
    async def test_missing_idempotency_key_is_rejected(self, client, product_id):
        response = await client.post(ORDERS, json=_body(product_id))
        assert response.status_code == 422
        assert any("Idempotency-Key" in str(err) for err in response.json()["detail"])

    async def test_replay_same_key_same_body_returns_same_order(
        self, client, product_id
    ):
        key = str(uuid.uuid4())
        body = _body(product_id)
        first = await client.post(ORDERS, json=body, headers=_h(key))
        assert first.status_code == 200, first.text
        second = await client.post(ORDERS, json=body, headers=_h(key))
        assert second.status_code == 200, second.text
        assert second.json()["id"] == first.json()["id"]

    async def test_same_key_different_body_is_rejected(self, client, product_id):
        key = str(uuid.uuid4())
        first = await client.post(ORDERS, json=_body(product_id), headers=_h(key))
        assert first.status_code == 200, first.text
        other = _body(product_id)
        other["items"][0]["quantity"] = 3
        response = await client.post(ORDERS, json=other, headers=_h(key))
        assert response.status_code == 422
        assert response.json()["detail"] == "idempotency_key_mismatch"

    async def test_key_scopes_to_the_user(self, client, db_session, product_id):
        key = str(uuid.uuid4())
        body = _body(product_id)
        first = await client.post(ORDERS, json=body, headers=_h(key))
        assert first.status_code == 200, first.text

        async def _admin_user():
            return ADMIN

        original = app.dependency_overrides[get_current_user]
        app.dependency_overrides[get_current_user] = _admin_user
        try:
            second = await client.post(ORDERS, json=body, headers=_h(key))
        finally:
            app.dependency_overrides[get_current_user] = original
        assert second.status_code == 200, second.text
        assert second.json()["id"] != first.json()["id"]

    async def test_expired_key_allows_a_new_order(self, client, db_session, product_id):
        key = str(uuid.uuid4())
        body = _body(product_id)
        first = await client.post(ORDERS, json=body, headers=_h(key))
        assert first.status_code == 200, first.text

        saved = await db_session.get(OrderIdempotencyKeyORM, f"{CUSTOMER.id}:{key}")
        assert saved is not None
        saved.expires_at = datetime.datetime(2000, 1, 1, tzinfo=datetime.UTC)
        await db_session.commit()

        second = await client.post(ORDERS, json=body, headers=_h(key))
        assert second.status_code == 200, second.text
        assert second.json()["id"] != first.json()["id"]


def _item(product_id: str, **overrides) -> dict:
    item = {"product_id": product_id, "quantity": 1}
    item.update(overrides)
    return item


@pytest_asyncio.fixture
async def stocked_product_id(db_session, product_id):
    """Same product with enough stock for the largest order the schema allows."""
    await db_session.execute(
        update(IngredientORM).values(
            stock_qty=str(MAX_PORTAL_ORDER_ITEMS * MAX_ITEM_QUANTITY)
        )
    )
    await db_session.commit()
    return product_id


class TestPortalOrderInputLimits:
    """US-SEC-06 T2: caps and extra="forbid" on the portal order."""

    async def test_computed_fields_from_the_client_are_rejected(
        self, client, product_id
    ):
        body = _body(product_id)
        body["items"][0].update(unit_price="0", product_name="Gratis")
        response = await client.post(ORDERS, json=body, headers=_h())
        assert response.status_code == 422

    async def test_unknown_top_level_field_is_rejected(self, client, product_id):
        response = await client.post(
            ORDERS, json=_body(product_id, total="1"), headers=_h()
        )
        assert response.status_code == 422

    async def test_items_at_the_cap_are_accepted(self, client, stocked_product_id):
        product_id = stocked_product_id
        items = [_item(product_id) for _ in range(MAX_PORTAL_ORDER_ITEMS)]
        response = await client.post(
            ORDERS, json=_body(product_id, items=items), headers=_h()
        )
        assert MAX_PORTAL_ORDER_ITEMS == 50
        assert response.status_code == 200, response.text

    async def test_items_over_the_cap_are_rejected(self, client, product_id):
        items = [_item(product_id) for _ in range(MAX_PORTAL_ORDER_ITEMS + 1)]
        response = await client.post(
            ORDERS, json=_body(product_id, items=items), headers=_h()
        )
        assert response.status_code == 422

    async def test_quantity_at_the_cap_is_accepted(self, client, stocked_product_id):
        product_id = stocked_product_id
        response = await client.post(
            ORDERS,
            json=_body(
                product_id, items=[_item(product_id, quantity=MAX_ITEM_QUANTITY)]
            ),
            headers=_h(),
        )
        assert MAX_ITEM_QUANTITY == 999
        assert response.status_code == 200, response.text

    async def test_quantity_over_the_cap_is_rejected(self, client, product_id):
        response = await client.post(
            ORDERS,
            json=_body(
                product_id, items=[_item(product_id, quantity=MAX_ITEM_QUANTITY + 1)]
            ),
            headers=_h(),
        )
        assert response.status_code == 422

    async def test_portion_note_at_the_cap_is_accepted(self, client, product_id):
        note = "n" * MAX_PORTION_NOTE_LENGTH
        response = await client.post(
            ORDERS,
            json=_body(product_id, items=[_item(product_id, portion_note=note)]),
            headers=_h(),
        )
        assert MAX_PORTION_NOTE_LENGTH == 200
        assert response.status_code == 200, response.text

    async def test_portion_note_over_the_cap_is_rejected(self, client, product_id):
        note = "n" * (MAX_PORTION_NOTE_LENGTH + 1)
        response = await client.post(
            ORDERS,
            json=_body(product_id, items=[_item(product_id, portion_note=note)]),
            headers=_h(),
        )
        assert response.status_code == 422

    async def test_product_id_over_36_chars_is_rejected(self, client, product_id):
        response = await client.post(
            ORDERS,
            json=_body(product_id, items=[_item("p" * 37)]),
            headers=_h(),
        )
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"][-1] == "product_id"

    async def test_delivery_address_at_the_cap_is_accepted(self, client, product_id):
        response = await client.post(
            ORDERS,
            json=_body(
                product_id,
                delivery_mode="delivery",
                delivery_address="a" * MAX_DELIVERY_ADDRESS_LENGTH,
            ),
            headers=_h(),
        )
        assert MAX_DELIVERY_ADDRESS_LENGTH == 300
        assert response.status_code == 200, response.text

    async def test_delivery_address_over_the_cap_is_rejected(self, client, product_id):
        response = await client.post(
            ORDERS,
            json=_body(
                product_id,
                delivery_mode="delivery",
                delivery_address="a" * (MAX_DELIVERY_ADDRESS_LENGTH + 1),
            ),
            headers=_h(),
        )
        assert response.status_code == 422

    async def test_coupon_code_over_the_cap_is_rejected(self, client, product_id):
        response = await client.post(
            ORDERS,
            json=_body(product_id, coupon_code="C" * (MAX_COUPON_CODE_LENGTH + 1)),
            headers=_h(),
        )
        assert MAX_COUPON_CODE_LENGTH == 50
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "coupon_code"]

    async def test_unknown_delivery_mode_is_rejected(self, client, product_id):
        response = await client.post(
            ORDERS, json=_body(product_id, delivery_mode="drone"), headers=_h()
        )
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "delivery_mode"]

    @pytest.mark.parametrize("payment_method", ["cash", "transfer", "mercadopago"])
    async def test_known_payment_methods_pass_validation(
        self, client, product_id, payment_method
    ):
        response = await client.post(
            ORDERS, json=_body(product_id, payment_method=payment_method), headers=_h()
        )
        assert response.status_code != 422, response.text


class TestPortalOrderFrontendContract:
    """US-SEC-06 T3: the payload the checkout builds still validates.

    Mirrors `PortalOrderPayload` (frontend/src/types/orders.ts) as filled by
    `StepReview.confirm` (frontend/src/components/checkout/StepReview.tsx).
    """

    @staticmethod
    def _frontend_payload(product_id: str, **overrides) -> dict:
        payload = {
            "items": [
                {"product_id": product_id, "quantity": 3, "portion_note": ""},
            ],
            "date": (
                datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=2)
            ).isoformat(),
            "phone": "+5493541000001",
            "delivery_mode": "delivery",
            "delivery_address": "Calle 14 450, Rio Tercero",
            "payment_method": "transfer",
            "coupon_code": None,
        }
        payload.update(overrides)
        return payload

    async def test_delivery_payload_is_accepted(self, client, product_id):
        response = await client.post(
            ORDERS, json=self._frontend_payload(product_id), headers=_h()
        )
        assert response.status_code == 200, response.text

    async def test_pickup_payload_with_null_address_is_accepted(
        self, client, product_id
    ):
        response = await client.post(
            ORDERS,
            json=self._frontend_payload(
                product_id,
                delivery_mode="pickup",
                delivery_address=None,
                payment_method="cash",
            ),
            headers=_h(),
        )
        assert response.status_code == 200, response.text


class TestTransferNeedsAnAccount:
    """US-TRA-01 T5: transfer is only accepted when the admin loaded an account."""

    async def test_transfer_without_account_is_a_422_with_its_code(
        self, client, product_id, db_session
    ):
        await db_session.execute(delete(TransferAccountORM))
        await db_session.commit()

        response = await client.post(
            ORDERS, json=_body(product_id, payment_method="transfer"), headers=_h()
        )

        assert response.status_code == 422
        body = response.json()
        assert body["code"] == "transfer_not_available"
        assert body["detail"].startswith("La transferencia no está disponible")

    @pytest.mark.parametrize("payment_method", ["cash", "mercadopago"])
    async def test_other_methods_work_without_account(
        self, client, product_id, db_session, payment_method
    ):
        await db_session.execute(delete(TransferAccountORM))
        await db_session.commit()

        response = await client.post(
            ORDERS, json=_body(product_id, payment_method=payment_method), headers=_h()
        )

        assert response.status_code == 200, response.text

    async def test_transfer_with_account_is_accepted(self, client, product_id):
        response = await client.post(
            ORDERS, json=_body(product_id, payment_method="transfer"), headers=_h()
        )
        assert response.status_code == 200, response.text


class TestDeliveryModeIsRequired:
    """US-ENT-01 T4: nothing preselects the delivery mode, so the API asks for it."""

    async def test_missing_delivery_mode_is_a_422(self, client, product_id):
        body = _body(product_id)
        del body["delivery_mode"]

        response = await client.post(ORDERS, json=body, headers=_h())

        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "delivery_mode"]

    async def test_pickup_with_an_address_is_stored_without_it(
        self, client, product_id
    ):
        response = await client.post(
            ORDERS,
            json=_body(
                product_id,
                delivery_mode="pickup",
                delivery_address="Calle Falsa 123",
            ),
            headers=_h(),
        )

        assert response.status_code == 200, response.text
        body = response.json()
        assert body["delivery_mode"] == "pickup"
        assert body["delivery_address"] is None
        mine = await client.get(f"/api/v1/orders/mine/{body['code']}")
        assert mine.json()["delivery_address"] is None
