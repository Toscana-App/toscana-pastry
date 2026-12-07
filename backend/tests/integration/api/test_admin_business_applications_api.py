import datetime
import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from api.v1.auth.dependencies import (
    get_business_application_repository,
    get_user_repository,
)
from data.db import get_db
from data.models import OrderORM, TenantORM
from data.repositories.sql_business_application_repository import (
    SQLBusinessApplicationRepository,
)
from data.repositories.sql_user_repository import SQLUserRepository
from domain.models import User, UserRole
from main import app

BA_PATH = "/api/v1/business-applications"
ADMIN_LIST_PATH = "/api/v1/admin/business-applications"
DNI_VALID = "351" + "61234"


@pytest_asyncio.fixture
async def client(db_session):
    async def override_get_db():
        yield db_session

    async def override_get_user_repository():
        yield SQLUserRepository(db_session)

    async def override_get_business_application_repository():
        yield SQLBusinessApplicationRepository(db_session)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_user_repository] = (
        override_get_user_repository
    )
    app.dependency_overrides[get_business_application_repository] = (
        override_get_business_application_repository
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            yield ac
    finally:
        app.dependency_overrides = {}


async def _auth(client: AsyncClient, email: str) -> dict[str, str]:
    response = await client.post("/api/v1/auth/login", json={"email": email})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.cookies['auth_token']}"}


async def _make_user(db_session, email: str, role: UserRole) -> User:
    user_repo = SQLUserRepository(db_session)
    user = User(email=email, role=role)
    await user_repo.save(user)
    return user


def _payload(**overrides):
    payload = {
        "first_name": "María",
        "last_name": "González",
        "dni": DNI_VALID,
        "street_line_1": "San Martín 123",
        "city": "Córdoba",
    }
    payload.update(overrides)
    return payload


