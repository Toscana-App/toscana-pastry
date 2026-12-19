"""Build the database schema on a new database (US-SEC-02).

In prod the API connects as toscana_app, which can't create tables, so a new
database gets its schema once from this script, connected as the database
owner (DATABASE_URL pointing to the owner, not to toscana_app). It is safe to
run again: existing tables are left as they are.

Order on a new database:
1. `uv run python scripts/init_schema.py` with DATABASE_URL = owner.
2. As superuser: migrations 0018, 0026 and 0027 (role toscana_app and RLS).
3. Deploy runbook: password of toscana_app from a secret, then DATABASE_URL of
   the API pointing to toscana_app.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))


async def _run() -> int:
    # Imported here so --help works without a configured environment.
    from core.config import settings
    from data.db import build_engine, init_db
    from data.models import Base

    engine = build_engine(settings.database_url)
    try:
        await init_db(Base, bind=engine)
    finally:
        await engine.dispose()
    print(f"Esquema listo: {len(Base.metadata.tables)} tablas.")
    return 0


def main(argv: "list[str] | None" = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    return asyncio.run(_run())


if __name__ == "__main__":
    sys.exit(main())
