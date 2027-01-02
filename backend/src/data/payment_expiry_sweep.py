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

from sqlalchemy.ext.asyncio import async_sessionmaker

from core.config import Settings
from data.db import AsyncSessionLocal
from data.repositories.sql_order_repository import SQLOrderRepository
from data.system_rls import enter_system_rls, reset_rls
from domain.order import OrderStatus
from domain.use_cases.expire_pending_payment import ExpirePendingPayment

logger = logging.getLogger(__name__)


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
            await enter_system_rls(session)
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
            await reset_rls(session)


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
