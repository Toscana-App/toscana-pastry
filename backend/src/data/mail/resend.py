"""Adapter de Resend vía API REST (httpx; sin dependencias nuevas).

- Sin `RESEND_API_KEY` (o sin `EMAILS_FROM_EMAIL`) → `is_configured = False`:
  el endpoint degrada a 503 `mail_not_configured` (RF-P1-16), nunca a 500.
- `RESEND_API_BASE` es configurable para pruebas (no se llama a la API real).
"""

import logging

import httpx

from domain.email import EmailMessage, EmailSender, MailDeliveryError

logger = logging.getLogger(__name__)

DEFAULT_RESEND_API_BASE = "https://api.resend.com"


class ResendEmailSender(EmailSender):
    def __init__(
        self,
        api_key: str = "",
        api_base: str = DEFAULT_RESEND_API_BASE,
        from_email: str = "",
        timeout_seconds: float = 10.0,
    ):
        self.api_key = (api_key or "").strip()
        self.api_base = (api_base or DEFAULT_RESEND_API_BASE).rstrip("/")
        self.from_email = (from_email or "").strip()
        self.timeout_seconds = timeout_seconds
        self.is_configured = bool(self.api_key and self.from_email)

    async def send(self, message: EmailMessage) -> None:
        if not self.is_configured:
            raise MailDeliveryError("Resend no configurado")
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.post(
                f"{self.api_base}/emails",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "from": self.from_email,
                    "to": [message.to],
                    "subject": message.subject,
                    "html": message.html,
                },
            )
        if response.status_code >= 300:
            # No exponer el body de Resend en logs de producción en detalle.
            logger.error(
                "Resend rejectó el envío (status %s, to=%s)",
                response.status_code,
                message.to,
            )
            raise MailDeliveryError(f"status {response.status_code}")
