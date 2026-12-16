"""UC-10: solicitud de recuperación de contraseña (RF-P1-16).

Respuesta genérica siempre (202): no se revela si el email existe.
Token opaco de un solo uso (solo se guarda su SHA-256), TTL 1 hora.
Sin proveedor de mail configurado → MailNotConfiguredError (503 explícita).
"""

from domain.auth.reset_tokens import generate_reset_token, reset_token_expires_at
from domain.email import EmailMessage, EmailSender, MailNotConfiguredError
from domain.repositories import PasswordResetTokenRepository, UserRepository
from data.mail.templates import build_password_reset_email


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
        user = await self.user_repo.get_by_email(email.strip().lower())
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
        await self.mail_sender.send(build_password_reset_email(user.email, link))
