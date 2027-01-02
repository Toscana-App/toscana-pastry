"""Order cancellation by the customer and its request (US-CAN-01).

"Cancellation requested" is not a state of the order machine: the order stays
`new` with `cancel_requested_at` set until Toscana accepts (cancels) or
dismisses it.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from domain.order import Order


class CancelledBy(StrEnum):
    CUSTOMER = "customer"
    ADMIN = "admin"
    SYSTEM = "system"


OTHER_REASON = "Otro motivo"
# The reasons the portal dialog offers, stored as the customer read them.
CANCEL_REASONS: tuple[str, ...] = (
    "Me equivoqué al pedir",
    "Cambié la fecha",
    OTHER_REASON,
)
MAX_CANCEL_NOTE_LENGTH = 200


class CancelOutcome(StrEnum):
    CANCELLED = "cancelled"
    REQUESTED = "requested"


class CancellationError(ValueError):
    """Base of the cancellation errors; the message is Spanish."""


_NOT_CANCELLABLE_CONFIRMED = (
    "Toscana ya confirmó este pedido, así que no se puede cancelar desde acá."
)
_NOT_CANCELLABLE_MESSAGES: dict[str, str] = {
    "delivered": "Este pedido ya se entregó, así que no se puede cancelar.",
    "cancelled:admin": "Toscana canceló este pedido.",
    "cancelled:system": (
        "Este pedido ya se canceló porque venció el plazo para pagarlo."
    ),
    "cancelled:customer": "Ya cancelaste este pedido.",
}


class OrderNotCancellableError(CancellationError):
    """The message follows the order's real state (review of #267)."""

    def __init__(
        self, status: str | None = None, cancelled_by: str | None = None
    ) -> None:
        key = f"{status}:{cancelled_by}" if status == "cancelled" else str(status)
        super().__init__(_NOT_CANCELLABLE_MESSAGES.get(key, _NOT_CANCELLABLE_CONFIRMED))


class CancelValidationError(CancellationError):
    pass


class CancelRequestPendingError(CancellationError):
    def __init__(self) -> None:
        super().__init__(
            "El cliente pidió cancelar este pedido. Aceptá o descartá la solicitud "
            "antes de confirmarlo."
        )


class NoCancelRequestError(CancellationError):
    def __init__(self) -> None:
        super().__init__("Este pedido no tiene una solicitud de cancelación pendiente.")


def validate_cancel_reason(
    reason: str | None, note: str | None
) -> tuple[str | None, str | None]:
    """Reason from the list (or none); a note only with "Otro motivo"."""
    if reason is not None and reason not in CANCEL_REASONS:
        raise CancelValidationError("Elegí un motivo de la lista.")
    cleaned = (note or "").strip() or None
    if cleaned is not None:
        if reason != OTHER_REASON:
            raise CancelValidationError(
                "La nota solo se puede sumar con el motivo «Otro motivo»."
            )
        if len(cleaned) > MAX_CANCEL_NOTE_LENGTH:
            raise CancelValidationError(
                f"La nota admite hasta {MAX_CANCEL_NOTE_LENGTH} caracteres."
            )
    return reason, cleaned


@dataclass(frozen=True)
class CancelResult:
    order: "Order"
    outcome: CancelOutcome
