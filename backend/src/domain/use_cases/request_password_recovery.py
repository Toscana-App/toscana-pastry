"""UC-10: solicitud de recuperación de contraseña (RF-P1-16).

Corre fuera del request (BackgroundTasks): el llamante responde 202 sin
esperar al envío. Orden: crear el token nuevo → enviar → revocar los
anteriores solo si el envío salió bien. Si el envío falla, el link
anterior sigue sirviendo. La revocación respeta un corte temporal:
un envío lento no revoca un link más nuevo.
El armado del mail se inyecta por constructor: la plantilla lee un
PNG del disco y eso no es dominio.
"""

import datetime
import logging
from collections.abc import Callable

from domain.auth.emails import normalize_email
from domain.auth.reset_tokens import generate_reset_token, reset_token_expires_at
from domain.email import EmailMessage, EmailSender
from domain.repositories import PasswordResetTokenRepository, UserRepository

logger = logging.getLogger(__name__)

EmailBuilder = Callable[[str, str], EmailMessage]


class RequestPasswordRecovery:
    def __init__(
        self,
        user_repo: UserRepository,
        reset_token_repo: PasswordResetTokenRepository,
        mail_sender: EmailSender,
        public_app_url: str,
        build_email: EmailBuilder,
    ):
        self.user_repo = user_repo
        self.reset_token_repo = reset_token_repo
        self.mail_sender = mail_sender
        self.public_app_url = public_app_url
        self.build_email = build_email

    async def execute(self, email: str) -> None:
        user = await self.user_repo.get_by_email(normalize_email(email))
        if user is None:
            return
        created_before = datetime.datetime.now(datetime.UTC)
        token, token_hash = generate_reset_token()
        await self.reset_token_repo.create(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=reset_token_expires_at(),
        )
        link = f"{self.public_app_url.rstrip('/')}/recuperar?token={token}"
        try:
            await self.mail_sender.send(self.build_email(user.email, link))
        except Exception as exc:  # noqa: BLE001 - background: nunca propaga
            logger.error(
                "Fallo el envío del email de recuperación (user_id=%s): %s",
                user.id,
                type(exc).__name__,
            )
            return
        await self.reset_token_repo.revoke_others(
            user.id, except_token_hash=token_hash, created_before=created_before
        )