async def _create_application(client, headers, **overrides) -> dict:
    response = await client.post(
        BA_PATH, json=_payload(**overrides), headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.asyncio
async def test_d4_post_as_negocio_returns_409(client, db_session):
    await _make_user(db_session, "ba-negocio@example.com", UserRole.NEGOCIO)
    headers = await _auth(client, "ba-negocio@example.com")
    response = await client.post(BA_PATH, json=_payload(), headers=headers)
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_d4_post_as_admin_returns_409(client, db_session):
    await _make_user(db_session, "ba-admin409@example.com", UserRole.ADMIN)
    headers = await _auth(client, "ba-admin409@example.com")
    response = await client.post(BA_PATH, json=_payload(), headers=headers)
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_d4_post_with_tenant_returns_409(client, db_session):
    user = await _make_user(db_session, "ba-tenant@example.com", UserRole.CUSTOMER)
    db_session.add(
        TenantORM(
            id=str(uuid.uuid4()),
            user_id=user.id,
            name="Mi negocio",
            created_at=datetime.datetime.now(datetime.UTC),
            updated_at=datetime.datetime.now(datetime.UTC),
        )
    )
    await db_session.commit()
    headers = await _auth(client, "ba-tenant@example.com")
    response = await client.post(BA_PATH, json=_payload(), headers=headers)
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_d4_post_with_order_returns_409(client, db_session):
    user = await _make_user(db_session, "ba-order@example.com", UserRole.CUSTOMER)
    db_session.add(
        OrderORM(
            id=str(uuid.uuid4()),
            customer_id=user.id,
            code="ORD-BA-1",
            date=datetime.datetime.now(datetime.UTC),
        )
    )
    await db_session.commit()
    headers = await _auth(client, "ba-order@example.com")
    response = await client.post(BA_PATH, json=_payload(), headers=headers)
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_d3b_repost_after_reject_reuses_id(client, db_session):
    await _make_user(db_session, "ba-admin-d3b@example.com", UserRole.ADMIN)
    admin_headers = await _auth(client, "ba-admin-d3b@example.com")

    applicant_headers = await _auth(client, "ba-applicant-d3b@example.com")
    first = await _create_application(client, applicant_headers)
    reject = await client.post(
        f"{ADMIN_LIST_PATH}/{first['id']}/reject", headers=admin_headers
    )
    assert reject.status_code == 200
    assert reject.json()["status"] == "rejected"

    repost = await client.post(
        BA_PATH, json=_payload(dni="351" + "69999"), headers=applicant_headers
    )
    assert repost.status_code == 201, repost.text
    assert repost.json()["id"] == first["id"]


@pytest.mark.asyncio
async def test_d6_list_pending_returns_only_pending_with_email(
    client, db_session
):
    await _make_user(db_session, "ba-admin-d6@example.com", UserRole.ADMIN)
    admin_headers = await _auth(client, "ba-admin-d6@example.com")

    pending_headers = await _auth(client, "ba-pending-d6@example.com")
    await _create_application(client, pending_headers)

    approved_headers = await _auth(client, "ba-approved-d6@example.com")
    approved_app = await _create_application(client, approved_headers)
    approve = await client.post(
        f"{ADMIN_LIST_PATH}/{approved_app['id']}/approve",
        headers=admin_headers,
    )
    assert approve.status_code == 200

    listing = await client.get(ADMIN_LIST_PATH, headers=admin_headers)
    assert listing.status_code == 200
    body = listing.json()
    assert body["total"] == 1
    item = body["applications"][0]
    assert item["status"] == "pending"
    assert item["email"] == "ba-pending-d6@example.com"


@pytest.mark.asyncio
async def test_d7_approve_sets_role_negocio(client, db_session):
    await _make_user(db_session, "ba-admin-d7@example.com", UserRole.ADMIN)
    admin_headers = await _auth(client, "ba-admin-d7@example.com")
    applicant_headers = await _auth(client, "ba-applicant-d7@example.com")
    application = await _create_application(client, applicant_headers)

    approve = await client.post(
        f"{ADMIN_LIST_PATH}/{application['id']}/approve", headers=admin_headers
    )
    assert approve.status_code == 200
    assert approve.json() == {"id": application["id"], "status": "approved"}

    me = await client.get("/api/v1/auth/me", headers=applicant_headers)
    body = me.json()
    assert body["role"] == "negocio"
    assert body["business_application_status"] == "approved"


@pytest.mark.asyncio
async def test_d8_reject_keeps_customer_role(client, db_session):
    await _make_user(db_session, "ba-admin-d8@example.com", UserRole.ADMIN)
    admin_headers = await _auth(client, "ba-admin-d8@example.com")
    applicant_headers = await _auth(client, "ba-applicant-d8@example.com")
    application = await _create_application(client, applicant_headers)

    reject = await client.post(
        f"{ADMIN_LIST_PATH}/{application['id']}/reject", headers=admin_headers
    )
    assert reject.status_code == 200
    assert reject.json()["status"] == "rejected"

    me = await client.get("/api/v1/auth/me", headers=applicant_headers)
    body = me.json()
    assert body["role"] == "customer"
    assert body["business_application_status"] == "rejected"


@pytest.mark.asyncio
async def test_d9_approve_already_decided_returns_409(client, db_session):
    await _make_user(db_session, "ba-admin-d9@example.com", UserRole.ADMIN)
    admin_headers = await _auth(client, "ba-admin-d9@example.com")
    applicant_headers = await _auth(client, "ba-applicant-d9@example.com")
    application = await _create_application(client, applicant_headers)

    first = await client.post(
        f"{ADMIN_LIST_PATH}/{application['id']}/approve", headers=admin_headers
    )
    assert first.status_code == 200
    second = await client.post(
        f"{ADMIN_LIST_PATH}/{application['id']}/approve", headers=admin_headers
    )
    assert second.status_code == 409


@pytest.mark.asyncio
async def test_d9_decide_nonexistent_returns_404(client, db_session):
    await _make_user(db_session, "ba-admin-d9b@example.com", UserRole.ADMIN)
    admin_headers = await _auth(client, "ba-admin-d9b@example.com")
    response = await client.post(
        f"{ADMIN_LIST_PATH}/{uuid.uuid4()}/approve", headers=admin_headers
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "La solicitud de negocio no existe."


@pytest.mark.asyncio
async def test_admin_endpoints_forbid_customer(client, db_session):
    customer_headers = await _auth(client, "ba-customer-403@example.com")
    response = await client.get(ADMIN_LIST_PATH, headers=customer_headers)
    assert response.status_code == 403
    for action in ("approve", "reject"):
        response = await client.post(
            f"{ADMIN_LIST_PATH}/{uuid.uuid4()}/{action}",
            headers=customer_headers,
        )
        assert response.status_code == 403, action
