"""Adapter de Resend vía API REST (httpx; sin dependencias nuevas).

- Sin `RESEND_API_KEY` (o sin `EMAILS_FROM_EMAIL`) → `is_configured = False`:
  el endpoint degrada a 503 `mail_not_configured` (RF-P1-16), nunca a 500.
- `RESEND_API_BASE` es configurable para pruebas (no se llama a la API real).
"""

import logging

import httpx

from domain.email import (
    EmailMessage,
    EmailSender,
    MailAlreadySentError,
    MailDeliveryError,
)

logger = logging.getLogger(__name__)

DEFAULT_RESEND_API_BASE = "https://api.resend.com"


class ResendEmailSender(EmailSender):
    def __init__(
        self,
        api_key: str = "",
        api_base: str = DEFAULT_RESEND_API_BASE,
        from_email: str = "",
        timeout_seconds: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.api_key = (api_key or "").strip()
        self.api_base = (api_base or DEFAULT_RESEND_API_BASE).rstrip("/")
        self.from_email = (from_email or "").strip()
        self.timeout_seconds = timeout_seconds
        self.transport = transport
        self.is_configured = bool(self.api_key and self.from_email)

    async def send(self, message: EmailMessage) -> None:
        if not self.is_configured:
            raise MailDeliveryError("Resend no configurado")
        payload = {
            "from": self.from_email,
            "to": [message.to],
            "subject": message.subject,
            "html": message.html,
        }
        if message.text:
            payload["text"] = message.text
        if message.headers:
            payload["headers"] = dict(message.headers)
        request_headers = {"Authorization": f"Bearer {self.api_key}"}
        if message.idempotency_key:
            # Resend drops a second send with the same key (24 h window).
            request_headers["Idempotency-Key"] = message.idempotency_key
        if message.attachments:
            # content_id permite embeber la imagen en el HTML vía cid:.
            payload["attachments"] = [
                {
                    "filename": att.filename,
                    "content": att.content_b64,
                    **({"content_id": att.content_id} if att.content_id else {}),
                }
                for att in message.attachments
            ]
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_seconds, transport=self.transport
            ) as client:
                response = await client.post(
                    f"{self.api_base}/emails",
                    headers=request_headers,
                    json=payload,
                )
        except httpx.HTTPError as exc:
            logger.error("Resend no respondió al envío: %s", type(exc).__name__)
            raise MailDeliveryError("Resend no respondió") from exc
        if (
            response.status_code == 409
            and message.idempotency_key
            and _error_name(response) == "invalid_idempotent_request"
        ):
            # Same key, another body: Resend accepted this key before.
            logger.warning("Resend ya recibió este envío (Idempotency-Key)")
            raise MailAlreadySentError("ya enviado")
        if response.status_code >= 300:
            # No exponer el body de Resend en logs de producción en detalle.
            logger.error(
                "Resend rejectó el envío (status %s)",
                response.status_code,
            )
            raise MailDeliveryError(f"status {response.status_code}")


def _error_name(response: httpx.Response) -> str | None:
    try:
        body = response.json()
    except ValueError:
        return None
    return body.get("name") if isinstance(body, dict) else None
