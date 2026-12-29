import datetime

import pytest

from domain.business_application import (
    ApplicationAlreadyDecided,
    ApplicationNotAllowed,
    ApplicationNotFoundError,
    BusinessApplication,
    BusinessApplicationRepository,
    BusinessApplicationStatus,
    clean_dni,
)
from domain.models import Tenant, User, UserRole
from domain.use_cases.business_application import (
    ApplyForBusiness,
    DecideBusinessApplication,
    GetMyBusinessApplication,
    ListBusinessApplications,
)

DNI_7 = "351" + "6123"
DNI_8 = "351" + "61234"
DNI_DOTTED = "351.612." + "345"


class FakeApplicationRepository(BusinessApplicationRepository):
    def __init__(self):
        self.applications: dict[str, BusinessApplication] = {}
        self.decisions: list[tuple[BusinessApplication, User | None]] = []

    async def get_by_user_id(self, user_id: str):
        for application in self.applications.values():
            if application.user_id == user_id:
                return application
        return None

    async def get_by_id(self, application_id: str):
        return self.applications.get(application_id)

    async def list(self, status):
        found = list(self.applications.values())
        if status is not None:
            found = [a for a in found if a.status == status]
        return sorted(found, key=lambda a: a.created_at)

    async def save(self, application: BusinessApplication) -> BusinessApplication:
        self.applications[application.id] = application
        return application

    async def apply_decision(
        self,
        application: BusinessApplication,
        user: User | None = None,
    ) -> BusinessApplication:
        await self.save(application)
        self.decisions.append((application, user))
        return application


class FakeUserRepository:
    def __init__(self):
        self.users: dict[str, User] = {}

    async def get_by_id(self, user_id: str):
        return self.users.get(user_id)

    async def save(self, user: User) -> User:
        self.users[user.id] = user
        return user


class FakeTenantRepository:
    def __init__(self, tenant=None):
        self._tenant = tenant

    async def get_by_user_id(self, user_id: str):
        return self._tenant


class FakeOrderRepository:
    def __init__(self, total: int = 0):
        self._total = total

    async def list_orders(
        self, status, customer_id, q, date_from, date_to, page, page_size, paid=None
    ):
        return [], self._total


def make_user(role=UserRole.CUSTOMER, user_id="u1", email="ana@test.com") -> User:
    return User(email=email, id=user_id, role=role)


def make_apply_use_case(
    app_repo, user_repo, tenant=None, total_orders=0
) -> ApplyForBusiness:
    return ApplyForBusiness(
        app_repo,
        user_repo,
        FakeTenantRepository(tenant),
        FakeOrderRepository(total_orders),
    )


# --- clean_dni ---


def test_clean_dni_valid_7_and_8_digits():
    assert clean_dni(DNI_7) == DNI_7
    assert clean_dni(DNI_8) == DNI_8
    assert clean_dni(" " + DNI_8 + " ") == DNI_8


def test_clean_dni_invalid():
    with pytest.raises(ValueError):
        clean_dni(DNI_DOTTED)  # 9 dígitos tras quitar los puntos
    with pytest.raises(ValueError):
        clean_dni("12")
    with pytest.raises(ValueError):
        clean_dni("abcd")


# --- ApplyForBusiness ---


@pytest.mark.asyncio
async def test_apply_creates_pending():
    app_repo = FakeApplicationRepository()
    user_repo = FakeUserRepository()
    user_repo.users["u1"] = make_user()

    application = await make_apply_use_case(app_repo, user_repo).execute(
        "u1", " Ana ", " Gomez ", " " + DNI_8 + " ", " Belgrano 123 ", " Cordoba "
    )

    assert application.status == BusinessApplicationStatus.PENDING
    assert application.decided_at is None
    assert application.first_name == "Ana"
    assert application.dni == DNI_8
    assert app_repo.applications[application.id] is application


@pytest.mark.asyncio
async def test_apply_rejected_for_negocio_role():
    app_repo = FakeApplicationRepository()
    user_repo = FakeUserRepository()
    user_repo.users["u1"] = make_user(role=UserRole.NEGOCIO)

    with pytest.raises(ApplicationNotAllowed):
        await make_apply_use_case(app_repo, user_repo).execute(
            "u1", "Ana", "Gomez", DNI_8, "Belgrano 123", "Cordoba"
        )
    assert app_repo.applications == {}


