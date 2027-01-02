"""US-CAN-01 T4, T5 and T7: cancel from Mis pedidos and resolve it in the admin."""

import asyncio
import datetime
from decimal import Decimal

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from api.v1.dependencies import get_current_user, require_admin
from api.v1.orders.dependencies import get_checkout_provider
from api.v1.orders.router import cancel_own_order_limiter
from data.db import get_db
from data.models import CouponORM, OrderEventORM, OrderORM
from data.repositories.sql_order_repository import SQLOrderRepository
from data.repositories.sql_user_repository import SQLUserRepository
from domain.models import User, UserRole
from domain.order import Order, OrderItem, PaymentMethod
from domain.order_states import OrderStatus
from domain.orders import OrderItemSnapshot
from domain.payment_states import PaymentStatus
from main import app
from pg_support import make_test_engine

CUSTOMER = User(email="cliente@example.com", role=UserRole.CUSTOMER)
OTHER = User(email="otro@example.com", role=UserRole.CUSTOMER)
ADMIN = User(email="admin@example.com", role=UserRole.ADMIN)


@pytest_asyncio.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session

    current = {"user": CUSTOMER}

    async def _current_user():
        return current["user"]

    async def _admin():
        return ADMIN

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = _current_user
    app.dependency_overrides[require_admin] = _admin
    cancel_own_order_limiter.reset()
    for user in (CUSTOMER, OTHER, ADMIN):
        await SQLUserRepository(db_session).save(user)
    db_session.add(
        CouponORM(
            id="c1", code="PROMO", code_key="promo", type="percent", value="10", uses=1
        )
    )
    await db_session.commit()
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ax:
            ax.current = current  # type: ignore[attr-defined]
            yield ax
    finally:
        app.dependency_overrides.clear()
        cancel_own_order_limiter.reset()


async def _order(db_session, **overrides) -> Order:
    item = OrderItem(
        product_id="p1",
        product_name="Torta",
        quantity=1,
        unit_price=Decimal("1000"),
        portions=1,
    )
    values = {
        "customer_id": CUSTOMER.id,
        "customer_name": CUSTOMER.email,
        "customer_phone": "3571000000",
        "date": datetime.datetime.now(datetime.UTC) + datetime.timedelta(days=2),
        "items": [item],
        "payment_method": PaymentMethod.CASH,
        "payment_status": PaymentStatus.PENDING,
        "coupon_code": "PROMO",
    }
    values.update(overrides)
    order = Order(**values)
    order.snapshots[item.id] = OrderItemSnapshot(rounded=Decimal("1000"))
    await SQLOrderRepository(db_session).add(order)
    return order


def _cancel_path(order: Order) -> str:
    return f"/api/v1/orders/mine/{order.code}/cancel"


async def _row(db_session, order: Order) -> OrderORM:
    return await db_session.get(OrderORM, order.id, populate_existing=True)


async def _uses(db_session) -> int:
    return (await db_session.get(CouponORM, "c1", populate_existing=True)).uses


# ─── T4: the customer's endpoint ───────────────────────────────────────────


