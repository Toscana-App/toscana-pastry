import ast
import hashlib
import io
import logging
import os
import struct
import zlib
from dataclasses import replace
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from PIL import Image
from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from api.v1.auth.dependencies import get_user_repository
from api.v1.ingredients.dependencies import get_ingredient_repository
from api.v1.products.dependencies import (
    get_image_storage,
    get_product_repository,
)
from api.v1.settings.dependencies import get_settings_repository
from api.v1.unhandled_errors import GENERIC_500_DETAIL
from data.accent import accent_fold
from data.db import get_db
from data.models import Base
from data.repositories.sql_ingredient_repository import SQLIngredientRepository
from data.repositories.sql_product_repository import SQLProductRepository
from data.repositories.sql_settings_repository import SQLSettingsRepository
from data.repositories.sql_user_repository import SQLUserRepository
from domain.image_normalize import (
    PLACEHOLDER_DATA_URL_PREFIX,
    make_blur_placeholder,
    normalize_image,
)
from domain.image_storage import ImageStorageUnavailable
from domain.image_validation import MAX_IMAGE_BYTES
from domain.models import User, UserRole
from image_storage_fakes import InMemoryImageStorage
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
    app.dependency_overrides[get_ingredient_repository] = (
        override_get_ingredient_repository
    )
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
    tokens = await login_as(client, email="admin@example.com")
    return tokens.access_token


async def _customer_token(client: AsyncClient) -> str:
    tokens = await login_as(client, email="customer@example.com")
    return tokens.access_token


async def _negocio_token(client: AsyncClient) -> str:
    tokens = await login_as(client, email="negocio@example.com")
    return tokens.access_token


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _expected_key(product_id: str, upload: bytes) -> str:
    """Key of what the endpoint stores: the normalized WebP of the upload."""
    stored = normalize_image(upload).data
    return f"products/{product_id}/{hashlib.sha256(stored).hexdigest()[:16]}.webp"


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


def _encode(image: Image.Image, fmt: str, **kwargs) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format=fmt, **kwargs)
    return buffer.getvalue()


def _picture(width: int, height: int, shade: int = 0x33) -> Image.Image:
    return Image.new("RGB", (width, height), (0x11, 0x22, shade))


def _png(width: int, height: int, shade: int = 0x33) -> bytes:
    return _encode(_picture(width, height, shade), "PNG")


def _jpeg(width: int, height: int, shade: int = 0x66) -> bytes:
    return _encode(_picture(width, height, shade), "JPEG")


def _webp(width: int, height: int, shade: int = 0x99) -> bytes:
    return _encode(_picture(width, height, shade), "WEBP")


def _stored_image(storage, key: str) -> Image.Image:
    return Image.open(io.BytesIO(storage.objects[key][0]))


async def _upload(
    client: AsyncClient,
    product_id: str,
    data: bytes,
    headers,
    content_type="application/octet-stream",
):
    return await client.post(
        f"/api/v1/products/{product_id}/image",
        files={"file": ("foto.png", data, content_type)},
        headers=headers,
    )


@pytest.mark.asyncio
async def test_upload_valid_png_stores_versioned_key_and_returns_absolute_url(
    client, storage
):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    data = _png(300, 300)
    response = await _upload(client, product["id"], data, headers)
    assert response.status_code == 201, response.text
    key = _expected_key(product["id"], data)
    assert response.json() == {
        "image_url": f"{MEDIA_BASE}/{key}",
        "image_placeholder": make_blur_placeholder(normalize_image(data).data),
    }
    assert key.endswith(".webp")
    assert storage.objects[key] == (normalize_image(data).data, "image/webp")
    detail = await client.get(f"/api/v1/products/{product['id']}", headers=headers)
    assert detail.json()["image_url"] == f"{MEDIA_BASE}/{key}"


