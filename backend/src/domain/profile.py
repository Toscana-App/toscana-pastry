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


def normalize_phone(value: str) -> str:
    """Normaliza al formato doméstico: código de área + número, sin 0 ni 15.

    Acepta "3571 499595", "03571 15 499595", "+54 357 15 499595",
    "0054 357 15 499595" y devuelve solo dígitos ("3571499595").
    El prefijo móvil "15" se busca tras el código de área (2 a 4 dígitos).
    """
    digits = re.sub(r"\D", "", value)
    if digits.startswith("0054"):
        digits = digits[4:]
    elif digits.startswith("54") and len(digits) > MIN_PHONE_DIGITS + 2:
        digits = digits[2:]
    digits = digits.removeprefix("0")
    for area_len in (4, 3, 2):
        if len(digits) > area_len + 2 and digits[area_len : area_len + 2] == "15":
            candidate = digits[:area_len] + digits[area_len + 2 :]
            if len(candidate) >= MIN_PHONE_DIGITS:
                return candidate
    return digits


def clean_phone(value: str) -> str:
    normalized = normalize_phone(value)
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