"""Ejecución determinista de agendas usando observaciones de una jornada.

El módulo es puro: no consulta reloj, base de datos, Streamlit ni servicios externos.
Todas las horas son minutos relativos a la apertura.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Hashable, Sequence

from engine.models import BufferBlock, EngineValidationError, ScheduledAppointment
from engine.objective import (
    ExecutedAppointment,
    ObjectiveResult,
    ObjectiveWeights,
    calculate_objective,
)

_FINAL_STATES = {
    "atendida",
    "no_asistio",
    "cancelada_tolerancia",
    "cancelada_previa",
}


def _finite(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EngineValidationError(f"{label} debe ser numérico.")
    converted = float(value)
    if not isfinite(converted):
        raise EngineValidationError(f"{label} debe ser finito.")
    return converted


@dataclass(frozen=True, slots=True)
class AppointmentObservation:
    """Datos observados de una cita, reutilizados en todas las agendas.

    `actual_*` se usa para reconstruir R. `lateness_minutes` y
    `service_duration_minutes` se conservan al mover la cita a otra hora.
    Una inasistencia no tiene desfase ni duración. Una cancelación por tolerancia
    puede no tener llegada registrada cuando la cancelación se hizo manualmente
    al vencer el plazo.
    """

    appointment_id: Hashable
    procedure_id: Hashable
    original_start_minute: int
    original_reserved_minutes: int
    original_cabin_id: int
    requires_machine: bool
    final_status: str
    actual_arrival_minute: float | None = None
    actual_start_minute: float | None = None
    actual_finish_minute: float | None = None
    lateness_minutes: float | None = None
    service_duration_minutes: float | None = None

    def __post_init__(self) -> None:
        if isinstance(self.original_start_minute, bool) or not isinstance(self.original_start_minute, int) or self.original_start_minute < 0:
            raise EngineValidationError("El inicio original debe ser un entero no negativo.")
        if isinstance(self.original_reserved_minutes, bool) or not isinstance(self.original_reserved_minutes, int) or self.original_reserved_minutes <= 0:
            raise EngineValidationError("La duración reservada original debe ser positiva.")
        if self.original_cabin_id not in (1, 2, 3):
            raise EngineValidationError("La cabina original debe ser 1, 2 o 3.")
        if not isinstance(self.requires_machine, bool):
            raise EngineValidationError("requires_machine debe ser booleano.")
        if self.final_status not in _FINAL_STATES:
            raise EngineValidationError("La observación tiene un estado final no reconocido.")

        numeric_fields = (
            (self.actual_arrival_minute, "Llegada real"),
            (self.actual_start_minute, "Inicio real"),
            (self.actual_finish_minute, "Fin real"),
            (self.lateness_minutes, "Desfase de puntualidad"),
            (self.service_duration_minutes, "Duración real del servicio"),
        )
        for value, label in numeric_fields:
            if value is not None:
                _finite(value, label)

        if self.final_status == "atendida":
            if any(value is None for value in (
                self.actual_arrival_minute,
                self.actual_start_minute,
                self.actual_finish_minute,
                self.lateness_minutes,
                self.service_duration_minutes,
            )):
                raise EngineValidationError("Una cita atendida requiere llegada, inicio, fin, desfase y duración.")
            assert self.actual_start_minute is not None
            assert self.actual_finish_minute is not None
            assert self.service_duration_minutes is not None
            if self.actual_finish_minute <= self.actual_start_minute or self.service_duration_minutes <= 0:
                raise EngineValidationError("La duración real de una cita atendida debe ser positiva.")
            if abs((self.actual_finish_minute - self.actual_start_minute) - self.service_duration_minutes) > 1e-9:
                raise EngineValidationError("La duración real no coincide con las horas registradas.")
        else:
            if self.actual_start_minute is not None or self.actual_finish_minute is not None or self.service_duration_minutes is not None:
                raise EngineValidationError("Una cita no atendida no puede tener inicio, fin o duración de servicio.")
            if self.final_status in {"no_asistio", "cancelada_previa"} and self.actual_arrival_minute is not None:
                raise EngineValidationError("La inasistencia o cancelación previa no puede tener llegada real.")

        if self.lateness_minutes is not None:
            expected = self.actual_arrival_minute - self.original_start_minute if self.actual_arrival_minute is not None else None
            if expected is not None and abs(expected - self.lateness_minutes) > 1e-9:
                raise EngineValidationError("El desfase no coincide con llegada real menos inicio programado.")


@dataclass(frozen=True, slots=True)
class ExecutionSimulation:
    """Resultado de ejecutar una agenda alternativa con observaciones fijas."""

    objective: ObjectiveResult
    appointments: tuple[ExecutedAppointment, ...]


def build_real_execution(
    observations: Sequence[AppointmentObservation],
    *,
    horizon_minutes: int,
    weights: ObjectiveWeights,
) -> ExecutionSimulation:
    """Reconstruye R exactamente desde los tiempos registrados."""
    executed: list[ExecutedAppointment] = []
    for item in observations:
        executed.append(
            ExecutedAppointment(
                appointment_id=item.appointment_id,
                cabin_id=item.original_cabin_id,
                scheduled_start_minute=item.original_start_minute,
                final_status=item.final_status,
                arrival_minute=item.actual_arrival_minute,
                service_start_minute=item.actual_start_minute,
                service_finish_minute=item.actual_finish_minute,
                requires_machine=item.requires_machine,
            )
        )
    result = tuple(executed)
    return ExecutionSimulation(
        objective=calculate_objective(result, horizon_minutes=horizon_minutes, weights=weights),
        appointments=result,
    )


def simulate_execution(
    placements: Sequence[ScheduledAppointment],
    observations: Sequence[AppointmentObservation],
    *,
    horizon_minutes: int,
    tolerance_minutes: float,
    machine_margin_minutes: float | None,
    weights: ObjectiveWeights,
    buffers: Sequence[BufferBlock] = (),
) -> ExecutionSimulation:
    """Ejecuta una agenda alternativa con los mismos desfases y duraciones.

    Cabina: se libera al terminar el servicio real.
    Máquina: se libera al terminar el servicio más δ.
    Los no-show y cancelados siguen cancelados; las cancelaciones previas no
    forman parte del nuevo plan y se conservan solo en el resultado.
    """
    tau = _finite(tolerance_minutes, "La tolerancia τ")
    if tau < 0:
        raise EngineValidationError("La tolerancia τ no puede ser negativa.")
    delta = 0.0 if machine_margin_minutes is None else _finite(machine_margin_minutes, "El tiempo de limpieza y preparación de la máquina depiladora láser después de cada uso (δ)")
    if delta < 0:
        raise EngineValidationError("El tiempo de limpieza y preparación de la máquina depiladora láser después de cada uso (δ) no puede ser negativo.")

    observation_by_id = {item.appointment_id: item for item in observations}
    if len(observation_by_id) != len(observations):
        raise EngineValidationError("Hay identificadores de observación duplicados.")
    placement_by_id = {item.appointment_id: item for item in placements}
    if len(placement_by_id) != len(placements):
        raise EngineValidationError("Hay asignaciones duplicadas.")
    if not set(placement_by_id).issubset(observation_by_id):
        raise EngineValidationError("La agenda contiene citas sin observaciones correspondientes.")

    required_ids = {
        item.appointment_id
        for item in observations
        if item.final_status != "cancelada_previa"
    }
    if set(placement_by_id) != required_ids:
        missing = required_ids - set(placement_by_id)
        extra = set(placement_by_id) - required_ids
        raise EngineValidationError(
            f"La agenda alternativa no coincide con las citas requeridas. Faltan: {len(missing)}; sobran: {len(extra)}."
        )

    ordered_placements = tuple(sorted(
        placements,
        key=lambda item: (item.start_minute, item.cabin_id, str(item.appointment_id)),
    ))
    ordered_buffers = tuple(sorted(
        buffers,
        key=lambda item: (item.interval.start_minute, item.interval.end_minute),
    ))
    for buffer in ordered_buffers:
        if buffer.interval.end_minute > horizon_minutes:
            raise EngineValidationError(f"La pausa «{buffer.label}» termina después del cierre.")
    for i, previous in enumerate(ordered_buffers):
        for current in ordered_buffers[i + 1:]:
            if (previous.cabin_id is None or current.cabin_id is None or previous.cabin_id == current.cabin_id) and previous.interval.overlaps(current.interval):
                raise EngineValidationError("Hay pausas que se solapan en una misma cabina.")
    # Valida capacidad, límites de jornada, buffers y máquina directamente.
    for placement in ordered_placements:
        if placement.interval.end_minute > horizon_minutes:
            raise EngineValidationError("Una asignación alternativa termina después del cierre.")
        observation = observation_by_id[placement.appointment_id]
        if placement.procedure_id != observation.procedure_id or placement.requires_machine != observation.requires_machine:
            raise EngineValidationError("La asignación no conserva el procedimiento y recurso de la cita original.")
        for buffer in ordered_buffers:
            if buffer.cabin_id in (None, placement.cabin_id) and placement.interval.overlaps(buffer.interval):
                raise EngineValidationError(f"La asignación se cruza con la pausa «{buffer.label}».")
    by_cabin: dict[int, list[ScheduledAppointment]] = {1: [], 2: [], 3: []}
    machine_jobs: list[ScheduledAppointment] = []
    for placement in ordered_placements:
        by_cabin[placement.cabin_id].append(placement)
        if placement.requires_machine:
            machine_jobs.append(placement)
    for cabin_id, cabin_items in by_cabin.items():
        cabin_items.sort(key=lambda item: item.start_minute)
        for previous, current in zip(cabin_items, cabin_items[1:]):
            if previous.interval.overlaps(current.interval):
                raise EngineValidationError(f"La agenda alternativa tiene solapamientos en cabina {cabin_id}.")
    machine_jobs.sort(key=lambda item: item.start_minute)
    for previous, current in zip(machine_jobs, machine_jobs[1:]):
        if previous.interval.overlaps(current.interval):
            raise EngineValidationError("La agenda alternativa tiene solapamientos en la máquina láser.")

    for item in observations:
        if item.final_status == "atendida" and item.lateness_minutes is not None and item.lateness_minutes > tau:
            raise EngineValidationError(
                f"La cita {item.appointment_id!r} figura atendida pese a superar τ en los datos observados."
            )
        if item.final_status == "cancelada_tolerancia" and item.lateness_minutes is not None and item.lateness_minutes <= tau:
            raise EngineValidationError(
                f"La cita {item.appointment_id!r} figura cancelada por tolerancia sin superar τ."
            )

    cabin_release = {1: 0.0, 2: 0.0, 3: 0.0}
    machine_release = 0.0
    simulated_by_id: dict[Hashable, ExecutedAppointment] = {}

    for placement in ordered_placements:
        observation = observation_by_id[placement.appointment_id]
        if observation.final_status == "no_asistio":
            simulated_by_id[placement.appointment_id] = ExecutedAppointment(
                appointment_id=placement.appointment_id,
                cabin_id=placement.cabin_id,
                scheduled_start_minute=placement.start_minute,
                final_status="no_asistio",
                requires_machine=placement.requires_machine,
            )
            continue

        if observation.final_status == "cancelada_tolerancia":
            arrival = (
                placement.start_minute + observation.lateness_minutes
                if observation.lateness_minutes is not None
                else None
            )
            simulated_by_id[placement.appointment_id] = ExecutedAppointment(
                appointment_id=placement.appointment_id,
                cabin_id=placement.cabin_id,
                scheduled_start_minute=placement.start_minute,
                final_status="cancelada_tolerancia",
                arrival_minute=arrival,
                requires_machine=placement.requires_machine,
            )
            continue

        assert observation.final_status == "atendida"
        assert observation.lateness_minutes is not None
        assert observation.service_duration_minutes is not None
        arrival = placement.start_minute + observation.lateness_minutes
        if observation.lateness_minutes > tau:
            simulated_by_id[placement.appointment_id] = ExecutedAppointment(
                appointment_id=placement.appointment_id,
                cabin_id=placement.cabin_id,
                scheduled_start_minute=placement.start_minute,
                final_status="cancelada_tolerancia",
                arrival_minute=arrival,
                requires_machine=placement.requires_machine,
            )
            continue

        service_start = max(
            float(arrival),
            float(placement.start_minute),
            cabin_release[placement.cabin_id],
        )
        if placement.requires_machine:
            service_start = max(service_start, machine_release)
        service_finish = service_start + observation.service_duration_minutes
        cabin_release[placement.cabin_id] = service_finish
        if placement.requires_machine:
            machine_release = service_finish + delta

        simulated_by_id[placement.appointment_id] = ExecutedAppointment(
            appointment_id=placement.appointment_id,
            cabin_id=placement.cabin_id,
            scheduled_start_minute=placement.start_minute,
            final_status="atendida",
            arrival_minute=arrival,
            service_start_minute=service_start,
            service_finish_minute=service_finish,
            requires_machine=placement.requires_machine,
        )

    # Las cancelaciones previas no se vuelven a agendar ni ocupan recursos.
    for observation in observations:
        if observation.final_status == "cancelada_previa":
            simulated_by_id[observation.appointment_id] = ExecutedAppointment(
                appointment_id=observation.appointment_id,
                cabin_id=observation.original_cabin_id,
                scheduled_start_minute=observation.original_start_minute,
                final_status="cancelada_previa",
                requires_machine=observation.requires_machine,
            )

    ordered_results = tuple(
        simulated_by_id[item.appointment_id] for item in observations
    )
    objective = calculate_objective(
        ordered_results,
        horizon_minutes=horizon_minutes,
        weights=weights,
    )
    return ExecutionSimulation(objective=objective, appointments=ordered_results)
