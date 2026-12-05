"""Simulación simplificada de agendas con órdenes aleatorios y seed reproducible.

Compara R (ejecución real), P (agenda original reproducida con las mismas
observaciones) y H (media de agendas reconstruidas con la misma heurística,
pero con órdenes de solicitudes aleatorios). No persiste ni expone resultados
individuales por réplica.
"""

from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass
from typing import Hashable, Mapping, Sequence

from engine.executor import (
    AppointmentObservation,
    ExecutionSimulation,
    build_real_execution,
    simulate_execution,
)
from engine.models import (
    BufferBlock,
    EngineValidationError,
    PlanningParameters,
    Procedure,
    ScheduledAppointment,
)
from engine.objective import ObjectiveWeights
from engine.planner import recommend_slots


@dataclass(frozen=True, slots=True)
class SimulationMetrics:
    """Los cuatro valores de la función objetivo para una agenda."""

    z1_waiting_minutes: float | None
    z2_overtime_minutes: float
    z3_idle_minutes: float
    z_total: float | None

    @classmethod
    def from_execution(cls, execution: ExecutionSimulation) -> "SimulationMetrics":
        result = execution.objective
        return cls(
            z1_waiting_minutes=result.z1_waiting_minutes,
            z2_overtime_minutes=result.z2_overtime_minutes,
            z3_idle_minutes=result.z3_idle_minutes,
            z_total=result.z_total,
        )


@dataclass(frozen=True, slots=True)
class RandomOrderSchedule:
    """Agenda construida para una réplica; puede quedar incompleta."""

    placements: tuple[ScheduledAppointment, ...]
    unplaced_ids: tuple[Hashable, ...]


@dataclass(frozen=True, slots=True)
class SimulationResult:
    """Resumen de una corrida, sin conservar resultados de cada réplica."""

    seed: int
    requested_replicas: int
    completed_replicas: int
    incomplete_replicas: int
    real: SimulationMetrics
    planned_reproduced: SimulationMetrics
    random_order_average: SimulationMetrics | None
    unplaced_appointment_counts: tuple[tuple[Hashable, int], ...]


def _validate_replicas_seed(n_replicas: int, seed: int) -> None:
    if isinstance(n_replicas, bool) or not isinstance(n_replicas, int) or n_replicas <= 0:
        raise EngineValidationError("El número de réplicas debe ser un entero positivo.")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise EngineValidationError("La seed debe ser un número entero.")


def _average_optional(values: Sequence[float | None]) -> float | None:
    available = [float(value) for value in values if value is not None]
    return sum(available) / len(available) if available else None


def build_random_order_schedule(
    observations: Sequence[AppointmentObservation],
    *,
    procedures: Mapping[Hashable, Procedure],
    parameters: PlanningParameters,
    buffers: Sequence[BufferBlock],
    seed: int,
) -> RandomOrderSchedule:
    """Permuta el orden y coloca cada cita con la heurística ya implementada.

    Las cancelaciones previas se excluyen porque no forman parte de las
    solicitudes vigentes de la jornada. No-show y cancelaciones por tolerancia
    sí conservan un bloque programado, como en una agenda creada sin conocer
    el resultado futuro de la asistencia.
    """
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise EngineValidationError("La seed debe ser un número entero.")
    identifiers = [item.appointment_id for item in observations]
    if len(identifiers) != len(set(identifiers)):
        raise EngineValidationError("Hay identificadores de cita duplicados en la simulación.")
    active = [item for item in observations if item.final_status != "cancelada_previa"]
    rng = random.Random(seed)
    rng.shuffle(active)

    placements: list[ScheduledAppointment] = []
    unplaced: list[Hashable] = []
    for observation in active:
        procedure = procedures.get(observation.procedure_id)
        if procedure is None:
            raise EngineValidationError(
                f"No existe el procedimiento histórico {observation.procedure_id!r} para la cita {observation.appointment_id!r}."
            )
        result = recommend_slots(
            procedure=procedure,
            parameters=parameters,
            appointments=placements,
            buffers=buffers,
        )
        recommendation = result.recommendation
        if recommendation is None:
            unplaced.append(observation.appointment_id)
            continue
        placements.append(
            ScheduledAppointment(
                appointment_id=observation.appointment_id,
                procedure_id=observation.procedure_id,
                start_minute=recommendation.start_minute,
                reserved_minutes=result.block.reserved_minutes,
                cabin_id=recommendation.cabin_id,
                requires_machine=procedure.requires_machine,
            )
        )

    return RandomOrderSchedule(
        placements=tuple(placements),
        unplaced_ids=tuple(unplaced),
    )


