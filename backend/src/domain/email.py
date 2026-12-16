"""Puerto de envío de email (transversal).

El dominio define el contrato; el adapter SMTP/HTTP vive en `data/mail`.
Los use cases lanzan `MailNotConfiguredError` (degrada a 503 explícita) o
dejan que `MailDeliveryError` se loguee sin fallar la operación principal
(RF-P1-16: sin proveedor → 503, nunca 500 genérico).
"""

from dataclasses import dataclass


class MailNotConfiguredError(Exception):
    """El proveedor de email no está configurado en este entorno."""


class MailDeliveryError(Exception):
    """El proveedor rechazó el envío."""


@dataclass(frozen=True, slots=True)
class EmailMessage:
    to: str
    subject: str
    html: str


class EmailSender:
    """Puerto (interface) para envío de emails transaccionales."""

    is_configured: bool = False

    async def send(self, message: EmailMessage) -> None:
        raise NotImplementedError