@pytest.mark.asyncio
@pytest.mark.parametrize("builder", [lambda: _jpeg(400, 300), lambda: _webp(320, 240)])
async def test_every_upload_is_stored_as_webp_whatever_its_type(
    client, storage, builder
):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    data = builder()
    response = await _upload(
        client, product["id"], data, headers, content_type="image/png"
    )
    assert response.status_code == 201, response.text
    key = _expected_key(product["id"], data)
    assert response.json()["image_url"] == f"{MEDIA_BASE}/{key}"
    assert storage.objects[key][1] == "image/webp"
    assert _stored_image(storage, key).format == "WEBP"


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
        + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", 300, 300, 8, 2, 0, 0, 0))
        + _png_chunk(b"IDAT", zlib.compress(os.urandom(MAX_IMAGE_BYTES)))
        + _png_chunk(b"IEND", b"")
    )
    response = await _upload(client, product["id"], huge, headers, "image/png")
    assert response.status_code == 422
    assert response.json()["code"] == "image_too_large"
    assert storage.objects == {}


@pytest.mark.asyncio
async def test_upload_of_14_mb_reaches_the_endpoint_and_is_stored(client, storage):
    # DI4 + DI7: the image route accepts up to 15 MB despite the 6 MiB global cap.
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    side = 2200  # 2200 x 2200 RGB noise: about 14.5 MB, does not compress
    noise = Image.frombytes("RGB", (side, side), os.urandom(side * side * 3))
    big = _encode(noise, "PNG", compress_level=0)
    assert 14 * 1000 * 1000 < len(big) < MAX_IMAGE_BYTES
    response = await _upload(client, product["id"], big, headers, "image/png")
    assert response.status_code == 201, response.text[:200]
    assert len(storage.objects) == 1
    (key,) = storage.objects
    assert _stored_image(storage, key).size == (2048, 2048)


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
async def test_replace_changes_url_and_deletes_old_key_after_commit(
    client, storage, events
):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    first = _png(300, 300)
    second = _jpeg(400, 300)
    old_url = (await _upload(client, product["id"], first, headers)).json()["image_url"]
    events.clear()

    response = await _upload(client, product["id"], second, headers)

    assert response.status_code == 201, response.text
    old_key = _expected_key(product["id"], first)
    new_key = _expected_key(product["id"], second)
    assert response.json()["image_url"] == f"{MEDIA_BASE}/{new_key}" != old_url
    assert events == [("put", new_key), ("update", new_key), ("delete", old_key)]
    assert list(storage.objects) == [new_key]


@pytest.mark.asyncio
async def test_reupload_of_same_bytes_keeps_the_key_and_the_file(
    client, storage, events
):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    data = _png(300, 300)
    await _upload(client, product["id"], data, headers)
    events.clear()

    response = await _upload(client, product["id"], data, headers)

    key = _expected_key(product["id"], data)
    assert response.status_code == 201
    assert response.json()["image_url"] == f"{MEDIA_BASE}/{key}"
    assert ("delete", key) not in events
    assert key in storage.objects


@pytest.mark.asyncio
async def test_db_failure_discards_new_key_and_keeps_old_one(
    client, storage, repo_state, db_session
):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    first = _png(300, 300)
    await _upload(client, product["id"], first, headers)
    old_key = _expected_key(product["id"], first)
    second = _jpeg(400, 300)
    new_key = _expected_key(product["id"], second)
    repo_state["fail_update"] = True

    response = await _upload(client, product["id"], second, headers)

    assert response.status_code == 500
    assert response.json()["detail"] == GENERIC_500_DETAIL
    assert "database write failed" not in response.text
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
    old_key = _expected_key(product["id"], first)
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
async def test_failure_deleting_old_key_is_logged_and_upload_succeeds(
    client, storage, caplog
):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    await _upload(client, product["id"], _png(300, 300), headers)
    storage.fail_delete = True
    second = _jpeg(400, 300)

    with caplog.at_level(logging.WARNING):
        response = await _upload(client, product["id"], second, headers)

    assert response.status_code == 201, response.text
    assert response.json()["image_url"].endswith(_expected_key(product["id"], second))
    assert any("image" in record.getMessage().lower() for record in caplog.records)


