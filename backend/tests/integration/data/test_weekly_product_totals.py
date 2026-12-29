"""US-SAB-05: weekly units per product + flavor, grouped by the database (Postgres)."""

import datetime

import pytest_asyncio

from data.models import CustomerORM
from data.repositories.sql_order_repository import SQLOrderRepository
from domain.orders import Order, OrderItem, OrderItemSnapshot

MONDAY = datetime.date(2030, 1, 7)
ACTIVE = ("confirmed", "preparing", "pending_delivery", "delivered")


@pytest_asyncio.fixture
async def repo(db_session):
    db_session.add(
        CustomerORM(
            id="c1",
            name="Ana",
            phone="351000",
            name_norm="ana",
            phone_norm="351000",
            created_at=datetime.datetime.now(datetime.UTC),
        )
    )
    await db_session.commit()
    return SQLOrderRepository(db_session)


def _item(product_id: str, name: str, qty: int, variant: tuple[str, str] | None = None):
    return OrderItem(
        product_id=product_id,
        product_name=name,
        qty=qty,
        portions=1,
        variant_id=variant[0] if variant else None,
        variant_name=variant[1] if variant else None,
    )


async def _order(repo, status: str, date: datetime.date, *items: OrderItem) -> None:
    await repo.create_full(
        Order(
            customer_id="c1",
            customer_name="Ana",
            customer_phone="351000",
            date=date,
            status=status,
            items=items,
            snapshots={item.safe_id: OrderItemSnapshot() for item in items},
        )
    )


async def test_groups_by_product_and_flavor(repo):
    choco = ("v-choco", "Chocolate")
    await _order(
        repo,
        "confirmed",
        MONDAY,
        _item("budin", "Budín", 2, choco),
        _item("budin", "Budín", 1, ("v-vainilla", "Vainilla")),
    )
    await _order(
        repo,
        "delivered",
        MONDAY + datetime.timedelta(days=6),
        _item("budin", "Budín", 3, choco),
        _item("budin", "Budín", 4),
    )
    await _order(repo, "cancelled", MONDAY, _item("budin", "Budín", 10, choco))
    await _order(repo, "new", MONDAY, _item("budin", "Budín", 10, choco))
    await _order(
        repo,
        "confirmed",
        MONDAY + datetime.timedelta(days=7),
        _item("budin", "Budín", 9, choco),
    )

    totals = await repo.weekly_product_totals(
        MONDAY, MONDAY + datetime.timedelta(days=6), ACTIVE
    )

    assert [(t.display_name, t.qty, t.orders) for t in totals] == [
        ("Budín", 4, 1),
        ("Budín · Chocolate", 5, 2),
        ("Budín · Vainilla", 1, 1),
    ]


async def test_empty_week(repo):
    assert await repo.weekly_product_totals(MONDAY, MONDAY, ACTIVE) == []
