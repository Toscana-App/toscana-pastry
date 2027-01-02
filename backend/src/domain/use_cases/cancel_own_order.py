"""US-CAN-01 T1: the customer cancels an order still `new`, or asks to.

One commit, under the order's lock. Without a payment the order goes to
`cancelled` (the stock never moved: it is deducted on confirm). With a payment
(`Order.counts_as_paid_for_cancellation`) it stays `new` as a request that
Toscana accepts or dismisses.
"""

import dataclasses
import datetime

from domain.cancellation import (
    CancelledBy,
    CancelOutcome,
    CancelResult,
    OrderNotCancellableError,
    validate_cancel_reason,
)
from domain.order import Order as PortalOrder
from domain.order_notifications import event_for_cancellation
from domain.order_states import OrderStatus, transition
from domain.repositories import OrderCancellationStore


class OwnOrderNotFoundError(LookupError):
    """The order does not exist or belongs to someone else (404, no probing)."""


class CancelOwnOrder:
    def __init__(self, store: OrderCancellationStore) -> None:
        self._store = store

    async def execute(
        self,
        order_id: str,
        *,
        customer_id: str,
        reason: str | None,
        note: str | None,
        now: datetime.datetime,
    ) -> CancelResult:
        store = self._store
        reason, note = validate_cancel_reason(reason, note)
        try:
            order = await store.lock_order(order_id)
            if order is None or order.customer_id != customer_id:
                raise OwnOrderNotFoundError(order_id)
            already = self._already_done(order)
            if already is not None:
                await store.rollback()  # nothing to write; release the lock
                return CancelResult(order=order, outcome=already)
            if order.status != OrderStatus.NEW:
                raise OrderNotCancellableError(
                    str(order.status),
                    str(order.cancelled_by) if order.cancelled_by else None,
                )

            if order.counts_as_paid_for_cancellation():
                await store.mark_cancel_requested(
                    order.id, reason=reason, note=note, actor_id=customer_id, at=now
                )
                result = CancelResult(
                    order=dataclasses.replace(
                        order,
                        cancel_requested_at=now,
                        cancel_reason=reason,
                        cancel_note=note,
                    ),
                    outcome=CancelOutcome.REQUESTED,
                )
            else:
                status = transition(order.status, OrderStatus.CANCELLED)
                await store.mark_cancelled(
                    order.id,
                    by=CancelledBy.CUSTOMER,
                    previous_status=order.status,
                    reason=reason,
                    note=note,
                    actor_id=customer_id,
                    at=now,
                )
                await store.enqueue_notification(
                    order.id,
                    event_for_cancellation(CancelledBy.CUSTOMER),
                    at=now,
                )
                result = CancelResult(
                    order=dataclasses.replace(
                        order,
                        status=status,
                        cancelled_by=CancelledBy.CUSTOMER,
                        cancel_reason=reason,
                        cancel_note=note,
                    ),
                    outcome=CancelOutcome.CANCELLED,
                )
            await store.commit()
            return result
        except Exception:
            await store.rollback()
            raise

    @staticmethod
    def _already_done(order: PortalOrder) -> CancelOutcome | None:
        """A double click or a second tab: answer the first result again."""
        if (
            order.status == OrderStatus.CANCELLED
            and order.cancelled_by == CancelledBy.CUSTOMER
        ):
            return CancelOutcome.CANCELLED
        if order.status == OrderStatus.NEW and order.cancel_requested_at is not None:
            return CancelOutcome.REQUESTED
        return None
