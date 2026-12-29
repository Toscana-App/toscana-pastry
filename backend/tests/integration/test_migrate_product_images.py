"""scripts/migrate_product_images.py against a test DB (US-IMG-05 T2)."""

import importlib.util
import io
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from data.models import ProductORM
from data.storage.local_image_storage import LocalImageStorage
from domain.image_normalize import (
    PLACEHOLDER_DATA_URL_PREFIX,
    make_blur_placeholder,
    normalize_image,
)
from domain.image_storage import ImageStorageUnavailable, product_image_key
from image_storage_fakes import InMemoryImageStorage
from pg_support import TEST_DATABASE_URL, make_test_engine

BACKEND = Path(__file__).resolve().parents[2]
SCRIPT = BACKEND / "scripts" / "migrate_product_images.py"
BASE_URL = "https://fotos.example.com"
VERSIONED = re.compile(r"^products/[^/]+/[0-9a-f]{16}\.webp$")


def _load_script():
    spec = importlib.util.spec_from_file_location("migrate_product_images", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


migration = _load_script()


def _png(width: int = 640, height: int = 480) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (200, 120, 40)).save(buffer, "PNG")
    return buffer.getvalue()


@pytest.fixture
async def sessions():
    engine = make_test_engine()
    yield async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    await engine.dispose()


@pytest.fixture
def source(tmp_path) -> Path:
    root = tmp_path / "media"
    (root / "products").mkdir(parents=True)
    return root


async def _add_product(
    sessions, product_id: str, image_key: str | None, **extra
) -> None:
    async with sessions() as session:
        session.add(
            ProductORM(
                id=product_id,
                name=f"Producto {product_id}",
                category="Tortas",
                image_key=image_key,
                **extra,
            )
        )
        await session.commit()


async def _row(sessions, product_id: str) -> ProductORM:
    async with sessions() as session:
        return (
            await session.execute(select(ProductORM).where(ProductORM.id == product_id))
        ).scalar_one()


@pytest.fixture
async def two_products(sessions, source):
    """p-ok has its old PNG on disk; p-lost points to a file that is gone."""
    original = _png()
    (source / "products" / "p-ok.png").write_bytes(original)
    await _add_product(sessions, "p-ok", "products/p-ok.png")
    await _add_product(sessions, "p-lost", "products/p-lost.jpg")
    return original


async def test_dry_run_changes_nothing_and_lists_both(sessions, source, two_products):
    storage = InMemoryImageStorage(BASE_URL)

    report = await migration.migrate(sessions, storage, source, dry_run=True)

    assert report.dry_run is True
    assert [item.product_id for item in report.migrated] == ["p-ok"]
    assert report.migrated[0].new_key == product_image_key(
        "p-ok", normalize_image(two_products).data, "webp"
    )
    assert report.missing == ["p-lost"]
    assert storage.objects == {}
    assert (await _row(sessions, "p-ok")).image_key == "products/p-ok.png"
    assert (await _row(sessions, "p-ok")).image_placeholder is None
    assert report.exit_code == 1


async def test_real_run_moves_the_photo_and_keeps_the_original(
    sessions, source, two_products
):
    storage = InMemoryImageStorage(BASE_URL)

    report = await migration.migrate(sessions, storage, source, dry_run=False)

    normalized = normalize_image(two_products).data
    row = await _row(sessions, "p-ok")
    assert VERSIONED.match(row.image_key)
    assert row.image_key == product_image_key("p-ok", normalized, "webp")
    assert await storage.read(row.image_key) == normalized
    assert row.image_placeholder == make_blur_placeholder(normalized)
    assert row.image_placeholder.startswith(PLACEHOLDER_DATA_URL_PREFIX)
    lost = await _row(sessions, "p-lost")
    assert (lost.image_key, lost.image_placeholder) == ("products/p-lost.jpg", None)
    assert [item.product_id for item in report.migrated] == ["p-ok"]
    assert report.missing == ["p-lost"]
    assert report.exit_code == 1
    assert (source / "products" / "p-ok.png").read_bytes() == two_products


