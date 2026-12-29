"""Primitiva apply_decision: aplicacion + rol del usuario en una sola
transaccion (ADR 0001)."""

import pytest
import pytest_asyncio
from sqlalchemy.exc import IntegrityError

from data.repositories.sql_business_application_repository import (
    SQLBusinessApplicationRepository,
)
from data.repositories.sql_user_repository import SQLUserRepository
from domain.business_application import (
    BusinessApplication,
    BusinessApplicationStatus,
)
from domain.models import User, UserRole


@pytest_asyncio.fixture
async def app_repository(db_session):
    return SQLBusinessApplicationRepository(db_session)


@pytest_asyncio.fixture
async def user_repository(db_session):
    return SQLUserRepository(db_session)


def _user(email: str, role: UserRole = UserRole.CUSTOMER) -> User:
    return User(email=email, role=role)


def _application(
    user_id: str, status: BusinessApplicationStatus
) -> BusinessApplication:
    return BusinessApplication(
        id="app-1",
        user_id=user_id,
        first_name="Gaspar",
        last_name="Spalla",
        dni="12345678",
        street_line_1="Calle 1 123",
        city="Rio Tercero",
        status=status,
    )


@pytest.mark.asyncio
async def test_apply_decision_persists_application_and_user_in_one_commit(
    app_repository: SQLBusinessApplicationRepository,
    user_repository: SQLUserRepository,
):
    user = _user("dueño@negocio.com")
    await user_repository.save(user)
    application = _application(user.id, BusinessApplicationStatus.PENDING)
    await app_repository.save(application)

    approved = _application(user.id, BusinessApplicationStatus.APPROVED)
    promoted = User(
        id=user.id,
        email=user.email,
        role=UserRole.NEGOCIO,
        google_id=user.google_id,
        first_name=user.first_name,
        last_name=user.last_name,
        birthdate=user.birthdate,
        phone=user.phone,
    )
    result = await app_repository.apply_decision(approved, promoted)

    assert result.status == BusinessApplicationStatus.APPROVED
    stored_app = await app_repository.get_by_id("app-1")
    assert stored_app is not None
    assert stored_app.status == BusinessApplicationStatus.APPROVED
    stored_user = await user_repository.get_by_id(user.id)
    assert stored_user is not None
    assert stored_user.role == UserRole.NEGOCIO


@pytest.mark.asyncio
async def test_apply_decision_rolls_back_application_when_user_write_fails(
    app_repository: SQLBusinessApplicationRepository,
    user_repository: SQLUserRepository,
):
    # Un user que viola la unique de email fuerza el fallo del commit:
    # la aplicacion debe quedarse intacta (una sola transaccion).
    other = _user("otro@negocio.com")
    await user_repository.save(other)
    user = _user("dueño@negocio.com")
    await user_repository.save(user)
    application = _application(user.id, BusinessApplicationStatus.PENDING)
    await app_repository.save(application)

    approved = _application(user.id, BusinessApplicationStatus.APPROVED)
    conflicting_user = User(
        id=user.id,
        email="otro@negocio.com",  # unique violation
        role=UserRole.NEGOCIO,
    )

    with pytest.raises(IntegrityError):
        await app_repository.apply_decision(approved, conflicting_user)

    stored_app = await app_repository.get_by_id("app-1")
    assert stored_app is not None
    assert stored_app.status == BusinessApplicationStatus.PENDING
    stored_user = await user_repository.get_by_id(user.id)
    assert stored_user is not None
    assert stored_user.role == UserRole.CUSTOMER
