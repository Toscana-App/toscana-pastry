import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from api.v1.auth.dependencies import get_user_repository
from api.v1.calc.dependencies import (
    get_calc_default_cost_repository,
    get_calc_material_category_repository,
    get_calc_product_category_repository,
    get_calc_settings_repository,
    get_calc_supplier_repository,
)
from data.accent import accent_fold
from data.db import get_db
from data.models import Base
from data.repositories.calc.sql_calc_default_cost_repository import (
    SQLCalcDefaultCostRepository,
)
from data.repositories.calc.sql_calc_material_category_repository import (
    SQLCalcMaterialCategoryRepository,
)
from data.repositories.calc.sql_calc_product_category_repository import (
    SQLCalcProductCategoryRepository,
)
from data.repositories.calc.sql_calc_settings_repository import (
    SQLCalcSettingsRepository,
)
from data.repositories.calc.sql_calc_supplier_repository import (
    SQLCalcSupplierRepository,
)
from data.repositories.sql_user_repository import SQLUserRepository
from domain.models import User, UserRole
from main import app
from session_support import login_as


@pytest_asyncio.fixture
async def db_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    @event.listens_for(engine.sync_engine, "connect")
    def _register_sqlite_functions(dbapi_connection, connection_record):
        dbapi_connection.create_function(
            "accent_fold", 1, accent_fold, deterministic=True
        )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
        engine, expire_on_commit=False, class_=AsyncSession
    )
    async with factory() as session:
        yield session


@pytest_asyncio.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session

    async def override_get_user_repository():
        yield SQLUserRepository(db_session)

    async def override_get_calc_settings_repository():
        yield SQLCalcSettingsRepository(db_session)

    async def override_get_material_category_repo():
        yield SQLCalcMaterialCategoryRepository(db_session)

    async def override_get_product_category_repo():
        yield SQLCalcProductCategoryRepository(db_session)

    async def override_get_supplier_repo():
        yield SQLCalcSupplierRepository(db_session)

    async def override_get_default_cost_repo():
        yield SQLCalcDefaultCostRepository(db_session)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_user_repository] = override_get_user_repository
    app.dependency_overrides[get_calc_settings_repository] = (
        override_get_calc_settings_repository
    )
    app.dependency_overrides[get_calc_material_category_repository] = (
        override_get_material_category_repo
    )
    app.dependency_overrides[get_calc_product_category_repository] = (
        override_get_product_category_repo
    )
    app.dependency_overrides[get_calc_supplier_repository] = override_get_supplier_repo
    app.dependency_overrides[get_calc_default_cost_repository] = (
        override_get_default_cost_repo
    )

    await SQLUserRepository(db_session).save(
        User(email="admin@example.com", role=UserRole.ADMIN)
    )
    await SQLUserRepository(db_session).save(
        User(email="customer@example.com", role=UserRole.CUSTOMER)
    )

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac
    finally:
        app.dependency_overrides = {}


async def _token_for(client: AsyncClient, email: str) -> str:
    tokens = await login_as(client, email=email)
    return tokens.access_token


async def _admin_token(client: AsyncClient) -> str:
    return await _token_for(client, "admin@example.com")


async def _customer_token(client: AsyncClient) -> str:
    return await _token_for(client, "customer@example.com")


