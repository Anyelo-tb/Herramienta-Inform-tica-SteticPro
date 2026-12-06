"""Modelos inmutables para el motor puro de planeación de SteticPro.

Todas las horas se expresan como minutos enteros desde la apertura de la jornada.
Los intervalos ocupados usan la convención semiabierta [inicio, fin): dos bloques
pueden tocarse en un extremo sin solaparse.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from math import isfinite
from typing import Hashable


class EngineValidationError(ValueError):
    """Entrada inconsistente para el motor matemático."""


class MissingPlanningParameters(EngineValidationError):
    """Faltan parámetros que son indispensables para planear la solicitud."""


def _require_integer(value: object, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise EngineValidationError(f"{field_name} debe ser un número entero de minutos.")
    return value


def _require_finite_number(value: object, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EngineValidationError(f"{field_name} debe ser numérico.")
    number = float(value)
    if not isfinite(number):
        raise EngineValidationError(f"{field_name} debe ser finito.")
    return number


@dataclass(frozen=True, slots=True)
class TimeInterval:
    """Intervalo [start_minute, end_minute), expresado desde la apertura."""

    start_minute: int
    end_minute: int

    def __post_init__(self) -> None:
        start = _require_integer(self.start_minute, "El inicio del intervalo")
        end = _require_integer(self.end_minute, "El fin del intervalo")
        if start < 0:
            raise EngineValidationError("El inicio del intervalo no puede ser negativo.")
        if end <= start:
            raise EngineValidationError("El fin del intervalo debe ser posterior al inicio.")

    @property
    def duration_minutes(self) -> int:
        return self.end_minute - self.start_minute

    def overlaps(self, other: "TimeInterval") -> bool:
        """Devuelve True cuando los intervalos semiabiertos se cruzan."""
        return (
            self.start_minute < other.end_minute
            and other.start_minute < self.end_minute
        )

    def contains(self, other: "TimeInterval") -> bool:
        return (
            self.start_minute <= other.start_minute
            and other.end_minute <= self.end_minute
        )


@dataclass(frozen=True, slots=True)
class Procedure:
    """Datos de un procedimiento; los parámetros ausentes permanecen como None."""

    procedure_id: Hashable
    name: str
    mu_minutes: float | None
    sigma_minutes: float | None
    rho_minutes: float | None
    requires_machine: bool
    active: bool = True

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise EngineValidationError("El procedimiento debe tener un nombre.")
        for value, label, strictly_positive in (
            (self.mu_minutes, "μ", True),
            (self.sigma_minutes, "σ", False),
            (self.rho_minutes, "ρ", False),
        ):
            if value is None:
                continue
            number = _require_finite_number(value, label)
            if strictly_positive and number <= 0:
                raise EngineValidationError("μ debe ser mayor que cero.")
            if not strictly_positive and number < 0:
                raise EngineValidationError(f"{label} no puede ser negativo.")
        if not isinstance(self.requires_machine, bool):
            raise EngineValidationError("requires_machine debe ser booleano.")


@dataclass(frozen=True, slots=True)
class PlanningParameters:
    """Parámetros usados por el planeador.

    k, delta y grid_minutes aceptan None para representar configuración incompleta.
    delta solo es obligatorio cuando el procedimiento solicitado usa la máquina.
    """

    horizon_minutes: int
    k: float | None
    delta_minutes: float | None
    grid_minutes: int | None

    def __post_init__(self) -> None:
        horizon = _require_integer(self.horizon_minutes, "La duración de jornada T")
        if horizon <= 0:
            raise EngineValidationError("La duración de jornada T debe ser positiva.")
        if self.k is not None:
            if _require_finite_number(self.k, "k") < 0:
                raise EngineValidationError("k no puede ser negativo.")
        if self.delta_minutes is not None:
            if _require_finite_number(self.delta_minutes, "δ") < 0:
                raise EngineValidationError("δ no puede ser negativo.")
        if self.grid_minutes is not None:
            grid = _require_integer(self.grid_minutes, "La grilla g")
            if grid <= 0:
                raise EngineValidationError("La grilla g debe ser un entero positivo.")


@dataclass(frozen=True, slots=True)
class BufferBlock:
    """Pausa de una cabina o de todo el centro cuando cabin_id es None."""

    interval: TimeInterval
    label: str = "Pausa"
    cabin_id: int | None = None

    def __post_init__(self) -> None:
        if self.cabin_id is not None and (isinstance(self.cabin_id, bool) or self.cabin_id not in (1, 2, 3)):
            raise EngineValidationError("La cabina de la pausa no es válida.")


@dataclass(frozen=True, slots=True)
class ScheduledAppointment:
    """Cita ya confirmada; su bloque reservado no se modifica al planear otra."""

    appointment_id: Hashable
    procedure_id: Hashable
    start_minute: int
    reserved_minutes: int
    cabin_id: int
    requires_machine: bool

    def __post_init__(self) -> None:
        start = _require_integer(self.start_minute, "El inicio de la cita")
        duration = _require_integer(self.reserved_minutes, "La duración reservada")
        cabin = _require_integer(self.cabin_id, "El identificador de cabina")
        if start < 0:
            raise EngineValidationError("El inicio de la cita no puede ser negativo.")
        if duration <= 0:
            raise EngineValidationError("La duración reservada debe ser positiva.")
        if cabin not in (1, 2, 3):
            raise EngineValidationError("La cabina debe ser 1, 2 o 3.")
        if not isinstance(self.requires_machine, bool):
            raise EngineValidationError("requires_machine debe ser booleano.")

    @property
    def interval(self) -> TimeInterval:
        return TimeInterval(self.start_minute, self.start_minute + self.reserved_minutes)


@dataclass(frozen=True, slots=True)
class PreferredWindow:
    """Ventana opcional aceptada por el cliente, relativa a la apertura.

    Si un extremo es None, se usa el límite correspondiente de la jornada.
    El bloque completo de la cita debe caber dentro de la ventana.
    """

    start_minute: int | None = None
    end_minute: int | None = None

    def __post_init__(self) -> None:
        if self.start_minute is not None:
            _require_integer(self.start_minute, "El inicio de la ventana")
            if self.start_minute < 0:
                raise EngineValidationError("El inicio de la ventana no puede ser negativo.")
        if self.end_minute is not None:
            _require_integer(self.end_minute, "El fin de la ventana")
            if self.end_minute <= 0:
                raise EngineValidationError("El fin de la ventana debe ser positivo.")
        if (
            self.start_minute is not None
            and self.end_minute is not None
            and self.end_minute <= self.start_minute
        ):
            raise EngineValidationError("La ventana preferida debe tener duración positiva.")


@dataclass(frozen=True, slots=True)
class BlockCalculation:
    """Desglose auditable del bloque teórico y del bloque ajustado a la grilla."""

    rho_minutes: float
    mu_minutes: float
    k: float
    sigma_minutes: float
    k_sigma_minutes: float
    machine_margin_minutes: float
    raw_minutes: float
    reserved_minutes: int
    grid_rounding_minutes: float


@dataclass(frozen=True, slots=True)
class CandidateSlot:
    """Una franja factible encontrada por la heurística."""

    start_minute: int
    end_minute: int
    cabin_id: int
    gap_start_minute: int
    gap_end_minute: int
    gap_slack_minutes: int
    cabin_load_minutes: int

    @property
    def reserved_minutes(self) -> int:
        return self.end_minute - self.start_minute


@dataclass(frozen=True, slots=True)
class PlanningResult:
    """Recomendación y alternativas; options tiene inicios no repetidos."""

    block: BlockCalculation
    feasible_slots_count: int
    options: tuple[CandidateSlot, ...]
    decision_rule: str | None

    @property
    def recommendation(self) -> CandidateSlot | None:
        return self.options[0] if self.options else None

    @property
    def alternatives(self) -> tuple[CandidateSlot, ...]:
        return self.options[1:]


@dataclass(frozen=True, slots=True)
class AvailableDateSuggestion:
    """Fecha futura con al menos una franja factible."""

    day: date
    planning_result: PlanningResult
