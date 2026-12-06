"""Casos de uso de Agenda: validación, planeación y persistencia.

La heurística permanece en engine/. Este servicio traduce los datos de SQLite
al modelo puro y vuelve a comprobar la franja dentro de una transacción antes
de confirmar la cita.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from database.connection import database_connection
from engine.models import (
    BufferBlock,
    EngineValidationError,
    MissingPlanningParameters,
    PlanningParameters,
    PlanningResult,
    PreferredWindow,
    Procedure,
    ScheduledAppointment,
    TimeInterval,
)
from engine.planner import recommend_slots
from engine.calendars import validate_calendar_inputs
from repositories import agenda_repository as repository
from services.validation import clock_to_minutes, validate_clock_time


class AgendaValidationError(ValueError):
    """Error funcional que se puede presentar directamente en la Agenda."""


def _clock_offset(clock_value: str, opening: str) -> int:
    return clock_to_minutes(clock_value) - clock_to_minutes(opening)


def minute_offset_to_clock(offset: int, opening: str) -> str:
    """Convierte minutos desde apertura a HH:mm."""
    total = clock_to_minutes(opening) + offset
    hour, minute = divmod(total, 60)
    if hour > 23:
        raise AgendaValidationError("La hora calculada queda fuera del día calendario.")
    return f"{hour:02d}:{minute:02d}"


def _load_effective_configuration(
    connection: sqlite3.Connection, requested_day: date
) -> tuple[dict[str, Any], dict[str, Any] | None, bool]:
    jornada = repository.get_jornada_by_date(connection, requested_day)
    if jornada and jornada.get("snapshot_json"):
        try:
            snapshot = json.loads(jornada["snapshot_json"])
        except (TypeError, json.JSONDecodeError) as exc:
            raise AgendaValidationError(
                "El snapshot de configuración de esta jornada no se puede leer."
            ) from exc
        if not isinstance(snapshot, dict):
            raise AgendaValidationError("El snapshot de configuración de esta jornada no es válido.")
        return snapshot, jornada, True
    return repository.read_current_configuration(connection), jornada, False


def _validate_and_build_inputs(
    snapshot: dict[str, Any],
    day_appointments: list[dict[str, Any]],
    procedure_id: int,
    preferred_start: str | None,
    preferred_end: str | None,
) -> tuple[Procedure, PlanningParameters, tuple[ScheduledAppointment, ...], tuple[BufferBlock, ...], PreferredWindow]:
    parameters_data = snapshot.get("parameters") or {}
    procedures_data = snapshot.get("procedures") or []
    buffers_data = snapshot.get("buffers") or []

    opening = validate_clock_time(parameters_data.get("apertura"), "Hora de apertura")
    closing = validate_clock_time(parameters_data.get("cierre"), "Hora de cierre")
    if opening is None or closing is None:
        raise MissingPlanningParameters("Faltan la hora de apertura o la hora de cierre.")
    opening_minutes = clock_to_minutes(opening)
    closing_minutes = clock_to_minutes(closing)
    if closing_minutes <= opening_minutes:
        raise AgendaValidationError("La hora de cierre debe ser posterior a la apertura.")
    horizon = closing_minutes - opening_minutes

    procedure_row = next(
        (item for item in procedures_data if int(item["id"]) == int(procedure_id)),
        None,
    )
    if procedure_row is None or not bool(procedure_row.get("activo", 0)):
        raise AgendaValidationError("El procedimiento no existe o está inactivo para esta jornada.")

    required_global = {
        # Se congela en el snapshot para aplicar la regla de tardanza durante ejecución.
        "tolerancia τ": parameters_data.get("tau"),
    }
    missing_global = [label for label, value in required_global.items() if value is None]
    has_active_machine_procedure = any(
        bool(item.get("activo", 0)) and bool(item.get("requiere_maquina", 0))
        for item in procedures_data
    )
    if has_active_machine_procedure and parameters_data.get("delta") is None:
        missing_global.append("limpieza y preparación de la máquina depiladora láser después de cada uso (δ)")
    if missing_global:
        raise MissingPlanningParameters(
            "Faltan parámetros globales para agendar: " + ", ".join(missing_global) + "."
        )

    procedure = Procedure(
        procedure_id=int(procedure_row["id"]),
        name=str(procedure_row["nombre"]),
        mu_minutes=procedure_row.get("mu"),
        rho_minutes=procedure_row.get("rho"),
        requires_machine=bool(procedure_row.get("requiere_maquina")),
        active=bool(procedure_row.get("activo", 1)),
    )
    planning_parameters = PlanningParameters(
        horizon_minutes=horizon,
        delta_minutes=(
            float(parameters_data["delta"])
            if parameters_data.get("delta") is not None
            else None
        ),
    )

    buffers: list[BufferBlock] = []
    for item in buffers_data:
        start_clock = validate_clock_time(item.get("inicio_hora"), "Inicio de la pausa")
        end_clock = validate_clock_time(item.get("fin_hora"), "Fin de la pausa")
        if start_clock is None or end_clock is None:
            raise AgendaValidationError("Hay una pausa sin hora inicial o final.")
        start = _clock_offset(start_clock, opening)
        end = _clock_offset(end_clock, opening)
        if start < 0 or end > horizon or end <= start:
            raise AgendaValidationError(
                f"La pausa «{item.get('etiqueta', 'Sin nombre')}» está fuera del horario de la jornada."
            )
        buffers.append(
            BufferBlock(
                interval=TimeInterval(start, end),
                label=str(item.get("etiqueta") or "Pausa"),
                cabin_id=item.get("cabina_id"),
            )
        )

    procedure_by_id = {int(item["id"]): item for item in procedures_data}
    scheduled: list[ScheduledAppointment] = []
    for appointment in day_appointments:
        saved_procedure = procedure_by_id.get(int(appointment["procedimiento_id"]))
        if saved_procedure is None:
            raise AgendaValidationError(
                f"No se encontró el procedimiento histórico de la cita {appointment['id']}."
            )
        scheduled.append(
            ScheduledAppointment(
                appointment_id=int(appointment["id"]),
                procedure_id=int(appointment["procedimiento_id"]),
                start_minute=int(appointment["s_n"]),
                reserved_minutes=int(appointment["delta_reservado"]),
                cabin_id=int(appointment["c_n"]),
                requires_machine=bool(saved_procedure.get("requiere_maquina")),
            )
        )

    start_clock = validate_clock_time(preferred_start, "Desde")
    end_clock = validate_clock_time(preferred_end, "Hasta")
    start_offset = _clock_offset(start_clock, opening) if start_clock is not None else None
    end_offset = _clock_offset(end_clock, opening) if end_clock is not None else None
    for label, offset in (("Desde", start_offset), ("Hasta", end_offset)):
        if offset is not None and (offset < 0 or offset > horizon):
            raise AgendaValidationError(
                f"La hora «{label}» debe estar entre {opening} y {closing}."
            )
    if start_offset is not None and end_offset is not None and end_offset <= start_offset:
        raise AgendaValidationError("La hora «Hasta» debe ser posterior a «Desde».")
    preferred_window = PreferredWindow(start_offset, end_offset)

    return procedure, planning_parameters, tuple(scheduled), tuple(buffers), preferred_window


def _plan_with_connection(
    connection: sqlite3.Connection,
    requested_day: date,
    procedure_id: int,
    preferred_start: str | None,
    preferred_end: str | None,
) -> tuple[PlanningResult, dict[str, Any], dict[str, Any] | None, bool, str]:
    snapshot, jornada, uses_snapshot = _load_effective_configuration(connection, requested_day)
    if jornada and jornada["estado"] != "abierta":
        raise AgendaValidationError(
            f"La jornada está en estado «{jornada['estado']}» y no admite nuevas citas."
        )
    appointments = repository.list_day_appointments(
        connection, requested_day, confirmed_only=True
    )
    procedure, parameters, scheduled, buffers, window = _validate_and_build_inputs(
        snapshot,
        appointments,
        procedure_id,
        preferred_start,
        preferred_end,
    )
    result = recommend_slots(
        procedure=procedure,
        parameters=parameters,
        appointments=scheduled,
        buffers=buffers,
        preferred_window=window,
    )
    opening = str(snapshot["parameters"]["apertura"])
    return result, snapshot, jornada, uses_snapshot, opening


def plan_appointment(
    requested_day: date,
    procedure_id: int,
    *,
    preferred_start: str | None = None,
    preferred_end: str | None = None,
    database_path: str | Path | None = None,
) -> dict[str, Any]:
    """Calcula recomendación y alternativas sin escribir en la base de datos."""
    try:
        with database_connection(database_path) as connection:
            result, snapshot, jornada, uses_snapshot, opening = _plan_with_connection(
                connection,
                requested_day,
                procedure_id,
                preferred_start,
                preferred_end,
            )
    except (EngineValidationError, KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, (AgendaValidationError, MissingPlanningParameters)):
            raise
        raise AgendaValidationError(str(exc)) from exc

    return {
        "result": result,
        "snapshot": snapshot,
        "uses_snapshot": uses_snapshot,
        "jornada_id": jornada["id"] if jornada else None,
        "opening": opening,
    }


def _candidate_record(candidate: Any) -> dict[str, Any]:
    return {
        "inicio_minuto": candidate.start_minute,
        "fin_minuto": candidate.end_minute,
        "cabina": candidate.cabin_id,
        "inicio_hueco": candidate.gap_start_minute,
        "fin_hueco": candidate.gap_end_minute,
        "sobrante_minutos": candidate.gap_slack_minutes,
        "carga_cabina_minutos": candidate.cabin_load_minutes,
    }


def confirm_appointment(
    requested_day: date,
    *,
    customer_name: str,
    customer_phone: str | None,
    procedure_id: int,
    selected_start_minute: int,
    selected_cabin_id: int,
    preferred_start: str | None = None,
    preferred_end: str | None = None,
    database_path: str | Path | None = None,
) -> int:
    """Revalida la franja y confirma cliente, jornada y cita en una transacción.

    La selección se identifica por inicio y cabina y se vuelve a comprobar usando
    el estado más reciente de SQLite, para rechazar resultados obsoletos.
    """
    clean_name = str(customer_name).strip()
    clean_phone = str(customer_phone or "").strip() or None
    if not clean_name:
        raise AgendaValidationError("El nombre del cliente es obligatorio.")
    if not clean_phone:
        raise AgendaValidationError("El teléfono del cliente es obligatorio.")

    try:
        with database_connection(database_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            result, snapshot, jornada, uses_snapshot, _opening = _plan_with_connection(
                connection,
                requested_day,
                procedure_id,
                preferred_start,
                preferred_end,
            )
            selected = next(
                (
                    candidate
                    for candidate in result.options
                    if candidate.start_minute == selected_start_minute
                    and candidate.cabin_id == selected_cabin_id
                ),
                None,
            )
            if selected is None:
                raise AgendaValidationError(
                    "La franja seleccionada ya no está disponible. Busca disponibilidad nuevamente."
                )

            if jornada is None:
                jornada_id = repository.create_jornada(connection, requested_day, snapshot)
            else:
                jornada_id = int(jornada["id"])

            client_id = repository.insert_client(connection, clean_name, clean_phone)
            recommended = result.recommendation
            origin = (
                "recomendada"
                if recommended is not None
                and recommended.start_minute == selected.start_minute
                and recommended.cabin_id == selected.cabin_id
                else "alternativa"
            )
            decision_record = {
                "block": asdict(result.block),
                "feasible_slots_evaluated": result.feasible_slots_count,
                "recommended": _candidate_record(recommended) if recommended else None,
                "selected": _candidate_record(selected),
                "origin": origin,
                "decision_rule": result.decision_rule,
                "preferred_window": {
                    "desde": preferred_start or None,
                    "hasta": preferred_end or None,
                },
                "configuration_snapshot_used": uses_snapshot,
            }
            appointment_id = repository.insert_appointment(
                connection,
                jornada_id=jornada_id,
                cliente_id=client_id,
                procedure_id=procedure_id,
                start_minute=selected.start_minute,
                cabin_id=selected.cabin_id,
                reserved_minutes=selected.reserved_minutes,
                origin=origin,
                decision_record=decision_record,
            )
            return appointment_id
    except (EngineValidationError, KeyError, TypeError, ValueError, sqlite3.IntegrityError) as exc:
        if isinstance(exc, AgendaValidationError):
            raise
        if isinstance(exc, MissingPlanningParameters):
            raise AgendaValidationError(str(exc)) from exc
        raise AgendaValidationError(str(exc)) from exc


def get_day_agenda(
    requested_day: date, database_path: str | Path | None = None
) -> dict[str, Any]:
    """Devuelve la configuración efectiva y todas las citas de una jornada."""
    with database_connection(database_path) as connection:
        snapshot, jornada, uses_snapshot = _load_effective_configuration(
            connection, requested_day
        )
        appointments = repository.list_day_appointments(connection, requested_day)
        current_buffers = repository.read_current_configuration(connection)["buffers"]
    def pause_values(items):
        return sorted((item["etiqueta"], item["inicio_hora"], item["fin_hora"], item.get("cabina_id") or 0) for item in items)
    return {
        "snapshot": snapshot,
        "uses_snapshot": uses_snapshot,
        "jornada": jornada,
        "appointments": appointments,
        "pauses_differ": bool(jornada and jornada["estado"] == "abierta" and pause_values(snapshot.get("buffers", [])) != pause_values(current_buffers)),
    }


def apply_current_pauses(requested_day: date, database_path: str | Path | None = None) -> None:
    """Actualiza solo las pausas de una jornada abierta si sus citas siguen siendo factibles."""
    try:
        with database_connection(database_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            snapshot, jornada, _ = _load_effective_configuration(connection, requested_day)
            if not jornada or jornada["estado"] != "abierta":
                raise AgendaValidationError("Solo se pueden actualizar pausas de jornadas abiertas.")
            current_buffers = repository.read_current_configuration(connection)["buffers"]
            opening = clock_to_minutes(snapshot["parameters"]["apertura"])
            horizon = clock_to_minutes(snapshot["parameters"]["cierre"]) - opening
            buffers = tuple(
                BufferBlock(TimeInterval(clock_to_minutes(item["inicio_hora"]) - opening, clock_to_minutes(item["fin_hora"]) - opening), item["etiqueta"], item.get("cabina_id"))
                for item in current_buffers
            )
            procedures = {int(item["id"]): item for item in snapshot["procedures"]}
            appointments = tuple(
                ScheduledAppointment(f"#{item['numero_dia']}", item["procedimiento_id"], item["s_n"], item["delta_reservado"], item["c_n"], bool(procedures[item["procedimiento_id"]]["requiere_maquina"]))
                for item in repository.list_day_appointments(connection, requested_day, confirmed_only=True)
            )
            validate_calendar_inputs(PlanningParameters(horizon, None), appointments, buffers)
            snapshot["buffers"] = current_buffers
            connection.execute("UPDATE jornadas SET snapshot_json = ? WHERE id = ?", (json.dumps(snapshot, ensure_ascii=False), jornada["id"]))
    except (EngineValidationError, sqlite3.Error) as exc:
        raise AgendaValidationError(f"No se actualizaron las pausas: {exc}") from exc


def cancel_appointment(
    appointment_id: int, database_path: str | Path | None = None
) -> None:
    """Cancela una cita confirmada de una jornada aún abierta."""
    try:
        with database_connection(database_path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """
                SELECT c.estado AS cita_estado, j.estado AS jornada_estado
                FROM citas AS c JOIN jornadas AS j ON j.id = c.jornada_id
                WHERE c.id = ?
                """,
                (appointment_id,),
            ).fetchone()
            if row is None:
                raise AgendaValidationError("La cita no existe.")
            if row["jornada_estado"] != "abierta":
                raise AgendaValidationError("Solo se pueden cancelar citas de jornadas abiertas.")
            if row["cita_estado"] != "confirmada":
                raise AgendaValidationError("La cita ya no está confirmada.")
            if not repository.cancel_appointment(connection, appointment_id):
                raise AgendaValidationError("No fue posible cancelar la cita.")
    except sqlite3.Error as exc:
        raise AgendaValidationError(f"No fue posible cancelar la cita: {exc}") from exc


def suggest_next_available(
    requested_day: date,
    procedure_id: int,
    number_of_days: int,
    *,
    preferred_start: str | None = None,
    preferred_end: str | None = None,
    database_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Busca días futuros de forma explícita, sin asumir un horizonte predeterminado."""
    if isinstance(number_of_days, bool) or not isinstance(number_of_days, int) or number_of_days <= 0:
        raise AgendaValidationError("Los días de búsqueda deben ser un entero positivo.")
    suggestions: list[dict[str, Any]] = []
    for offset in range(1, number_of_days + 1):
        candidate_day = requested_day + timedelta(days=offset)
        try:
            plan = plan_appointment(
                candidate_day,
                procedure_id,
                preferred_start=preferred_start,
                preferred_end=preferred_end,
                database_path=database_path,
            )
        except AgendaValidationError:
            # La fecha puede tener un snapshot histórico no válido para este procedimiento.
            continue
        result: PlanningResult = plan["result"]
        if result.recommendation is not None:
            suggestions.append(
                {
                    "fecha": candidate_day,
                    "result": result,
                    "opening": plan["opening"],
                }
            )
    return suggestions


