from __future__ import annotations

import json
from datetime import date

import pytest

from database.connection import database_connection
from repositories import configuracion_repository
from services.agenda_service import (
    AgendaValidationError,
    cancel_appointment,
    confirm_appointment,
    plan_appointment,
)
from services.configuracion_service import save_parameters, update_procedure
from services.ejecucion_service import (
    ExecutionValidationError,
    close_jornada,
    get_day_execution,
    mark_no_show,
    mark_tolerance_cancellation,
    record_current_event,
    reopen_jornada,
    save_execution_times,
)


DAY = date(2026, 12, 16)


def prepare_execution_configuration(database_path, *, tau="10", delta="0"):
    save_parameters(
        {
            "apertura": "08:00",
            "cierre": "17:00",
            "k": "0",
            "delta": delta,
            "tau": tau,
            "grilla_g": "5",
            # Pesos sintéticos de prueba para validar el cálculo automático al cerrar.
            "w1": "1",
            "w2": "1",
            "w3": "1",
        },
        database_path,
    )
    for procedure in configuracion_repository.list_procedures(database_path):
        update_procedure(
            int(procedure["id"]),
            {
                "nombre": procedure["nombre"],
                "categoria": procedure["categoria"],
                "mu": str(procedure["mu"]),
                "sigma": "0",
                "rho": "0",
                "requiere_maquina": bool(procedure["requiere_maquina"]),
                "activo": True,
            },
            database_path,
        )


def procedure_id(database_path, *, machine=False):
    procedures = configuracion_repository.list_procedures(database_path)
    return int(next(item for item in procedures if bool(item["requiere_maquina"]) is machine)["id"])


def book_appointment(
    database_path,
    *,
    machine=False,
    preferred_start=None,
    preferred_end=None,
    candidate=None,
    name="Cliente Ejecución",
):
    selected_procedure = procedure_id(database_path, machine=machine)
    plan = plan_appointment(
        DAY,
        selected_procedure,
        preferred_start=preferred_start,
        preferred_end=preferred_end,
        database_path=database_path,
    )
    selected = candidate or plan["result"].recommendation
    assert selected is not None
    appointment_id = confirm_appointment(
        DAY,
        customer_name=name,
        customer_phone="3001234567",
        procedure_id=selected_procedure,
        selected_start_minute=selected.start_minute,
        selected_cabin_id=selected.cabin_id,
        preferred_start=preferred_start,
        preferred_end=preferred_end,
        database_path=database_path,
    )
    return appointment_id, selected, selected_procedure


def test_fase_four_migration_creates_execution_table_and_audit_fields(database_path):
    with database_connection(database_path) as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(ejecuciones)").fetchall()
        }
        jornada_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(jornadas)").fetchall()
        }
    assert version == 7
    assert {
        "cita_id", "llegada_real", "inicio_real", "fin_real", "cabina_real",
        "estado_final", "notas",
    }.issubset(columns)
    assert {"cerrada_en", "reabierta_en", "reaperturas"}.issubset(jornada_columns)



def test_agenda_requires_tau_before_creating_jornada_snapshot(database_path):
    prepare_execution_configuration(database_path, tau="")
    selected_procedure = procedure_id(database_path)
    with pytest.raises(ValueError, match="tolerancia τ"):
        plan_appointment(DAY, selected_procedure, database_path=database_path)

def test_day_execution_starts_as_pending_and_uses_jornada_snapshot(database_path):
    prepare_execution_configuration(database_path)
    appointment_id, candidate, _ = book_appointment(database_path)

    execution = get_day_execution(DAY, database_path)
    item = execution["appointments"][0]
    assert item["cita_id"] == appointment_id
    assert item["estado_visual"] == "pendiente"
    assert execution["jornada"]["estado"] == "abierta"
    assert execution["tau_missing"] is False
    assert candidate.cabin_id == item["c_n"]


