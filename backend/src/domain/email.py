"""Puerto de envío de email (transversal).

El dominio define el contrato; el adapter SMTP/HTTP vive en `data/mail`.
La configuración del proveedor se chequea en la API antes de responder
(503 explícita, RF-P1-16); los fallos de envío se loguean sin fallar la
operación principal.
"""

from dataclasses import dataclass, field
from typing import Tuple


class MailDeliveryError(Exception):
    """El proveedor rechazó el envío."""


class MailAlreadySentError(MailDeliveryError):
    """The Idempotency-Key was already used: the mail went in an earlier try."""


@dataclass(frozen=True, slots=True)
class EmailAttachment:
    """Adjunto en base64. `content_id` lo convierte en embebible vía cid:.

    Gmail y otros clientes eliminan los data-URI base64 del HTML; la forma
    estándar de embeber imágenes (logo, etc.) es un adjunto con content-id
    referenciado como `<img src="cid:...">`.
    """

    filename: str
    content_b64: str
    content_id: str = ""


@dataclass(frozen=True, slots=True)
class EmailMessage:
    to: str
    subject: str
    html: str
    attachments: Tuple[EmailAttachment, ...] = field(default_factory=tuple)
    # US-MAIL-01: plain-text version, extra headers (List-Unsubscribe) and a
    # key the provider uses to drop a repeated send.
    text: str = ""
    headers: Tuple[Tuple[str, str], ...] = field(default_factory=tuple)
    idempotency_key: str | None = None


class EmailSender:
    """Puerto (interface) para envío de emails transaccionales."""

    is_configured: bool = False

    async def send(self, message: EmailMessage) -> None:
        raise NotImplementedError
