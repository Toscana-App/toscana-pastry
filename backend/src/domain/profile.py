import datetime
from dataclasses import dataclass

from domain.dates import local_today
from domain.models import User
from domain.whatsapp_provider import normalize_e164

MIN_NAME_LENGTH = 1
MAX_NAME_LENGTH = 60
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
    """Normaliza a E.164 reutilizando la normalización existente del dominio.

    Usa `normalize_e164` (domain/whatsapp_provider, la misma del flujo de
    checkout/WhatsApp): devuelve el número en E.164 (código de país +
    número), el mismo formato que usa el checkout.
    """
    try:
        return normalize_e164(value)
    except ValueError:
        raise ProfileValidationError(
            "El teléfono no es válido (formato esperado: +54XXXXXXXXXX)"
        ) from None


def clean_birthdate(value: str) -> datetime.date:
    try:
        birthdate = datetime.date.fromisoformat(value)
    except ValueError as exc:
        raise ProfileValidationError("La fecha de nacimiento no es válida") from exc
    if birthdate.year < MIN_BIRTHDATE_YEAR:
        raise ProfileValidationError(
            f"La fecha de nacimiento debe ser desde el año {MIN_BIRTHDATE_YEAR}"
        )
    if birthdate >= local_today():
        raise ProfileValidationError("La fecha de nacimiento no puede ser futura")
    return birthdate


@dataclass(frozen=True)
class UserProfile:
    first_name: str | None = None
    last_name: str | None = None
    birthdate: datetime.date | None = None
    phone: str | None = None
    order_status_emails: bool = True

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
            order_status_emails=user.order_status_emails,
        )
