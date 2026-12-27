import datetime

from domain.order import Order, is_payment_expired
from domain.repositories import PaymentExpiryStore


class ExpirePendingPayment:
    """S3 — shared payment-expiry use case (odd/tasks/payment-expiry-sweep.md).

    The only expiry decision lives in the domain (`is_payment_expired`):
    Mercado Pago orders that are `new`, unpaid and `pending` for 24 h or more.
    The store only applies the transition under its optimistic guard
    (`rowcount == 1`), so two runs — or a sweep plus a simultaneous customer
    return — expire once and release the coupon exactly once.

    Both callers share this use case: `_expire_if_due` (customer return via
    POST/GET /orders/{id}/payment) and the periodic sweep.
    """

    def __init__(self, store: PaymentExpiryStore):
        self._store = store

    async def execute(self, order: Order, now: datetime.datetime) -> Order:
        if not is_payment_expired(order, now):
            return order
        if await self._store.expire_pending_payment(order.id):
            return await self._store.get(order.id) or order
        return order
