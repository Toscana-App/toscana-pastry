import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from api.v1.auth.dependencies import get_user_repository
from api.v1.products.dependencies import get_product_repository
from data.db import get_db
from data.models import ProductORM
from data.repositories.sql_product_repository import SQLProductRepository
from data.repositories.sql_user_repository import SQLUserRepository
from domain.models import User, UserRole
from main import app
from session_support import login_as

_ADMIN = "admin@example.com"
_NEGOCIO = "negocio@example.com"
_CLIENTE = "cliente@example.com"


@pytest_asyncio.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session

    async def override_get_user_repository():
        yield SQLUserRepository(db_session)

    async def override_get_product_repository():
        yield SQLProductRepository(db_session)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_user_repository] = override_get_user_repository
    app.dependency_overrides[get_product_repository] = override_get_product_repository

    user_repo = SQLUserRepository(db_session)
    for email, role in (
        (_ADMIN, UserRole.ADMIN),
        (_NEGOCIO, UserRole.NEGOCIO),
        (_CLIENTE, UserRole.CUSTOMER),
    ):
        await user_repo.save(User(email=email, role=role))

    for name, category, tags, available in (
        ("Torta publicada", "Tortas", ["vegano"], True),
        ("Torta borrador", "Tortas", ["vegano"], False),
        ("Receta secreta", "Secretos", ["oculto"], False),
    ):
        db_session.add(
            ProductORM(
                id=str(uuid.uuid4()),
                name=name,
                category=category,
                description="",
                prep_time_min=0,
                servings=6,
                difficulty="simple",
                available=available,
                tags=tags,
            )
        )
    await db_session.commit()

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac
    finally:
        app.dependency_overrides = {}


async def _headers_for(client: AsyncClient, email: str) -> dict[str, str]:
    tokens = await login_as(client, email=email)
    return {"Authorization": f"Bearer {tokens.access_token}"}


@pytest.mark.asyncio
@pytest.mark.parametrize("query", ["", "?audience=consumidor_final"])
async def test_admin_categories_count_unpublished_products(client, query):
    headers = await _headers_for(client, _ADMIN)
    response = await client.get(f"/api/v1/products/categories{query}", headers=headers)
    assert response.status_code == 200
    assert response.json() == {
        "categories": [
            {"name": "Secretos", "count": 1},
            {"name": "Tortas", "count": 2},
        ]
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("email", "audience"),
    [(_NEGOCIO, "revendedores"), (_CLIENTE, "consumidor_final")],
)
async def test_non_admin_categories_skip_unpublished_products(client, email, audience):
    headers = await _headers_for(client, email)
    response = await client.get(
        f"/api/v1/products/categories?audience={audience}", headers=headers
    )
    assert response.status_code == 200
    assert response.json() == {"categories": [{"name": "Tortas", "count": 1}]}


@pytest.mark.asyncio
@pytest.mark.parametrize("query", ["", "?audience=consumidor_final"])
async def test_admin_tags_count_unpublished_products(client, query):
    headers = await _headers_for(client, _ADMIN)
    response = await client.get(f"/api/v1/products/tags{query}", headers=headers)
    assert response.status_code == 200
    assert response.json() == {
        "tags": [
            {"name": "oculto", "count": 1},
            {"name": "vegano", "count": 2},
        ]
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("email", "audience"),
    [(_NEGOCIO, "revendedores"), (_CLIENTE, "consumidor_final")],
)
async def test_non_admin_tags_skip_unpublished_products(client, email, audience):
    headers = await _headers_for(client, email)
    response = await client.get(
        f"/api/v1/products/tags?audience={audience}", headers=headers
    )
    assert response.status_code == 200
    assert response.json() == {"tags": [{"name": "vegano", "count": 1}]}


@pytest.mark.asyncio
async def test_tags_group_spellings_case_insensitively(client, db_session):
    """The tag filter ignores case, so its chips and counts must too."""
    for name, tags in (
        ("Muffin", ["Vegano"]),
        ("Brownie", ["Sin TACC", "sin tacc"]),
        ("Alfajor", ["sin TACC"]),
    ):
        db_session.add(
            ProductORM(
                id=str(uuid.uuid4()),
                name=name,
                category="Tortas",
                description="",
                prep_time_min=0,
                servings=6,
                difficulty="simple",
                available=True,
                tags=tags,
            )
        )
    await db_session.commit()
    headers = await _headers_for(client, _ADMIN)

    response = await client.get("/api/v1/products/tags", headers=headers)

    assert response.status_code == 200
    tags = response.json()["tags"]
    counts = {tag["name"].lower(): tag["count"] for tag in tags}
    assert len(tags) == len(counts)
    assert counts == {"oculto": 1, "sin tacc": 2, "vegano": 3}
