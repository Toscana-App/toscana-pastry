"""Máquina de estados GoF compartida (base para pedidos y pagos).

Aporta el mecanismo (lookup por estado, labels derivados, transición
validada) sin duplicar el plomado en cada dominio. Cada módulo define
su propio error histórico (subclase de ``InvalidTransitionError``) y lo
inyecta vía ``error_cls``: el contrato de errores y de mensajes de cada
máquina no cambia al compartir la base.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from enum import StrEnum
from typing import ClassVar, Dict, Generic, Mapping, Tuple, Type, TypeVar

S = TypeVar("S", bound=StrEnum)


class InvalidTransitionError(ValueError):
    """Transición no permitida por la máquina de estados.

    Contrato histórico de mensajes: ``Transicion invalida: <from> -> <to>``
    (los tests de pedidos y pagos lo asumen literal).
    """

    def __init__(self, current: str, target: str):
        self.current = current
        self.target = target
        super().__init__(f"Transicion invalida: {current} -> {target}")


class State(ABC, Generic[S]):
    """Estado base para una máquina de estados GoF.

    ``transitions`` acepta cualquier forma declarativa (dict
    ``{target: target}`` o tuple de destinos); la base solo asume que es
    consultable con ``in``. El error de transición invalida lo aporta el
    módulo vía ``error_cls`` (contrato histórico de cada dominio).
    """

    error_cls: ClassVar[Type[InvalidTransitionError]] = InvalidTransitionError

    @property
    @abstractmethod
    def status(self) -> S:
        ...

    @property
    @abstractmethod
    def label(self) -> str:
        ...

    @property
    @abstractmethod
    def transitions(self) -> Mapping[S, S] | Tuple[S, ...]:
        ...

    def can_transition_to(self, target: S) -> bool:
        return target in self.transitions

    def transition_to(self, target: S) -> S:
        if target not in self.transitions:
            raise self.error_cls(str(self.status), str(target))
        return target


class StateMachine(Generic[S]):
    """Máquina de estados GoF completa.

    ``status_cls`` es la clase ``StrEnum`` concreta: en tiempo de ejecución
    la genérica no conoce su parámetro de tipo, así que el lookup y la
    resolución de destinos se hacen contra ella.
    """

    def __init__(
        self,
        states: Tuple[State[S], ...],
        status_cls: Type[S],
        error_cls: Type[InvalidTransitionError] = InvalidTransitionError,
    ):
        self._state_by_status: Dict[S, State[S]] = {
            state.status: state for state in states
        }
        self._status_cls: Type[S] = status_cls
        self._error_cls: Type[InvalidTransitionError] = error_cls

    def state_for(self, status: str | S) -> State[S] | None:
        try:
            return self._state_by_status[self._status_cls(status)]
        except (ValueError, KeyError):
            return None

    def is_known_status(self, status: str | S) -> bool:
        return self.state_for(status) is not None

    def transition(self, current: str | S, target: str | S) -> S:
        state = self.state_for(current)
        if state is None:
            raise self._error_cls(str(current), str(target))
        try:
            resolved_target = self._status_cls(target)
        except ValueError:
            raise self._error_cls(str(current), str(target)) from None
        return state.transition_to(resolved_target)


def make_labels(states: Tuple[State[S], ...]) -> Dict[str, str]:
    """Diccionario global de labels derivado de los estados."""
    return {state.status.value: state.label for state in states}
