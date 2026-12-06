import datetime
import re
from dataclasses import dataclass

from domain.models import User

MIN_NAME_LENGTH = 1
MAX_NAME_LENGTH = 60
MIN_PHONE_DIGITS = 8
MAX_PHONE_DIGITS = 15
MIN_BIRTHDATE_YEAR = 1900


class ProfileValidationError(Exception):
    pass


def clean_name(value: str) -> str:
    cleaned = value.strip()
    if len(cleaned) < MIN_NAME_LENGTH:
        raise ProfileValidationError("El nombre es requerido")
    if len(cleaned) > MAX_NAME_LENGTH:
        raise ProfileValidationError(
            f"El nombre debe tener {MAX_NAME_LENGTH} caracteres o menos"
        )
    return cleaned


def clean_phone(value: str) -> str:
    normalized = re.sub(r"\D", "", value)
    if len(normalized) < MIN_PHONE_DIGITS or len(normalized) > MAX_PHONE_DIGITS:
        raise ProfileValidationError(
            f"El teléfono debe tener entre {MIN_PHONE_DIGITS} y {MAX_PHONE_DIGITS} dígitos"
        )
    return normalized


def clean_birthdate(value: str) -> datetime.date:
    try:
        birthdate = datetime.date.fromisoformat(value)
    except ValueError:
        raise ProfileValidationError("La fecha de nacimiento no es válida")
    if birthdate.year < MIN_BIRTHDATE_YEAR:
        raise ProfileValidationError(
            f"La fecha de nacimiento debe ser desde el año {MIN_BIRTHDATE_YEAR}"
        )
    if birthdate >= datetime.date.today():
        raise ProfileValidationError("La fecha de nacimiento no puede ser futura")
    return birthdate


@dataclass(frozen=True)
class UserProfile:

    first_name: str | None = None
    last_name: str | None = None
    birthdate: datetime.date | None = None
    phone: str | None = None

    @property
    def onboarding_complete(self) -> bool:
        return (
            self.first_name is not None
            and self.last_name is not None
            and self.birthdate is not None
            and self.phone is not None
        )

    @classmethod
    def from_user(cls, user: User) -> "UserProfile":
        return cls(
            first_name=user.first_name,
            last_name=user.last_name,
            birthdate=user.birthdate,
            phone=user.phone,
        )