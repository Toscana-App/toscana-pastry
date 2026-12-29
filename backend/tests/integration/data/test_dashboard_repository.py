import datetime
import uuid
from decimal import Decimal

import pytest

from data.models import OrderItemORM, OrderORM
from data.repositories.sql_dashboard_repository import SQLDashboardRepository
from domain.dashboard import DashboardPeriod

PERIOD = DashboardPeriod(datetime.date(2026, 5, 1), datetime.date(2026, 5, 31))


def _utc(*args: int) -> datetime.datetime:
    return datetime.datetime(*args, tzinfo=datetime.UTC)


async def _add_order(
    session,
    *,
    when: datetime.datetime,
    items: list[tuple[str, str, int, str]],
) -> None:
    order_id = str(uuid.uuid4())
    session.add(
        OrderORM(
            id=order_id,
            customer_id="customer-1",
            code=f"TP{uuid.uuid4().hex[:6].upper()}",
            status="confirmed",
            date=when,
            payment_method="cash",
            created_at=when,
        )
    )
    await session.flush()
    for index, (product_id, name, quantity, unit_price) in enumerate(items):
        session.add(
            OrderItemORM(
                id=str(uuid.uuid4()),
                order_id=order_id,
                product_id=product_id,
                product_name=name,
                quantity=quantity,
                unit_price=unit_price,
                position=index,
            )
        )
    await session.flush()


@pytest.mark.asyncio
async def test_top_products_merges_a_renamed_product_under_its_latest_name(
    db_session,
):
    await _add_order(
        db_session,
        when=_utc(2026, 5, 2, 15),
        items=[("torta", "Torta", 2, "1000.00"), ("alfajor", "Alfajor", 10, "250.00")],
    )
    await _add_order(
        db_session,
        when=_utc(2026, 5, 10, 15),
        items=[("torta", "Torta de chocolate", 1, "1000.00")],
    )
    await db_session.commit()

    top = await SQLDashboardRepository(db_session).top_products(PERIOD, 1)

    assert len(top) == 1
    assert top[0].product_id == "torta"
    assert top[0].product_name == "Torta de chocolate"
    assert top[0].quantity == 3
    assert top[0].revenue == Decimal("3000.00")


@pytest.mark.asyncio
async def test_top_products_returns_one_row_per_product(db_session):
    await _add_order(
        db_session,
        when=_utc(2026, 5, 2, 15),
        items=[("torta", "Torta", 1, "1000.00")],
    )
    await _add_order(
        db_session,
        when=_utc(2026, 5, 3, 15),
        items=[
            ("torta", "Torta grande", 1, "1000.00"),
            ("alfajor", "Alfajor", 1, "200.00"),
        ],
    )
    await db_session.commit()

    top = await SQLDashboardRepository(db_session).top_products(PERIOD, 5)

    assert [p.product_id for p in top] == ["torta", "alfajor"]
    assert [p.product_name for p in top] == ["Torta grande", "Alfajor"]
