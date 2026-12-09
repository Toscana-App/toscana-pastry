"""Maquina de estados de pago (GoF State) — unica dueña del flujo de pagos.

Valores persistentes (API, frontend, BD), siempre en inglés snake_case:
    pending / approved / rejected / failed

Semantica: `approved` es terminal (paid es monotónico); un intento
rechazado o fallido solo lo desbloquea un `approved`. El origen `None`
(sin evento de provider registrado aún) transiciona a cualquier valor.

El mecanismo (lookup, labels, transición validada) es compartido vía
``domain.state_machine``; este módulo aporta la máquina concreta y el
contrato histórico de errores (``InvalidPaymentTransitionError``).
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final, Mapping, Tuple, cast

from domain.state_machine import (
    InvalidTransitionError,
    State,
    StateMachine,
    make_labels,
)


class PaymentStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    FAILED = "failed"


class InvalidPaymentTransitionError(InvalidTransitionError):
    """Transicion de pago no permitida por la maquina (mismo contrato que pedidos)."""


class PaymentState(State[PaymentStatus]):
    """Base de dominio: levanta el error historico del modulo."""

    error_cls = InvalidPaymentTransitionError


class PendingState(PaymentState):
    @property
    def status(self) -> PaymentStatus:
        return PaymentStatus.PENDING

    @property
    def label(self) -> str:
        return "Pagando"

    @property
    def transitions(self) -> Mapping[PaymentStatus, PaymentStatus]:
        return {
            PaymentStatus.APPROVED: PaymentStatus.APPROVED,
            PaymentStatus.REJECTED: PaymentStatus.REJECTED,
            PaymentStatus.FAILED: PaymentStatus.FAILED,
        }


class ApprovedState(PaymentState):
    @property
    def status(self) -> PaymentStatus:
        return PaymentStatus.APPROVED

    @property
    def label(self) -> str:
        return "Aprobado"

    @property
    def transitions(self) -> Mapping[PaymentStatus, PaymentStatus]:
        return {}


class RejectedState(PaymentState):
    @property
    def status(self) -> PaymentStatus:
        return PaymentStatus.REJECTED

    @property
    def label(self) -> str:
        return "Rechazado"

    @property
    def transitions(self) -> Mapping[PaymentStatus, PaymentStatus]:
        return {PaymentStatus.APPROVED: PaymentStatus.APPROVED}


class FailedState(PaymentState):
    @property
    def status(self) -> PaymentStatus:
        return PaymentStatus.FAILED

    @property
    def label(self) -> str:
        return "Fallido"

    @property
    def transitions(self) -> Mapping[PaymentStatus, PaymentStatus]:
        return {PaymentStatus.APPROVED: PaymentStatus.APPROVED}


_ALL_STATES: Final[Tuple[PaymentState, ...]] = (
    PendingState(),
    ApprovedState(),
    RejectedState(),
    FailedState(),
)

payment_state_machine: StateMachine[PaymentStatus] = StateMachine(
    _ALL_STATES, status_cls=PaymentStatus, error_cls=InvalidPaymentTransitionError
)

PAYMENT_STATUS_LABELS: Final[dict[str, str]] = make_labels(_ALL_STATES)


def state_for(status: str | PaymentStatus) -> PaymentState | None:
    """Estado de la maquina para un valor, o None si es desconocido."""
    return cast("PaymentState | None", payment_state_machine.state_for(status))


def is_known_payment_status(status: str | PaymentStatus) -> bool:
    """True si el valor pertenece a la maquina."""
    return payment_state_machine.is_known_status(status)


def transition(
    current: str | PaymentStatus | None, target: str | PaymentStatus
) -> PaymentStatus:
    """Transicion validada. Mantiene el contrato de error de O1.

    `current=None` (sin evento de provider aún) transiciona a cualquier
    valor conocido. Levanta InvalidPaymentTransitionError si el origen o
    destino no pertenece a la maquina, o si la transicion no esta permitida.
    """
    if current is None:
        try:
            return PaymentStatus(target)
        except ValueError:
            raise InvalidPaymentTransitionError("None", str(target)) from None
    return payment_state_machine.transition(current, target)