async def test_second_run_migrates_nothing(sessions, source, two_products):
    storage = InMemoryImageStorage(BASE_URL)
    await migration.migrate(sessions, storage, source, dry_run=False)
    stored = dict(storage.objects)
    key = (await _row(sessions, "p-ok")).image_key

    report = await migration.migrate(sessions, storage, source, dry_run=False)

    assert report.migrated == []
    assert report.up_to_date == ["p-ok"]
    assert storage.objects == stored
    assert (await _row(sessions, "p-ok")).image_key == key


async def test_unreadable_original_is_reported_and_the_rest_continues(sessions, source):
    (source / "products" / "p-bad.png").write_bytes(b"\x89PNG\r\n\x1a\n not really")
    (source / "products" / "p-good.png").write_bytes(_png())
    await _add_product(sessions, "p-bad", "products/p-bad.png")
    await _add_product(sessions, "p-good", "products/p-good.png")
    storage = InMemoryImageStorage(BASE_URL)

    report = await migration.migrate(sessions, storage, source, dry_run=False)

    assert [item.product_id for item in report.migrated] == ["p-good"]
    assert [(e.product_id, e.code) for e in report.errors] == [
        ("p-bad", "image_too_small")
    ]
    assert (await _row(sessions, "p-bad")).image_key == "products/p-bad.png"
    assert report.exit_code == 1


async def test_products_without_photo_are_ignored_and_all_ok_exits_zero(
    sessions, source
):
    (source / "products" / "p1.webp").write_bytes(_png())
    await _add_product(sessions, "p1", "products/p1.webp")
    await _add_product(sessions, "p-none", None)

    report = await migration.migrate(
        sessions, InMemoryImageStorage(BASE_URL), source, dry_run=False
    )

    assert [item.product_id for item in report.migrated] == ["p1"]
    assert report.missing == [] and report.errors == []
    assert report.exit_code == 0


async def test_versioned_non_webp_key_from_us_img_01_is_migrated(sessions, source):
    old_key = "products/p2/0123456789abcdef.png"
    (source / "products" / "p2").mkdir()
    (source / old_key).write_bytes(_png())
    await _add_product(sessions, "p2", old_key)

    report = await migration.migrate(
        sessions, InMemoryImageStorage(BASE_URL), source, dry_run=False
    )

    assert [item.old_key for item in report.migrated] == [old_key]
    assert VERSIONED.match((await _row(sessions, "p2")).image_key)


async def test_unsafe_key_in_the_db_is_an_error_and_reads_nothing_outside(
    sessions, source, tmp_path
):
    (tmp_path / "secret.png").write_bytes(_png())
    await _add_product(sessions, "p-evil", "products/../../secret.png")

    report = await migration.migrate(
        sessions, InMemoryImageStorage(BASE_URL), source, dry_run=False
    )

    assert [(e.product_id, e.code) for e in report.errors] == [
        ("p-evil", "invalid_key")
    ]
    assert (await _row(sessions, "p-evil")).image_key == "products/../../secret.png"


async def test_soft_deleted_products_are_migrated_too(sessions, source):
    import datetime

    (source / "products" / "p-del.png").write_bytes(_png())
    await _add_product(
        sessions,
        "p-del",
        "products/p-del.png",
        deleted_at=datetime.datetime.now(datetime.UTC),
    )

    report = await migration.migrate(
        sessions, InMemoryImageStorage(BASE_URL), source, dry_run=False
    )

    assert [item.product_id for item in report.migrated] == ["p-del"]


async def test_row_changed_during_migration_is_left_alone(
    sessions, source, monkeypatch
):
    # An admin uploads a new photo while the script works on the old one.
    (source / "products" / "p-race.png").write_bytes(_png())
    await _add_product(sessions, "p-race", "products/p-race.png")
    storage = InMemoryImageStorage(BASE_URL)
    original_put = storage.put

    async def put_then_admin_uploads(key, data, content_type):
        await original_put(key, data, content_type)
        async with sessions() as session:
            row = await session.get(ProductORM, "p-race")
            row.image_key = "products/p-race/ffffffffffffffff.webp"
            await session.commit()

    monkeypatch.setattr(storage, "put", put_then_admin_uploads)

    report = await migration.migrate(sessions, storage, source, dry_run=False)

    assert report.migrated == []
    assert [(e.product_id, e.code) for e in report.errors] == [
        ("p-race", "row_changed")
    ]
    assert (
        await _row(sessions, "p-race")
    ).image_key == "products/p-race/ffffffffffffffff.webp"
    assert storage.objects == {}


