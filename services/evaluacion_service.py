"""Casos de uso y persistencia para evaluar jornadas cerradas.

La matemática vive en engine/objective.py. Este servicio solo convierte datos
persistidos a minutos relativos a apertura y guarda insumos/resultados.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any

from database.connection import database_connection
from engine.objective import (
    ExecutedAppointment,
    ObjectiveWeights,
    calculate_objective,
)
from repositories import ejecucion_repository, evaluacion_repository
from services.validation import clock_to_minutes, validate_clock_time


class EvaluationValidationError(ValueError):
    """Error de configuración, estado o datos para evaluar una jornada."""


_WEIGHT_FIELDS = ("w1", "w2", "w3")


def _weights_from_values(values: dict[str, Any], *, source: str) -> tuple[ObjectiveWeights, str]:
    missing = [field for field in _WEIGHT_FIELDS if values.get(field) is None]
    if missing:
        raise EvaluationValidationError(
            "Faltan pesos para calcular Z: " + ", ".join(missing) + ". Define w1, w2 y w3 en Configuración."
        )
    try:
        weights = ObjectiveWeights(
            w1=float(values["w1"]),
            w2=float(values["w2"]),
            w3=float(values["w3"]),
        )
    except (TypeError, ValueError) as exc:
        raise EvaluationValidationError(f"Los pesos del objetivo no son válidos: {exc}") from exc
    return weights, source


def _snapshot_horizon(snapshot: dict[str, Any]) -> tuple[str, str, int]:
    parameters = snapshot.get("parameters") or {}
    try:
        opening = validate_clock_time(parameters.get("apertura"), "Hora de apertura")
        closing = validate_clock_time(parameters.get("cierre"), "Hora de cierre")
    except ValueError as exc:
        raise EvaluationValidationError(str(exc)) from exc
    if opening is None or closing is None:
        raise EvaluationValidationError(
            "El snapshot de la jornada no contiene apertura y cierre definidos."
        )
    horizon = clock_to_minutes(closing) - clock_to_minutes(opening)
    if horizon <= 0:
        raise EvaluationValidationError("El horario del snapshot no define una jornada válida.")
    return opening, closing, horizon


def _appointments_from_records(
    snapshot: dict[str, Any],
    appointment_records: list[dict[str, Any]],
    *,
    opening: str,
) -> tuple[ExecutedAppointment, ...]:
    opening_minute = clock_to_minutes(opening)
    procedure_by_id = {
        int(item["id"]): item for item in snapshot.get("procedures", [])
    }
    results: list[ExecutedAppointment] = []
    for item in appointment_records:
        status = item.get("estado_final")
        if status is None:
            raise EvaluationValidationError(
                f"La cita #{item.get('numero_dia', item.get('cita_id'))} todavía no tiene estado final."
            )
        procedure = procedure_by_id.get(int(item["procedimiento_id"]))
        if procedure is None:
            raise EvaluationValidationError(
                f"No se encontró el procedimiento del snapshot para la cita #{item['numero_dia']}."
            )

        def relative_clock(field: str) -> int | None:
            value = item.get(field)
            return clock_to_minutes(value) - opening_minute if value else None

        try:
            results.append(
                ExecutedAppointment(
                    appointment_id=int(item["cita_id"]),
                    cabin_id=int(item["c_n"]),
                    scheduled_start_minute=int(item["s_n"]),
                    final_status=str(status),
                    arrival_minute=relative_clock("llegada_real"),
                    service_start_minute=relative_clock("inicio_real"),
                    service_finish_minute=relative_clock("fin_real"),
                    requires_machine=bool(procedure.get("requiere_maquina", 0)),
                )
            )
        except (TypeError, ValueError) as exc:
            raise EvaluationValidationError(
                f"Los datos de ejecución de la cita #{item.get('numero_dia', item.get('cita_id'))} no son válidos: {exc}"
            ) from exc
    return tuple(results)


def build_evaluation_payload(
    snapshot: dict[str, Any],
    appointment_records: list[dict[str, Any]],
    *,
    weights: ObjectiveWeights,
    weight_source: str,
) -> dict[str, Any]:
    """Construye insumos y resultados sin consultar ni modificar la base de datos."""
    # Streamlit puede conservar objetos creados antes de recargar el motor.
    # Reconstruir sus valores con las clases del cálculo vigente evita mezclar
    # identidades de clases entre versiones del módulo.
    from engine.objective import ExecutedAppointment, ObjectiveWeights, calculate_objective

    weights = ObjectiveWeights(w1=weights.w1, w2=weights.w2, w3=weights.w3)
    opening, closing, horizon = _snapshot_horizon(snapshot)
    appointments = tuple(
        ExecutedAppointment(**asdict(item))
        for item in _appointments_from_records(
            snapshot, appointment_records, opening=opening
        )
    )
    objective = calculate_objective(
        appointments,
        horizon_minutes=horizon,
        weights=weights,
    )
    result = asdict(objective)
    procedure_by_id = {
        int(item["id"]): item for item in snapshot.get("procedures", [])
    }
    metadata_by_id = {
        int(item["cita_id"]): {
            "appointment_id": int(item["cita_id"]),
            "client_name": item.get("cliente_nombre"),
            "procedure_id": int(item["procedimiento_id"]),
            "procedure_name": procedure_by_id[int(item["procedimiento_id"])]["nombre"],
            "reserved_minutes": int(item["delta_reservado"]),
            "origin": item.get("origen"),
        }
        for item in appointment_records
    }
    inputs = {
        "apertura": opening,
        "cierre": closing,
        "horizon_minutes": horizon,
        "weight_source": weight_source,
        "weights": asdict(weights),
        "appointments": [asdict(item) for item in appointments],
        "appointment_metadata": [metadata_by_id[key] for key in sorted(metadata_by_id)],
        "pauses": [dict(item) for item in snapshot.get("buffers", [])],
    }
    return {
        "weights": asdict(weights),
        "weight_source": weight_source,
        "inputs": inputs,
        "result": result,
        "warnings": list(objective.warnings),
    }


def _load_snapshot(jornada: dict[str, Any]) -> dict[str, Any]:
    try:
        snapshot = json.loads(jornada.get("snapshot_json") or "{}")
    except (TypeError, json.JSONDecodeError) as exc:
        raise EvaluationValidationError("No se pudo leer el snapshot de la jornada.") from exc
    if not isinstance(snapshot, dict):
        raise EvaluationValidationError("El snapshot de la jornada no tiene un formato válido.")
    return snapshot


def evaluate_closed_jornada(
    requested_day: date,
    *,
    allow_current_weights: bool = False,
    weights_override: dict[str, float] | None = None,
    weight_source_override: str | None = None,
    database_path: str | Path | None = None,
) -> dict[str, Any]:
    """Calcula y guarda Z de una jornada cerrada.

    Por defecto se usan los pesos congelados en el snapshot. Si faltan (por
    ejemplo, en una jornada creada antes de esta fase), solo se permite tomar
    los pesos globales vigentes cuando el usuario lo autoriza explícitamente.
    La fuente exacta queda registrada junto al resultado.
    """
    with database_connection(database_path) as connection:
        jornada = ejecucion_repository.get_jornada(connection, requested_day)
        if jornada is None:
            raise EvaluationValidationError("No existe una jornada para la fecha seleccionada.")
        if jornada["estado"] != "cerrada":
            raise EvaluationValidationError("Solo se pueden evaluar jornadas cerradas.")

        snapshot = _load_snapshot(jornada)
        parameter_snapshot = snapshot.get("parameters") or {}
        if weights_override is not None:
            weights, weight_source = _weights_from_values(
                weights_override,
                source=weight_source_override or "pesos guardados para esta evaluación",
            )
        else:
            try:
                weights, weight_source = _weights_from_values(
                    parameter_snapshot, source="snapshot de la jornada"
                )
            except EvaluationValidationError:
                if not allow_current_weights:
                    raise
                current_weights = evaluacion_repository.latest_global_weights(connection)
                weights, weight_source = _weights_from_values(
                    current_weights,
                    source="configuración vigente al evaluar (autorizada por usuario)",
                )

        appointment_records = ejecucion_repository.list_day_executions(
            connection, requested_day
        )
        payload = build_evaluation_payload(
            snapshot,
            appointment_records,
            weights=weights,
            weight_source=weight_source,
        )
        evaluacion_repository.upsert_evaluation(
            connection, jornada_id=int(jornada["id"]), payload=payload
        )
        return evaluacion_repository.get_evaluation_by_jornada_id(
            connection, int(jornada["id"])
        ) or {}


def get_evaluation_for_day(
    requested_day: date, database_path: str | Path | None = None
) -> dict[str, Any] | None:
    with database_connection(database_path) as connection:
        jornada = ejecucion_repository.get_jornada(connection, requested_day)
        if jornada is None:
            return None
        evaluation = evaluacion_repository.get_evaluation_by_jornada_id(
            connection, int(jornada["id"])
        )
        if evaluation is not None:
            evaluation["inputs"].setdefault("pauses", _load_snapshot(jornada).get("buffers", []))
        return evaluation


def list_closed_jornadas(
    database_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    with database_connection(database_path) as connection:
        return evaluacion_repository.get_closed_jornadas(connection)