@pytest.mark.asyncio
async def test_material_categories_requires_auth(client):
    response = await client.get("/api/v1/calc/material-categories")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_material_categories_forbidden_customer(client):
    token = await _customer_token(client)
    response = await client.post(
        "/api/v1/calc/material-categories",
        json={"name": "Harinas"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_product_categories_requires_auth(client):
    response = await client.get("/api/v1/calc/product-categories")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_suppliers_requires_auth(client):
    response = await client.get("/api/v1/calc/suppliers")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_default_costs_requires_auth(client):
    response = await client.get("/api/v1/calc/default-costs")
    assert response.status_code == 401


class TestMaterialCategories:
    _PATH = "/api/v1/calc/material-categories"

    @pytest.mark.asyncio
    async def test_list_empty(self, client):
        token = await _admin_token(client)
        response = await client.get(
            self._PATH, headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        body = response.json()
        assert body["items"] == []
        assert body["total"] == 0

    @pytest.mark.asyncio
    async def test_create(self, client):
        token = await _admin_token(client)
        response = await client.post(
            self._PATH,
            json={"name": "Harinas", "description": "Todo tipo de harinas"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 201
        body = response.json()
        assert body["name"] == "Harinas"
        assert body["description"] == "Todo tipo de harinas"
        assert "id" in body

    @pytest.mark.asyncio
    async def test_create_duplicate_rejected(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}
        await client.post(self._PATH, json={"name": "Harinas"}, headers=headers)
        dup = await client.post(self._PATH, json={"name": "harinas"}, headers=headers)
        assert dup.status_code == 409
        assert "nombre" in dup.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_update(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}

        create = await client.post(
            self._PATH, json={"name": "Harinas"}, headers=headers
        )
        cat_id = create.json()["id"]

        update = await client.patch(
            f"{self._PATH}/{cat_id}",
            json={"description": "Harinas especiales"},
            headers=headers,
        )
        assert update.status_code == 200
        assert update.json()["description"] == "Harinas especiales"

    @pytest.mark.asyncio
    async def test_update_empty_body_rejected(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}

        create = await client.post(
            self._PATH, json={"name": "Harinas"}, headers=headers
        )
        cat_id = create.json()["id"]

        update = await client.patch(
            f"{self._PATH}/{cat_id}",
            json={},
            headers=headers,
        )
        assert update.status_code == 422

    @pytest.mark.asyncio
    async def test_delete(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}

        create = await client.post(
            self._PATH, json={"name": "Harinas"}, headers=headers
        )
        cat_id = create.json()["id"]

        delete = await client.delete(f"{self._PATH}/{cat_id}", headers=headers)
        assert delete.status_code == 204

        list_resp = await client.get(self._PATH, headers=headers)
        assert cat_id not in [item["id"] for item in list_resp.json()["items"]]

    @pytest.mark.asyncio
    async def test_search(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}

        await client.post(self._PATH, json={"name": "Harinas"}, headers=headers)
        await client.post(self._PATH, json={"name": "Levaduras"}, headers=headers)

        search = await client.get(f"{self._PATH}?q=harinas", headers=headers)
        assert search.status_code == 200
        assert search.json()["total"] == 1
        assert search.json()["items"][0]["name"] == "Harinas"

    @pytest.mark.asyncio
    async def test_pagination(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}

        for i in range(5):
            await client.post(self._PATH, json={"name": f"Cat-{i}"}, headers=headers)

        page1 = await client.get(f"{self._PATH}?page=1&page_size=2", headers=headers)
        assert page1.json()["total"] == 5
        assert len(page1.json()["items"]) == 2
        assert page1.json()["page"] == 1

        page2 = await client.get(f"{self._PATH}?page=2&page_size=2", headers=headers)
        assert len(page2.json()["items"]) == 2
        assert page2.json()["page"] == 2

    @pytest.mark.asyncio
    async def test_create_blank_name_rejected(self, client):
        token = await _admin_token(client)
        response = await client.post(
            self._PATH,
            json={"name": "   "},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_create_name_too_long_rejected(self, client):
        token = await _admin_token(client)
        response = await client.post(
            self._PATH,
            json={"name": "a" * 81},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_create_description_too_long_rejected(self, client):
        token = await _admin_token(client)
        response = await client.post(
            self._PATH,
            json={"name": "Cat", "description": "x" * 201},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 422


class TestProductCategories:
    _PATH = "/api/v1/calc/product-categories"

    @pytest.mark.asyncio
    async def test_list_empty(self, client):
        token = await _admin_token(client)
        response = await client.get(
            self._PATH, headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        assert response.json()["total"] == 0

    @pytest.mark.asyncio
    async def test_create(self, client):
        token = await _admin_token(client)
        response = await client.post(
            self._PATH,
            json={"name": "Pasteles", "description": "Pasteles y tortas"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 201
        assert response.json()["name"] == "Pasteles"

    @pytest.mark.asyncio
    async def test_create_duplicate_rejected(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}
        await client.post(self._PATH, json={"name": "Pasteles"}, headers=headers)
        dup = await client.post(self._PATH, json={"name": "pasteles"}, headers=headers)
        assert dup.status_code == 409

    @pytest.mark.asyncio
    async def test_update(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}

        create = await client.post(
            self._PATH, json={"name": "Pasteles"}, headers=headers
        )
        cat_id = create.json()["id"]

        update = await client.patch(
            f"{self._PATH}/{cat_id}",
            json={"description": "Tortas y pasteles"},
            headers=headers,
        )
        assert update.status_code == 200
        assert update.json()["description"] == "Tortas y pasteles"

    @pytest.mark.asyncio
    async def test_delete(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}

        create = await client.post(
            self._PATH, json={"name": "Pasteles"}, headers=headers
        )
        cat_id = create.json()["id"]

        delete = await client.delete(f"{self._PATH}/{cat_id}", headers=headers)
        assert delete.status_code == 204

    @pytest.mark.asyncio
    async def test_search(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}

        await client.post(self._PATH, json={"name": "Pasteles"}, headers=headers)
        await client.post(self._PATH, json={"name": "Galletas"}, headers=headers)

        search = await client.get(f"{self._PATH}?q=pastel", headers=headers)
        assert search.json()["total"] == 1
        assert search.json()["items"][0]["name"] == "Pasteles"


class TestSuppliers:
    _PATH = "/api/v1/calc/suppliers"

    @pytest.mark.asyncio
    async def test_list_empty(self, client):
        token = await _admin_token(client)
        response = await client.get(
            self._PATH, headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 200
        assert response.json()["total"] == 0

    @pytest.mark.asyncio
    async def test_create_minimal(self, client):
        token = await _admin_token(client)
        response = await client.post(
            self._PATH,
            json={"name": "Distribuidora Central"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 201
        assert response.json()["name"] == "Distribuidora Central"

    @pytest.mark.asyncio
    async def test_create_full(self, client):
        token = await _admin_token(client)
        response = await client.post(
            self._PATH,
            json={
                "name": "Lacteos SA",
                "contact_name": "Juan Perez",
                "phone": "+5491112345678",
                "email": "ventas@lacteos.com",
                "notes": "Proveedor de quesos",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 201
        body = response.json()
        assert body["contact_name"] == "Juan Perez"
        assert body["email"] == "ventas@lacteos.com"

    @pytest.mark.asyncio
    async def test_update(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}

        create = await client.post(
            self._PATH, json={"name": "Lacteos SA"}, headers=headers
        )
        sup_id = create.json()["id"]

        update = await client.patch(
            f"{self._PATH}/{sup_id}",
            json={"notes": "Nuevo proveedor de leche"},
            headers=headers,
        )
        assert update.status_code == 200
        assert update.json()["notes"] == "Nuevo proveedor de leche"

    @pytest.mark.asyncio
    async def test_delete(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}

        create = await client.post(
            self._PATH, json={"name": "Lacteos SA"}, headers=headers
        )
        sup_id = create.json()["id"]

        delete = await client.delete(f"{self._PATH}/{sup_id}", headers=headers)
        assert delete.status_code == 204

    @pytest.mark.asyncio
    async def test_search(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}

        await client.post(
            self._PATH, json={"name": "Distribuidora Central"}, headers=headers
        )
        await client.post(
            self._PATH, json={"name": "Distribuidora Norte"}, headers=headers
        )

        search = await client.get(f"{self._PATH}?q=central", headers=headers)
        assert search.json()["total"] == 1

    @pytest.mark.asyncio
    async def test_create_invalid_email_rejected(self, client):
        token = await _admin_token(client)
        response = await client.post(
            self._PATH,
            json={"name": "A", "email": "not-an-email"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_create_blank_name_rejected(self, client):
        token = await _admin_token(client)
        response = await client.post(
            self._PATH,
            json={"name": "   "},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 422


class TestDefaultCosts:
    _PATH = "/api/v1/calc/default-costs"

    @pytest.mark.asyncio
    async def test_list_empty(self, client):
        token = await _admin_token(client)
        response = await client.get(
            self._PATH,
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        assert response.json()["total"] == 0

    @pytest.mark.asyncio
    async def test_create_labor(self, client):
        token = await _admin_token(client)
        response = await client.post(
            self._PATH,
            json={
                "name": "Mano de obra",
                "type": "labor",
                "default_unit_cost_or_rate": 5000,
                "default_quantity_or_minutes": "60",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 201
        body = response.json()
        assert body["type"] == "labor"
        assert body["default_unit_cost_or_rate"] == 5000

    @pytest.mark.asyncio
    async def test_create_extra_cost(self, client):
        token = await _admin_token(client)
        response = await client.post(
            self._PATH,
            json={
                "name": "Gas",
                "type": "extra_cost",
                "default_unit_cost_or_rate": 1000,
                "default_quantity_or_minutes": "0",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 201
        assert response.json()["type"] == "extra_cost"

    @pytest.mark.asyncio
    async def test_update(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}

        create = await client.post(
            self._PATH,
            json={
                "name": "Mano de obra",
                "type": "labor",
                "default_unit_cost_or_rate": 5000,
                "default_quantity_or_minutes": "60",
            },
            headers=headers,
        )
        cost_id = create.json()["id"]

        update = await client.patch(
            f"{self._PATH}/{cost_id}",
            json={"default_unit_cost_or_rate": 6000},
            headers=headers,
        )
        assert update.status_code == 200
        assert update.json()["default_unit_cost_or_rate"] == 6000

    @pytest.mark.asyncio
    async def test_delete(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}

        create = await client.post(
            self._PATH,
            json={
                "name": "Gas",
                "type": "extra_cost",
                "default_unit_cost_or_rate": 1000,
                "default_quantity_or_minutes": "0",
            },
            headers=headers,
        )
        cost_id = create.json()["id"]

        delete = await client.delete(f"{self._PATH}/{cost_id}", headers=headers)
        assert delete.status_code == 204

    @pytest.mark.asyncio
    async def test_type_filter(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}

        await client.post(
            self._PATH,
            json={
                "name": "Mano de obra",
                "type": "labor",
                "default_unit_cost_or_rate": 5000,
                "default_quantity_or_minutes": "60",
            },
            headers=headers,
        )
        await client.post(
            self._PATH,
            json={
                "name": "Gas",
                "type": "extra_cost",
                "default_unit_cost_or_rate": 1000,
                "default_quantity_or_minutes": "0",
            },
            headers=headers,
        )

        labor = await client.get(f"{self._PATH}?type=labor", headers=headers)
        assert labor.json()["total"] == 1
        assert labor.json()["items"][0]["type"] == "labor"

    @pytest.mark.asyncio
    async def test_search(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}

        await client.post(
            self._PATH,
            json={
                "name": "Mano de obra principal",
                "type": "labor",
                "default_unit_cost_or_rate": 5000,
                "default_quantity_or_minutes": "60",
            },
            headers=headers,
        )
        await client.post(
            self._PATH,
            json={
                "name": "Mano de obra secundaria",
                "type": "labor",
                "default_unit_cost_or_rate": 3000,
                "default_quantity_or_minutes": "30",
            },
            headers=headers,
        )

        search = await client.get(f"{self._PATH}?q=secundaria", headers=headers)
        assert search.json()["total"] == 1
        assert "secundaria" in search.json()["items"][0]["name"]

    @pytest.mark.asyncio
    async def test_create_negative_cost_rejected(self, client):
        token = await _admin_token(client)
        response = await client.post(
            self._PATH,
            json={
                "name": "A",
                "type": "labor",
                "default_unit_cost_or_rate": -1,
                "default_quantity_or_minutes": "0",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_create_invalid_type_rejected(self, client):
        token = await _admin_token(client)
        response = await client.post(
            self._PATH,
            json={
                "name": "A",
                "type": "invalid",
                "default_unit_cost_or_rate": 0,
                "default_quantity_or_minutes": "0",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_pagination(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}

        for i in range(5):
            await client.post(
                self._PATH,
                json={
                    "name": f"Costo-{i}",
                    "type": "labor",
                    "default_unit_cost_or_rate": 1000 * (i + 1),
                    "default_quantity_or_minutes": "0",
                },
                headers=headers,
            )

        page = await client.get(f"{self._PATH}?page=1&page_size=2", headers=headers)
        assert page.json()["total"] == 5
        assert len(page.json()["items"]) == 2


class TestAccentInsensitiveDuplicates:
    _PATH = "/api/v1/calc/material-categories"

    @pytest.mark.asyncio
    async def test_material_category_accent_duplicate_rejected(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}
        await client.post(self._PATH, json={"name": "Harinas"}, headers=headers)
        dup = await client.post(
            self._PATH, json={"name": "Harin\u00e1s"}, headers=headers
        )
        assert dup.status_code == 409

    @pytest.mark.asyncio
    async def test_product_category_accent_duplicate_rejected(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}
        path = "/api/v1/calc/product-categories"
        await client.post(path, json={"name": "Levaduras"}, headers=headers)
        dup = await client.post(path, json={"name": "Levad\u00faras"}, headers=headers)
        assert dup.status_code == 409


class TestUpdatedAtRefreshOnPatch:
    @pytest.mark.asyncio
    async def test_material_category_updated_at_refreshes(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}
        path = "/api/v1/calc/material-categories"
        create = await client.post(path, json={"name": "TestUpdate"}, headers=headers)
        cat_id = create.json()["id"]
        first_updated = create.json()["updated_at"]

        import asyncio

        await asyncio.sleep(0.1)

        update = await client.patch(
            f"{path}/{cat_id}",
            json={"description": "updated"},
            headers=headers,
        )
        assert update.status_code == 200
        second_updated = update.json()["updated_at"]
        assert second_updated > first_updated

    @pytest.mark.asyncio
    async def test_product_category_updated_at_refreshes(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}
        path = "/api/v1/calc/product-categories"
        create = await client.post(path, json={"name": "TestUpdate"}, headers=headers)
        cat_id = create.json()["id"]
        first_updated = create.json()["updated_at"]

        import asyncio

        await asyncio.sleep(0.1)

        update = await client.patch(
            f"{path}/{cat_id}",
            json={"description": "updated"},
            headers=headers,
        )
        assert update.status_code == 200
        second_updated = update.json()["updated_at"]
        assert second_updated > first_updated

    @pytest.mark.asyncio
    async def test_supplier_updated_at_refreshes(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}
        path = "/api/v1/calc/suppliers"
        create = await client.post(path, json={"name": "TestUpdate"}, headers=headers)
        sup_id = create.json()["id"]
        first_updated = create.json()["updated_at"]

        import asyncio

        await asyncio.sleep(0.1)

        update = await client.patch(
            f"{path}/{sup_id}",
            json={"notes": "updated"},
            headers=headers,
        )
        assert update.status_code == 200
        second_updated = update.json()["updated_at"]
        assert second_updated > first_updated

    @pytest.mark.asyncio
    async def test_default_cost_updated_at_refreshes(self, client):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}
        path = "/api/v1/calc/default-costs"
        create = await client.post(
            path,
            json={
                "name": "TestUpdate",
                "type": "labor",
                "default_unit_cost_or_rate": 1000,
                "default_quantity_or_minutes": "0",
            },
            headers=headers,
        )
        cost_id = create.json()["id"]
        first_updated = create.json()["updated_at"]

        import asyncio

        await asyncio.sleep(0.1)

        update = await client.patch(
            f"{path}/{cost_id}",
            json={"status": "inactive"},
            headers=headers,
        )
        assert update.status_code == 200
        second_updated = update.json()["updated_at"]
        assert second_updated > first_updated


def _support_payload(path: str, name: str) -> dict:
    if path.endswith("/default-costs"):
        return {
            "name": name,
            "type": "extra_cost",
            "default_unit_cost_or_rate": 1000,
            "default_quantity_or_minutes": "0",
        }
    return {"name": name}


class TestSearchLikeWildcards:
    """% and _ in q are literal characters, not LIKE wildcards."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "path",
        [
            "/api/v1/calc/material-categories",
            "/api/v1/calc/product-categories",
            "/api/v1/calc/suppliers",
            "/api/v1/calc/default-costs",
        ],
    )
    @pytest.mark.parametrize(
        ("q", "match", "other"),
        [
            ("100%", "Cacao 100%", "Cacao 1000"),
            ("sin_tacc", "Sin_TACC", "SinXTACC"),
        ],
    )
    async def test_search_takes_wildcards_literally(
        self, client, path, q, match, other
    ):
        token = await _admin_token(client)
        headers = {"Authorization": f"Bearer {token}"}
        for name in (match, other):
            created = await client.post(
                path, json=_support_payload(path, name), headers=headers
            )
            assert created.status_code == 201, created.text

        search = await client.get(path, params={"q": q}, headers=headers)

        assert search.status_code == 200
        assert [item["name"] for item in search.json()["items"]] == [match]
        assert search.json()["total"] == 1