def test_recording_three_times_marks_attended_and_keeps_assigned_cabin(database_path):
    prepare_execution_configuration(database_path)
    appointment_id, candidate, _ = book_appointment(database_path)

    result = save_execution_times(
        appointment_id,
        arrival="08:00",
        start="08:00",
        finish="08:40",
        notes="Registro manual de prueba",
        database_path=database_path,
    )
    execution = get_day_execution(DAY, database_path)
    item = execution["appointments"][0]
    assert result["estado_final"] == "atendida"
    assert item["estado_final"] == "atendida"
    assert item["cabina_real"] == candidate.cabin_id
    assert execution["jornada"]["estado"] == "en_ejecucion"
    assert item["notas"] == "Registro manual de prueba"


def test_arrival_exactly_at_tolerance_is_not_cancelled(database_path):
    prepare_execution_configuration(database_path, tau="10")
    appointment_id, _candidate, _ = book_appointment(database_path)

    result = save_execution_times(
        appointment_id,
        arrival="08:10",
        start="08:10",
        finish="08:50",
        database_path=database_path,
    )
    assert result["estado_final"] == "atendida"
    assert get_day_execution(DAY, database_path)["appointments"][0]["estado_final"] == "atendida"


def test_arrival_after_tolerance_cancels_and_discards_service_times(database_path):
    prepare_execution_configuration(database_path, tau="10")
    appointment_id, _candidate, _ = book_appointment(database_path)

    result = save_execution_times(
        appointment_id,
        arrival="08:11",
        start="08:11",
        finish="08:50",
        database_path=database_path,
    )
    item = get_day_execution(DAY, database_path)["appointments"][0]
    assert result["cancelada_por_tolerancia"] is True
    assert item["estado_final"] == "cancelada_tolerancia"
    assert item["llegada_real"] == "08:11"
    assert item["inicio_real"] is None
    assert item["fin_real"] is None
    assert item["cabina_real"] is None


def test_temporal_order_is_enforced_and_manual_times_are_editable(database_path):
    prepare_execution_configuration(database_path)
    appointment_id, _candidate, _ = book_appointment(
        database_path, preferred_start="09:00", preferred_end="10:00"
    )

    with pytest.raises(ExecutionValidationError, match="anterior a la llegada"):
        save_execution_times(
            appointment_id,
            arrival="09:10",
            start="09:05",
            finish="09:30",
            database_path=database_path,
        )
    with pytest.raises(ExecutionValidationError, match="inicio programado"):
        save_execution_times(
            appointment_id,
            arrival="08:55",
            start="08:59",
            finish="09:30",
            database_path=database_path,
        )

    save_execution_times(
        appointment_id,
        arrival="08:55",
        start="09:00",
        finish="09:30",
        database_path=database_path,
    )
    assert get_day_execution(DAY, database_path)["appointments"][0]["estado_final"] == "atendida"


def test_start_and_finish_require_previous_event_and_valid_hhmm(database_path):
    prepare_execution_configuration(database_path)
    appointment_id, _candidate, _ = book_appointment(database_path)

    with pytest.raises(ExecutionValidationError, match="llegada antes"):
        record_current_event(appointment_id, "start", "08:00", database_path=database_path)
    with pytest.raises(ExecutionValidationError, match="HH:mm"):
        save_execution_times(
            appointment_id,
            arrival="8am",
            start=None,
            finish=None,
            database_path=database_path,
        )
    record_current_event(appointment_id, "arrival", "08:00", database_path=database_path)
    record_current_event(appointment_id, "start", "08:05", database_path=database_path)
    record_current_event(appointment_id, "finish", "08:45", database_path=database_path)

    item = get_day_execution(DAY, database_path)["appointments"][0]
    assert item["estado_final"] == "atendida"
    assert item["llegada_real"] == "08:00"
    assert item["inicio_real"] == "08:05"
    assert item["fin_real"] == "08:45"


