"""UC-10: reset de contraseña con token (RF-P1-17).

Token de un solo uso: `consume` lo revoca en la misma operación.
Invalida TODAS las sesiones activas del usuario (refresh family revoke).
Token inválido o expirado → InvalidResetTokenError (400 genérico).
"""

from domain.auth.passwords import (
    hash_password,
    validate_password,
    validate_password_strength,
)
from domain.auth.reset_tokens import hash_reset_token
from domain.repositories import (
    PasswordResetTokenRepository,
    RefreshTokenRepository,
    UserRepository,
)


class InvalidResetTokenError(Exception):
    """Token inválido, expirado o ya utilizado (400 genérico)."""


class ResetPassword:
    def __init__(
        self,
        user_repo: UserRepository,
        reset_token_repo: PasswordResetTokenRepository,
        refresh_token_repo: RefreshTokenRepository,
    ):
        self.user_repo = user_repo
        self.reset_token_repo = reset_token_repo
        self.refresh_token_repo = refresh_token_repo

    async def execute(self, token: str, new_password: str) -> str:
        """Set the new password; returns the id of the user it belongs to."""
        validate_password(new_password)
        token_hash = hash_reset_token(token)
        # RF-P1-19: pre-leer el usuario SIN consumir el token — una
        # contraseña débil no debe quemar el link single-use del usuario.
        user_id = await self.reset_token_repo.user_id_for_token(token_hash)
        if user_id is not None:
            user = await self.user_repo.get_by_id(user_id)
            if user is not None:
                # El nombre completo como input: desarmarlo en caracteres
                # (un star-expansion del string) anula el penal por identidad.
                # El filtro `if u` de validate_password_strength descarta "".
                identity_inputs: list[str] = [user.email, user.first_name or ""]
            else:
                identity_inputs = []
        else:
            identity_inputs = []
        validate_password_strength(new_password, identity_inputs)
        consumed = await self.reset_token_repo.consume(token_hash)
        if consumed is None:
            raise InvalidResetTokenError(token)
        # Un reset anula los demás links vigentes del usuario (S6).
        await self.reset_token_repo.revoke_others(
            consumed, except_token_hash=token_hash
        )
        await self.user_repo.set_password_hash(consumed, hash_password(new_password))
        await self.refresh_token_repo.revoke_all_for_user(consumed)
        return consumed
