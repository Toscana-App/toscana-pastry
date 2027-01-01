import dataclasses
import datetime

from domain.cancellation import CancelledBy, CancelRequestPendingError
from domain.delivery import revocation_reason
from domain.order_notifications import event_for_cancellation, event_for_status
from domain.order_states import (
    InvalidStatusTransitionError,
    OrderStatus,
    transition,
)
from domain.orders import InsufficientOrderStockError, Order
from domain.repositories import DeliveryLinkRepository, OrderTransitionStore
from domain.use_cases.order_stock_effects import deduct_order_stock, restore_order_stock


class TransitionOrderStatus:
    """O1 — Transicion de estado de pedido (solo revalida la maquina bajo lock)."""

    def __init__(
        self, store: OrderTransitionStore, delivery_links: DeliveryLinkRepository
    ) -> None:
        self._store = store
        self._delivery_links = delivery_links

    async def execute(
        self, order_id: str, target: str, *, actor_id: str | None = None
    ) -> Order:
        store = self._store
        try:
            order = await store.lock_order(order_id)
            if order is None:
                raise InvalidStatusTransitionError("inexistente", target)
            resolved = transition(order.status, target)
            if order.cancel_requested_at is not None and resolved != (
                OrderStatus.CANCELLED
            ):
                # US-CAN-01 decision 6: accept or dismiss the request first.
                raise CancelRequestPendingError()

            if resolved == OrderStatus.CONFIRMED:
                await deduct_order_stock(order, store)
            elif resolved == OrderStatus.CANCELLED and order.status != OrderStatus.NEW:
                # new -> cancelled no tuvo efecto de stock (O5/S4): el stock
                # se descuenta recien al confirmar.
                await restore_order_stock(order, store)

            await store.set_status(order.id, resolved)
            now = datetime.datetime.now(datetime.UTC)
            if resolved == OrderStatus.CANCELLED:
                # US-CAN-01: who cancelled, the coupon use back and an event.
                await store.mark_cancelled(
                    order.id,
                    by=CancelledBy.ADMIN,
                    previous_status=order.status,
                    reason=None,
                    note=None,
                    actor_id=actor_id,
                    at=now,
                )
                event = event_for_cancellation(CancelledBy.ADMIN)
            else:
                event = event_for_status(resolved, delivery_mode=order.delivery_mode)
            if event is not None:
                # US-MAIL-01: the mail is queued in the same commit.
                await store.enqueue_notification(order.id, event, at=now)
            reason = revocation_reason(resolved)
            if reason is not None:
                await self._delivery_links.revoke_active(order.id, reason)
            await store.commit()
            return dataclasses.replace(order, status=resolved)
        except (
            InsufficientOrderStockError,
            InvalidStatusTransitionError,
            CancelRequestPendingError,
        ):
            await store.rollback()
            raise
        except Exception:
            await store.rollback()
            raise