def test_no_show_can_be_corrected_when_arrival_is_later_registered(database_path):
    prepare_execution_configuration(database_path)
    appointment_id, _candidate, _ = book_appointment(database_path)
    mark_no_show(appointment_id, notes="No llegó", database_path=database_path)

    item = get_day_execution(DAY, database_path)["appointments"][0]
    assert item["estado_final"] == "no_asistio"
    assert item["notas"] == "No llegó"
    record_current_event(appointment_id, "arrival", "08:00", database_path=database_path)
    corrected = get_day_execution(DAY, database_path)["appointments"][0]
    assert corrected["estado_final"] is None
    assert corrected["llegada_real"] == "08:00"



def test_no_show_is_rejected_after_arrival_has_been_recorded(database_path):
    prepare_execution_configuration(database_path)
    appointment_id, _candidate, _ = book_appointment(database_path)
    record_current_event(appointment_id, "arrival", "08:00", database_path=database_path)
    with pytest.raises(ExecutionValidationError, match="ya tiene horas registradas"):
        mark_no_show(appointment_id, database_path=database_path)

def test_tolerance_cancellation_requires_strictly_exceeding_deadline(database_path):
    prepare_execution_configuration(database_path, tau="10")
    appointment_id, _candidate, _ = book_appointment(database_path)

    with pytest.raises(ExecutionValidationError, match="Todavía no se ha superado"):
        mark_tolerance_cancellation(
            appointment_id, current_time="08:10", database_path=database_path
        )
    mark_tolerance_cancellation(
        appointment_id, current_time="08:11", database_path=database_path
    )
    item = get_day_execution(DAY, database_path)["appointments"][0]
    assert item["estado_final"] == "cancelada_tolerancia"


def test_execution_time_entry_requires_tau_but_no_show_does_not(database_path):
    prepare_execution_configuration(database_path, tau="10")
    appointment_id, _candidate, _ = book_appointment(database_path)
    with database_connection(database_path) as connection:
        jornada = connection.execute(
            "SELECT id, snapshot_json FROM jornadas WHERE fecha = ?", (DAY.isoformat(),)
        ).fetchone()
        snapshot = json.loads(jornada["snapshot_json"])
        snapshot["parameters"]["tau"] = None
        connection.execute(
            "UPDATE jornadas SET snapshot_json = ? WHERE id = ?",
            (json.dumps(snapshot), jornada["id"]),
        )

    with pytest.raises(ExecutionValidationError, match="tolerancia.*τ"):
        save_execution_times(
            appointment_id,
            arrival="08:00",
            start="08:00",
            finish="08:20",
            database_path=database_path,
        )
    mark_no_show(appointment_id, database_path=database_path)
    assert get_day_execution(DAY, database_path)["appointments"][0]["estado_final"] == "no_asistio"


def test_closing_requires_final_state_for_every_confirmed_appointment(database_path):
    prepare_execution_configuration(database_path)
    book_appointment(database_path)
    with pytest.raises(ExecutionValidationError, match="Falta un estado final"):
        close_jornada(DAY, database_path)
    assert get_day_execution(DAY, database_path)["jornada"]["estado"] == "abierta"


def test_closing_materializes_prior_cancellations_and_freezes_jornada(database_path):
    prepare_execution_configuration(database_path)
    appointment_id, _candidate, _ = book_appointment(database_path, name="Cancelado antes")
    cancel_appointment(appointment_id, database_path)

    warnings = close_jornada(DAY, database_path)
    execution = get_day_execution(DAY, database_path)
    item = execution["appointments"][0]
    assert warnings == []
    assert item["estado_final"] == "cancelada_previa"
    assert execution["jornada"]["estado"] == "cerrada"
    assert execution["jornada"]["cerrada_en"] is not None


