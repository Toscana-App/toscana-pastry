import ast
import hashlib
import logging
import os
import struct
import zlib
from dataclasses import replace
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from main import app
from api.v1.products.image_service import MAX_IMAGE_BYTES
from data.accent import accent_fold
from data.models import Base
from data.repositories.sql_user_repository import SQLUserRepository
from data.repositories.sql_settings_repository import SQLSettingsRepository
from data.repositories.sql_ingredient_repository import SQLIngredientRepository
from data.repositories.sql_product_repository import SQLProductRepository
from data.db import get_db
from api.v1.auth.dependencies import get_user_repository
from api.v1.settings.dependencies import get_settings_repository
from api.v1.ingredients.dependencies import get_ingredient_repository
from api.v1.products.dependencies import (
    get_image_storage,
    get_product_repository,
)
from domain.image_storage import ImageStorageUnavailable
from domain.models import User, UserRole
from image_storage_fakes import InMemoryImageStorage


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


MEDIA_BASE = "http://media.test/media"


class RecordingStorage(InMemoryImageStorage):
    """In-memory storage that logs calls into a shared event list."""

    def __init__(self, events: list, fail_delete: bool = False) -> None:
        super().__init__(MEDIA_BASE)
        self.events = events
        self.fail_delete = fail_delete
        self.fail_put = False

    async def put(self, key, data, content_type):
        self.events.append(("put", key))
        if self.fail_put:
            raise ImageStorageUnavailable("garage unreachable")
        await super().put(key, data, content_type)

    async def delete(self, key):
        self.events.append(("delete", key))
        if self.fail_delete:
            raise OSError("disk unavailable")
        await super().delete(key)


class RecordingProductRepository(SQLProductRepository):
    """Product repository that logs updates and can fail them on demand."""

    def __init__(self, session, events: list, fail_update: bool = False) -> None:
        super().__init__(session)
        self.events = events
        self.fail_update = fail_update

    async def update(self, product):
        self.events.append(("update", product.image_key))
        if self.fail_update:
            raise RuntimeError("database write failed")
        return await super().update(product)


@pytest.fixture
def events():
    return []


@pytest.fixture
def storage(events):
    return RecordingStorage(events)


@pytest.fixture
def repo_state():
    return {"fail_update": False}


@pytest_asyncio.fixture
async def client(db_session, storage, events, repo_state):
    async def override_get_db():
        yield db_session

    async def override_get_user_repository():
        yield SQLUserRepository(db_session)

    async def override_get_settings_repository():
        yield SQLSettingsRepository(db_session)

    async def override_get_ingredient_repository():
        yield SQLIngredientRepository(db_session)

    async def override_get_product_repository():
        yield RecordingProductRepository(
            db_session, events, fail_update=repo_state["fail_update"]
        )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_user_repository] = override_get_user_repository
    app.dependency_overrides[get_settings_repository] = override_get_settings_repository
    app.dependency_overrides[get_ingredient_repository] = override_get_ingredient_repository
    app.dependency_overrides[get_product_repository] = override_get_product_repository
    app.dependency_overrides[get_image_storage] = lambda: storage
    user_repo = SQLUserRepository(db_session)
    await user_repo.save(User(email="admin@example.com", role=UserRole.ADMIN))
    await user_repo.save(User(email="negocio@example.com", role=UserRole.NEGOCIO))
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac
    finally:
        app.dependency_overrides = {}


async def _admin_token(client: AsyncClient) -> str:
    response = await client.post(
        "/api/v1/auth/login", json={"email": "admin@example.com"}
    )
    assert response.status_code == 200
    return response.cookies["auth_token"]


async def _customer_token(client: AsyncClient) -> str:
    response = await client.post(
        "/api/v1/auth/login", json={"email": "customer@example.com"}
    )
    assert response.status_code == 200
    return response.cookies["auth_token"]


async def _negocio_token(client: AsyncClient) -> str:
    response = await client.post(
        "/api/v1/auth/login", json={"email": "negocio@example.com"}
    )
    assert response.status_code == 200
    return response.cookies["auth_token"]


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _expected_key(product_id: str, data: bytes, ext: str) -> str:
    return f"products/{product_id}/{hashlib.sha256(data).hexdigest()[:16]}.{ext}"


