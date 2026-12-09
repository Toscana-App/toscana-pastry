"""Máquina de estados de pedidos (GoF State) — única dueña del ciclo de vida.

Valores persistentes (API, frontend, BD), siempre en inglés snake_case:
    new / confirmed / preparing / pending_delivery / delivered / cancelled

Máquina:
    new -> confirmed -> preparing -> pending_delivery -> delivered
    new -> cancelled           (O5/S4: sin efecto de stock)
    confirmed -> cancelled
    preparing -> cancelled

El mecanismo (lookup, labels, transición validada) es compartido vía
``domain.state_machine``; este módulo aporta la máquina concreta y el
contrato histórico de errores (``InvalidStatusTransitionError``).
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


class OrderStatus(StrEnum):
    NEW = "new"
    CONFIRMED = "confirmed"
    PREPARING = "preparing"
    PENDING_DELIVERY = "pending_delivery"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class InvalidStatusTransitionError(InvalidTransitionError):
    """Transicion no permitida por la maquina de estados de pedidos."""


class OrderState(State[OrderStatus]):
    """Base de dominio: levanta el error historico del modulo."""

    error_cls = InvalidStatusTransitionError


class NewState(OrderState):
    @property
    def status(self) -> OrderStatus:
        return OrderStatus.NEW

    @property
    def label(self) -> str:
        return "Nuevo"

    @property
    def transitions(self) -> Mapping[OrderStatus, OrderStatus]:
        # O5/S4: sin efecto de stock; ver e2e B5
        return {
            OrderStatus.CONFIRMED: OrderStatus.CONFIRMED,
            OrderStatus.CANCELLED: OrderStatus.CANCELLED,
        }


class ConfirmedState(OrderState):
    @property
    def status(self) -> OrderStatus:
        return OrderStatus.CONFIRMED

    @property
    def label(self) -> str:
        return "Confirmado"

    @property
    def transitions(self) -> Mapping[OrderStatus, OrderStatus]:
        return {
            OrderStatus.PREPARING: OrderStatus.PREPARING,
            OrderStatus.CANCELLED: OrderStatus.CANCELLED,
        }


class PreparingState(OrderState):
    @property
    def status(self) -> OrderStatus:
        return OrderStatus.PREPARING

    @property
    def label(self) -> str:
        return "Pendiente preparación"

    @property
    def transitions(self) -> Mapping[OrderStatus, OrderStatus]:
        return {
            OrderStatus.PENDING_DELIVERY: OrderStatus.PENDING_DELIVERY,
            OrderStatus.CANCELLED: OrderStatus.CANCELLED,
        }


class PendingDeliveryState(OrderState):
    @property
    def status(self) -> OrderStatus:
        return OrderStatus.PENDING_DELIVERY

    @property
    def label(self) -> str:
        return "Pendiente entrega"

    @property
    def transitions(self) -> Mapping[OrderStatus, OrderStatus]:
        return {OrderStatus.DELIVERED: OrderStatus.DELIVERED}


class DeliveredState(OrderState):
    @property
    def status(self) -> OrderStatus:
        return OrderStatus.DELIVERED

    @property
    def label(self) -> str:
        return "Entregado"

    @property
    def transitions(self) -> Mapping[OrderStatus, OrderStatus]:
        return {}


class CancelledState(OrderState):
    @property
    def status(self) -> OrderStatus:
        return OrderStatus.CANCELLED

    @property
    def label(self) -> str:
        return "Cancelado"

    @property
    def transitions(self) -> Mapping[OrderStatus, OrderStatus]:
        return {}


_ORDER_STATES: Final[Tuple[OrderState, ...]] = (
    NewState(),
    ConfirmedState(),
    PreparingState(),
    PendingDeliveryState(),
    DeliveredState(),
    CancelledState(),
)

order_state_machine: StateMachine[OrderStatus] = StateMachine(
    _ORDER_STATES, status_cls=OrderStatus, error_cls=InvalidStatusTransitionError
)

ORDER_STATUS_LABELS: Final[dict[str, str]] = make_labels(_ORDER_STATES)


def state_for(status: str | OrderStatus) -> OrderState | None:
    """Estado de la maquina para un valor, o None si es desconocido."""
    return cast("OrderState | None", order_state_machine.state_for(status))


def is_known_status(status: str | OrderStatus) -> bool:
    """True si el valor pertenece a la maquina."""
    return order_state_machine.is_known_status(status)


def transition(
    current: str | OrderStatus, target: str | OrderStatus
) -> OrderStatus:
    """Transicion validada. Mantiene el contrato de error historico.

    Levanta InvalidStatusTransitionError si el estado origen o destino no
    pertenece a la maquina, o si la transicion no esta permitida.
    """
    return order_state_machine.transition(current, target)