async def test_owner_cancels_a_new_order(client, db_session):
    order = await _order(db_session)

    response = await client.post(
        _cancel_path(order), json={"reason": "Me equivoqué al pedir"}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "cancelled"
    assert body["cancelled_by"] == "customer"
    assert body["cancel_requested"] is False
    assert (await _row(db_session, order)).cancel_reason == "Me equivoqué al pedir"
    assert await _uses(db_session) == 0


async def test_empty_body_cancels_without_reason(client, db_session):
    order = await _order(db_session)
    response = await client.post(_cancel_path(order), json={})
    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"


async def test_mercadopago_in_progress_becomes_a_request(client, db_session):
    order = await _order(
        db_session,
        payment_method=PaymentMethod.MERCADOPAGO,
        payment_status=PaymentStatus.PENDING,
    )

    response = await client.post(
        _cancel_path(order), json={"reason": "Otro motivo", "note": "Viajo"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "new"
    assert body["cancel_requested"] is True
    assert await _uses(db_session) == 1


async def test_another_customer_gets_404(client, db_session):
    order = await _order(db_session)
    client.current["user"] = OTHER
    response = await client.post(_cancel_path(order), json={})
    assert response.status_code == 404
    assert (await _row(db_session, order)).status == "new"


async def test_unknown_code_is_404(client):
    response = await client.post("/api/v1/orders/mine/TPNOPE/cancel", json={})
    assert response.status_code == 404


async def test_confirmed_order_is_409(client, db_session):
    order = await _order(db_session, status=OrderStatus.CONFIRMED)
    response = await client.post(_cancel_path(order), json={})
    assert response.status_code == 409
    assert response.json()["code"] == "order_not_cancellable"
    assert response.json()["detail"].startswith("Toscana ya confirmó")


@pytest.mark.parametrize(
    "body",
    [
        {"reason": "Porque sí"},
        {"reason": "Otro motivo", "note": "x" * 201},
        {"reason": "Cambié la fecha", "extra": 1},
    ],
)
async def test_invalid_bodies_are_422(client, db_session, body):
    order = await _order(db_session)
    response = await client.post(_cancel_path(order), json=body)
    assert response.status_code == 422


async def test_note_without_other_reason_is_422(client, db_session):
    order = await _order(db_session)
    response = await client.post(
        _cancel_path(order), json={"reason": "Cambié la fecha", "note": "hola"}
    )
    assert response.status_code == 422
    assert "Otro motivo" in response.json()["detail"]


async def test_a_burst_gets_429(client, db_session):
    order = await _order(db_session, status=OrderStatus.CONFIRMED)
    statuses = [
        (await client.post(_cancel_path(order), json={})).status_code
        for _ in range(cancel_own_order_limiter.max_requests + 1)
    ]
    assert statuses[-1] == 429


async def test_without_session_is_401(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ax:
            response = await ax.post("/api/v1/orders/mine/TP123456/cancel", json={})
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 401


async def test_two_simultaneous_cancels_cancel_once(client, db_session):
    order = await _order(db_session)
    engine = make_test_engine()

    async def fresh_db():
        from sqlalchemy.ext.asyncio import AsyncSession

        async with AsyncSession(engine, expire_on_commit=False) as session:
            yield session

    app.dependency_overrides[get_db] = fresh_db
    try:
        responses = await asyncio.gather(
            client.post(_cancel_path(order), json={}),
            client.post(_cancel_path(order), json={}),
        )
    finally:
        await engine.dispose()
    assert [r.status_code for r in responses] == [200, 200]
    events = await db_session.scalar(
        select(func.count())
        .select_from(OrderEventORM)
        .where(OrderEventORM.order_id == order.id)
    )
    assert events == 1
    assert await _uses(db_session) == 0


async def test_payment_after_cancel_is_409(client, db_session):
    order = await _order(
        db_session, payment_method=PaymentMethod.MERCADOPAGO, payment_status=None
    )
    await client.post(_cancel_path(order), json={})
    app.dependency_overrides[get_checkout_provider] = lambda: object()

    response = await client.post(
        f"/api/v1/orders/{order.id}/payment", headers={"Idempotency-Key": "k1"}
    )
    assert response.status_code == 409


# ─── T5: admin blocks, accepts and dismisses ───────────────────────────────


async def _requested(client, db_session) -> Order:
    order = await _order(
        db_session,
        payment_method=PaymentMethod.MERCADOPAGO,
        payment_status=PaymentStatus.PENDING,
    )
    await client.post(
        _cancel_path(order), json={"reason": "Otro motivo", "note": "Me mudé"}
    )
    return order


async def test_confirm_with_a_request_is_409(client, db_session):
    order = await _requested(client, db_session)
    response = await client.patch(
        f"/api/v1/orders/{order.id}/status", json={"status": "confirmed"}
    )
    assert response.status_code == 409
    assert response.json()["code"] == "cancel_request_pending"
    assert (await _row(db_session, order)).status == "new"


async def test_confirm_receipt_with_a_request_is_409(client, db_session):
    order = await _order(db_session, payment_method=PaymentMethod.TRANSFER)
    row = await _row(db_session, order)
    row.receipt_file = "pdf"
    row.receipt_content_type = "application/pdf"
    row.receipt_size_bytes = 10
    row.receipt_uploaded_at = datetime.datetime.now(datetime.UTC)
    await db_session.commit()
    await client.post(_cancel_path(order), json={})
    assert (await _row(db_session, order)).cancel_requested_at is not None

    response = await client.post(f"/api/v1/orders/{order.id}/receipt/confirm")

    assert response.status_code == 409
    assert response.json()["code"] == "cancel_request_pending"


async def test_admin_accepts_by_cancelling(client, db_session):
    order = await _requested(client, db_session)

    response = await client.patch(
        f"/api/v1/orders/{order.id}/status", json={"status": "cancelled"}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "cancelled"
    assert body["cancelled_by"] == "admin"
    assert body["cancel_requested"] is True
    assert body["cancel_requested_at"] is not None
    assert body["cancel_reason"] == "Otro motivo"
    assert body["cancel_note"] == "Me mudé"
    assert await _uses(db_session) == 0


async def test_admin_cancel_without_request_gives_the_coupon_back(client, db_session):
    order = await _order(db_session)
    response = await client.patch(
        f"/api/v1/orders/{order.id}/status", json={"status": "cancelled"}
    )
    assert response.status_code == 200
    assert response.json()["cancelled_by"] == "admin"
    assert await _uses(db_session) == 0


async def test_dismiss_clears_the_request(client, db_session):
    order = await _requested(client, db_session)

    response = await client.post(f"/api/v1/orders/{order.id}/cancel-request/dismiss")

    assert response.status_code == 200, response.text
    assert response.json()["cancel_requested_at"] is None
    assert response.json()["cancel_requested"] is False
    row = await _row(db_session, order)
    assert row.cancel_requested_at is None and row.status == "new"
    types = (
        await db_session.execute(
            select(OrderEventORM.type).where(OrderEventORM.order_id == order.id)
        )
    ).scalars()
    assert sorted(types) == ["cancel_request_dismissed", "cancel_requested"]
    confirm = await client.patch(
        f"/api/v1/orders/{order.id}/status", json={"status": "confirmed"}
    )
    assert confirm.status_code != 409


async def test_dismiss_without_request_is_409(client, db_session):
    order = await _order(db_session)
    response = await client.post(f"/api/v1/orders/{order.id}/cancel-request/dismiss")
    assert response.status_code == 409
    assert response.json()["code"] == "no_cancel_request"


async def test_dismiss_unknown_order_is_404(client):
    response = await client.post("/api/v1/orders/nope/cancel-request/dismiss")
    assert response.status_code == 404


async def test_dismiss_needs_admin(client, db_session):
    order = await _requested(client, db_session)
    app.dependency_overrides.pop(require_admin)
    for user in (CUSTOMER, User(email="negocio@example.com", role=UserRole.NEGOCIO)):
        client.current["user"] = user
        response = await client.post(
            f"/api/v1/orders/{order.id}/cancel-request/dismiss"
        )
        assert response.status_code == 403


# ─── T7: what each side sees ──────────────────────────────────────────────


async def test_admin_list_shows_the_request(client, db_session):
    order = await _requested(client, db_session)
    response = await client.get("/api/v1/orders")
    [item] = [i for i in response.json()["items"] if i["id"] == order.id]
    assert item["cancel_requested"] is True
    assert item["cancel_reason"] == "Otro motivo"


async def test_portal_detail_shows_the_request_but_not_the_note(client, db_session):
    order = await _requested(client, db_session)
    body = (await client.get(f"/api/v1/orders/mine/{order.code}")).json()
    assert body["cancel_requested"] is True
    assert "cancel_note" not in body


# ─── Review of #267: paying or uploading a receipt while the order is cancelled ──


async def _cancel_behind_the_request(db_session, order: Order) -> None:
    """Another tab cancels right after this request read the order."""
    row = await _row(db_session, order)
    row.status = OrderStatus.CANCELLED.value
    row.cancelled_by = "customer"
    await db_session.commit()


async def test_a_payment_claim_on_a_cancelled_order_does_not_apply(db_session):
    order = await _order(
        db_session, payment_method=PaymentMethod.MERCADOPAGO, payment_status=None
    )
    await _cancel_behind_the_request(db_session, order)

    assert await SQLOrderRepository(db_session).claim_payment_pending(order.id) is False
    assert (await _row(db_session, order)).payment_status is None


async def test_paying_while_another_tab_cancels_is_409_not_payable(
    client, db_session, monkeypatch
):
    order = await _order(
        db_session, payment_method=PaymentMethod.MERCADOPAGO, payment_status=None
    )
    app.dependency_overrides[get_checkout_provider] = lambda: object()
    original = SQLOrderRepository.get_payment_attempt

    async def cancel_then_read(self, order_id, key):
        await _cancel_behind_the_request(db_session, order)
        return await original(self, order_id, key)

    monkeypatch.setattr(SQLOrderRepository, "get_payment_attempt", cancel_then_read)

    response = await client.post(
        f"/api/v1/orders/{order.id}/payment", headers={"Idempotency-Key": "k1"}
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "order_not_payable"
    assert (await _row(db_session, order)).payment_status is None


async def test_a_receipt_on_an_order_cancelled_meanwhile_is_refused(db_session):
    from data.repositories.sql_order_repository import SQLReceiptVerificationStore
    from domain.receipt import ReceiptOrderTerminalError

    order = await _order(
        db_session, payment_method=PaymentMethod.TRANSFER, payment_status=None
    )
    await _cancel_behind_the_request(db_session, order)

    with pytest.raises(ReceiptOrderTerminalError):
        await SQLReceiptVerificationStore(db_session).save_receipt(
            order.id,
            file="pdf",
            content_type="application/pdf",
            size_bytes=10,
            uploaded_at=datetime.datetime.now(datetime.UTC),
        )
    await db_session.rollback()
    assert (await _row(db_session, order)).receipt_file is None


async def test_a_second_receipt_still_reads_as_already_uploaded(db_session):
    from data.repositories.sql_order_repository import SQLReceiptVerificationStore

    order = await _order(
        db_session, payment_method=PaymentMethod.TRANSFER, payment_status=None
    )
    store = SQLReceiptVerificationStore(db_session)
    kwargs = {
        "file": "pdf",
        "content_type": "application/pdf",
        "size_bytes": 10,
        "uploaded_at": datetime.datetime.now(datetime.UTC),
    }
    assert await store.save_receipt(order.id, **kwargs) is True
    await db_session.commit()
    assert await store.save_receipt(order.id, **kwargs) is False


async def test_a_receipt_race_with_the_cancel_gives_one_outcome(client, db_session):
    """Postgres: the cancel holds the row lock; the upload's UPDATE waits and
    then sees the cancelled order, so the two never both apply."""
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from data.repositories.sql_order_repository import (
        SQLOrderCancellationStore,
        SQLReceiptVerificationStore,
    )
    from domain.receipt import ReceiptOrderTerminalError
    from domain.use_cases.cancel_own_order import CancelOwnOrder

    order = await _order(
        db_session, payment_method=PaymentMethod.TRANSFER, payment_status=None
    )
    engine = make_test_engine()
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    try:

        async def cancel():
            async with factory() as session:
                return await CancelOwnOrder(SQLOrderCancellationStore(session)).execute(
                    order.id,
                    customer_id=CUSTOMER.id,
                    reason=None,
                    note=None,
                    now=datetime.datetime.now(datetime.UTC),
                )

        async def upload():
            async with factory() as session:
                try:
                    applied = await SQLReceiptVerificationStore(session).save_receipt(
                        order.id,
                        file="pdf",
                        content_type="application/pdf",
                        size_bytes=10,
                        uploaded_at=datetime.datetime.now(datetime.UTC),
                    )
                    await session.commit()
                    return applied
                except ReceiptOrderTerminalError:
                    await session.rollback()
                    return "terminal"

        await asyncio.gather(cancel(), upload())
    finally:
        await engine.dispose()
    row = await _row(db_session, order)
    # Either the receipt won (the cancel became a request, PC1) or the cancel
    # won and no receipt was stored: never a cancelled order with a receipt.
    assert not (row.status == "cancelled" and row.receipt_file is not None)


# ─── Review of #267: minors ────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("status", "cancelled_by", "start"),
    [
        (OrderStatus.CONFIRMED, None, "Toscana ya confirmó"),
        (OrderStatus.PREPARING, None, "Toscana ya confirmó"),
        (OrderStatus.DELIVERED, None, "Este pedido ya se entregó"),
        (OrderStatus.CANCELLED, "admin", "Toscana canceló este pedido"),
        (OrderStatus.CANCELLED, "system", "Este pedido ya se canceló porque venció"),
    ],
)
async def test_the_409_says_what_happened_to_the_order(
    client, db_session, status, cancelled_by, start
):
    order = await _order(db_session, status=status)
    if cancelled_by is not None:
        row = await _row(db_session, order)
        row.cancelled_by = cancelled_by
        await db_session.commit()

    response = await client.post(_cancel_path(order), json={})

    assert response.status_code == 409
    assert response.json()["code"] == "order_not_cancellable"
    assert response.json()["detail"].startswith(start), response.json()["detail"]


async def test_an_expired_mercadopago_payment_is_not_a_request(client, db_session):
    order = await _order(
        db_session,
        payment_method=PaymentMethod.MERCADOPAGO,
        payment_status=PaymentStatus.PENDING,
    )
    row = await _row(db_session, order)
    row.created_at = datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=25)
    await db_session.commit()

    response = await client.post(_cancel_path(order), json={})

    assert response.status_code == 409
    assert response.json()["detail"].startswith("Este pedido ya se canceló porque")
    row = await _row(db_session, order)
    assert row.status == "cancelled"
    assert row.cancelled_by == "system"
    assert row.cancel_requested_at is None
    assert await _uses(db_session) == 0


async def test_a_payment_before_an_accepted_request_is_not_paid_after_cancel(
    client, db_session
):
    order = await _order(db_session, payment_method=PaymentMethod.MERCADOPAGO)
    row = await _row(db_session, order)
    row.paid_at = datetime.datetime.now(datetime.UTC) - datetime.timedelta(minutes=5)
    row.payment_status = PaymentStatus.APPROVED.value
    await db_session.commit()
    await client.post(_cancel_path(order), json={})
    assert (await _row(db_session, order)).cancel_requested_at is not None

    response = await client.patch(
        f"/api/v1/orders/{order.id}/status", json={"status": "cancelled"}
    )

    assert response.status_code == 200, response.text
    detail = (await client.get(f"/api/v1/orders/{order.id}")).json()
    assert detail["paid"] is True
    assert detail["paid_after_cancel"] is False


async def test_a_payment_after_the_cancel_is_paid_after_cancel(client, db_session):
    order = await _order(db_session, payment_method=PaymentMethod.MERCADOPAGO)
    await client.patch(
        f"/api/v1/orders/{order.id}/status", json={"status": "cancelled"}
    )
    row = await _row(db_session, order)
    assert row.cancelled_at is not None
    row.paid_at = row.cancelled_at + datetime.timedelta(minutes=1)
    await db_session.commit()

    detail = (await client.get(f"/api/v1/orders/{order.id}")).json()
    assert detail["paid_after_cancel"] is True


async def test_rejecting_a_receipt_with_a_request_is_not_a_customer_cancel(
    client, db_session
):
    order = await _order(db_session, payment_method=PaymentMethod.TRANSFER)
    row = await _row(db_session, order)
    row.receipt_file = "pdf"
    row.receipt_content_type = "application/pdf"
    row.receipt_size_bytes = 10
    row.receipt_uploaded_at = datetime.datetime.now(datetime.UTC)
    await db_session.commit()
    await client.post(_cancel_path(order), json={})
    assert (await _row(db_session, order)).cancel_requested_at is not None

    response = await client.post(f"/api/v1/orders/{order.id}/receipt/reject")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "cancelled"
    assert body["cancelled_by"] == "admin"
    # The admin label "Cancelado a pedido del cliente" reads cancel_requested.
    assert body["cancel_requested"] is False
    types = (
        await db_session.execute(
            select(OrderEventORM.type).where(OrderEventORM.order_id == order.id)
        )
    ).scalars()
    assert "cancel_request_dismissed" in list(types)
