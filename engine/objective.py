"""Cálculo puro de la función objetivo de una jornada ejecutada.

Todas las horas son minutos relativos a la apertura. Este módulo no accede a
SQLite, Streamlit, HTTP ni al reloj del sistema.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Hashable, Iterable

from engine.models import EngineValidationError

_FINAL_STATES = {
    "atendida",
    "no_asistio",
    "cancelada_tolerancia",
    "cancelada_previa",
}


def _number(value: object, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EngineValidationError(f"{field} debe ser numérico.")
    result = float(value)
    if not isfinite(result):
        raise EngineValidationError(f"{field} debe ser finito.")
    return result


@dataclass(frozen=True, slots=True)
class ObjectiveWeights:
    """Pesos configurados por el usuario para Z1, Z2 y Z3."""

    w1: float
    w2: float
    w3: float

    def __post_init__(self) -> None:
        for name in ("w1", "w2", "w3"):
            value = _number(getattr(self, name), name)
            if value < 0:
                raise EngineValidationError(f"{name} no puede ser negativo.")


@dataclass(frozen=True, slots=True)
class ExecutedAppointment:
    """Datos mínimos de una cita para evaluar la jornada.

    `scheduled_start_minute` es relativo a apertura. Los tiempos reales también
    son relativos a apertura; `arrival_minute` puede ser negativo si llegó antes
    de abrir, lo cual no agrega espera por sí mismo.
    """

    appointment_id: Hashable
    cabin_id: int
    scheduled_start_minute: float
    final_status: str
    arrival_minute: float | None = None
    service_start_minute: float | None = None
    service_finish_minute: float | None = None
    requires_machine: bool = False

    def __post_init__(self) -> None:
        if isinstance(self.cabin_id, bool) or self.cabin_id not in (1, 2, 3):
            raise EngineValidationError("La cabina de la cita debe ser 1, 2 o 3.")
        scheduled = _number(self.scheduled_start_minute, "El inicio programado")
        if scheduled < 0:
            raise EngineValidationError("El inicio programado no puede ser negativo.")
        if self.final_status not in _FINAL_STATES:
            raise EngineValidationError("La cita debe tener un estado final reconocido.")
        if not isinstance(self.requires_machine, bool):
            raise EngineValidationError("requires_machine debe ser booleano.")

        for value, label in (
            (self.arrival_minute, "La llegada real"),
            (self.service_start_minute, "El inicio real"),
            (self.service_finish_minute, "El fin real"),
        ):
            if value is not None:
                _number(value, label)

        if self.final_status == "atendida":
            if any(
                value is None
                for value in (
                    self.arrival_minute,
                    self.service_start_minute,
                    self.service_finish_minute,
                )
            ):
                raise EngineValidationError(
                    "Una cita atendida requiere llegada, inicio y fin reales."
                )
            assert self.arrival_minute is not None
            assert self.service_start_minute is not None
            assert self.service_finish_minute is not None
            if self.service_start_minute < max(
                self.arrival_minute, self.scheduled_start_minute
            ):
                raise EngineValidationError(
                    "El inicio real no puede ser anterior a la llegada ni al inicio programado."
                )
            if self.service_finish_minute <= self.service_start_minute:
                raise EngineValidationError("El fin real debe ser posterior al inicio real.")
        elif self.service_start_minute is not None or self.service_finish_minute is not None:
            raise EngineValidationError(
                "Una cita no atendida no puede tener inicio ni fin de servicio."
            )
        elif self.final_status == "no_asistio" and self.arrival_minute is not None:
            raise EngineValidationError("Una inasistencia no puede tener llegada registrada.")
        elif self.final_status == "cancelada_previa" and self.arrival_minute is not None:
            raise EngineValidationError(
                "Una cancelación previa no puede tener llegada registrada."
            )


@dataclass(frozen=True, slots=True)
class AppointmentObjectiveDetail:
    appointment_id: Hashable
    cabin_id: int
    final_status: str
    scheduled_start_minute: float
    arrival_minute: float | None
    service_start_minute: float | None
    service_finish_minute: float | None
    lateness_minutes: float | None
    waiting_minutes: float | None
    service_duration_minutes: float | None
    requires_machine: bool


@dataclass(frozen=True, slots=True)
class CabinObjectiveDetail:
    cabin_id: int
    service_count: int
    last_finish_minute: float
    workload_minutes: float
    overtime_minutes: float
    idle_minutes: float


@dataclass(frozen=True, slots=True)
class ObjectiveResult:
    horizon_minutes: int
    attended_count: int
    no_show_count: int
    tolerance_cancelled_count: int
    prior_cancelled_count: int
    z1_waiting_minutes: float | None
    z2_overtime_minutes: float
    z3_idle_minutes: float
    weighted_z1: float | None
    weighted_z2: float
    weighted_z3: float
    z_total: float | None
    weights: ObjectiveWeights
    appointments: tuple[AppointmentObjectiveDetail, ...]
    cabins: tuple[CabinObjectiveDetail, ...]
    warnings: tuple[str, ...]


def calculate_objective(
    appointments: Iterable[ExecutedAppointment],
    *,
    horizon_minutes: int,
    weights: ObjectiveWeights,
) -> ObjectiveResult:
    """Calcula Z1, Z2, Z3 y Z conforme a la sección 3.4 de SPEC.md."""
    if isinstance(horizon_minutes, bool) or not isinstance(horizon_minutes, int):
        raise EngineValidationError("La duración T debe ser un entero de minutos.")
    if horizon_minutes <= 0:
        raise EngineValidationError("La duración T debe ser positiva.")
    if not isinstance(weights, ObjectiveWeights):
        raise EngineValidationError("Se requieren los pesos w1, w2 y w3.")

    items = tuple(appointments)
    identifiers = [item.appointment_id for item in items]
    if len(identifiers) != len(set(identifiers)):
        raise EngineValidationError("Hay identificadores de cita duplicados.")

    waits: list[float] = []
    by_cabin: dict[int, list[ExecutedAppointment]] = {1: [], 2: [], 3: []}
    details: list[AppointmentObjectiveDetail] = []
    no_show_count = 0
    tolerance_cancelled_count = 0
    prior_cancelled_count = 0

    for item in items:
        if not isinstance(item, ExecutedAppointment):
            raise EngineValidationError(
                "Todas las entradas deben ser instancias de ExecutedAppointment."
            )
        lateness = (
            item.arrival_minute - item.scheduled_start_minute
            if item.arrival_minute is not None
            else None
        )
        waiting: float | None = None
        duration: float | None = None
        if item.final_status == "atendida":
            assert item.arrival_minute is not None
            assert item.service_start_minute is not None
            assert item.service_finish_minute is not None
            waiting = item.service_start_minute - max(
                item.arrival_minute, item.scheduled_start_minute
            )
            duration = item.service_finish_minute - item.service_start_minute
            waits.append(waiting)
            by_cabin[item.cabin_id].append(item)
        elif item.final_status == "no_asistio":
            no_show_count += 1
        elif item.final_status == "cancelada_tolerancia":
            tolerance_cancelled_count += 1
        elif item.final_status == "cancelada_previa":
            prior_cancelled_count += 1

        details.append(
            AppointmentObjectiveDetail(
                appointment_id=item.appointment_id,
                cabin_id=item.cabin_id,
                final_status=item.final_status,
                scheduled_start_minute=float(item.scheduled_start_minute),
                arrival_minute=(float(item.arrival_minute) if item.arrival_minute is not None else None),
                service_start_minute=(float(item.service_start_minute) if item.service_start_minute is not None else None),
                service_finish_minute=(float(item.service_finish_minute) if item.service_finish_minute is not None else None),
                lateness_minutes=lateness,
                waiting_minutes=waiting,
                service_duration_minutes=duration,
                requires_machine=item.requires_machine,
            )
        )

    cabin_details: list[CabinObjectiveDetail] = []
    for cabin_id in (1, 2, 3):
        cabin_items = by_cabin[cabin_id]
        if cabin_items:
            finishes = [float(item.service_finish_minute) for item in cabin_items]
            durations = [
                float(item.service_finish_minute) - float(item.service_start_minute)
                for item in cabin_items
            ]
            last_finish = max(finishes)
            workload = sum(durations)
        else:
            # Convención expresa del informe: F_c = 0 y U_c = 0.
            last_finish = 0.0
            workload = 0.0
        overtime = max(0.0, last_finish - horizon_minutes)
        idle = float(horizon_minutes) - workload
        cabin_details.append(
            CabinObjectiveDetail(
                cabin_id=cabin_id,
                service_count=len(cabin_items),
                last_finish_minute=last_finish,
                workload_minutes=workload,
                overtime_minutes=overtime,
                idle_minutes=idle,
            )
        )

    z1 = sum(waits) / len(waits) if waits else None
    z2 = sum(item.overtime_minutes for item in cabin_details) / 3.0
    z3 = sum(item.idle_minutes for item in cabin_details) / 3.0
    weighted_z1 = weights.w1 * z1 if z1 is not None else None
    weighted_z2 = weights.w2 * z2
    weighted_z3 = weights.w3 * z3
    z_total = (
        weighted_z1 + weighted_z2 + weighted_z3
        if weighted_z1 is not None
        else None
    )

    warnings: list[str] = []
    if z1 is None:
        warnings.append(
            "No hubo citas atendidas: Z1 y Z total no se pueden calcular porque no existe promedio de espera."
        )
    for cabin in cabin_details:
        if cabin.idle_minutes < 0:
            warnings.append(
                f"La cabina {cabin.cabin_id} tiene U_c mayor que T; su inactividad se conserva negativa "
                "según la fórmula del informe."
            )
        if cabin.last_finish_minute > horizon_minutes:
            warnings.append(
                f"La cabina {cabin.cabin_id} terminó después del cierre de la jornada."
            )

    return ObjectiveResult(
        horizon_minutes=horizon_minutes,
        attended_count=len(waits),
        no_show_count=no_show_count,
        tolerance_cancelled_count=tolerance_cancelled_count,
        prior_cancelled_count=prior_cancelled_count,
        z1_waiting_minutes=z1,
        z2_overtime_minutes=z2,
        z3_idle_minutes=z3,
        weighted_z1=weighted_z1,
        weighted_z2=weighted_z2,
        weighted_z3=weighted_z3,
        z_total=z_total,
        weights=weights,
        appointments=tuple(details),
        cabins=tuple(cabin_details),
        warnings=tuple(warnings),
    )
