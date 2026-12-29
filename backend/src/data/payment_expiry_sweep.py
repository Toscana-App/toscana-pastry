"""Periodic payment-expiry sweep (odd/tasks/payment-expiry-sweep.md — T3/T4).

One fresh session per run with the RLS `system` context (migration 0034).
The repository only reads candidates by state; the domain decides expiry
(`is_payment_expired` through the shared `ExpirePendingPayment` use case) and
the transition is applied under the optimistic guard (`rowcount == 1`), so
two runs — or a sweep plus a simultaneous customer return — expire once.
"""

import asyncio
import datetime
import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from core.config import Settings
from data.db import AsyncSessionLocal
from data.repositories.sql_order_repository import SQLOrderRepository
from domain.order import OrderStatus
from domain.use_cases.expire_pending_payment import ExpirePendingPayment

logger = logging.getLogger(__name__)

_SYSTEM_RLS_CONTEXT = text(
    "SELECT set_config('app.current_user_id', '', false),"
    " set_config('app.current_role', 'system', false),"
    " set_config('app.webhook_order_id', '', false)"
)

# Same reset the request path runs in data.db.get_db: the sweep owns its
# session, and a pooled connection must not leak the `system` context.
_RLS_RESET = text(
    "SELECT set_config('app.current_user_id', '', false),"
    " set_config('app.current_role', '', false),"
    " set_config('app.webhook_order_id', '', false)"
)


async def run_payment_expiry_sweep(
    now: datetime.datetime | None = None,
    session_factory: async_sessionmaker | None = None,
) -> int:
    """One sweep run: expires every candidate past 24 h; returns the count."""
    if now is None:
        now = datetime.datetime.now(datetime.UTC)
    factory = session_factory if session_factory is not None else AsyncSessionLocal
    async with factory() as session:
        try:
            if _is_postgres(session):
                await session.execute(_SYSTEM_RLS_CONTEXT)
            repo = SQLOrderRepository(session)
            use_case = ExpirePendingPayment(repo)
            expired = 0
            for order in await repo.list_payment_expiry_candidates():
                result = await use_case.execute(order, now)
                if result.status is not OrderStatus.NEW:
                    expired += 1
            logger.info("payment-expiry-sweep: %d orders expired", expired)
            return expired
        except Exception:
            await session.rollback()
            raise
        finally:
            await _reset_rls(session)


async def payment_expiry_sweep_loop(interval_seconds: int) -> None:
    """Lifespan task: run the sweep immediately, then every interval."""
    while True:
        try:
            await run_payment_expiry_sweep()
        except Exception:
            logger.exception("payment-expiry-sweep run failed")
        await asyncio.sleep(interval_seconds)


def start_payment_expiry_sweep(settings: Settings) -> asyncio.Task | None:
    """Start the sweep task when the config switch is on; None otherwise."""
    if not settings.PAYMENT_EXPIRY_SWEEP_ENABLED:
        return None
    return asyncio.create_task(
        payment_expiry_sweep_loop(settings.PAYMENT_EXPIRY_SWEEP_INTERVAL_SECONDS)
    )


def _is_postgres(session: AsyncSession) -> bool:
    bind = getattr(session, "bind", None)
    return bind is not None and bind.dialect.name == "postgresql"


async def _reset_rls(session: AsyncSession) -> None:
    if not _is_postgres(session):
        return
    try:
        await session.execute(_RLS_RESET)
        await session.commit()
    except Exception:  # noqa: BLE001 - cleanup must never mask the original error
        await session.invalidate()