async def _create_product(client: AsyncClient, headers):
    ingredient = await client.post(
        "/api/v1/ingredients",
        json={
            "name": "Almendra molida",
            "unit": "kg",
            "price_per_unit": 280000,
            "stock_qty": 10,
        },
        headers=headers,
    )
    assert ingredient.status_code == 201, ingredient.text
    response = await client.post(
        "/api/v1/products",
        json={
            "name": "Budín de Almendra",
            "category": "Budines",
            "recipe": [
                {
                    "ingredient_id": ingredient.json()["id"],
                    "qty": "250",
                    "unit": "g",
                }
            ],
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def _png_chunk(tag: bytes, payload: bytes) -> bytes:
    return (
        struct.pack(">I", len(payload))
        + tag
        + payload
        + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
    )


def _png(width: int, height: int) -> bytes:
    ihdr = _png_chunk(
        b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    )
    raw = b"".join(b"\x00" + b"\x11\x22\x33" * width for _ in range(height))
    idat = _png_chunk(b"IDAT", zlib.compress(raw))
    return b"\x89PNG\r\n\x1a\n" + ihdr + idat + _png_chunk(b"IEND", b"")


def _jpeg(width: int, height: int) -> bytes:
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    sof0 = (
        b"\xff\xc0"
        + struct.pack(">H", 9)
        + b"\x08"
        + struct.pack(">HH", height, width)
        + b"\x01"
        + b"\x01\x11\x00"
    )
    return b"\xff\xd8" + app0 + sof0 + b"\xff\xd9"


def _webp(width: int, height: int) -> bytes:
    payload = b"\x00" + b"\x00\x00\x00" + struct.pack("<I", width - 1)[:3] + struct.pack("<I", height - 1)[:3]
    chunk = b"VP8X" + struct.pack("<I", len(payload)) + payload
    return b"RIFF" + struct.pack("<I", 4 + len(chunk)) + b"WEBP" + chunk


async def _upload(client: AsyncClient, product_id: str, data: bytes, headers, content_type="application/octet-stream"):
    return await client.post(
        f"/api/v1/products/{product_id}/image",
        files={"file": ("foto.png", data, content_type)},
        headers=headers,
    )




@pytest.mark.asyncio
async def test_upload_valid_png_stores_versioned_key_and_returns_absolute_url(client, storage):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    data = _png(300, 300)
    response = await _upload(client, product["id"], data, headers)
    assert response.status_code == 201, response.text
    key = _expected_key(product["id"], data, "png")
    assert response.json() == {"image_url": f"{MEDIA_BASE}/{key}"}
    assert storage.objects[key] == (data, "image/png")
    detail = await client.get(f"/api/v1/products/{product['id']}", headers=headers)
    assert detail.json()["image_url"] == f"{MEDIA_BASE}/{key}"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "builder,ext,content_type",
    [(lambda: _jpeg(400, 300), "jpg", "image/jpeg"), (lambda: _webp(320, 240), "webp", "image/webp")],
)
async def test_upload_extension_and_content_type_come_from_real_type(client, storage, builder, ext, content_type):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    data = builder()
    response = await _upload(client, product["id"], data, headers, content_type="image/png")
    assert response.status_code == 201, response.text
    key = _expected_key(product["id"], data, ext)
    assert response.json()["image_url"] == f"{MEDIA_BASE}/{key}"
    assert storage.objects[key][1] == content_type


@pytest.mark.asyncio
async def test_upload_invalid_type_ignores_content_type(client, storage):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    gif = b"GIF89a" + b"\x00" * 64
    response = await _upload(
        client, product["id"], gif, headers, content_type="image/jpeg"
    )
    assert response.status_code == 422
    assert response.json()["code"] == "image_invalid_type"
    assert storage.objects == {}


@pytest.mark.asyncio
async def test_upload_oversize_is_422(client, storage):
    # Just over 5 MiB, under the 6 MiB request cap (US-SEC-06).
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    huge = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(
            b"IHDR", struct.pack(">IIBBBBB", 300, 300, 8, 2, 0, 0, 0)
        )
        + _png_chunk(b"IDAT", zlib.compress(os.urandom(MAX_IMAGE_BYTES)))
        + _png_chunk(b"IEND", b"")
    )
    response = await _upload(client, product["id"], huge, headers, "image/png")
    assert response.status_code == 422
    assert response.json()["code"] == "image_too_large"
    assert storage.objects == {}


