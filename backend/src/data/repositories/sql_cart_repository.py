import datetime
import logging
from typing import NamedTuple, cast

from sqlalchemy import delete, func, select
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from data.models import CartItemORM, CartORM
from domain.cart import CART_TTL_DAYS, MAX_QTY

logger = logging.getLogger(__name__)


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC)


class CartLineRow(NamedTuple):
    """A stored cart line: one per (product, variant) for each user."""

    line_id: str
    product_id: str
    variant_id: str | None
    qty: int


def _row(orm: CartItemORM) -> CartLineRow:
    return CartLineRow(orm.id, orm.product_id, orm.variant_id, orm.qty)


class SQLCartRepository:
    """Cart lines keyed by (user, product, variant). No method commits:
    the router decides when the transaction ends."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_state(self, user_id: str) -> tuple[list[CartLineRow], str | None]:
        cutoff = _now() - datetime.timedelta(days=CART_TTL_DAYS)
        pruned = cast(
            "CursorResult",
            await self.session.execute(
                delete(CartItemORM).where(
                    CartItemORM.user_id == user_id,
                    CartItemORM.updated_at < cutoff,
                )
            ),
        )
        if pruned.rowcount:
            logger.info(
                "Cart TTL: pruned %d stale lines for user %s",
                pruned.rowcount,
                user_id,
            )
            remaining = await self.count_items(user_id)
            if remaining == 0:
                cart = await self.session.get(CartORM, user_id)
                if cart is not None and cart.coupon_code is not None:
                    cart.coupon_code = None
            await self.session.commit()
        cart = await self.session.get(CartORM, user_id)
        coupon_code = cart.coupon_code if cart is not None else None
        result = await self.session.execute(
            select(CartItemORM)
            .where(CartItemORM.user_id == user_id)
            .order_by(CartItemORM.created_at, CartItemORM.id)
        )
        lines = [_row(orm) for orm in result.scalars().all()]
        return lines, coupon_code

    async def count_items(self, user_id: str) -> int:
        result = await self.session.execute(
            select(func.count())
            .select_from(CartItemORM)
            .where(CartItemORM.user_id == user_id)
        )
        return int(result.scalar_one())

    async def _find(
        self, user_id: str, product_id: str, variant_id: str | None
    ) -> CartItemORM | None:
        variant_match = (
            CartItemORM.variant_id.is_(None)
            if variant_id is None
            else CartItemORM.variant_id == variant_id
        )
        result = await self.session.execute(
            select(CartItemORM).where(
                CartItemORM.user_id == user_id,
                CartItemORM.product_id == product_id,
                variant_match,
            )
        )
        return result.scalars().first()

    async def get_line(
        self, user_id: str, product_id: str, variant_id: str | None
    ) -> CartLineRow | None:
        orm = await self._find(user_id, product_id, variant_id)
        return _row(orm) if orm is not None else None

    async def set_qty(
        self, user_id: str, product_id: str, variant_id: str | None, qty: int
    ) -> None:
        """Creates the line or replaces its quantity."""
        orm = await self._find(user_id, product_id, variant_id)
        if orm is not None:
            orm.qty = qty
            orm.updated_at = _now()
        else:
            self.session.add(
                CartItemORM(
                    user_id=user_id,
                    product_id=product_id,
                    variant_id=variant_id,
                    qty=qty,
                    updated_at=_now(),
                )
            )
        await self._touch_cart(user_id)
        await self.session.flush()

    async def add_qty(
        self, user_id: str, product_id: str, variant_id: str | None, qty: int
    ) -> int:
        """Adds to the line (creating it), capped at MAX_QTY. Returns the new qty."""
        orm = await self._find(user_id, product_id, variant_id)
        current = orm.qty if orm is not None else 0
        new_qty = min(current + qty, MAX_QTY)
        await self.set_qty(user_id, product_id, variant_id, new_qty)
        return new_qty

    async def remove_line(self, user_id: str, line_id: str) -> bool:
        """Deletes one line of this user; False if it does not exist or is not theirs."""
        result = await self.session.execute(
            select(CartItemORM).where(
                CartItemORM.user_id == user_id,
                CartItemORM.id == line_id,
            )
        )
        orm = result.scalars().first()
        if orm is None:
            return False
        await self.session.delete(orm)
        await self.session.flush()
        if await self.count_items(user_id) == 0:
            await self.clear_coupon(user_id)
        await self._touch_cart(user_id)
        return True

    async def delete_lines(self, user_id: str, product_ids: list[str]) -> int:
        """Elimina las lineas de esos productos, de cualquier sabor. Devuelve cuantas.

        No hace commit: el caller decide cuando confirmar la transaccion.
        """
        if not product_ids:
            return 0
        result = cast(
            "CursorResult",
            await self.session.execute(
                delete(CartItemORM).where(
                    CartItemORM.user_id == user_id,
                    CartItemORM.product_id.in_(product_ids),
                )
            ),
        )
        return result.rowcount or 0

    async def set_coupon_code(self, user_id: str, code: str) -> None:
        await self._touch_cart(user_id)
        cart = await self.session.get(CartORM, user_id)
        if cart is None:
            raise RuntimeError("cart row missing after touch")
        cart.coupon_code = code

    async def clear_coupon(self, user_id: str) -> None:
        cart = await self.session.get(CartORM, user_id)
        if cart is not None:
            cart.coupon_code = None
            await self._touch_cart(user_id)

    async def commit(self) -> None:
        await self.session.commit()

    async def _touch_cart(self, user_id: str) -> None:
        cart = await self.session.get(CartORM, user_id)
        if cart is None:
            self.session.add(CartORM(user_id=user_id))
            await self.session.flush()
