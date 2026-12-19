"""UC-10: solicitud de recuperación de contraseña (RF-P1-16).

Respuesta genérica siempre (202): no se revela si el email existe.
Token opaco de un solo uso (solo se guarda su SHA-256), TTL 1 hora.
Sin proveedor de mail configurado → MailNotConfiguredError (503 explícita).
"""

import logging

from domain.auth.emails import normalize_email
from domain.auth.reset_tokens import generate_reset_token, reset_token_expires_at
from domain.email import (
    EmailMessage,
    EmailSender,
    MailDeliveryError,
    MailNotConfiguredError,
)
from domain.repositories import PasswordResetTokenRepository, UserRepository
from data.mail.templates import build_password_reset_email

logger = logging.getLogger(__name__)


class RequestPasswordRecovery:
    def __init__(
        self,
        user_repo: UserRepository,
        reset_token_repo: PasswordResetTokenRepository,
        mail_sender: EmailSender,
        public_app_url: str,
    ):
        self.user_repo = user_repo
        self.reset_token_repo = reset_token_repo
        self.mail_sender = mail_sender
        self.public_app_url = public_app_url

    async def execute(self, email: str) -> None:
        user = await self.user_repo.get_by_email(normalize_email(email))
        if user is None:
            return
        if not self.mail_sender.is_configured:
            raise MailNotConfiguredError("RESEND_API_KEY no configurada")
        token, token_hash = generate_reset_token()
        # Un solo link vigente por usuario: el anterior deja de servir.
        await self.reset_token_repo.revoke_for_user(user.id)
        await self.reset_token_repo.create(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=reset_token_expires_at(),
        )
        link = f"{self.public_app_url.rstrip('/')}/recuperar?token={token}"
        try:
            await self.mail_sender.send(build_password_reset_email(user.email, link))
        except MailDeliveryError as exc:
            # RF-P1-16: proveedor configurado pero rechazo de entrega
            # (dominio caído, rate limit, ...) → se loguea y NO falla la
            # operación principal: el token persistido sigue vigente hasta
            # el TTL y la respuesta es el 202 genérico (anti-enumeración).
            logger.error(
                "Fallo el envío del email de recuperación (user_id=%s): %s",
                user.id,
                exc,
            )