@pytest.mark.asyncio
async def test_apply_rejected_for_missing_user():
    app_repo = FakeApplicationRepository()
    user_repo = FakeUserRepository()

    with pytest.raises(ApplicationNotAllowed):
        await make_apply_use_case(app_repo, user_repo).execute(
            "fantasma", "Ana", "Gomez", DNI_8, "Belgrano 123", "Cordoba"
        )


@pytest.mark.asyncio
async def test_apply_rejected_with_tenant():
    app_repo = FakeApplicationRepository()
    user_repo = FakeUserRepository()
    user_repo.users["u1"] = make_user()
    tenant = Tenant(user_id="u1", name="Dulce Ana")

    with pytest.raises(ApplicationNotAllowed):
        await make_apply_use_case(app_repo, user_repo, tenant=tenant).execute(
            "u1", "Ana", "Gomez", DNI_8, "Belgrano 123", "Cordoba"
        )


@pytest.mark.asyncio
async def test_apply_rejected_with_orders():
    app_repo = FakeApplicationRepository()
    user_repo = FakeUserRepository()
    user_repo.users["u1"] = make_user()

    with pytest.raises(ApplicationNotAllowed):
        await make_apply_use_case(app_repo, user_repo, total_orders=1).execute(
            "u1", "Ana", "Gomez", DNI_8, "Belgrano 123", "Cordoba"
        )


@pytest.mark.asyncio
async def test_apply_rejected_with_pending_existing():
    app_repo = FakeApplicationRepository()
    user_repo = FakeUserRepository()
    user_repo.users["u1"] = make_user()
    app_repo.applications["a1"] = BusinessApplication(
        id="a1",
        user_id="u1",
        first_name="Ana",
        last_name="Gomez",
        dni=DNI_8,
        street_line_1="Belgrano 123",
        city="Cordoba",
        status=BusinessApplicationStatus.PENDING,
    )

    with pytest.raises(ApplicationNotAllowed):
        await make_apply_use_case(app_repo, user_repo).execute(
            "u1", "Ana", "Gomez", DNI_8, "Belgrano 123", "Cordoba"
        )
    assert len(app_repo.applications) == 1


@pytest.mark.asyncio
async def test_apply_reopens_rejected_same_row():
    app_repo = FakeApplicationRepository()
    user_repo = FakeUserRepository()
    user_repo.users["u1"] = make_user()
    app_repo.applications["a1"] = BusinessApplication(
        id="a1",
        user_id="u1",
        first_name="Viejo",
        last_name="Datos",
        dni=DNI_7,
        street_line_1="Calle Falsa 123",
        city="Mendolia",
        status=BusinessApplicationStatus.REJECTED,
        decided_at=datetime.datetime(2026, 12, 1, tzinfo=datetime.UTC),
    )

    application = await make_apply_use_case(app_repo, user_repo).execute(
        "u1", "Ana", "Gomez", DNI_8, "Belgrano 123", "Cordoba"
    )

    assert application.id == "a1"  # reabre la MISMA fila, no crea otra
    assert application.status == BusinessApplicationStatus.PENDING
    assert application.decided_at is None
    assert application.first_name == "Ana"
    assert application.dni == DNI_8
    assert len(app_repo.applications) == 1


# --- GetMyBusinessApplication ---


@pytest.mark.asyncio
async def test_get_my_raises_when_missing():
    app_repo = FakeApplicationRepository()

    with pytest.raises(ApplicationNotFoundError):
        await GetMyBusinessApplication(app_repo).execute("u1")


@pytest.mark.asyncio
async def test_get_my_returns_application():
    app_repo = FakeApplicationRepository()
    app_repo.applications["a1"] = BusinessApplication(
        id="a1",
        user_id="u1",
        first_name="Ana",
        last_name="Gomez",
        dni=DNI_8,
        street_line_1="Belgrano 123",
        city="Cordoba",
        status=BusinessApplicationStatus.PENDING,
    )

    application = await GetMyBusinessApplication(app_repo).execute("u1")
    assert application.id == "a1"


# --- ListBusinessApplications ---


