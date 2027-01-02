import csv
import datetime
import io
import json
from io import StringIO

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from api.v1.auth.dependencies import get_user_repository
from api.v1.orders.dependencies import get_now
from api.v1.orders.router import get_order_repository
from data.db import get_db
from data.models import BudgetItemORM, BudgetORM, CustomerORM, OrderItemORM, OrderORM
from data.repositories.sql_order_repository import SQLOrderRepository
from data.repositories.sql_user_repository import SQLUserRepository
from domain.dates import local_today
from domain.models import User, UserRole
from main import app
from session_support import login_as

# Monday 01:30 UTC is still Sunday in Argentina (ART): the default week is the
# ISO week of the ART date (Mon 2026-03-02 to Sun 2026-03-08). A fixed clock on
# that edge keeps these tests independent of when and where they run.
FIXED_NOW = datetime.datetime(2026, 3, 9, 1, 30, tzinfo=datetime.UTC)

ORDER_SNAPSHOT = {
    "lines": [],
    "materials": "0",
    "waste": "0",
    "materials_con_merma": "0",
    "labor": "0",
    "gas": "0",
    "base": "0",
    "margin_pct": "0",
    "final": "0",
    "rounded": "0",
}


@pytest_asyncio.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session

    async def override_get_user_repository():
        yield SQLUserRepository(db_session)

    async def override_get_order_repository():
        yield SQLOrderRepository(db_session)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_user_repository] = override_get_user_repository
    app.dependency_overrides[get_order_repository] = override_get_order_repository
    app.dependency_overrides[get_now] = lambda: FIXED_NOW
    await SQLUserRepository(db_session).save(
        User(email="admin@example.com", role=UserRole.ADMIN)
    )
    await SQLUserRepository(db_session).save(
        User(email="customer@example.com", role=UserRole.CUSTOMER)
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac
    finally:
        app.dependency_overrides = {}


async def _admin_token(client: AsyncClient) -> str:
    tokens = await login_as(client, email="admin@example.com")
    return tokens.access_token


async def _customer_token(client: AsyncClient) -> str:
    tokens = await login_as(client, email="customer@example.com")
    return tokens.access_token


async def _seed_customer(session: AsyncSession, cid: str, name: str, phone: str):
    now = datetime.datetime.now(datetime.UTC)
    session.add(
        CustomerORM(
            id=cid,
            name=name,
            phone=phone,
            name_norm=name.lower().replace(" ", "_"),
            phone_norm=phone,
            created_at=now,
        )
    )
    await session.commit()


async def _seed_order(
    session: AsyncSession,
    oid: str,
    customer: str,
    name: str,
    phone: str,
    order_date: datetime.date,
    status: str,
    total_cents: int,
    paid: bool = False,
    method: str = "cash",
):
    now = datetime.datetime.now(datetime.UTC)
    await _seed_customer(session, customer, name, phone)
    session.add(
        OrderORM(
            id=oid,
            code=f"T-0001-{oid[-4:]}",
            customer_id=customer,
            customer_name=name,
            customer_phone=phone,
            date=datetime.datetime(
                order_date.year, order_date.month, order_date.day, 12
            ),
            status=status,
            paid_at=now if paid else None,
            payment_method=method,
            created_at=now,
            updated_at=now,
        )
    )
    snap = dict(ORDER_SNAPSHOT)
    snap["final"] = f"{total_cents / 100:.2f}"
    snap["rounded"] = f"{total_cents / 100:.2f}"
    session.add(
        OrderItemORM(
            id=f"{oid}-i1",
            order_id=oid,
            product_id="p1",
            product_name="Tortín de vainilla",
            quantity=1,
            portions=1,
            note="",
            position=0,
            snapshot=json.dumps(snap),
        )
    )
    await session.commit()


async def _seed_budget(
    session: AsyncSession,
    bid: str,
    seq: str,
    customer: str,
    name: str,
    phone: str,
    created: datetime.date,
    status: str,
    unit_selling_cents: int,
    qty: int = 1,
):
    await _seed_customer(session, customer, name, phone)
    session.add(
        BudgetORM(
            id=bid,
            seq=seq,
            customer_id=customer,
            customer_name=name,
            customer_phone=phone,
            status=status,
            calculation_mode="cost_plus",
            version=0,
            created_at=datetime.datetime(created.year, created.month, created.day, 10),
            updated_at=datetime.datetime(created.year, created.month, created.day, 10),
        )
    )
    session.add(
        BudgetItemORM(
            id=f"{bid}-i1",
            budget_id=bid,
            product_id="p1",
            product_name="Torta red velvet",
            qty=qty,
            unit_cost="50.00",
            unit_selling=f"{unit_selling_cents / 100:.2f}",
            price_overridden=False,
            position=0,
        )
    )
    await session.commit()


def _this_week():
    today = local_today(FIXED_NOW)
    monday = today - datetime.timedelta(days=today.weekday())
    return monday, monday + datetime.timedelta(days=6)


@pytest.mark.asyncio
async def test_weekly_requires_authentication(client, db_session):
    response = await client.get("/api/v1/orders/weekly")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_weekly_forbidden_for_customer(client, db_session):
    token = await _customer_token(client)
    response = await client.get(
        "/api/v1/orders/weekly", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_weekly_default_week_aggregates(client, db_session):
    monday, _ = _this_week()
    await _seed_order(
        db_session,
        "ord-1",
        "c1",
        "Juan Pérez",
        "+54 9 11 5555-0001",
        monday,
        "confirmed",
        1234567,
        paid=True,
        method="cash",
    )
    await _seed_order(
        db_session,
        "ord-2",
        "c2",
        "María Gómez",
        "+54 9 11 5555-0002",
        monday + datetime.timedelta(days=1),
        "delivered",
        80000,
        paid=False,
        method="mp",
    )
    await _seed_order(
        db_session,
        "ord-3",
        "c3",
        "Fuera de Semana",
        "+54 9 11 5555-0003",
        monday - datetime.timedelta(days=8),
        "confirmed",
        500000,
    )
    await _seed_order(
        db_session,
        "ord-4",
        "c4",
        "Pendiente Confirmar",
        "+54 9 11 5555-0004",
        monday,
        "new",
        70000,
    )

    token = await _admin_token(client)
    response = await client.get(
        "/api/v1/orders/weekly", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["week"]["from"] == monday.isoformat()
    assert body["week"]["to"] == (monday + datetime.timedelta(days=6)).isoformat()
    assert body["totals"]["amount"] == 1234567 + 80000
    assert body["totals"]["paid"] == 1234567
    assert body["totals"]["unpaid"] == 80000
    items = body["items"]
    assert len(items) == 2
    names = {i["customer"] for i in items}
    assert names == {"Juan Pérez", "María Gómez"}
    juan = next(i for i in items if i["customer"] == "Juan Pérez")
    assert juan["total"] == 1234567
    assert juan["paid"] is True
    assert juan["payment_method"] == "cash"


@pytest.mark.asyncio
async def test_weekly_includes_active_prep_states(client, db_session):
    monday, _ = _this_week()
    await _seed_order(
        db_session,
        "ord-w1",
        "w1",
        "En Preparación",
        "+54 9 11 5555-0021",
        monday,
        "preparing",
        100000,
        paid=False,
        method="cash",
    )
    await _seed_order(
        db_session,
        "ord-w2",
        "w2",
        "Pendiente Entrega",
        "+54 9 11 5555-0022",
        monday + datetime.timedelta(days=1),
        "pending_delivery",
        50000,
        paid=True,
        method="mp",
    )
    await _seed_order(
        db_session,
        "ord-w3",
        "w3",
        "Cancelado",
        "+54 9 11 5555-0023",
        monday,
        "cancelled",
        999999,
    )
    await _seed_order(
        db_session,
        "ord-w4",
        "w4",
        "Sin Confirmar",
        "+54 9 11 5555-0024",
        monday,
        "new",
        888888,
    )

    token = await _admin_token(client)
    response = await client.get(
        "/api/v1/orders/weekly", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200
    body = response.json()
    names = {i["customer"] for i in body["items"]}
    assert names == {"En Preparación", "Pendiente Entrega"}
    assert body["totals"]["amount"] == 150000
    assert body["totals"]["paid"] == 50000
    assert body["totals"]["unpaid"] == 100000


@pytest.mark.asyncio
async def test_weekly_iso_week_param(client, db_session):
    anchor = datetime.date(2026, 11, 2)
    iso = f"{anchor.isocalendar().year}-W{anchor.isocalendar().week:02d}"
    await _seed_order(
        db_session,
        "ord-1",
        "c1",
        "Juan Pérez",
        "+54 9 11 5555-0001",
        anchor,
        "confirmed",
        100000,
        paid=True,
    )

    token = await _admin_token(client)
    response = await client.get(
        f"/api/v1/orders/weekly?week={iso}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["week"]["from"] == anchor.isoformat()
    assert body["week"]["to"] == (anchor + datetime.timedelta(days=6)).isoformat()
    assert body["totals"]["amount"] == 100000


@pytest.mark.asyncio
async def test_weekly_bad_week_422(client, db_session):
    token = await _admin_token(client)
    for bad in ("2026-W99", "no-es-una-semana", "2026/44"):
        response = await client.get(
            f"/api/v1/orders/weekly?week={bad}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 422, bad


@pytest.mark.asyncio
async def test_orders_export_csv_default(client, db_session):
    monday, _ = _this_week()
    await _seed_order(
        db_session,
        "ord-1",
        "c1",
        "Juan Pérez",
        "+54 9 11 5555-0001",
        monday,
        "confirmed",
        1234567,
        paid=True,
    )

    token = await _admin_token(client)
    response = await client.get(
        "/api/v1/orders/export", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200
    assert "text/csv" in response.headers["content-type"]
    assert "attachment" in response.headers["content-disposition"]
    body = response.text
    assert (
        "id,cliente,fecha,estado,pago,metodo,producto,sabor,cantidad,"
        "precio_unitario,subtotal,total_pedido"
    ) in body
    assert "Tortín de vainilla" in body
    assert "Juan Pérez" in body
    assert "confirmed" in body
    assert "$12.345,67" in body


@pytest.mark.asyncio
async def test_orders_export_csv_with_no_customer_name(client, db_session):
    # customer_name is nullable: the export shows an empty cell instead of
    # failing with a 500.
    monday, _ = _this_week()
    await _seed_order(
        db_session,
        "ord-9",
        "c9",
        "Ana",
        "+54 9 11 5555-0009",
        monday,
        "confirmed",
        100000,
    )
    order = await db_session.get(OrderORM, "ord-9")
    order.customer_name = None
    await db_session.commit()

    token = await _admin_token(client)
    response = await client.get(
        "/api/v1/orders/export", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200, response.text
    row = next(csv.DictReader(io.StringIO(response.text)))
    assert row["id"] == "ord-9"
    assert row["cliente"] == ""
    assert row["metodo"] == "cash"


async def _seed_same_day_with_and_without_name(db_session) -> None:
    """Two orders on the same day, the second with no customer name."""
    monday, _ = _this_week()
    await _seed_order(
        db_session,
        "ord-a",
        "ca",
        "Beto",
        "+54 9 11 5555-0010",
        monday,
        "confirmed",
        100000,
    )
    await _seed_order(
        db_session,
        "ord-b",
        "cb",
        "Carla",
        "+54 9 11 5555-0011",
        monday,
        "confirmed",
        200000,
    )
    order = await db_session.get(OrderORM, "ord-b")
    order.customer_name = None
    await db_session.commit()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/orders/weekly",
        "/api/v1/orders/weekly/pdf",
        "/api/v1/orders/export",
        "/api/v1/orders/export?format=pdf",
        "/api/v1/orders",
    ],
)
async def test_same_day_order_with_no_customer_name_does_not_fail(
    client, db_session, path
):
    # Sorting by (date, customer_name) compared None with text and answered 500.
    await _seed_same_day_with_and_without_name(db_session)

    token = await _admin_token(client)
    response = await client.get(path, headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200, response.text


@pytest.mark.asyncio
async def test_orders_list_shows_an_empty_name_for_an_order_without_one(
    client, db_session
):
    await _seed_same_day_with_and_without_name(db_session)

    token = await _admin_token(client)
    response = await client.get(
        "/api/v1/orders", headers={"Authorization": f"Bearer {token}"}
    )

    names = {item["id"]: item["customer_name"] for item in response.json()["items"]}
    assert names == {"ord-a": "Beto", "ord-b": ""}


@pytest.mark.asyncio
async def test_weekly_and_export_put_the_order_without_a_name_first_that_day(
    client, db_session
):
    await _seed_same_day_with_and_without_name(db_session)
    token = await _admin_token(client)
    headers = {"Authorization": f"Bearer {token}"}

    weekly = await client.get("/api/v1/orders/weekly", headers=headers)
    export = await client.get("/api/v1/orders/export", headers=headers)

    assert [o["id"] for o in weekly.json()["items"]] == ["ord-b", "ord-a"]
    assert [o["customer"] for o in weekly.json()["items"]] == ["", "Beto"]
    rows = list(csv.DictReader(io.StringIO(export.text)))
    assert [r["id"] for r in rows] == ["ord-b", "ord-a"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "path,call",
    [
        ("/api/v1/orders/weekly/pdf", "render_weekly"),
        ("/api/v1/orders/export?format=pdf", "render_orders_export"),
    ],
)
async def test_pdfs_get_an_empty_name_for_an_order_without_one(
    client, db_session, pdf_fake, path, call
):
    await _seed_same_day_with_and_without_name(db_session)
    token = await _admin_token(client)

    response = await client.get(path, headers={"Authorization": f"Bearer {token}"})

    assert response.status_code == 200, response.text
    payload = next(p for name, p in pdf_fake.calls if name == call)
    assert [o["cliente"] for o in payload["orders"]] == ["", "Beto"]


@pytest.mark.asyncio
async def test_orders_export_filters(client, db_session):
    monday, _ = _this_week()
    await _seed_order(
        db_session,
        "ord-1",
        "c1",
        "Con Filtro",
        "+54 9 11 5555-0011",
        monday,
        "confirmed",
        100000,
        paid=True,
    )
    await _seed_order(
        db_session,
        "ord-2",
        "c2",
        "Sin Filtro",
        "+54 9 11 5555-0012",
        monday,
        "new",
        200000,
        paid=False,
    )

    token = await _admin_token(client)
    response = await client.get(
        "/api/v1/orders/export?status=confirmed",
        headers={"Authorization": f"Bearer {token}"},
    )
    body = response.text
    assert "Con Filtro" in body
    assert "Sin Filtro" not in body

    response = await client.get(
        "/api/v1/orders/export?paid=false",
        headers={"Authorization": f"Bearer {token}"},
    )
    body = response.text
    assert "Sin Filtro" in body
    assert "Con Filtro" not in body


@pytest.mark.asyncio
async def test_orders_export_pdf(client, db_session):
    monday, _ = _this_week()
    await _seed_order(
        db_session,
        "ord-1",
        "c1",
        "Juan Pérez",
        "+54 9 11 5555-0001",
        monday,
        "confirmed",
        1234567,
        paid=True,
    )

    token = await _admin_token(client)
    response = await client.get(
        "/api/v1/orders/export?format=pdf",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert "attachment" in response.headers["content-disposition"]
    assert "pedidos_" in response.headers["content-disposition"]
    assert response.content.startswith(b"%PDF")


@pytest.mark.asyncio
async def test_orders_export_invalid_format_422(client, db_session):
    token = await _admin_token(client)
    response = await client.get(
        "/api/v1/orders/export?format=xlsx",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_orders_export_requires_authentication(client, db_session):
    assert (await client.get("/api/v1/orders/export")).status_code == 401


@pytest.mark.asyncio
async def test_budgets_export_csv_default(client, db_session):
    created = datetime.date(2026, 11, 1)
    await _seed_budget(
        db_session,
        "bud-1",
        "00042",
        "c1",
        "María Gómez",
        "+54 9 11 5555-0100",
        created,
        "enviado",
        452000,
    )

    token = await _admin_token(client)
    response = await client.get(
        "/api/v1/budgets/export", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200
    assert "text/csv" in response.headers["content-type"]
    body = response.text
    assert "seq,cliente,telefono,fecha,enviado,estado,total_venta,iva" in body
    assert "#00042" in body
    assert "María Gómez" in body
    assert "enviado" in body
    assert "$4.520,00" in body
    assert "$949,20" in body


@pytest.mark.asyncio
async def test_budgets_export_pdf(client, db_session):
    created = datetime.date(2026, 11, 1)
    await _seed_budget(
        db_session,
        "bud-1",
        "00042",
        "c1",
        "María Gómez",
        "+54 9 11 5555-0100",
        created,
        "enviado",
        452000,
    )

    token = await _admin_token(client)
    response = await client.get(
        "/api/v1/budgets/export?format=pdf",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert "attachment" in response.headers["content-disposition"]
    assert "presupuestos_" in response.headers["content-disposition"]
    assert response.content.startswith(b"%PDF")


@pytest.mark.asyncio
async def test_budgets_export_requires_authentication(client, db_session):
    assert (await client.get("/api/v1/budgets/export")).status_code == 401


_EVIL_NAME = '=HYPERLINK("http://evil","x")'


def _csv_rows(text: str) -> list[list[str]]:
    return list(csv.reader(StringIO(text)))


@pytest.mark.asyncio
async def test_orders_export_csv_neutralizes_formulas(client, db_session):
    monday, _ = _this_week()
    await _seed_order(
        db_session,
        "ord-1",
        "c1",
        _EVIL_NAME,
        "+54 9 11 5555-0001",
        monday,
        "confirmed",
        -50000,
        paid=True,
        method="@cash",
    )

    token = await _admin_token(client)
    response = await client.get(
        "/api/v1/orders/export", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200
    header, row = _csv_rows(response.text)
    by_column = dict(zip(header, row, strict=True))
    assert by_column["cliente"] == "'" + _EVIL_NAME
    assert by_column["metodo"] == "'@cash"
    assert by_column["total_pedido"] == "-$500,00"
    assert by_column["producto"] == "Tortín de vainilla"
    assert by_column["sabor"] == ""


@pytest.mark.asyncio
async def test_budgets_export_csv_neutralizes_formulas(client, db_session):
    created = datetime.date(2026, 11, 1)
    await _seed_budget(
        db_session,
        "bud-1",
        "00042",
        "c1",
        _EVIL_NAME,
        "+5491155550100",
        created,
        "enviado",
        452000,
    )

    token = await _admin_token(client)
    response = await client.get(
        "/api/v1/budgets/export", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200
    header, row = _csv_rows(response.text)
    by_column = dict(zip(header, row, strict=True))
    assert by_column["cliente"] == "'" + _EVIL_NAME
    assert by_column["telefono"] == "'+5491155550100"
    assert by_column["seq"] == "#00042"
    assert by_column["total_venta"] == "$4.520,00"
    assert by_column["iva"] == "$949,20"


@pytest.mark.asyncio
async def test_weekly_default_week_follows_the_argentina_date(client, db_session):
    token = await _admin_token(client)
    response = await client.get(
        "/api/v1/orders/weekly", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200
    assert response.json()["week"] == {"from": "2026-03-02", "to": "2026-03-08"}
