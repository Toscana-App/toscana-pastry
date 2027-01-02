import datetime
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum

from domain.models import User

MIN_DNI_LENGTH = 7
MAX_DNI_LENGTH = 8
MAX_FIRST_NAME_LENGTH = 60
MAX_LAST_NAME_LENGTH = 80
MAX_STREET_LINE_1_LENGTH = 120
MAX_CITY_LENGTH = 80


class BusinessApplicationStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class ApplicationNotAllowed(Exception):
    pass


class ApplicationNotFoundError(Exception):
    pass


class ApplicationAlreadyDecided(Exception):
    pass


def clean_dni(value: str) -> str:
    digits = re.sub(r"\D", "", value.strip())
    if len(digits) < MIN_DNI_LENGTH or len(digits) > MAX_DNI_LENGTH:
        raise ValueError("El DNI no es válido (7 u 8 dígitos)")
    return digits


def clean_first_name(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("El nombre es requerido")
    if len(cleaned) > MAX_FIRST_NAME_LENGTH:
        raise ValueError(
            f"El nombre debe tener {MAX_FIRST_NAME_LENGTH} caracteres o menos"
        )
    return cleaned


def clean_last_name(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("El apellido es requerido")
    if len(cleaned) > MAX_LAST_NAME_LENGTH:
        raise ValueError(
            f"El apellido debe tener {MAX_LAST_NAME_LENGTH} caracteres o menos"
        )
    return cleaned


def clean_street_line_1(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("La calle y número son requeridos")
    if len(cleaned) > MAX_STREET_LINE_1_LENGTH:
        raise ValueError(
            f"La calle y número debe tener {MAX_STREET_LINE_1_LENGTH} caracteres o menos"
        )
    return cleaned


def clean_city(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("La ciudad es requerida")
    if len(cleaned) > MAX_CITY_LENGTH:
        raise ValueError(f"La ciudad debe tener {MAX_CITY_LENGTH} caracteres o menos")
    return cleaned


@dataclass
class BusinessApplication:
    id: str
    user_id: str
    first_name: str
    last_name: str
    dni: str
    street_line_1: str
    city: str
    status: BusinessApplicationStatus
    created_at: datetime.datetime = field(
        default_factory=lambda: datetime.datetime.now(datetime.UTC)
    )
    decided_at: datetime.datetime | None = None


class BusinessApplicationRepository(ABC):
    @abstractmethod
    async def get_by_user_id(self, user_id: str) -> BusinessApplication | None:
        pass

    @abstractmethod
    async def get_by_id(self, application_id: str) -> BusinessApplication | None:
        pass

    async def get_by_id_for_update(
        self, application_id: str
    ) -> BusinessApplication | None:
        """Read the application and hold it until the transaction ends, so two
        decisions on it run one after the other."""
        return await self.get_by_id(application_id)

    @abstractmethod
    async def list(
        self, status: BusinessApplicationStatus | None
    ) -> list[BusinessApplication]:
        pass

    @abstractmethod
    async def save(self, application: BusinessApplication) -> BusinessApplication:
        pass

    @abstractmethod
    async def apply_decision(
        self,
        application: BusinessApplication,
        user: User | None = None,
    ) -> BusinessApplication:
        """Persiste la decision de la aplicacion (y el rol del usuario si se
        pasa) en una sola transaccion (ADR 0001)."""
        pass
