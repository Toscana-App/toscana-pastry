"""Puerto de envío de email (transversal).

El dominio define el contrato; el adapter SMTP/HTTP vive en `data/mail`.
Los use cases lanzan `MailNotConfiguredError` (degrada a 503 explícita) o
dejan que `MailDeliveryError` se loguee sin fallar la operación principal
(RF-P1-16: sin proveedor → 503, nunca 500 genérico).
"""

from dataclasses import dataclass, field
from typing import Tuple


class MailNotConfiguredError(Exception):
    """El proveedor de email no está configurado en este entorno."""


class MailDeliveryError(Exception):
    """El proveedor rechazó el envío."""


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


class EmailSender:
    """Puerto (interface) para envío de emails transaccionales."""

    is_configured: bool = False

    async def send(self, message: EmailMessage) -> None:
        raise NotImplementedError