@pytest.mark.asyncio
async def test_upload_small_dimensions_is_422(client, storage):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    response = await _upload(client, product["id"], _png(100, 100), headers)
    assert response.status_code == 422
    assert response.json()["code"] == "image_too_small"
    assert storage.objects == {}


@pytest.mark.asyncio
@pytest.mark.parametrize("token_of", [_customer_token, _negocio_token])
async def test_upload_forbidden_for_customer_and_negocio(client, storage, token_of):
    product = await _create_product(client, _bearer(await _admin_token(client)))
    response = await _upload(
        client, product["id"], _png(300, 300), _bearer(await token_of(client))
    )
    assert response.status_code == 403
    assert storage.objects == {}


@pytest.mark.asyncio
async def test_upload_anonymous_is_401(client):
    product = await _create_product(client, _bearer(await _admin_token(client)))
    response = await _upload(client, product["id"], _png(300, 300), {})
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_upload_nonexistent_product_is_404(client, storage):
    response = await _upload(
        client, "no-existe", _png(300, 300), _bearer(await _admin_token(client))
    )
    assert response.status_code == 404
    assert storage.objects == {}


@pytest.mark.asyncio
async def test_replace_changes_url_and_deletes_old_key_after_commit(client, storage, events):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    first = _png(300, 300)
    second = _jpeg(400, 300)
    old_url = (await _upload(client, product["id"], first, headers)).json()["image_url"]
    events.clear()

    response = await _upload(client, product["id"], second, headers)

    assert response.status_code == 201, response.text
    old_key = _expected_key(product["id"], first, "png")
    new_key = _expected_key(product["id"], second, "jpg")
    assert response.json()["image_url"] == f"{MEDIA_BASE}/{new_key}" != old_url
    assert events == [("put", new_key), ("update", new_key), ("delete", old_key)]
    assert list(storage.objects) == [new_key]


@pytest.mark.asyncio
async def test_reupload_of_same_bytes_keeps_the_key_and_the_file(client, storage, events):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    data = _png(300, 300)
    await _upload(client, product["id"], data, headers)
    events.clear()

    response = await _upload(client, product["id"], data, headers)

    key = _expected_key(product["id"], data, "png")
    assert response.status_code == 201
    assert response.json()["image_url"] == f"{MEDIA_BASE}/{key}"
    assert ("delete", key) not in events
    assert key in storage.objects


@pytest.mark.asyncio
async def test_db_failure_discards_new_key_and_keeps_old_one(client, storage, repo_state, db_session):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    first = _png(300, 300)
    await _upload(client, product["id"], first, headers)
    old_key = _expected_key(product["id"], first, "png")
    second = _jpeg(400, 300)
    new_key = _expected_key(product["id"], second, "jpg")
    repo_state["fail_update"] = True

    with pytest.raises(RuntimeError, match="database write failed"):
        await _upload(client, product["id"], second, headers)

    assert list(storage.objects) == [old_key]
    assert new_key not in storage.objects
    stored = await SQLProductRepository(db_session).get(product["id"])
    assert stored.image_key == old_key


@pytest.mark.asyncio
async def test_storage_unavailable_is_503_in_spanish_and_keeps_old_photo(
    client, storage, events, db_session, caplog
):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    first = _png(300, 300)
    await _upload(client, product["id"], first, headers)
    old_key = _expected_key(product["id"], first, "png")
    storage.fail_put = True
    events.clear()

    with caplog.at_level(logging.WARNING):
        response = await _upload(client, product["id"], _jpeg(400, 300), headers)

    assert response.status_code == 503, response.text
    assert response.json()["detail"] == (
        "No se pudo guardar la foto. Reintentá en unos minutos."
    )
    assert "garage" not in response.text
    assert [name for name, _ in events] == ["put"]
    assert list(storage.objects) == [old_key]
    stored = await SQLProductRepository(db_session).get(product["id"])
    assert stored.image_key == old_key
    assert any("image" in record.getMessage().lower() for record in caplog.records)


@pytest.mark.asyncio
async def test_failure_deleting_old_key_is_logged_and_upload_succeeds(client, storage, caplog):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    await _upload(client, product["id"], _png(300, 300), headers)
    storage.fail_delete = True
    second = _jpeg(400, 300)

    with caplog.at_level(logging.WARNING):
        response = await _upload(client, product["id"], second, headers)

    assert response.status_code == 201, response.text
    assert response.json()["image_url"].endswith(_expected_key(product["id"], second, "jpg"))
    assert any("image" in record.getMessage().lower() for record in caplog.records)