@pytest.mark.asyncio
async def test_delete_image_clears_row_before_deleting_file(
    client, storage, events, db_session
):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    data = _png(300, 300)
    await _upload(client, product["id"], data, headers)
    key = _expected_key(product["id"], data)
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
async def test_delete_image_file_failure_is_logged_and_still_204(
    client, storage, caplog, db_session
):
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
async def test_delete_image_forbidden_for_customer_and_negocio(
    client, storage, token_of
):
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
    source = (
        Path(__file__).resolve().parents[3]
        / "src"
        / "api"
        / "v1"
        / "products"
        / "router.py"
    )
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
async def test_admin_list_and_detail_return_absolute_url_or_null(
    client, db_session, key
):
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
async def test_store_catalog_and_detail_return_absolute_url_or_null(
    client, db_session, token_of, audience, key
):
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


@pytest.mark.asyncio
async def test_large_png_is_stored_as_webp_at_2048_on_the_long_side(client, storage):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    data = _png(3000, 2000)

    response = await _upload(client, product["id"], data, headers, "image/png")

    assert response.status_code == 201, response.text
    assert response.json()["image_url"].endswith(".webp")
    (key,) = storage.objects
    stored = _stored_image(storage, key)
    assert (stored.format, stored.size) == ("WEBP", (2048, 1365))


@pytest.mark.asyncio
async def test_jpeg_with_gps_is_stored_without_exif(client, storage):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    exif = Image.Exif()
    exif[0x010F] = "PhoneMaker"
    exif.get_ifd(0x8825)[2] = (31.0, 23.0, 0.0)
    data = _encode(_picture(400, 300), "JPEG", exif=exif.tobytes())

    response = await _upload(client, product["id"], data, headers, "image/jpeg")

    assert response.status_code == 201, response.text
    (key,) = storage.objects
    stored_bytes = storage.objects[key][0]
    assert b"PhoneMaker" not in stored_bytes
    assert len(_stored_image(storage, key).getexif()) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "build,code",
    [
        (
            lambda: _encode(
                _picture(300, 300),
                "WEBP",
                save_all=True,
                append_images=[_picture(300, 300, 0xEE)],
                duration=100,
            ),
            "image_animated",
        ),
        (lambda: _png(300, 300)[:40] + b"garbage", "image_unreadable"),
    ],
)
async def test_images_that_cannot_be_normalized_are_422(client, storage, build, code):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)

    response = await _upload(client, product["id"], build(), headers)

    assert response.status_code == 422
    assert response.json()["code"] == code
    assert response.json()["detail"]
    assert storage.objects == {}


@pytest.mark.asyncio
async def test_more_than_40_megapixels_is_422_without_decoding(client, storage):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    header_only = b"\x89PNG\r\n\x1a\n" + _png_chunk(
        b"IHDR", struct.pack(">IIBBBBB", 8000, 6000, 8, 2, 0, 0, 0)
    )

    response = await _upload(client, product["id"], header_only, headers)

    assert response.status_code == 422
    assert response.json()["code"] == "image_too_large_dimensions"
    assert storage.objects == {}


@pytest.mark.asyncio
async def test_normalization_runs_in_a_worker_thread(client, storage, monkeypatch):
    import anyio.to_thread

    offloaded = []
    original = anyio.to_thread.run_sync

    async def spy(func, *args, **kwargs):
        offloaded.append(func)
        return await original(func, *args, **kwargs)

    monkeypatch.setattr(anyio.to_thread, "run_sync", spy)
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)

    response = await _upload(client, product["id"], _png(300, 300), headers)

    assert response.status_code == 201, response.text
    assert normalize_image in offloaded


# --- US-IMG-06 T3: blur placeholder next to image_url -------------------------


async def _store_placeholders(client, product_id: str) -> dict:
    """image_placeholder as each read returns it: admin list/detail and both stores."""
    admin = _bearer(await _admin_token(client))
    seen = {}
    listing = await client.get("/api/v1/products", headers=admin)
    [item] = [i for i in listing.json()["items"] if i["id"] == product_id]
    seen["admin_list"] = item["image_placeholder"]
    seen["admin_detail"] = (
        await client.get(f"/api/v1/products/{product_id}", headers=admin)
    ).json()["image_placeholder"]
    for token_of, audience in [
        (_negocio_token, "revendedores"),
        (_customer_token, "consumidor_final"),
    ]:
        headers = _bearer(await token_of(client))
        catalog = await client.get(
            f"/api/v1/products?audience={audience}", headers=headers
        )
        [row] = [r for r in catalog.json()["products"] if r["id"] == product_id]
        seen[f"{audience}_catalog"] = row["image_placeholder"]
        detail = await client.get(
            f"/api/v1/products/{product_id}?audience={audience}", headers=headers
        )
        seen[f"{audience}_detail"] = detail.json()["image_placeholder"]
    return seen


