"""UC-08: registro público con email + contraseña (rol customer).

El registro crea una cuenta cliente; negocio/admin siguen siendo roles
fijados a nivel de datos, nunca por API pública.
"""

from domain.auth.emails import normalize_email
from domain.auth.passwords import (
    hash_password,
    validate_password,
    validate_password_strength,
)
from domain.models import User, UserRole
from domain.repositories import UserRepository


class EmailAlreadyRegisteredError(Exception):
    """El email ya tiene cuenta (RFC-P1-14: 400 con código, sin detalle extra)."""


class RegisterUser:
    def __init__(self, user_repo: UserRepository):
        self.user_repo = user_repo

    async def execute(
        self, email: str, password: str, first_name: str | None = None
    ) -> User:
        validate_password(password)
        normalized_email = normalize_email(email)
        # RF-P1-19: fortaleza ANTES que el check de email duplicado —
        # password débil con email desconocido debe dar el mismo 422 (D6).
        validate_password_strength(password, [normalized_email, first_name])
        existing = await self.user_repo.get_by_email(normalized_email)
        if existing is not None:
            raise EmailAlreadyRegisteredError(normalized_email)
        user = User(
            email=normalized_email,
            role=UserRole.CUSTOMER,
            first_name=first_name.strip() if first_name else None,
            password_hash=hash_password(password),
        )
        await self.user_repo.save(user)
        return user
