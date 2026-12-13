"""Move product photos uploaded before US-IMG-02 to normalized WebP keys (US-IMG-05).

Usage, from ``backend/``::

    uv run python scripts/migrate_product_images.py --dry-run
    uv run python scripts/migrate_product_images.py

For every product whose ``image_key`` is not yet ``products/<id>/<hash>.webp``
it reads the original from the source folder (``MEDIA_ROOT`` by default),
normalizes it, uploads it to the configured storage (``IMAGE_STORAGE``),
and points the row to the new key with its blur placeholder, one commit per
product. Originals are never deleted. A second run changes nothing. The exit
code is 1 when any product was missing its file or failed.
"""

import argparse
import asyncio
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_SRC = Path(__file__).resolve().parents[1] / "src"
if str(BACKEND_SRC) not in sys.path:
    sys.path.insert(0, str(BACKEND_SRC))

from anyio import to_thread
from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from data.models import ProductORM
from domain.image_normalize import make_blur_placeholder, normalize_image
from domain.image_storage import (
    ImageStorage,
    product_image_key,
    validate_storage_key,
)
from domain.image_validation import ImageValidationError

# What every upload stores since US-IMG-02; anything else gets migrated.
_CURRENT_KEY = re.compile(r"^products/(?P<id>[^/]+)/[0-9a-f]{16}\.webp$")
# Local disk, Garage (boto3) or the DB being down: report it and go on.
_WRITE_ERRORS = (OSError, BotoCoreError, ClientError, SQLAlchemyError)
EXIT_OK = 0
EXIT_WITH_PROBLEMS = 1


@dataclass(frozen=True)
class Migrated:
    product_id: str
    old_key: str
    new_key: str


@dataclass(frozen=True)
class Failed:
    product_id: str
    code: str
    detail: str


@dataclass
class MigrationReport:
    dry_run: bool
    migrated: list[Migrated] = field(default_factory=list)
    up_to_date: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    errors: list[Failed] = field(default_factory=list)

    @property
    def exit_code(self) -> int:
        return EXIT_WITH_PROBLEMS if self.missing or self.errors else EXIT_OK


def is_current_key(product_id: str, key: str) -> bool:
    match = _CURRENT_KEY.match(key)
    return match is not None and match.group("id") == product_id


def _normalize_with_placeholder(data: bytes) -> tuple[bytes, str]:
    image = normalize_image(data)
    return image.data, make_blur_placeholder(image.data)


async def migrate(
    sessions: async_sessionmaker[AsyncSession],
    storage: ImageStorage,
    source: Path,
    *,
    dry_run: bool,
) -> MigrationReport:
    report = MigrationReport(dry_run=dry_run)
    async with sessions() as session:
        rows = (
            await session.execute(
                select(ProductORM.id, ProductORM.image_key)
                .where(ProductORM.image_key.is_not(None))
                .order_by(ProductORM.id)
            )
        ).all()
    for product_id, old_key in rows:
        if is_current_key(product_id, old_key):
            report.up_to_date.append(product_id)
            continue
        await _migrate_one(sessions, storage, source, product_id, old_key, report)
    return report