def test_close_and_reopen_requires_explicit_confirmation(database_path):
    prepare_execution_configuration(database_path)
    appointment_id, _candidate, _ = book_appointment(database_path)
    mark_no_show(appointment_id, database_path=database_path)
    close_jornada(DAY, database_path)

    with pytest.raises(ExecutionValidationError, match="Confirma explícitamente"):
        reopen_jornada(DAY, confirmed=False, database_path=database_path)
    reopen_jornada(DAY, confirmed=True, database_path=database_path)
    jornada = get_day_execution(DAY, database_path)["jornada"]
    assert jornada["estado"] == "en_ejecucion"
    assert jornada["cerrada_en"] is None
    assert jornada["reaperturas"] == 1


def test_closed_jornada_records_are_immutable_until_reopened(database_path):
    prepare_execution_configuration(database_path)
    appointment_id, _candidate, _ = book_appointment(database_path)
    mark_no_show(appointment_id, database_path=database_path)
    close_jornada(DAY, database_path)

    with pytest.raises(ExecutionValidationError, match="reabrirla"):
        mark_no_show(appointment_id, database_path=database_path)
    reopen_jornada(DAY, confirmed=True, database_path=database_path)
    save_execution_times(
        appointment_id,
        arrival="08:00",
        start="08:00",
        finish="08:35",
        database_path=database_path,
    )
    assert get_day_execution(DAY, database_path)["appointments"][0]["estado_final"] == "atendida"



def test_close_rejects_inconsistent_timestamps_even_if_record_was_edited_outside_ui(database_path):
    prepare_execution_configuration(database_path)
    appointment_id, _candidate, _ = book_appointment(database_path)
    save_execution_times(
        appointment_id,
        arrival="08:00",
        start="08:00",
        finish="08:30",
        database_path=database_path,
    )
    with database_connection(database_path) as connection:
        connection.execute(
            "UPDATE ejecuciones SET inicio_real = '07:59' WHERE cita_id = ?",
            (appointment_id,),
        )
    with pytest.raises(ExecutionValidationError, match="horas incoherentes"):
        close_jornada(DAY, database_path)



def test_close_rejects_attended_appointment_that_exceeded_tolerance(database_path):
    prepare_execution_configuration(database_path, tau="10")
    appointment_id, _candidate, _ = book_appointment(database_path)
    save_execution_times(
        appointment_id,
        arrival="08:00",
        start="08:00",
        finish="08:30",
        database_path=database_path,
    )
    with database_connection(database_path) as connection:
        connection.execute(
            "UPDATE ejecuciones SET llegada_real = '08:11', inicio_real = '08:12' WHERE cita_id = ?",
            (appointment_id,),
        )
    with pytest.raises(ExecutionValidationError, match="superó τ"):
        close_jornada(DAY, database_path)

def test_saving_notes_does_not_clear_tolerance_cancellation_without_arrival(database_path):
    prepare_execution_configuration(database_path, tau="10")
    appointment_id, _candidate, _ = book_appointment(database_path)
    mark_tolerance_cancellation(
        appointment_id, current_time="08:11", database_path=database_path
    )
    result = save_execution_times(
        appointment_id,
        arrival=None,
        start=None,
        finish=None,
        notes="Se confirmó que no llegó dentro del margen.",
        database_path=database_path,
    )
    item = get_day_execution(DAY, database_path)["appointments"][0]
    assert result["estado_final"] == "cancelada_tolerancia"
    assert item["estado_final"] == "cancelada_tolerancia"
    assert item["notas"] == "Se confirmó que no llegó dentro del margen."

