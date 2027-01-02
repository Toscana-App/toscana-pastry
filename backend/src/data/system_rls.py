"""RLS context of the background tasks that run with no user (migration 0034).

The payment-expiry sweep and the order email dispatcher own their sessions
and commit many times in one run. After a commit the session may take
another pooled connection, so the `system` context is set per transaction:
an ``after_begin`` hook runs ``set_config(..., true)`` at the start of each
one, and the value ends with it. Nothing goes back to the pool with it
(review of #268).
"""

from typing import Any

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession

_SYSTEM_RLS_CONTEXT = text(
    "SELECT set_config('app.current_user_id', '', true),"
    " set_config('app.current_role', 'system', true),"
    " set_config('app.webhook_order_id', '', true)"
)

# Same reset the request path runs in data.db.get_db, for a connection that
# a session-level set_config (the request path) may have left behind.
_RLS_RESET = text(
    "SELECT set_config('app.current_user_id', '', false),"
    " set_config('app.current_role', '', false),"
    " set_config('app.webhook_order_id', '', false)"
)

_HOOK_KEY = "system_rls_hook"


def is_postgres(session: AsyncSession) -> bool:
    bind = getattr(session, "bind", None)
    return bind is not None and bind.dialect.name == "postgresql"


def _set_system_context(session: Any, transaction: Any, connection: Any) -> None:
    connection.execute(_SYSTEM_RLS_CONTEXT)


async def enter_system_rls(session: AsyncSession) -> None:
    """Run every transaction of ``session`` as `system`, from the current one on."""
    if not is_postgres(session) or session.info.get(_HOOK_KEY):
        return
    event.listen(session.sync_session, "after_begin", _set_system_context)
    session.info[_HOOK_KEY] = True
    if session.in_transaction():
        # This transaction began before the hook existed.
        await session.execute(_SYSTEM_RLS_CONTEXT)


async def reset_rls(session: AsyncSession) -> None:
    """Stop the `system` context and clear any session-level one."""
    if not is_postgres(session):
        return
    if session.info.pop(_HOOK_KEY, False):
        event.remove(session.sync_session, "after_begin", _set_system_context)
    try:
        await session.rollback()
        await session.execute(_RLS_RESET)
        await session.commit()
    except Exception:  # noqa: BLE001 - cleanup must never mask the original error
        await session.invalidate()
