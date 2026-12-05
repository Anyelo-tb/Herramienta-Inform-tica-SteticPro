"""Casos de uso de ejecución real de las jornadas.

Este servicio registra hechos observados y valida reglas operativas. No calcula
la función objetivo: ese cálculo corresponde a la Fase 5 y al motor puro.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

from database.connection import database_connection
from repositories import agenda_repository
from repositories import ejecucion_repository as repository
from repositories import evaluacion_repository
from services.validation import clock_to_minutes, validate_clock_time


class ExecutionValidationError(ValueError):
    """Error funcional del registro y cierre de ejecución."""


_FINAL_STATES = {
    "atendida",
    "no_asistio",
    "cancelada_tolerancia",
    "cancelada_previa",
}


def _load_snapshot(connection: sqlite3.Connection, requested_day: date) -> tuple[dict[str, Any], dict[str, Any] | None]:
    jornada = repository.get_jornada(connection, requested_day)
    if jornada and jornada.get("snapshot_json"):
        try:
            snapshot = json.loads(jornada["snapshot_json"])
        except (TypeError, json.JSONDecodeError) as exc:
            raise ExecutionValidationError(
                "El snapshot de configuración de esta jornada no se puede leer."
            ) from exc
        if not isinstance(snapshot, dict):
            raise ExecutionValidationError("El snapshot de configuración de esta jornada no es válido.")
        return snapshot, jornada
    return agenda_repository.read_current_configuration(connection), jornada


def _get_appointment_context(
    connection: sqlite3.Connection, appointment_id: int
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    row = connection.execute(
        """
        SELECT c.*, j.fecha, j.estado AS jornada_estado, j.snapshot_json,
               cl.nombre AS cliente_nombre
        FROM citas AS c
        JOIN jornadas AS j ON j.id = c.jornada_id
        JOIN clientes AS cl ON cl.id = c.cliente_id
        WHERE c.id = ?
        """,
        (appointment_id,),
    ).fetchone()
    if row is None:
        raise ExecutionValidationError("La cita no existe.")
    appointment = dict(row)
    if not appointment.get("snapshot_json"):
        raise ExecutionValidationError("La jornada no tiene un snapshot de configuración.")
    try:
        snapshot = json.loads(appointment["snapshot_json"])
    except (TypeError, json.JSONDecodeError) as exc:
        raise ExecutionValidationError("El snapshot de la jornada no se puede leer.") from exc
    procedure = next(
        (
            item for item in snapshot.get("procedures", [])
            if int(item.get("id", -1)) == int(appointment["procedimiento_id"])
        ),
        None,
    )
    if procedure is None:
        raise ExecutionValidationError(
            f"No se encontró el procedimiento histórico de la cita {appointment_id}."
        )
    return appointment, snapshot, procedure


def _validate_mutable_appointment(appointment: dict[str, Any]) -> None:
    if appointment["jornada_estado"] == "cerrada":
        raise ExecutionValidationError(
            "La jornada está cerrada. Debes reabrirla con confirmación antes de editarla."
        )
    if appointment["jornada_estado"] not in {"abierta", "en_ejecucion"}:
        raise ExecutionValidationError("El estado de la jornada no permite registrar ejecución.")
    if appointment["estado"] != "confirmada":
        raise ExecutionValidationError(
            "La cita fue cancelada previamente desde Agenda y no admite registro de servicio."
        )


def _get_tau(snapshot: dict[str, Any]) -> float:
    raw_tau = (snapshot.get("parameters") or {}).get("tau")
    if raw_tau is None:
        raise ExecutionValidationError(
            "Falta definir la tolerancia de impuntualidad τ en Configuración antes de registrar horarios."
        )
    tau = float(raw_tau)
    if tau < 0:
        raise ExecutionValidationError("La tolerancia τ no puede ser negativa.")
    return tau


def _validate_optional_clock(raw_value: object, label: str) -> str | None:
    try:
        return validate_clock_time(raw_value, label)
    except ValueError as exc:
        raise ExecutionValidationError(str(exc)) from exc


def _scheduled_start_absolute(appointment: dict[str, Any], snapshot: dict[str, Any]) -> int:
    opening = validate_clock_time(
        (snapshot.get("parameters") or {}).get("apertura"), "Hora de apertura"
    )
    if opening is None:
        raise ExecutionValidationError("El snapshot no contiene una hora de apertura válida.")
    return clock_to_minutes(opening) + int(appointment["s_n"])


def _upsert_times(
    connection: sqlite3.Connection,
    appointment: dict[str, Any],
    snapshot: dict[str, Any],
    *,
    arrival: object,
    start: object,
    finish: object,
    notes: object,
) -> dict[str, Any]:
    _validate_mutable_appointment(appointment)
    tau = _get_tau(snapshot)
    clean_arrival = _validate_optional_clock(arrival, "Llegada real")
    clean_start = _validate_optional_clock(start, "Inicio real")
    clean_finish = _validate_optional_clock(finish, "Fin real")
    clean_notes = str(notes or "").strip() or None

    if clean_start is not None and clean_arrival is None:
        raise ExecutionValidationError("Registra la llegada antes de registrar el inicio del servicio.")
    if clean_finish is not None and clean_start is None:
        raise ExecutionValidationError("Registra el inicio antes de registrar el fin del servicio.")

    # La tolerancia se mide respecto del inicio programado. Un exceso cancela
    # la cita de acuerdo con la decisión confirmada por el usuario.
    if clean_arrival is not None:
        scheduled_start = _scheduled_start_absolute(appointment, snapshot)
        lateness = clock_to_minutes(clean_arrival) - scheduled_start
        if lateness > tau:
            repository.upsert_execution(
                connection,
                appointment_id=int(appointment["id"]),
                arrival=clean_arrival,
                start=None,
                finish=None,
                cabin_id=None,
                final_status="cancelada_tolerancia",
                notes=clean_notes,
            )
            repository.set_jornada_in_execution(connection, int(appointment["jornada_id"]))
            return {
                "estado_final": "cancelada_tolerancia",
                "cancelada_por_tolerancia": True,
                "mensaje": (
                    f"La llegada fue {lateness:g} minutos después del inicio programado; "
                    "supera τ y la cita quedó cancelada."
                ),
            }

    if clean_arrival is not None and clean_start is not None:
        arrival_minutes = clock_to_minutes(clean_arrival)
        start_minutes = clock_to_minutes(clean_start)
        scheduled_start = _scheduled_start_absolute(appointment, snapshot)
        if start_minutes < arrival_minutes:
            raise ExecutionValidationError("El inicio real no puede ser anterior a la llegada.")
        if start_minutes < scheduled_start:
            raise ExecutionValidationError(
                "El inicio real no puede ser anterior al inicio programado de la cita."
            )
    if clean_start is not None and clean_finish is not None:
        if clock_to_minutes(clean_finish) <= clock_to_minutes(clean_start):
            raise ExecutionValidationError("El fin real debe ser posterior al inicio real.")

    final_status = None
    cabin_real = None
    if clean_arrival is not None and clean_start is not None and clean_finish is not None:
        final_status = "atendida"
        # La cabina queda fija: se guarda la asignada en Agenda, sin override.
        cabin_real = int(appointment["c_n"])

    repository.upsert_execution(
        connection,
        appointment_id=int(appointment["id"]),
        arrival=clean_arrival,
        start=clean_start,
        finish=clean_finish,
        cabin_id=cabin_real,
        final_status=final_status,
        notes=clean_notes,
    )
    repository.set_jornada_in_execution(connection, int(appointment["jornada_id"]))
    return {
        "estado_final": final_status,
        "cancelada_por_tolerancia": False,
        "mensaje": "Registro de ejecución guardado correctamente.",
    }


def get_day_execution(
    requested_day: date, database_path: str | Path | None = None
) -> dict[str, Any]:
    """Devuelve agenda, registros reales y advertencias de una jornada."""
    with database_connection(database_path) as connection:
        snapshot, jornada = _load_snapshot(connection, requested_day)
        appointments = repository.list_day_executions(connection, requested_day)
    procedures = {int(item["id"]): item for item in snapshot.get("procedures", [])}
    for appointment in appointments:
        appointment["procedimiento"] = procedures.get(
            int(appointment["procedimiento_id"]), {}
        )
        if appointment["estado_final"] is None:
            if any(
                appointment.get(field)
                for field in ("llegada_real", "inicio_real", "fin_real")
            ):
                appointment["estado_visual"] = "registro_parcial"
            elif appointment["cita_estado"] == "cancelada":
                appointment["estado_visual"] = "cancelada_previa"
            else:
                appointment["estado_visual"] = "pendiente"
        else:
            appointment["estado_visual"] = appointment["estado_final"]
    tau_missing = (snapshot.get("parameters") or {}).get("tau") is None
    warnings = _execution_warnings(appointments, snapshot)
    return {
        "fecha": requested_day,
        "snapshot": snapshot,
        "jornada": jornada,
        "appointments": appointments,
        "tau_missing": tau_missing,
        "warnings": warnings,
    }


def save_execution_times(
    appointment_id: int,
    *,
    arrival: str | None,
    start: str | None,
    finish: str | None,
    notes: str | None = None,
    database_path: str | Path | None = None,
) -> dict[str, Any]:
    """Guarda/corrige las tres horas; las tres completas clasifican como atendida."""
    try:
        with database_connection(database_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            appointment, snapshot, _procedure = _get_appointment_context(
                connection, appointment_id
            )
            _validate_mutable_appointment(appointment)
            existing = repository.get_execution_for_appointment(connection, appointment_id) or {}
            if (
                not arrival and not start and not finish
                and existing.get("estado_final") in {"no_asistio", "cancelada_tolerancia"}
                and existing.get("llegada_real") is None
            ):
                # Guardar/editar notas no debe borrar accidentalmente una inasistencia final.
                repository.upsert_execution(
                    connection,
                    appointment_id=appointment_id,
                    arrival=None,
                    start=None,
                    finish=None,
                    cabin_id=None,
                    final_status=str(existing["estado_final"]),
                    notes=str(notes or "").strip() or None,
                )
                repository.set_jornada_in_execution(connection, int(appointment["jornada_id"]))
                return {
                    "estado_final": str(existing["estado_final"]),
                    "cancelada_por_tolerancia": False,
                    "mensaje": "Notas del estado final actualizadas.",
                }
            return _upsert_times(
                connection,
                appointment,
                snapshot,
                arrival=arrival,
                start=start,
                finish=finish,
                notes=notes,
            )
    except sqlite3.IntegrityError as exc:
        raise ExecutionValidationError(f"No fue posible guardar la ejecución: {exc}") from exc


def record_current_event(
    appointment_id: int,
    event: str,
    current_time: str,
    *,
    database_path: str | Path | None = None,
) -> dict[str, Any]:
    """Registra llegada/inicio/fin con la hora actual, conservando las otras marcas."""
    if event not in {"arrival", "start", "finish"}:
        raise ExecutionValidationError("El tipo de marca de tiempo no es válido.")
    clean_current = _validate_optional_clock(current_time, "Hora actual")
    if clean_current is None:
        raise ExecutionValidationError("No se recibió una hora válida.")
    with database_connection(database_path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        appointment, snapshot, _procedure = _get_appointment_context(
            connection, appointment_id
        )
        existing = repository.get_execution_for_appointment(connection, appointment_id) or {}
        values = {
            "arrival": existing.get("llegada_real"),
            "start": existing.get("inicio_real"),
            "finish": existing.get("fin_real"),
        }
        values[event] = clean_current
        return _upsert_times(
            connection,
            appointment,
            snapshot,
            arrival=values["arrival"],
            start=values["start"],
            finish=values["finish"],
            notes=existing.get("notas"),
        )


def mark_no_show(
    appointment_id: int,
    *,
    notes: str | None = None,
    database_path: str | Path | None = None,
) -> None:
    """Marca una inasistencia; no requiere τ porque no hay hora de llegada que comparar."""
    with database_connection(database_path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        appointment, _snapshot, _procedure = _get_appointment_context(
            connection, appointment_id
        )
        _validate_mutable_appointment(appointment)
        existing = repository.get_execution_for_appointment(connection, appointment_id) or {}
        if any(existing.get(field) for field in ("llegada_real", "inicio_real", "fin_real")):
            raise ExecutionValidationError(
                "La cita ya tiene horas registradas. Corrige o elimina esas horas antes de marcar inasistencia."
            )
        repository.upsert_execution(
            connection,
            appointment_id=appointment_id,
            arrival=None,
            start=None,
            finish=None,
            cabin_id=None,
            final_status="no_asistio",
            notes=str(notes or "").strip() or None,
        )
        repository.set_jornada_in_execution(connection, int(appointment["jornada_id"]))


def mark_tolerance_cancellation(
    appointment_id: int,
    *,
    current_time: str,
    notes: str | None = None,
    database_path: str | Path | None = None,
) -> None:
    """Confirma cancelación por tolerancia cuando ya venció el plazo y no hay llegada."""
    clean_now = _validate_optional_clock(current_time, "Hora actual")
    if clean_now is None:
        raise ExecutionValidationError("No se recibió una hora actual válida.")
    with database_connection(database_path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        appointment, snapshot, _procedure = _get_appointment_context(
            connection, appointment_id
        )
        _validate_mutable_appointment(appointment)
        tau = _get_tau(snapshot)
        existing = repository.get_execution_for_appointment(connection, appointment_id) or {}
        if existing.get("llegada_real"):
            raise ExecutionValidationError(
                "Ya hay una llegada registrada. La tolerancia se determina con esa hora."
            )
        deadline = _scheduled_start_absolute(appointment, snapshot) + tau
        if clock_to_minutes(clean_now) <= deadline:
            raise ExecutionValidationError(
                "Todavía no se ha superado la tolerancia. La cancelación se sugiere solo después del límite."
            )
        repository.upsert_execution(
            connection,
            appointment_id=appointment_id,
            arrival=None,
            start=None,
            finish=None,
            cabin_id=None,
            final_status="cancelada_tolerancia",
            notes=str(notes or "").strip() or "Sin llegada registrada al vencer la tolerancia.",
        )
        repository.set_jornada_in_execution(connection, int(appointment["jornada_id"]))


def _format_absolute_minute(value: float) -> str:
    whole_minute = int(value)
    hour, minute = divmod(whole_minute, 60)
    return f"{hour:02d}:{minute:02d}"


def _execution_warnings(
    appointments: list[dict[str, Any]], snapshot: dict[str, Any]
) -> list[str]:
    """Detecta solapamientos reales; advierte, pero no impide cerrar la jornada."""
    procedures = {int(item["id"]): item for item in snapshot.get("procedures", [])}
    delta_raw = (snapshot.get("parameters") or {}).get("delta")
    delta = float(delta_raw) if delta_raw is not None else None
    attended: list[dict[str, Any]] = []
    for item in appointments:
        if item.get("estado_final") != "atendida":
            continue
        if not item.get("inicio_real") or not item.get("fin_real"):
            continue
        procedure = procedures.get(int(item["procedimiento_id"]), {})
        start = clock_to_minutes(item["inicio_real"])
        finish = clock_to_minutes(item["fin_real"])
        attended.append(
            {
                "id": int(item["cita_id"]),
                "cabin": int(item["c_n"]),
                "start": start,
                "finish": finish,
                "machine": bool(procedure.get("requiere_maquina", 0)),
            }
        )

    warnings: list[str] = []
    for index, first in enumerate(attended):
        for second in attended[index + 1 :]:
            overlap_start = max(first["start"], second["start"])
            overlap_finish = min(first["finish"], second["finish"])
            if first["cabin"] == second["cabin"] and overlap_start < overlap_finish:
                warnings.append(
                    f"Solapamiento real en cabina {first['cabin']} entre las citas "
                    f"#{first['id']} y #{second['id']} ({_format_absolute_minute(overlap_start)}–"
                    f"{_format_absolute_minute(overlap_finish)})."
                )

            if first["machine"] and second["machine"]:
                if delta is None:
                    warnings.append(
                        "No se pudo comprobar el solapamiento de máquina porque δ falta en el snapshot."
                    )
                    continue
                first_machine_end = first["finish"] + delta
                second_machine_end = second["finish"] + delta
                machine_overlap_start = max(first["start"], second["start"])
                machine_overlap_finish = min(first_machine_end, second_machine_end)
                if machine_overlap_start < machine_overlap_finish:
                    warnings.append(
                        f"Solapamiento real del láser entre las citas #{first['id']} y "
                        f"#{second['id']} ({_format_absolute_minute(machine_overlap_start)}–"
                        f"{_format_absolute_minute(machine_overlap_finish)}), incluyendo δ."
                    )
    return warnings


def close_jornada(
    requested_day: date, database_path: str | Path | None = None
) -> list[str]:
    """Cierra si todas las citas tienen estado final; devuelve advertencias no bloqueantes."""
    with database_connection(database_path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        jornada = repository.get_jornada(connection, requested_day)
        if jornada is None:
            raise ExecutionValidationError("No existe una jornada para la fecha seleccionada.")
        if jornada["estado"] == "cerrada":
            raise ExecutionValidationError("La jornada ya está cerrada.")
        repository.create_prior_cancellation_records(connection, int(jornada["id"]))
        appointments = repository.list_day_executions(connection, requested_day)
        incomplete: list[str] = []
        snapshot = json.loads(jornada["snapshot_json"] or "{}")
        parameters = snapshot.get("parameters") or {}
        tau = float(parameters["tau"]) if parameters.get("tau") is not None else None
        procedures = {
            int(item["id"]): item for item in snapshot.get("procedures", [])
        }
        for item in appointments:
            final_status = item.get("estado_final")
            appointment_label = f"#{item['numero_dia']} · {item['cliente_nombre']}"
            if item["cita_estado"] == "cancelada" and final_status is None:
                continue
            if final_status not in _FINAL_STATES:
                incomplete.append(appointment_label)
                continue
            if final_status == "atendida":
                if not all(item.get(field) for field in ("llegada_real", "inicio_real", "fin_real")):
                    incomplete.append(appointment_label + " (faltan horas)")
                    continue
                if tau is None:
                    incomplete.append(appointment_label + " (falta τ en el snapshot)")
                    continue
                arrival_minute = clock_to_minutes(item["llegada_real"])
                start_minute = clock_to_minutes(item["inicio_real"])
                finish_minute = clock_to_minutes(item["fin_real"])
                scheduled_start = _scheduled_start_absolute(item, snapshot)
                if start_minute < max(arrival_minute, scheduled_start) or finish_minute <= start_minute:
                    incomplete.append(appointment_label + " (horas incoherentes)")
                    continue
                if arrival_minute - scheduled_start > tau:
                    incomplete.append(appointment_label + " (superó τ y no puede figurar atendida)")
                    continue
                if item.get("cabina_real") != item.get("c_n"):
                    incomplete.append(appointment_label + " (la cabina real no coincide con la asignada)")
                    continue
            else:
                if item.get("inicio_real") or item.get("fin_real"):
                    incomplete.append(appointment_label + " (una cita no atendida no puede tener inicio/fin)")
                    continue
                if final_status == "no_asistio" and item.get("llegada_real"):
                    incomplete.append(appointment_label + " (no asistió, pero tiene llegada registrada)")
                    continue
                if final_status == "cancelada_tolerancia" and item.get("llegada_real"):
                    if tau is None:
                        incomplete.append(appointment_label + " (falta τ en el snapshot)")
                        continue
                    lateness = clock_to_minutes(item["llegada_real"]) - _scheduled_start_absolute(item, snapshot)
                    if lateness <= tau:
                        incomplete.append(appointment_label + " (no superó la tolerancia registrada)")
                        continue
                if final_status == "cancelada_previa" and item["cita_estado"] != "cancelada":
                    incomplete.append(appointment_label + " (cancelación previa no válida)")
                    continue
        if incomplete:
            raise ExecutionValidationError(
                "No se puede cerrar la jornada. Falta un estado final o tiempos coherentes en: "
                + "; ".join(incomplete)
                + "."
            )
        warnings = _execution_warnings(appointments, snapshot)

        # Al cerrar, calcular automáticamente la función objetivo si los pesos
        # quedaron definidos en el snapshot de la jornada. Los registros
        # históricos sin pesos pueden cerrarse, pero requieren autorización
        # explícita en la pantalla Evaluación para usar pesos vigentes.
        weight_values = {key: parameters.get(key) for key in ("w1", "w2", "w3")}
        if all(value is not None for value in weight_values.values()):
            from engine.objective import ObjectiveWeights
            from services.evaluacion_service import build_evaluation_payload

            try:
                objective_weights = ObjectiveWeights(
                    w1=float(weight_values["w1"]),
                    w2=float(weight_values["w2"]),
                    w3=float(weight_values["w3"]),
                )
                evaluation_payload = build_evaluation_payload(
                    snapshot,
                    appointments,
                    weights=objective_weights,
                    weight_source="snapshot de la jornada",
                )
                evaluacion_repository.upsert_evaluation(
                    connection,
                    jornada_id=int(jornada["id"]),
                    payload=evaluation_payload,
                )
            except (TypeError, ValueError) as exc:
                raise ExecutionValidationError(
                    f"No se pudo calcular la evaluación al cerrar la jornada: {exc}"
                ) from exc
        else:
            missing_weights = [
                key for key, value in weight_values.items() if value is None
            ]
            warnings.append(
                "La jornada se cerró, pero la evaluación queda pendiente: el snapshot no contiene "
                + ", ".join(missing_weights)
                + ". En Evaluación podrás autorizar el uso de los pesos vigentes y quedarán registrados."
            )

        repository.close_jornada(connection, int(jornada["id"]))
        return warnings


def reopen_jornada(
    requested_day: date,
    *,
    confirmed: bool,
    database_path: str | Path | None = None,
) -> None:
    """Reabre explícitamente una jornada cerrada para corregir registros."""
    if not confirmed:
        raise ExecutionValidationError("Confirma explícitamente la reapertura de la jornada.")
    with database_connection(database_path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        jornada = repository.get_jornada(connection, requested_day)
        if jornada is None:
            raise ExecutionValidationError("No existe una jornada para la fecha seleccionada.")
        if jornada["estado"] != "cerrada":
            raise ExecutionValidationError("Solo se puede reabrir una jornada cerrada.")
        evaluacion_repository.delete_evaluation(connection, int(jornada["id"]))
        repository.reopen_jornada(connection, int(jornada["id"]))