def get_procedure_readiness(
    requested_day: date,
    procedure_id: int,
    database_path: str | Path | None = None,
) -> tuple[bool, list[str]]:
    """Evalúa requisitos de agendamiento para el procedimiento y jornada elegidos."""
    with database_connection(database_path) as connection:
        snapshot, jornada, _uses_snapshot = _load_effective_configuration(
            connection, requested_day
        )
    if jornada and jornada["estado"] != "abierta":
        return False, [f"La jornada está en estado «{jornada['estado']}»."]

    parameters = snapshot.get("parameters") or {}
    procedures = snapshot.get("procedures") or []
    selected = next(
        (item for item in procedures if int(item["id"]) == int(procedure_id)), None
    )
    if selected is None or not bool(selected.get("activo", 0)):
        return False, ["El procedimiento no existe o está inactivo para esta jornada."]

    missing: list[str] = []
    if parameters.get("apertura") is None:
        missing.append("Hora de apertura")
    if parameters.get("cierre") is None:
        missing.append("Hora de cierre")
    if parameters.get("tau") is None:
        missing.append("Tolerancia de impuntualidad τ (necesaria para ejecutar la jornada)")
    has_active_machine_procedure = any(
        bool(item.get("activo", 0)) and bool(item.get("requiere_maquina", 0))
        for item in procedures
    )
    if has_active_machine_procedure and parameters.get("delta") is None:
        missing.append("Limpieza y preparación de la máquina depiladora láser después de cada uso (δ)")
    for field, label in (
        ("mu", "Duración nominal μ"),
        ("rho", "Alistamiento y bioseguridad ρ"),
    ):
        if selected.get(field) is None:
            missing.append(f"{label} del procedimiento")
    if missing:
        return False, missing

    try:
        opening = validate_clock_time(parameters.get("apertura"), "Hora de apertura")
        closing = validate_clock_time(parameters.get("cierre"), "Hora de cierre")
        if opening is None or closing is None:
            return False, ["Define la hora de apertura y la hora de cierre."]
        if clock_to_minutes(closing) <= clock_to_minutes(opening):
            return False, ["La hora de cierre debe ser posterior a la apertura."]
    except ValueError as exc:
        return False, [str(exc)]
    return True, []