@pytest.mark.asyncio
async def test_delete_image_clears_row_before_deleting_file(client, storage, events, db_session):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    data = _png(300, 300)
    await _upload(client, product["id"], data, headers)
    key = _expected_key(product["id"], data, "png")
    events.clear()

    response = await client.delete(
        f"/api/v1/products/{product['id']}/image", headers=headers
    )

    assert response.status_code == 204
    assert events == [("update", None), ("delete", key)]
    assert storage.objects == {}
    assert (await SQLProductRepository(db_session).get(product["id"])).image_key is None
    detail = await client.get(f"/api/v1/products/{product['id']}", headers=headers)
    assert detail.json()["image_url"] is None


@pytest.mark.asyncio
async def test_delete_image_file_failure_is_logged_and_still_204(client, storage, caplog, db_session):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    await _upload(client, product["id"], _png(300, 300), headers)
    storage.fail_delete = True

    with caplog.at_level(logging.WARNING):
        response = await client.delete(
            f"/api/v1/products/{product['id']}/image", headers=headers
        )

    assert response.status_code == 204
    assert (await SQLProductRepository(db_session).get(product["id"])).image_key is None
    assert any("image" in record.getMessage().lower() for record in caplog.records)


@pytest.mark.asyncio
async def test_delete_without_image_is_404(client):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    response = await client.delete(
        f"/api/v1/products/{product['id']}/image", headers=headers
    )
    assert response.status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize("token_of", [_customer_token, _negocio_token])
async def test_delete_image_forbidden_for_customer_and_negocio(client, storage, token_of):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    await _upload(client, product["id"], _png(300, 300), headers)
    response = await client.delete(
        f"/api/v1/products/{product['id']}/image",
        headers=_bearer(await token_of(client)),
    )
    assert response.status_code == 403
    assert len(storage.objects) == 1


def test_router_has_no_synchronous_file_io():
    source = Path(__file__).resolve().parents[3] / "src" / "api" / "v1" / "products" / "router.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    names = {
        node.attr if isinstance(node, ast.Attribute) else node.id
        for node in ast.walk(tree)
        if isinstance(node, (ast.Attribute, ast.Name))
    }
    assert names.isdisjoint({"write_bytes", "unlink", "get_media_root", "mkdir"})


# --- T6: image_url is absolute on every read --------------------------------


async def _publish_with_image(db_session, product_id: str, key: str | None) -> None:
    repo = SQLProductRepository(db_session)
    product = await repo.get(product_id)
    await repo.update(replace(product, available=True, image_key=key))


@pytest.mark.asyncio
@pytest.mark.parametrize("key", ["products/p/0123456789abcdef.webp", None])
async def test_admin_list_and_detail_return_absolute_url_or_null(client, db_session, key):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    await _publish_with_image(db_session, product["id"], key)
    expected = f"{MEDIA_BASE}/{key}" if key else None

    listing = await client.get("/api/v1/products", headers=headers)
    detail = await client.get(f"/api/v1/products/{product['id']}", headers=headers)

    assert listing.status_code == 200, listing.text
    [item] = [i for i in listing.json()["items"] if i["id"] == product["id"]]
    assert item["image_url"] == expected
    assert detail.json()["image_url"] == expected


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "token_of,audience",
    [(_negocio_token, "revendedores"), (_customer_token, "consumidor_final")],
)
@pytest.mark.parametrize("key", ["products/p/0123456789abcdef.webp", None])
async def test_store_catalog_and_detail_return_absolute_url_or_null(client, db_session, token_of, audience, key):
    product = await _create_product(client, _bearer(await _admin_token(client)))
    await _publish_with_image(db_session, product["id"], key)
    headers = _bearer(await token_of(client))
    expected = f"{MEDIA_BASE}/{key}" if key else None

    catalog = await client.get(f"/api/v1/products?audience={audience}", headers=headers)
    detail = await client.get(
        f"/api/v1/products/{product['id']}?audience={audience}", headers=headers
    )

    assert catalog.status_code == 200, catalog.text
    [item] = [p for p in catalog.json()["products"] if p["id"] == product["id"]]
    assert item["image_url"] == expected
    assert detail.status_code == 200, detail.text
    assert detail.json()["image_url"] == expected