async def test_local_storage_writes_next_to_the_originals(sessions, source):
    (source / "products" / "p3.png").write_bytes(_png())
    await _add_product(sessions, "p3", "products/p3.png")
    storage = LocalImageStorage(source, BASE_URL)

    await migration.migrate(sessions, storage, source, dry_run=False)

    key = (await _row(sessions, "p3")).image_key
    assert (source / key).is_file()
    assert (source / "products" / "p3.png").is_file()


def test_format_report_names_every_product(sessions):
    report = migration.MigrationReport(dry_run=True)
    report.migrated.append(
        migration.Migrated("p1", "products/p1.png", "products/p1/aaaaaaaaaaaaaaaa.webp")
    )
    report.up_to_date.append("p2")
    report.placeholder_added.append("p5")
    report.missing.append("p3")
    report.errors.append(migration.Failed("p4", "image_unreadable", "No se pudo leer"))

    text = migration.format_report(report)

    assert "PRUEBA" in text
    for product_id in ("p1", "p2", "p3", "p4", "p5"):
        assert product_id in text
    assert "Placeholder agregado: 1" in text


def test_cli_dry_run_against_the_test_db(tmp_path):
    env = {
        **os.environ,
        "DATABASE_URL": TEST_DATABASE_URL,
        "IMAGE_STORAGE": "local",
        "MEDIA_ROOT": str(tmp_path),
        "ENVIRONMENT": "dev",
    }
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--dry-run"],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "PRUEBA" in result.stdout
    assert "Migradas: 0" in result.stdout


async def test_row_changed_to_the_same_picture_keeps_the_object(
    sessions, source, monkeypatch
):
    # The admin re-uploaded the very same photo: same key, so it must not be deleted.
    original = _png()
    (source / "products" / "p-same.png").write_bytes(original)
    await _add_product(sessions, "p-same", "products/p-same.png")
    storage = InMemoryImageStorage(BASE_URL)
    original_put = storage.put

    async def put_then_admin_uploads_same(key, data, content_type):
        await original_put(key, data, content_type)
        async with sessions() as session:
            row = await session.get(ProductORM, "p-same")
            row.image_key = key
            await session.commit()

    monkeypatch.setattr(storage, "put", put_then_admin_uploads_same)

    report = await migration.migrate(sessions, storage, source, dry_run=False)

    key = (await _row(sessions, "p-same")).image_key
    assert [(e.product_id, e.code) for e in report.errors] == [
        ("p-same", "row_changed")
    ]
    assert await storage.read(key) == normalize_image(original).data


async def test_storage_failure_is_reported_and_the_row_is_untouched(
    sessions, source, monkeypatch
):
    for product_id in ("p-a", "p-b"):
        (source / "products" / f"{product_id}.png").write_bytes(_png())
        await _add_product(sessions, product_id, f"products/{product_id}.png")
    storage = InMemoryImageStorage(BASE_URL)
    original_put = storage.put

    async def flaky_put(key, data, content_type):
        if key.startswith("products/p-a/"):
            raise ImageStorageUnavailable("EndpointConnectionError")
        await original_put(key, data, content_type)

    monkeypatch.setattr(storage, "put", flaky_put)

    report = await migration.migrate(sessions, storage, source, dry_run=False)

    assert [(e.product_id, e.code) for e in report.errors] == [("p-a", "write_failed")]
    assert (await _row(sessions, "p-a")).image_key == "products/p-a.png"
    assert [item.product_id for item in report.migrated] == ["p-b"]


def _webp(width: int, height: int, **save_options) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (90, 160, 210)).save(
        buffer, "WEBP", quality=90, **save_options
    )
    return buffer.getvalue()


def _orientation_exif() -> bytes:
    exif = Image.Exif()
    exif[0x0112] = 1  # Orientation: normal
    return exif.tobytes()