async def _migrate_one(
    sessions: async_sessionmaker[AsyncSession],
    storage: ImageStorage,
    source: Path,
    product_id: str,
    old_key: str,
    report: MigrationReport,
) -> None:
    try:
        path = source.joinpath(*validate_storage_key(old_key).split("/"))
    except ValueError:
        report.errors.append(
            Failed(product_id, "invalid_key", "La clave guardada no es una ruta válida")
        )
        return
    if not await to_thread.run_sync(path.is_file):
        report.missing.append(product_id)
        return
    try:
        original = await to_thread.run_sync(path.read_bytes)
        data, placeholder = await to_thread.run_sync(
            _normalize_with_placeholder, original
        )
    except ImageValidationError as error:
        report.errors.append(Failed(product_id, error.code, error.detail))
        return
    except OSError as error:
        report.errors.append(Failed(product_id, "read_failed", str(error)))
        return

    new_key = product_image_key(product_id, data, "webp")
    if report.dry_run:
        report.migrated.append(Migrated(product_id, old_key, new_key))
        return
    try:
        await storage.put(new_key, data, "image/webp")
        changed = await _point_row_to(
            sessions, product_id, old_key, new_key, placeholder
        )
    except _WRITE_ERRORS as error:
        report.errors.append(
            Failed(product_id, "write_failed", f"{type(error).__name__}: {error}")
        )
        return
    if not changed:
        # Someone uploaded a new photo meanwhile: theirs wins. Ours is an
        # orphan, unless they uploaded the very same picture (same key).
        await _delete_orphan(sessions, storage, product_id, new_key)
        report.errors.append(
            Failed(
                product_id, "row_changed", "La foto cambió mientras corría el script"
            )
        )
        return
    report.migrated.append(Migrated(product_id, old_key, new_key))


async def _point_row_to(
    sessions: async_sessionmaker[AsyncSession],
    product_id: str,
    old_key: str,
    new_key: str,
    placeholder: str,
) -> bool:
    async with sessions() as session:
        result = await session.execute(
            update(ProductORM)
            .where(ProductORM.id == product_id, ProductORM.image_key == old_key)
            .values(image_key=new_key, image_placeholder=placeholder)
        )
        await session.commit()
    return result.rowcount == 1


async def _delete_orphan(
    sessions: async_sessionmaker[AsyncSession],
    storage: ImageStorage,
    product_id: str,
    key: str,
) -> None:
    async with sessions() as session:
        current = await session.scalar(
            select(ProductORM.image_key).where(ProductORM.id == product_id)
        )
    if current == key:
        return
    try:
        await storage.delete(key)
    except (OSError, BotoCoreError, ClientError) as error:  # best effort
        print(f"No se pudo borrar {key}: {type(error).__name__}", file=sys.stderr)


def format_report(report: MigrationReport) -> str:
    title = "PRUEBA (--dry-run): no se escribió nada" if report.dry_run else "Migración"
    verb = "se migraría" if report.dry_run else "migrada"
    lines = [title, f"Migradas: {len(report.migrated)}"]
    lines += [
        f"  {m.product_id}: {m.old_key} -> {m.new_key} ({verb})"
        for m in report.migrated
    ]
    lines.append(f"Ya al día: {len(report.up_to_date)}")
    lines += [f"  {product_id}" for product_id in report.up_to_date]
    lines.append(f"Sin archivo: {len(report.missing)}")
    lines += [f"  {product_id}" for product_id in report.missing]
    lines.append(f"Con error: {len(report.errors)}")
    lines += [f"  {e.product_id}: {e.code} ({e.detail})" for e in report.errors]
    lines.append("Los originales no se tocaron.")
    return "\n".join(lines)


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="solo informa: no escribe en el storage ni en la DB",
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=None,
        help="carpeta con las fotos originales (por defecto MEDIA_ROOT)",
    )
    return parser.parse_args(argv)


async def _run(args: argparse.Namespace) -> int:
    # Imported here so --help works without a configured environment.
    from api.v1.products.dependencies import get_image_storage
    from core.config import settings, validate_startup
    from data.db import DATABASE_URL, build_engine

    validate_startup()
    engine = build_engine(DATABASE_URL)
    try:
        sessions = async_sessionmaker(
            engine, expire_on_commit=False, class_=AsyncSession
        )
        source = args.source or Path(settings.MEDIA_ROOT)
        report = await migrate(
            sessions, get_image_storage(), source, dry_run=args.dry_run
        )
    finally:
        await engine.dispose()
    print(format_report(report))
    return report.exit_code


def main(argv: list[str] | None = None) -> int:
    return asyncio.run(_run(_parse_args(sys.argv[1:] if argv is None else argv)))


if __name__ == "__main__":
    sys.exit(main())
