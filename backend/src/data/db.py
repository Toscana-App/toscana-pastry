from typing import Any

from sqlalchemy import event, text
from sqlalchemy.engine import ExceptionContext
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from core.config import Settings, settings

# SQLSTATE Postgres raises when it cancels a statement (statement_timeout).
_QUERY_CANCELED_SQLSTATE = "57014"


class DatabaseQueryTimeoutError(Exception):
    """A database statement ran longer than the configured statement timeout."""


class UnsafeDatabaseRoleError(RuntimeError):
    """The API is connected with a role that skips Row Level Security."""


class SchemaNotReadyError(RuntimeError):
    """The database has no tables yet (or some are missing)."""


# One-off command that builds the schema on a new database, run as its owner.
SCHEMA_BOOTSTRAP_COMMAND = "uv run python scripts/init_schema.py"

_TABLES_IN_CURRENT_SCHEMA = text(
    "SELECT c.relname FROM pg_class c"
    " JOIN pg_namespace n ON n.oid = c.relnamespace"
    " WHERE n.nspname = current_schema() AND c.relkind IN ('r', 'p')"
)


_CURRENT_ROLE_ATTRIBUTES = text(
    "SELECT current_user, rolsuper, rolbypassrls FROM pg_roles"
    " WHERE rolname = current_user"
)


def db_connect_args(statement_timeout_ms: int) -> dict[str, Any]:
    """asyncpg connect args that make Postgres cancel slow statements."""
    return {"server_settings": {"statement_timeout": str(statement_timeout_ms)}}


def translate_query_timeout(context: ExceptionContext) -> BaseException | None:
    """Turn a Postgres statement cancellation into DatabaseQueryTimeoutError."""
    sqlstate = getattr(context.original_exception, "sqlstate", None)
    if sqlstate == _QUERY_CANCELED_SQLSTATE:
        return DatabaseQueryTimeoutError(str(context.original_exception))
    return None


def build_engine(
    url: str,
    statement_timeout_ms: int = settings.DB_STATEMENT_TIMEOUT_MS,
    **kwargs: Any,
) -> AsyncEngine:
    """Create an async engine whose every statement is bounded by a timeout."""
    new_engine = create_async_engine(
        url, connect_args=db_connect_args(statement_timeout_ms), **kwargs
    )
    event.listen(new_engine.sync_engine, "handle_error", translate_query_timeout)
    return new_engine


def build_app_engine(current: Settings = settings) -> AsyncEngine:
    """The API's engine: URL and SQL echo come from Settings (echo off by default)."""
    return build_engine(current.database_url, echo=current.DB_ECHO)


engine = build_app_engine()


async def assert_restricted_role(bind: AsyncEngine) -> None:
    """Refuse to run as a superuser or BYPASSRLS role: RLS would not apply."""
    async with bind.connect() as conn:
        row = (await conn.execute(_CURRENT_ROLE_ATTRIBUTES)).one()
    role, is_superuser, bypasses_rls = row
    if is_superuser:
        raise UnsafeDatabaseRoleError(
            f"Database role {role!r} is a superuser; connect as toscana_app"
        )
    if bypasses_rls:
        raise UnsafeDatabaseRoleError(
            f"Database role {role!r} has BYPASSRLS; connect as toscana_app"
        )


_ACCENT_FOLD_DDL = (
    "CREATE EXTENSION IF NOT EXISTS unaccent",
    """
    CREATE OR REPLACE FUNCTION accent_fold(text) RETURNS text
    LANGUAGE sql IMMUTABLE PARALLEL SAFE
    AS $$ SELECT lower(public.unaccent('public.unaccent', $1)) $$
    """,
)


async def init_db(base, bind=engine) -> None:
    async with bind.begin() as conn:
        for statement in _ACCENT_FOLD_DDL:
            await conn.execute(text(statement))
        await conn.run_sync(base.metadata.create_all)


async def assert_schema_ready(base, bind=engine) -> None:
    """Refuse to start when the tables the models need don't exist.

    In prod the API can't create them (its role has no CREATE): a new database
    is built once with SCHEMA_BOOTSTRAP_COMMAND, connected as the owner.
    """
    async with bind.connect() as conn:
        existing = set((await conn.execute(_TABLES_IN_CURRENT_SCHEMA)).scalars())
    missing = sorted(set(base.metadata.tables) - existing)
    if missing:
        shown = ", ".join(missing[:5])
        raise SchemaNotReadyError(
            f"Database schema not ready: {len(missing)} tables missing ({shown}). "
            f"Build it once as the database owner with `{SCHEMA_BOOTSTRAP_COMMAND}`, "
            "then apply the role and RLS migrations (0018, 0026, 0027)."
        )


AsyncSessionLocal = async_sessionmaker(
    engine, expire_on_commit=False, class_=AsyncSession
)

_RLS_RESET = (
    "SELECT set_config('app.current_user_id', '', false),"
    " set_config('app.current_role', '', false),"
    " set_config('app.webhook_order_id', '', false)"
)


async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            # A failed request must not commit its partial writes; the RLS
            # reset below runs (and commits) in its own transaction.
            await session.rollback()
            raise
        finally:
            bind = getattr(session, "bind", None)
            if bind is not None and bind.dialect.name == "postgresql":
                try:
                    await session.execute(text(_RLS_RESET))
                    await session.commit()
                except Exception:  # noqa: BLE001 - cleanup must never mask the original error
                    await session.invalidate()
