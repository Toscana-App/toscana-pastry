import datetime
import uuid
from dataclasses import dataclass, replace

from domain.business_application import (
    ApplicationAlreadyDecided,
    ApplicationNotAllowed,
    ApplicationNotFoundError,
    BusinessApplication,
    BusinessApplicationRepository,
    BusinessApplicationStatus,
    clean_city,
    clean_dni,
    clean_first_name,
    clean_last_name,
    clean_street_line_1,
)
from domain.models import UserRole
from domain.repositories import OrderRepository, TenantRepository, UserRepository


class ApplyForBusiness:

    def __init__(
        self,
        application_repo: BusinessApplicationRepository,
        user_repo: UserRepository,
        tenant_repo: TenantRepository,
        order_repo: OrderRepository,
    ):
        self._application_repo = application_repo
        self._user_repo = user_repo
        self._tenant_repo = tenant_repo
        self._order_repo = order_repo

    async def execute(
        self,
        user_id: str,
        first_name: str,
        last_name: str,
        dni: str,
        street_line_1: str,
        city: str,
    ) -> BusinessApplication:
        user = await self._user_repo.get_by_id(user_id)
        if user is None or user.role != UserRole.CUSTOMER:
            raise ApplicationNotAllowed(
                "Solo cuentas de cliente pueden aplicar a negocio."
            )

        tenant = await self._tenant_repo.get_by_user_id(user_id)
        if tenant is not None:
            raise ApplicationNotAllowed("Ya tenés un negocio.")

        _, total = await self._order_repo.list_orders(
            None, str(user_id), None, None, None, 1, 1
        )
        if total > 0:
            raise ApplicationNotAllowed(
                "Ya no podés aplicar a negocio porque tenés pedidos."
            )

        existing = await self._application_repo.get_by_user_id(user_id)
        if (
            existing is not None
            and existing.status == BusinessApplicationStatus.PENDING
        ):
            raise ApplicationNotAllowed("Ya tenés una solicitud en revisión.")

        application = BusinessApplication(
            id=existing.id if existing is not None else str(uuid.uuid4()),
            user_id=str(user_id),
            first_name=clean_first_name(first_name),
            last_name=clean_last_name(last_name),
            dni=clean_dni(dni),
            street_line_1=clean_street_line_1(street_line_1),
            city=clean_city(city),
            status=BusinessApplicationStatus.PENDING,
            decided_at=None,
        )
        return await self._application_repo.save(application)


class GetMyBusinessApplication:

    def __init__(self, application_repo: BusinessApplicationRepository):
        self._application_repo = application_repo

    async def execute(self, user_id: str) -> BusinessApplication:
        application = await self._application_repo.get_by_user_id(user_id)
        if application is None:
            raise ApplicationNotFoundError(
                "No existe una solicitud de negocio para este usuario."
            )
        return application


@dataclass
class BusinessApplicationItem:
    id: str
    user_id: str
    email: str | None
    first_name: str
    last_name: str
    dni: str
    street_line_1: str
    city: str
    status: BusinessApplicationStatus
    created_at: datetime.datetime


class ListBusinessApplications:

    def __init__(
        self,
        application_repo: BusinessApplicationRepository,
        user_repo: UserRepository,
    ):
        self._application_repo = application_repo
        self._user_repo = user_repo

    async def execute(
        self, status: BusinessApplicationStatus = BusinessApplicationStatus.PENDING
    ) -> list[BusinessApplicationItem]:
        applications = await self._application_repo.list(status)
        items: list[BusinessApplicationItem] = []
        for application in applications:
            user = await self._user_repo.get_by_id(application.user_id)
            items.append(
                BusinessApplicationItem(
                    id=application.id,
                    user_id=application.user_id,
                    email=user.email if user else None,
                    first_name=application.first_name,
                    last_name=application.last_name,
                    dni=application.dni,
                    street_line_1=application.street_line_1,
                    city=application.city,
                    status=application.status,
                    created_at=application.created_at,
                )
            )
        return items


class DecideBusinessApplication:

    def __init__(
        self,
        application_repo: BusinessApplicationRepository,
        user_repo: UserRepository,
    ):
        self._application_repo = application_repo
        self._user_repo = user_repo

    async def execute(self, application_id: str, decision: str) -> BusinessApplication:
        application = await self._application_repo.get_by_id(application_id)
        if application is None:
            raise ApplicationNotFoundError("La solicitud de negocio no existe.")
        if application.status != BusinessApplicationStatus.PENDING:
            raise ApplicationAlreadyDecided("La solicitud ya fue decidida.")

        if decision == "approve":
            application = replace(
                application,
                status=BusinessApplicationStatus.APPROVED,
                decided_at=datetime.datetime.now(datetime.UTC),
            )
            user = await self._user_repo.get_by_id(application.user_id)
            if user is not None:
                user = replace(user, role=UserRole.NEGOCIO)
            # Rol + aplicacion en una sola transaccion (ADR 0001).
            return await self._application_repo.apply_decision(
                application, user
            )
        elif decision == "reject":
            application = replace(
                application,
                status=BusinessApplicationStatus.REJECTED,
                decided_at=datetime.datetime.now(datetime.UTC),
            )
        else:
            raise ValueError("Decisión inválida.")

        return await self._application_repo.save(application)