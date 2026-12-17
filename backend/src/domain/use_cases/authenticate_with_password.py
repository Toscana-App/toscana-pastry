"""UC-09: login con email + contraseña (RF-P1-15).

Respuesta genérica ante credenciales inválidas (anti-enumeración): 401
idéntico si el email no existe o si la cuenta no tiene contraseña.
Rehash transparente de parámetros de argon2 en el próximo login exitoso.
"""

from domain.auth.lockout import normalize_email
from domain.auth.passwords import (
    DUMMY_HASH,
    check_needs_rehash,
    hash_password,
    verify_password,
)
from domain.models import User
from domain.repositories import UserRepository


class InvalidCredentialsError(Exception):
    """Email o contraseña incorrectos (401 genérico, sin revelar cuál)."""


class AuthenticateWithPassword:
    def __init__(self, user_repo: UserRepository):
        self.user_repo = user_repo

    async def execute(self, email: str, password: str) -> User:
        normalized_email = normalize_email(email)
        user = await self.user_repo.get_by_email(normalized_email)
        stored_hash = user.password_hash if user is not None else None
        if stored_hash is None:
            # Igual tiempo de verificación: no filtrar cuentas por timing.
            verify_password(DUMMY_HASH, password)
            raise InvalidCredentialsError(normalized_email)
        if not verify_password(stored_hash, password):
            raise InvalidCredentialsError(normalized_email)
        if check_needs_rehash(stored_hash):
            await self.user_repo.set_password_hash(user.id, hash_password(password))
        return user