async def _add_normalized_without_placeholder(
    sessions, source, product_id: str
) -> tuple[str, bytes]:
    """A photo uploaded between US-IMG-02 and US-IMG-06: normalized, no placeholder."""
    data = normalize_image(_png()).data
    key = product_image_key(product_id, data, "webp")
    (source / "products" / product_id).mkdir()
    (source / key).write_bytes(data)
    await _add_product(sessions, product_id, key)
    return key, data


async def test_normalized_webp_without_placeholder_only_gets_the_placeholder(
    sessions, source
):
    key, data = await _add_normalized_without_placeholder(sessions, source, "p-n")
    storage = InMemoryImageStorage(BASE_URL)

    report = await migration.migrate(sessions, storage, source, dry_run=False)

    assert report.placeholder_added == ["p-n"]
    assert report.migrated == [] and report.up_to_date == []
    row = await _row(sessions, "p-n")
    assert row.image_key == key
    assert row.image_placeholder == make_blur_placeholder(data)
    assert await storage.read(key) == data
    assert report.exit_code == 0

    again = await migration.migrate(sessions, storage, source, dry_run=False)
    assert again.up_to_date == ["p-n"] and again.placeholder_added == []


async def test_dry_run_lists_the_missing_placeholder_and_writes_nothing(
    sessions, source
):
    key, _ = await _add_normalized_without_placeholder(sessions, source, "p-n")
    storage = InMemoryImageStorage(BASE_URL)

    report = await migration.migrate(sessions, storage, source, dry_run=True)

    assert report.placeholder_added == ["p-n"]
    assert storage.objects == {}
    row = await _row(sessions, "p-n")
    assert (row.image_key, row.image_placeholder) == (key, None)


@pytest.mark.parametrize(
    "raw",
    [
        pytest.param(lambda: _webp(3000, 2000), id="too-large"),
        pytest.param(lambda: _webp(800, 600, exif=_orientation_exif()), id="with-exif"),
    ],
)
async def test_unnormalized_webp_with_a_current_key_is_normalized(
    sessions, source, raw
):
    """US-IMG-01 stored WebP uploads as sent: same key shape, never normalized."""
    original = raw()
    old_key = product_image_key("p-raw", original, "webp")
    (source / "products" / "p-raw").mkdir()
    (source / old_key).write_bytes(original)
    await _add_product(sessions, "p-raw", old_key)
    storage = InMemoryImageStorage(BASE_URL)

    report = await migration.migrate(sessions, storage, source, dry_run=False)

    normalized = normalize_image(original).data
    assert [(m.old_key, m.new_key) for m in report.migrated] == [
        (old_key, product_image_key("p-raw", normalized, "webp"))
    ]
    row = await _row(sessions, "p-raw")
    assert row.image_placeholder == make_blur_placeholder(normalized)


async def test_missing_file_for_a_row_without_placeholder_is_reported(sessions, source):
    data = normalize_image(_png()).data
    await _add_product(sessions, "p-gone", product_image_key("p-gone", data, "webp"))

    report = await migration.migrate(
        sessions, InMemoryImageStorage(BASE_URL), source, dry_run=False
    )

    assert report.missing == ["p-gone"]
    assert (await _row(sessions, "p-gone")).image_placeholder is None


async def test_placeholder_set_meanwhile_is_left_alone(sessions, source, monkeypatch):
    key, _ = await _add_normalized_without_placeholder(sessions, source, "p-n")
    storage = InMemoryImageStorage(BASE_URL)
    original_put = storage.put

    async def put_then_someone_reuploads(k, data, content_type):
        await original_put(k, data, content_type)
        async with sessions() as session:
            row = await session.get(ProductORM, "p-n")
            row.image_placeholder = "data:image/webp;base64,theirs"
            await session.commit()

    monkeypatch.setattr(storage, "put", put_then_someone_reuploads)

    report = await migration.migrate(sessions, storage, source, dry_run=False)

    assert [(e.product_id, e.code) for e in report.errors] == [("p-n", "row_changed")]
    row = await _row(sessions, "p-n")
    assert (row.image_key, row.image_placeholder) == (
        key,
        "data:image/webp;base64,theirs",
    )
    assert key in storage.objects