@pytest.mark.asyncio
async def test_upload_stores_placeholder_and_every_read_returns_it(client, db_session):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    await _publish_with_image(db_session, product["id"], None)
    data = _png(600, 400)

    response = await _upload(client, product["id"], data, headers)

    assert response.status_code == 201, response.text
    expected = make_blur_placeholder(normalize_image(data).data)
    assert expected.startswith(PLACEHOLDER_DATA_URL_PREFIX)
    assert response.json()["image_placeholder"] == expected
    seen = await _store_placeholders(client, product["id"])
    assert set(seen.values()) == {expected}, seen


@pytest.mark.asyncio
async def test_product_without_photo_has_null_placeholder(client, db_session):
    product = await _create_product(client, _bearer(await _admin_token(client)))
    await _publish_with_image(db_session, product["id"], None)
    seen = await _store_placeholders(client, product["id"])
    assert set(seen.values()) == {None}, seen


@pytest.mark.asyncio
async def test_replacing_the_photo_replaces_the_placeholder(client):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    first = (await _upload(client, product["id"], _png(300, 300, 0x10), headers)).json()
    second = (
        await _upload(client, product["id"], _png(300, 300, 0xF0), headers)
    ).json()
    assert first["image_placeholder"] != second["image_placeholder"]
    detail = await client.get(f"/api/v1/products/{product['id']}", headers=headers)
    assert detail.json()["image_placeholder"] == second["image_placeholder"]


@pytest.mark.asyncio
async def test_deleting_the_photo_clears_the_placeholder(client, db_session):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    await _upload(client, product["id"], _png(300, 300), headers)

    deleted = await client.delete(
        f"/api/v1/products/{product['id']}/image", headers=headers
    )

    assert deleted.status_code == 204
    stored = await SQLProductRepository(db_session).get(product["id"])
    assert (stored.image_key, stored.image_placeholder) == (None, None)
    detail = await client.get(f"/api/v1/products/{product['id']}", headers=headers)
    assert detail.json()["image_placeholder"] is None


@pytest.mark.asyncio
async def test_editing_the_product_keeps_its_placeholder(client):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    uploaded = (await _upload(client, product["id"], _png(300, 300), headers)).json()

    patched = await client.patch(
        f"/api/v1/products/{product['id']}",
        json={"name": "Budín de Limón"},
        headers=headers,
    )

    assert patched.status_code == 200, patched.text
    assert patched.json()["image_placeholder"] == uploaded["image_placeholder"]


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["post", "patch"])
async def test_client_cannot_send_a_placeholder(client, method):
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)
    url = (
        "/api/v1/products" if method == "post" else f"/api/v1/products/{product['id']}"
    )
    body = {"image_placeholder": "data:image/webp;base64,AA"}
    if method == "post":
        body |= {"name": "Otro", "category": "Budines", "recipe": []}

    response = await getattr(client, method)(url, json=body, headers=headers)

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_normalization_uses_its_own_small_thread_limiter(
    client, storage, monkeypatch
):
    # A 40 MP RGBA bitmap is ~160 MB, so only a couple of photos decode at once.
    import anyio.to_thread

    from api.v1.products import router as products_router

    limiters = {}
    original = anyio.to_thread.run_sync

    async def spy(func, *args, **kwargs):
        limiters[func] = kwargs.get("limiter")
        return await original(func, *args, **kwargs)

    monkeypatch.setattr(anyio.to_thread, "run_sync", spy)
    headers = _bearer(await _admin_token(client))
    product = await _create_product(client, headers)

    response = await _upload(client, product["id"], _png(300, 300), headers)

    assert response.status_code == 201, response.text
    limiter = limiters[normalize_image]
    assert limiter is products_router.image_processing_limiter
    assert limiters[make_blur_placeholder] is limiter
    assert limiter.total_tokens == products_router.IMAGE_PROCESSING_CONCURRENCY == 2
