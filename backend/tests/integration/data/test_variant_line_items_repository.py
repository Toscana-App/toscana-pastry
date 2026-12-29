"""US-SAB-06: order and budget items keep their flavor through both repositories."""

import datetime
import json
import uuid
from decimal import Decimal

import pytest_asyncio
from sqlalchemy import select

from data.models import BudgetVersionORM, CustomerORM, OrderItemORM
from data.repositories.sql_budget_repository import SQLBudgetRepository
from data.repositories.sql_order_repository import SQLOrderRepository
from domain.budgets import Budget, BudgetItem
from domain.order import Order, OrderItem, PaymentMethod
from domain.orders import Order as P6Order
from domain.orders import OrderItem as P6OrderItem
from domain.orders import OrderItemSnapshot

CUSTOMER_ID = "customer-1"


@pytest_asyncio.fixture
async def customer(db_session):
    db_session.add(
        CustomerORM(
            id=CUSTOMER_ID,
            name="María",
            phone="351000",
            name_norm="maria",
            phone_norm="351000",
            created_at=datetime.datetime.now(datetime.UTC),
        )
    )
    await db_session.commit()


def _portal_order(**item_fields) -> Order:
    return Order(
        customer_id=str(uuid.uuid4()),
        date=datetime.datetime.now(datetime.UTC),
        items=[
            OrderItem(
                product_id="budin",
                product_name="Budín",
                quantity=2,
                unit_price=Decimal(1000),
                **item_fields,
            )
        ],
        payment_method=PaymentMethod.CASH,
    )


def _admin_order(*items: P6OrderItem) -> P6Order:
    return P6Order(
        customer_id=CUSTOMER_ID,
        customer_name="María",
        customer_phone="351000",
        date=datetime.datetime.now(datetime.UTC).date(),
        items=items,
        snapshots={item.safe_id: OrderItemSnapshot() for item in items},
    )


def _budget(*items: BudgetItem) -> Budget:
    return Budget(
        customer_id=CUSTOMER_ID,
        customer_name="María",
        customer_phone="351000",
        items=items,
        margin_pct=Decimal(100),
    )


def _budget_item(**fields) -> BudgetItem:
    return BudgetItem(
        product_id="budin",
        product_name="Budín",
        qty=1,
        unit_cost=Decimal(500),
        unit_selling=Decimal(1000),
        **fields,
    )


class TestPortalOrders:
    async def test_item_with_variant_round_trips(self, db_session):
        repo = SQLOrderRepository(db_session)
        order = await repo.add(
            _portal_order(variant_id="v-choco", variant_name="Chocolate")
        )
        stored = await repo.get(order.id)
        assert stored is not None
        item = stored.items[0]
        assert (item.variant_id, item.variant_name) == ("v-choco", "Chocolate")
        assert item.display_name == "Budín · Chocolate"

    async def test_item_without_variant_reads_as_today(self, db_session):
        repo = SQLOrderRepository(db_session)
        order = await repo.add(_portal_order())
        stored = await repo.get(order.id)
        assert stored is not None
        assert stored.items[0].variant_id is None
        assert stored.items[0].display_name == "Budín"


class TestAdminOrders:
    async def test_create_full_and_get_full_keep_the_variant(
        self, db_session, customer
    ):
        repo = SQLOrderRepository(db_session)
        order = await repo.create_full(
            _admin_order(
                P6OrderItem(
                    product_id="budin",
                    qty=1,
                    portions=6,
                    product_name="Budín",
                    variant_id="v-choco",
                    variant_name="Chocolate",
                ),
                P6OrderItem(
                    product_id="budin", qty=1, portions=6, product_name="Budín"
                ),
            )
        )
        stored = await repo.get_full(order.id)
        assert stored is not None
        assert [(i.variant_id, i.variant_name) for i in stored.items] == [
            ("v-choco", "Chocolate"),
            (None, None),
        ]

    async def test_update_full_keeps_the_variant(self, db_session, customer):
        repo = SQLOrderRepository(db_session)
        order = await repo.create_full(
            _admin_order(
                P6OrderItem(product_id="budin", qty=1, portions=6, product_name="Budín")
            )
        )
        flavored = P6OrderItem(
            product_id="budin",
            qty=2,
            portions=6,
            product_name="Budín",
            variant_id="v-limon",
            variant_name="Limón",
        )
        updated = _admin_order(flavored)
        updated = P6Order(**{**updated.__dict__, "id": order.id})
        await repo.update_full(updated)
        rows = (
            (
                await db_session.execute(
                    select(OrderItemORM).where(OrderItemORM.order_id == order.id)
                )
            )
            .scalars()
            .all()
        )
        assert [(r.quantity, r.variant_id, r.variant_name) for r in rows] == [
            (2, "v-limon", "Limón")
        ]

    async def test_existing_rows_have_null_variant(self, db_session, customer):
        repo = SQLOrderRepository(db_session)
        order = await repo.create_full(
            _admin_order(
                P6OrderItem(product_id="budin", qty=1, portions=6, product_name="Budín")
            )
        )
        row = (
            await db_session.execute(
                select(OrderItemORM).where(OrderItemORM.order_id == order.id)
            )
        ).scalar_one()
        assert (row.variant_id, row.variant_name) == (None, None)


class TestBudgets:
    async def test_create_update_and_get_keep_the_variant(self, db_session, customer):
        repo = SQLBudgetRepository(db_session)
        budget = await repo.create(
            _budget(_budget_item(variant_id="v-choco", variant_name="Chocolate"))
        )
        stored = await repo.get(budget.id)
        assert stored is not None
        assert (stored.items[0].variant_id, stored.items[0].variant_name) == (
            "v-choco",
            "Chocolate",
        )

        edited = Budget(
            **{
                **stored.__dict__,
                "items": (
                    _budget_item(variant_id="v-limon", variant_name="Limón"),
                    _budget_item(),
                ),
            }
        )
        await repo.update(edited)
        stored = await repo.get(budget.id)
        assert stored is not None
        assert [(i.variant_id, i.variant_name) for i in stored.items] == [
            ("v-limon", "Limón"),
            (None, None),
        ]

    async def test_sent_version_snapshot_carries_the_variant(
        self, db_session, customer
    ):
        repo = SQLBudgetRepository(db_session)
        budget = await repo.create(
            _budget(_budget_item(variant_id="v-choco", variant_name="Chocolate"))
        )
        sent = Budget(
            **{
                **budget.__dict__,
                "status": "enviado",
                "version": 1,
                "sent_at": datetime.datetime.now(datetime.UTC),
            }
        )
        await repo.mark_sent(sent)
        version = (
            await db_session.execute(
                select(BudgetVersionORM).where(BudgetVersionORM.budget_id == budget.id)
            )
        ).scalar_one()
        item = json.loads(version.snapshot)["items"][0]
        assert (item["variant_id"], item["variant_name"]) == ("v-choco", "Chocolate")