def test_close_allows_real_cabin_overlap_but_returns_warning(database_path):
    prepare_execution_configuration(database_path)
    first_id, first, procedure = book_appointment(database_path, machine=False, name="Primero")
    plan = plan_appointment(DAY, procedure, database_path=database_path)
    second = next(
        option for option in plan["result"].options
        if option.cabin_id == first.cabin_id and option.start_minute >= first.end_minute
    )
    second_id, _candidate, _ = book_appointment(
        database_path, machine=False, candidate=second, name="Segundo"
    )

    save_execution_times(
        first_id, arrival="08:00", start="08:00", finish="09:10", database_path=database_path
    )
    second_start = 8 * 60 + second.start_minute
    second_clock = f"{second_start // 60:02d}:{second_start % 60:02d}"
    second_finish = second_start + 15
    second_finish_clock = f"{second_finish // 60:02d}:{second_finish % 60:02d}"
    save_execution_times(
        second_id,
        arrival=second_clock,
        start=second_clock,
        finish=second_finish_clock,
        database_path=database_path,
    )

    warnings = close_jornada(DAY, database_path)
    assert any("Solapamiento real en cabina" in warning for warning in warnings)
    assert get_day_execution(DAY, database_path)["jornada"]["estado"] == "cerrada"


def test_close_allows_machine_overlap_and_includes_delta_in_warning(database_path):
    prepare_execution_configuration(database_path, delta="5")
    first_id, first, procedure = book_appointment(database_path, machine=True, name="Láser 1")
    plan = plan_appointment(DAY, procedure, database_path=database_path)
    second = next(
        option for option in plan["result"].options
        if option.start_minute >= first.end_minute
    )
    second_id, _candidate, _ = book_appointment(
        database_path, machine=True, candidate=second, name="Láser 2"
    )

    first_start = 8 * 60 + first.start_minute
    first_start_clock = f"{first_start // 60:02d}:{first_start % 60:02d}"
    # El primer servicio termina antes de que comience el segundo; el solapamiento
    # solo aparece porque la máquina sigue ocupada durante δ después del fin real.
    first_finish = first_start + 12
    first_finish_clock = f"{first_finish // 60:02d}:{first_finish % 60:02d}"
    second_start = 8 * 60 + second.start_minute + 5
    second_start_clock = f"{second_start // 60:02d}:{second_start % 60:02d}"
    second_finish = second_start + 5
    second_finish_clock = f"{second_finish // 60:02d}:{second_finish % 60:02d}"

    save_execution_times(
        first_id,
        arrival=first_start_clock,
        start=first_start_clock,
        finish=first_finish_clock,
        database_path=database_path,
    )
    save_execution_times(
        second_id,
        arrival=second_start_clock,
        start=second_start_clock,
        finish=second_finish_clock,
        database_path=database_path,
    )

    warnings = close_jornada(DAY, database_path)
    assert any("Solapamiento real del láser" in warning and "incluyendo δ" in warning for warning in warnings)


def test_arrival_edit_after_tolerance_cancellation_can_correct_record(database_path):
    prepare_execution_configuration(database_path, tau="10")
    appointment_id, _candidate, _ = book_appointment(database_path)
    save_execution_times(
        appointment_id,
        arrival="08:15",
        start=None,
        finish=None,
        database_path=database_path,
    )
    corrected = save_execution_times(
        appointment_id,
        arrival="08:05",
        start="08:05",
        finish="08:40",
        database_path=database_path,
    )
    assert corrected["estado_final"] == "atendida"


def test_reclose_after_objective_module_reload(database_path, monkeypatch):
    """El cierre admite los valores conservados antes de recargar el motor."""
    import importlib
    import engine.objective
    from services.evaluacion_service import get_evaluation_for_day

    prepare_execution_configuration(database_path)
    appointment_id, _, _ = book_appointment(database_path)
    mark_no_show(appointment_id, database_path=database_path)
    close_jornada(DAY, database_path)
    previous = get_evaluation_for_day(DAY, database_path)
    reopen_jornada(DAY, confirmed=True, database_path=database_path)
    for name, value in vars(engine.objective).copy().items():
        monkeypatch.setattr(engine.objective, name, value)
    importlib.reload(engine.objective)
    close_jornada(DAY, database_path)
    current = get_evaluation_for_day(DAY, database_path)
    assert get_day_execution(DAY, database_path)["jornada"]["estado"] == "cerrada"
    assert current["result"] == previous["result"]
    assert current["inputs"]["weights"] == previous["inputs"]["weights"]
