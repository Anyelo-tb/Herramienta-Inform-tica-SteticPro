"""Casos de uso para simular jornadas cerradas y persistir solo resúmenes."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any

from database.connection import database_connection
from engine.executor import AppointmentObservation
from engine.models import (
    BufferBlock,
    EngineValidationError,
    PlanningParameters,
    Procedure,
    TimeInterval,
)
from engine.objective import ObjectiveWeights
from engine.simulation import run_simulation
from repositories import ejecucion_repository, evaluacion_repository, simulacion_repository
from services.validation import clock_to_minutes, validate_clock_time


class SimulationValidationError(ValueError):
    """Error de configuración, estado o datos de simulación."""


def _relative_clock(value: Any, label: str, opening_minutes: int) -> float | None:
    if value in (None, ""):
        return None
    try:
        clean = validate_clock_time(value, label)
        assert clean is not None
        return float(clock_to_minutes(clean) - opening_minutes)
    except ValueError as exc:
        raise SimulationValidationError(str(exc)) from exc


def build_simulation_inputs(
    snapshot: dict[str, Any],
    appointment_records: list[dict[str, Any]],
    *,
    weights_values: dict[str, Any],
) -> tuple[
    int,
    float,
    ObjectiveWeights,
    PlanningParameters,
    dict[int, Procedure],
    tuple[BufferBlock, ...],
    tuple[AppointmentObservation, ...],
    dict[str, Any],
]:
    """Convierte snapshot y registros a dataclasses del motor sin I/O adicional."""
    parameters_data = snapshot.get("parameters") or {}
    try:
        opening = validate_clock_time(parameters_data.get("apertura"), "Hora de apertura")
        closing = validate_clock_time(parameters_data.get("cierre"), "Hora de cierre")
    except ValueError as exc:
        raise SimulationValidationError(str(exc)) from exc
    if opening is None or closing is None:
        raise SimulationValidationError("El snapshot no tiene apertura y cierre definidos.")
    opening_minutes = clock_to_minutes(opening)
    horizon = clock_to_minutes(closing) - opening_minutes
    if horizon <= 0:
        raise SimulationValidationError("El horario del snapshot no define una jornada válida.")

    try:
        if parameters_data.get("k") is None:
            raise SimulationValidationError("Falta k en el snapshot de la jornada.")
        if parameters_data.get("grilla_g") is None:
            raise SimulationValidationError("Falta la grilla g en el snapshot de la jornada.")
        if parameters_data.get("tau") is None:
            raise SimulationValidationError("Falta τ en el snapshot de la jornada.")
        planning_parameters = PlanningParameters(
            horizon_minutes=horizon,
            k=float(parameters_data["k"]),
            delta_minutes=(
                float(parameters_data["delta"])
                if parameters_data.get("delta") is not None
                else None
            ),
            grid_minutes=int(parameters_data["grilla_g"]),
        )
        tolerance = float(parameters_data["tau"])
        if tolerance < 0:
            raise SimulationValidationError("La tolerancia τ del snapshot no puede ser negativa.")
        weights = ObjectiveWeights(
            w1=float(weights_values["w1"]),
            w2=float(weights_values["w2"]),
            w3=float(weights_values["w3"]),
        )
    except (KeyError, TypeError, ValueError, EngineValidationError) as exc:
        if isinstance(exc, SimulationValidationError):
            raise
        raise SimulationValidationError(f"Los parámetros del snapshot no son válidos: {exc}") from exc

    procedures: dict[int, Procedure] = {}
    for item in snapshot.get("procedures", []):
        try:
            procedure_id = int(item["id"])
            procedures[procedure_id] = Procedure(
                procedure_id=procedure_id,
                name=str(item["nombre"]),
                mu_minutes=(float(item["mu"]) if item.get("mu") is not None else None),
                sigma_minutes=(float(item["sigma"]) if item.get("sigma") is not None else None),
                rho_minutes=(float(item["rho"]) if item.get("rho") is not None else None),
                requires_machine=bool(item.get("requiere_maquina", 0)),
                active=bool(item.get("activo", 1)),
            )
        except (KeyError, TypeError, ValueError, EngineValidationError) as exc:
            raise SimulationValidationError(
                f"Hay un procedimiento inválido en el snapshot: {exc}"
            ) from exc

    buffers: list[BufferBlock] = []
    for item in snapshot.get("buffers", []):
        try:
            start_clock = validate_clock_time(item.get("inicio_hora"), "Inicio de la pausa")
            end_clock = validate_clock_time(item.get("fin_hora"), "Fin de la pausa")
            if start_clock is None or end_clock is None:
                raise SimulationValidationError("Hay una pausa sin hora inicial o final en el snapshot.")
            start = clock_to_minutes(start_clock) - opening_minutes
            end = clock_to_minutes(end_clock) - opening_minutes
            buffers.append(
                BufferBlock(
                    interval=TimeInterval(start, end),
                    label=str(item.get("etiqueta") or "Pausa"),
                    cabin_id=item.get("cabina_id"),
                )
            )
        except (TypeError, ValueError, EngineValidationError) as exc:
            if isinstance(exc, SimulationValidationError):
                raise
            raise SimulationValidationError(f"Hay una pausa inválida en el snapshot: {exc}") from exc

    observations: list[AppointmentObservation] = []
    for item in appointment_records:
        status = item.get("estado_final")
        if status is None:
            raise SimulationValidationError(
                f"La cita #{item.get('numero_dia', item.get('cita_id'))} no tiene un estado final para simular."
            )
        procedure_id = int(item["procedimiento_id"])
        procedure = procedures.get(procedure_id)
        if procedure is None:
            raise SimulationValidationError(
                f"No se encontró el procedimiento del snapshot para la cita #{item['numero_dia']}."
            )
        scheduled_start = int(item["s_n"])
        arrival = _relative_clock(item.get("llegada_real"), "Llegada real", opening_minutes)
        actual_start = _relative_clock(item.get("inicio_real"), "Inicio real", opening_minutes)
        actual_finish = _relative_clock(item.get("fin_real"), "Fin real", opening_minutes)
        lateness = arrival - scheduled_start if arrival is not None else None
        duration = (
            actual_finish - actual_start
            if actual_start is not None and actual_finish is not None
            else None
        )
        try:
            observations.append(
                AppointmentObservation(
                    appointment_id=int(item["cita_id"]),
                    procedure_id=procedure_id,
                    original_start_minute=scheduled_start,
                    original_reserved_minutes=int(item["delta_reservado"]),
                    original_cabin_id=int(item["c_n"]),
                    requires_machine=procedure.requires_machine,
                    final_status=str(status),
                    actual_arrival_minute=arrival,
                    actual_start_minute=actual_start,
                    actual_finish_minute=actual_finish,
                    lateness_minutes=lateness,
                    service_duration_minutes=duration,
                )
            )
        except (TypeError, ValueError, EngineValidationError) as exc:
            raise SimulationValidationError(
                f"Los registros de ejecución de la cita #{item.get('numero_dia', item.get('cita_id'))} no son válidos: {exc}"
            ) from exc

    if not observations:
        raise SimulationValidationError("La jornada no tiene citas para simular.")

    required_procedures = {
        item.procedure_id for item in observations if item.final_status != "cancelada_previa"
    }
    for procedure_id in required_procedures:
        procedure = procedures[procedure_id]
        missing = [
            label
            for label, value in (
                ("μ", procedure.mu_minutes),
                ("σ", procedure.sigma_minutes),
                ("ρ", procedure.rho_minutes),
            )
            if value is None
        ]
        if missing:
            raise SimulationValidationError(
                f"El procedimiento «{procedure.name}» tiene parámetros faltantes: {', '.join(missing)}."
            )
        if procedure.requires_machine and planning_parameters.delta_minutes is None:
            raise SimulationValidationError("Falta δ en el snapshot para las citas con máquina láser.")

    input_payload = {
        "opening": opening,
        "closing": closing,
        "horizon_minutes": horizon,
        "tolerance_minutes": tolerance,
        "weights": asdict(weights),
        "planning_parameters": asdict(planning_parameters),
        "procedures": [asdict(procedures[key]) for key in sorted(procedures)],
        "buffers": [asdict(item) for item in buffers],
        "observations": [asdict(item) for item in observations],
    }
    return (
        horizon,
        tolerance,
        weights,
        planning_parameters,
        procedures,
        tuple(buffers),
        tuple(observations),
        input_payload,
    )


def run_simulation_for_day(
    requested_day: date,
    *,
    n_replicas: int,
    seed: int,
    database_path: str | Path | None = None,
) -> dict[str, Any]:
    """Ejecuta una corrida para jornada cerrada y persiste resumen e insumos."""
    if isinstance(n_replicas, bool) or not isinstance(n_replicas, int) or n_replicas <= 0:
        raise SimulationValidationError("El número de réplicas debe ser un entero positivo.")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise SimulationValidationError("La seed debe ser un número entero.")

    with database_connection(database_path) as connection:
        jornada = ejecucion_repository.get_jornada(connection, requested_day)
        if jornada is None:
            raise SimulationValidationError("No existe una jornada para la fecha seleccionada.")
        if jornada["estado"] != "cerrada":
            raise SimulationValidationError("Solo se pueden simular jornadas cerradas.")
        evaluation = evaluacion_repository.get_evaluation_by_jornada_id(
            connection, int(jornada["id"])
        )
        if evaluation is None:
            raise SimulationValidationError(
                "La jornada debe tener una evaluación guardada antes de ejecutar la simulación."
            )
        try:
            snapshot = json.loads(jornada.get("snapshot_json") or "{}")
        except (TypeError, json.JSONDecodeError) as exc:
            raise SimulationValidationError("No se pudo leer el snapshot de la jornada.") from exc
        if not isinstance(snapshot, dict):
            raise SimulationValidationError("El snapshot de la jornada no tiene un formato válido.")
        appointment_records = ejecucion_repository.list_day_executions(
            connection, requested_day
        )
        weights_values = evaluation.get("inputs", {}).get("weights") or {
            "w1": evaluation["w1"],
            "w2": evaluation["w2"],
            "w3": evaluation["w3"],
        }
        jornada_id = int(jornada["id"])

    (
        _horizon,
        tolerance,
        weights,
        planning_parameters,
        procedures,
        buffers,
        observations,
        inputs,
    ) = build_simulation_inputs(
        snapshot,
        appointment_records,
        weights_values=weights_values,
    )
    try:
        result = run_simulation(
            observations,
            procedures=procedures,
            parameters=planning_parameters,
            buffers=buffers,
            tolerance_minutes=tolerance,
            weights=weights,
            n_replicas=n_replicas,
            seed=seed,
        )
    except (EngineValidationError, ValueError) as exc:
        raise SimulationValidationError(str(exc)) from exc

    summary = asdict(result)
    inputs.update({"seed": seed, "n_replicas": n_replicas, "fuente_pesos": evaluation["fuente_pesos"]})
    with database_connection(database_path) as connection:
        current_jornada = ejecucion_repository.get_jornada(connection, requested_day)
        if current_jornada is None or current_jornada["estado"] != "cerrada":
            raise SimulationValidationError(
                "La jornada cambió de estado durante la simulación; no se guardó la corrida."
            )
        simulation_id = simulacion_repository.create_simulation_run(
            connection,
            jornada_id=jornada_id,
            seed=seed,
            requested_replicas=n_replicas,
            completed_replicas=result.completed_replicas,
            incomplete_replicas=result.incomplete_replicas,
            summary=summary,
            inputs=inputs,
        )
        saved = simulacion_repository.get_run(connection, simulation_id)
    return saved or {}


def list_simulations_for_day(
    requested_day: date,
    database_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    with database_connection(database_path) as connection:
        return simulacion_repository.list_runs_for_day(connection, requested_day)