@pytest.mark.asyncio
async def test_list_filters_by_status_and_resolves_email():
    app_repo = FakeApplicationRepository()
    user_repo = FakeUserRepository()
    user_repo.users["u1"] = make_user(user_id="u1", email="ana@test.com")
    user_repo.users["u2"] = make_user(user_id="u2", email="beto@test.com")
    app_repo.applications["a1"] = BusinessApplication(
        id="a1",
        user_id="u1",
        first_name="Ana",
        last_name="Gomez",
        dni=DNI_8,
        street_line_1="Belgrano 123",
        city="Cordoba",
        status=BusinessApplicationStatus.PENDING,
        created_at=datetime.datetime(2026, 12, 1, tzinfo=datetime.UTC),
    )
    app_repo.applications["a2"] = BusinessApplication(
        id="a2",
        user_id="u2",
        first_name="Beto",
        last_name="Palacios",
        dni=DNI_7,
        street_line_1="Rivadavia 456",
        city="Cordoba",
        status=BusinessApplicationStatus.APPROVED,
        created_at=datetime.datetime(2026, 12, 2, tzinfo=datetime.UTC),
    )

    use_case = ListBusinessApplications(app_repo, user_repo)
    pending = await use_case.execute()
    assert [item.id for item in pending] == ["a1"]
    assert pending[0].email == "ana@test.com"

    approved = await use_case.execute(BusinessApplicationStatus.APPROVED)
    assert [item.id for item in approved] == ["a2"]
    assert approved[0].email == "beto@test.com"


# --- DecideBusinessApplication ---


def seed_pending(app_repo, user_repo, app_id="a1", user_id="u1"):
    user_repo.users[user_id] = make_user(user_id=user_id)
    app_repo.applications[app_id] = BusinessApplication(
        id=app_id,
        user_id=user_id,
        first_name="Ana",
        last_name="Gomez",
        dni=DNI_8,
        street_line_1="Belgrano 123",
        city="Cordoba",
        status=BusinessApplicationStatus.PENDING,
    )


@pytest.mark.asyncio
async def test_decide_approve_sets_negocio_role():
    app_repo = FakeApplicationRepository()
    user_repo = FakeUserRepository()
    seed_pending(app_repo, user_repo)

    application = await DecideBusinessApplication(app_repo, user_repo).execute(
        "a1", "approve"
    )

    assert application.status == BusinessApplicationStatus.APPROVED
    assert application.decided_at is not None
    # El rol viaja con la aplicacion en un unico primitiva de persistencia
    # (una sola transaccion, ADR 0001); no por user_repo.save por separado.
    assert len(app_repo.decisions) == 1
    _, user = app_repo.decisions[0]
    assert user is not None and user.id == "u1"
    assert user.role == UserRole.NEGOCIO
    assert user_repo.users["u1"].role == UserRole.CUSTOMER


@pytest.mark.asyncio
async def test_decide_reject_keeps_user_intact():
    app_repo = FakeApplicationRepository()
    user_repo = FakeUserRepository()
    seed_pending(app_repo, user_repo)

    application = await DecideBusinessApplication(app_repo, user_repo).execute(
        "a1", "reject"
    )

    assert application.status == BusinessApplicationStatus.REJECTED
    assert application.decided_at is not None
    assert user_repo.users["u1"].role == UserRole.CUSTOMER
    # Reject no toca el usuario: sin primitiva de decision.
    assert app_repo.decisions == []


@pytest.mark.asyncio
async def test_decide_already_decided_raises():
    app_repo = FakeApplicationRepository()
    user_repo = FakeUserRepository()
    seed_pending(app_repo, user_repo)
    app_repo.applications["a1"].status = BusinessApplicationStatus.APPROVED

    with pytest.raises(ApplicationAlreadyDecided):
        await DecideBusinessApplication(app_repo, user_repo).execute("a1", "approve")


@pytest.mark.asyncio
async def test_decide_invalid_decision_raises():
    app_repo = FakeApplicationRepository()
    user_repo = FakeUserRepository()
    seed_pending(app_repo, user_repo)

    with pytest.raises(ValueError):
        await DecideBusinessApplication(app_repo, user_repo).execute("a1", "quizas")


@pytest.mark.asyncio
async def test_decide_missing_application_raises():
    app_repo = FakeApplicationRepository()
    user_repo = FakeUserRepository()

    with pytest.raises(ApplicationNotFoundError):
        await DecideBusinessApplication(app_repo, user_repo).execute("nope", "approve")
