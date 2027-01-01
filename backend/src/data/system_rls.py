"""RLS context of the background tasks that run with no user (migration 0034).

The payment-expiry sweep and the order email dispatcher own their sessions:
they set `app.current_role = 'system'` and reset it afterwards, the same
reset the request path runs in data.db.get_db, so a pooled connection never
leaks the `system` context.
"""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

_SYSTEM_RLS_CONTEXT = text(
    "SELECT set_config('app.current_user_id', '', false),"
    " set_config('app.current_role', 'system', false),"
    " set_config('app.webhook_order_id', '', false)"
)

_RLS_RESET = text(
    "SELECT set_config('app.current_user_id', '', false),"
    " set_config('app.current_role', '', false),"
    " set_config('app.webhook_order_id', '', false)"
)


def is_postgres(session: AsyncSession) -> bool:
    bind = getattr(session, "bind", None)
    return bind is not None and bind.dialect.name == "postgresql"


async def enter_system_rls(session: AsyncSession) -> None:
    if is_postgres(session):
        await session.execute(_SYSTEM_RLS_CONTEXT)


async def reset_rls(session: AsyncSession) -> None:
    if not is_postgres(session):
        return
    try:
        await session.execute(_RLS_RESET)
        await session.commit()
    except Exception:  # noqa: BLE001 - cleanup must never mask the original error
        await session.invalidate()
