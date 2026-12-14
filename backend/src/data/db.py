import os
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.engine import ExceptionContext
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from core.config import settings

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:password@localhost:5432/toscana_db",
)

# SQLSTATE Postgres raises when it cancels a statement (statement_timeout).
_QUERY_CANCELED_SQLSTATE = "57014"


class DatabaseQueryTimeoutError(Exception):
    """A database statement ran longer than the configured statement timeout."""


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


engine = build_engine(DATABASE_URL, echo=True)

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


AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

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
                except Exception:
                    await session.invalidate()