def run_simulation(
    observations: Sequence[AppointmentObservation],
    *,
    procedures: Mapping[Hashable, Procedure],
    parameters: PlanningParameters,
    buffers: Sequence[BufferBlock],
    tolerance_minutes: float,
    weights: ObjectiveWeights,
    n_replicas: int,
    seed: int,
) -> SimulationResult:
    """Compara R, P y la media H mediante órdenes aleatorios reproducibles.

    Las mismas observaciones de puntualidad y duración real se reutilizan en P
    y en todas las réplicas H (números aleatorios comunes). Solo se guarda el
    resumen agregado; las salidas individuales de las réplicas son transitorias.
    """
    _validate_replicas_seed(n_replicas, seed)
    items = tuple(observations)
    if not items:
        raise EngineValidationError("La jornada no tiene citas para simular.")
    if len({item.appointment_id for item in items}) != len(items):
        raise EngineValidationError("Hay identificadores de cita duplicados en la simulación.")

    horizon = parameters.horizon_minutes
    required_procedures = {
        item.procedure_id for item in items if item.final_status != "cancelada_previa"
    }
    missing_procedures = required_procedures - set(procedures)
    if missing_procedures:
        raise EngineValidationError(
            "Faltan procedimientos del snapshot para: "
            + ", ".join(str(value) for value in sorted(missing_procedures, key=str))
        )
    for procedure_id in required_procedures:
        procedure = procedures[procedure_id]
        matching = [item for item in items if item.procedure_id == procedure_id and item.final_status != "cancelada_previa"]
        if not procedure.active:
            raise EngineValidationError(f"El procedimiento {procedure.name!r} está inactivo en el snapshot.")
        if any(item.requires_machine != procedure.requires_machine for item in matching):
            raise EngineValidationError(f"El indicador de máquina no coincide para el procedimiento {procedure.name!r}.")
    has_machine_jobs = any(
        item.requires_machine and item.final_status != "cancelada_previa"
        for item in items
    )
    if has_machine_jobs and parameters.delta_minutes is None:
        raise EngineValidationError("Falta δ en el snapshot para simular citas con máquina láser.")

    real_execution = build_real_execution(
        items,
        horizon_minutes=horizon,
        weights=weights,
    )
    real_metrics = SimulationMetrics.from_execution(real_execution)

    original_placements = tuple(
        ScheduledAppointment(
            appointment_id=item.appointment_id,
            procedure_id=item.procedure_id,
            start_minute=item.original_start_minute,
            reserved_minutes=item.original_reserved_minutes,
            cabin_id=item.original_cabin_id,
            requires_machine=item.requires_machine,
        )
        for item in items
        if item.final_status != "cancelada_previa"
    )
    planned_execution = simulate_execution(
        original_placements,
        items,
        horizon_minutes=horizon,
        tolerance_minutes=tolerance_minutes,
        machine_margin_minutes=parameters.delta_minutes,
        weights=weights,
        buffers=buffers,
    )
    planned_metrics = SimulationMetrics.from_execution(planned_execution)

    master_rng = random.Random(seed)
    replica_metrics: list[SimulationMetrics] = []
    incomplete = 0
    unplaced_counts: Counter[Hashable] = Counter()
    for _replica_index in range(n_replicas):
        replica_seed = master_rng.getrandbits(64)
        schedule = build_random_order_schedule(
            items,
            procedures=procedures,
            parameters=parameters,
            buffers=buffers,
            seed=replica_seed,
        )
        if schedule.unplaced_ids:
            incomplete += 1
            unplaced_counts.update(schedule.unplaced_ids)
            continue

        execution = simulate_execution(
            schedule.placements,
            items,
            horizon_minutes=horizon,
            tolerance_minutes=tolerance_minutes,
            machine_margin_minutes=parameters.delta_minutes,
            weights=weights,
            buffers=buffers,
        )
        replica_metrics.append(SimulationMetrics.from_execution(execution))

    average = None
    if replica_metrics:
        average = SimulationMetrics(
            z1_waiting_minutes=_average_optional([item.z1_waiting_minutes for item in replica_metrics]),
            z2_overtime_minutes=sum(item.z2_overtime_minutes for item in replica_metrics) / len(replica_metrics),
            z3_idle_minutes=sum(item.z3_idle_minutes for item in replica_metrics) / len(replica_metrics),
            z_total=_average_optional([item.z_total for item in replica_metrics]),
        )

    return SimulationResult(
        seed=seed,
        requested_replicas=n_replicas,
        completed_replicas=len(replica_metrics),
        incomplete_replicas=incomplete,
        real=real_metrics,
        planned_reproduced=planned_metrics,
        random_order_average=average,
        unplaced_appointment_counts=tuple(
            sorted(unplaced_counts.items(), key=lambda item: str(item[0]))
        ),
    )
