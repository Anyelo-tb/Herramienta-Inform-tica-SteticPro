from __future__ import annotations

import json
from datetime import date

import pytest

from database.connection import database_connection
from repositories import agenda_repository
from repositories import configuracion_repository
from services.agenda_service import (
    AgendaValidationError,
    cancel_appointment,
    confirm_appointment,
    get_day_agenda,
    get_procedure_readiness,
    plan_appointment,
    suggest_next_available,
)
from services.configuracion_service import (
    create_buffer,
    save_parameters,
    update_procedure,
)

REQUESTED_DAY = date(2026, 12, 10)


@pytest.mark.parametrize("phone", [None, "", "   "])
def test_new_appointment_requires_phone(database_path, phone):
    prepare_ready_configuration(database_path)
    with pytest.raises(AgendaValidationError, match="teléfono.*obligatorio"):
        confirm_appointment(
            REQUESTED_DAY,
            customer_name="Cliente prueba",
            customer_phone=phone,
            procedure_id=machine_procedure_id(database_path),
            selected_start_minute=0,
            selected_cabin_id=1,
            database_path=database_path,
        )
    assert not get_day_agenda(REQUESTED_DAY, database_path)["appointments"]


def prepare_ready_configuration(database_path):
    save_parameters(
        {
            "apertura": "08:00",
            "cierre": "17:00",
            "k": "0",
            "delta": "0",
            "tau": "10",
            "grilla_g": "5",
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


def test_applying_current_pauses_updates_open_day_without_moving_appointments(database_path):
    from services.agenda_service import apply_current_pauses
    prepare_ready_configuration(database_path)
    plan = plan_appointment(REQUESTED_DAY, machine_procedure_id(database_path), database_path=database_path)
    slot = plan["result"].recommendation
    confirm_appointment(REQUESTED_DAY, customer_name="Prueba", customer_phone="3001234567", procedure_id=machine_procedure_id(database_path), selected_start_minute=slot.start_minute, selected_cabin_id=slot.cabin_id, database_path=database_path)
    before = get_day_agenda(REQUESTED_DAY, database_path)
    create_buffer({"etiqueta": "Almuerzo", "inicio_hora": "12:00", "fin_hora": "13:00", "cabina_id": 2}, database_path)
    assert get_day_agenda(REQUESTED_DAY, database_path)["pauses_differ"]
    apply_current_pauses(REQUESTED_DAY, database_path)
    after = get_day_agenda(REQUESTED_DAY, database_path)
    assert not after["pauses_differ"]
    assert after["snapshot"]["buffers"][0]["cabina_id"] == 2
    assert after["appointments"] == before["appointments"]


def test_applying_conflicting_pauses_is_rejected_atomically(database_path):
    from services.agenda_service import apply_current_pauses
    prepare_ready_configuration(database_path)
    confirm_appointment(REQUESTED_DAY, customer_name="Prueba", customer_phone="3001234567", procedure_id=machine_procedure_id(database_path), selected_start_minute=0, selected_cabin_id=1, database_path=database_path)
    before = get_day_agenda(REQUESTED_DAY, database_path)
    create_buffer({"etiqueta": "Almuerzo", "inicio_hora": "08:00", "fin_hora": "09:00", "cabina_id": 1}, database_path)
    with pytest.raises(AgendaValidationError, match="cruza"):
        apply_current_pauses(REQUESTED_DAY, database_path)
    assert get_day_agenda(REQUESTED_DAY, database_path)["snapshot"] == before["snapshot"]
    with database_connection(database_path) as connection:
        connection.execute("UPDATE jornadas SET estado = 'cerrada'")
    with pytest.raises(AgendaValidationError, match="jornadas abiertas"):
        apply_current_pauses(REQUESTED_DAY, database_path)


def machine_procedure_id(database_path):
    procedures = configuracion_repository.list_procedures(database_path)
    return int(next(item for item in procedures if item["requiere_maquina"])["id"])


def non_machine_procedure_id(database_path):
    procedures = configuracion_repository.list_procedures(database_path)
    return int(next(item for item in procedures if not item["requiere_maquina"])["id"])


def confirm_slot(database_path, start=0, cabin=1, procedure_id=None, name="Cliente Prueba"):
    if procedure_id is None:
        procedure_id = machine_procedure_id(database_path)
    return confirm_appointment(
        REQUESTED_DAY,
        customer_name=name,
        customer_phone="3001234567",
        procedure_id=procedure_id,
        selected_start_minute=start,
        selected_cabin_id=cabin,
        database_path=database_path,
    )


def test_fase_three_and_four_migrations_create_agenda_and_execution_tables(database_path):
    with database_connection(database_path) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        version = connection.execute("PRAGMA user_version").fetchone()[0]
    assert {"clientes", "jornadas", "citas", "ejecuciones"}.issubset(tables)
    assert version == 8


def test_agenda_is_blocked_while_required_configuration_is_empty(database_path):
    procedure_id = machine_procedure_id(database_path)
    ready, missing = get_procedure_readiness(REQUESTED_DAY, procedure_id, database_path)
    assert not ready
    assert "Hora de apertura" in missing
    with pytest.raises(ValueError, match="apertura|parámetros"):
        plan_appointment(REQUESTED_DAY, procedure_id, database_path=database_path)


def test_ready_configuration_generates_recommendation_and_distinct_start_alternatives(database_path):
    prepare_ready_configuration(database_path)
    procedure_id = machine_procedure_id(database_path)
    ready, missing = get_procedure_readiness(REQUESTED_DAY, procedure_id, database_path)
    assert ready
    assert missing == []

    plan = plan_appointment(REQUESTED_DAY, procedure_id, database_path=database_path)
    result = plan["result"]
    assert result.recommendation is not None
    assert result.recommendation.start_minute == 0
    assert result.recommendation.cabin_id == 1
    starts = [option.start_minute for option in result.options]
    assert len(starts) == len(set(starts))
    assert result.block.reserved_minutes == 5


def test_preferred_window_limits_candidates_and_rejects_invalid_clock(database_path):
    prepare_ready_configuration(database_path)
    procedure_id = non_machine_procedure_id(database_path)
    plan = plan_appointment(
        REQUESTED_DAY,
        procedure_id,
        preferred_start="09:00",
        preferred_end="10:00",
        database_path=database_path,
    )
    assert plan["result"].recommendation.start_minute >= 60
    assert plan["result"].recommendation.end_minute <= 120

    with pytest.raises(AgendaValidationError, match="HH:mm"):
        plan_appointment(
            REQUESTED_DAY,
            procedure_id,
            preferred_start="9am",
            database_path=database_path,
        )


def test_confirm_revalidates_and_persists_recommended_appointment_and_snapshot(database_path):
    prepare_ready_configuration(database_path)
    procedure_id = machine_procedure_id(database_path)
    plan = plan_appointment(REQUESTED_DAY, procedure_id, database_path=database_path)
    chosen = plan["result"].recommendation

    appointment_id = confirm_slot(
        database_path,
        start=chosen.start_minute,
        cabin=chosen.cabin_id,
        procedure_id=procedure_id,
    )
    agenda = get_day_agenda(REQUESTED_DAY, database_path)
    assert agenda["uses_snapshot"] is True
    assert agenda["jornada"]["estado"] == "abierta"
    assert len(agenda["appointments"]) == 1
    saved = agenda["appointments"][0]
    assert saved["id"] == appointment_id
    assert saved["estado"] == "confirmada"
    assert saved["origen"] == "recomendada"
    assert saved["cliente_nombre"] == "Cliente Prueba"
    decision = json.loads(saved["registro_decision"])
    assert decision["block"]["reserved_minutes"] == 5
    assert decision["selected"]["cabina"] == chosen.cabin_id
    assert decision["feasible_slots_evaluated"] > 0


def test_confirming_an_alternative_saves_alternative_origin(database_path):
    prepare_ready_configuration(database_path)
    procedure_id = non_machine_procedure_id(database_path)
    result = plan_appointment(REQUESTED_DAY, procedure_id, database_path=database_path)["result"]
    alternative = result.options[1]
    appointment_id = confirm_slot(
        database_path,
        start=alternative.start_minute,
        cabin=alternative.cabin_id,
        procedure_id=procedure_id,
    )
    agenda = get_day_agenda(REQUESTED_DAY, database_path)
    saved = next(item for item in agenda["appointments"] if item["id"] == appointment_id)
    assert saved["origen"] == "alternativa"


def test_confirmation_rejects_stale_recommendation_if_slot_is_taken(database_path):
    prepare_ready_configuration(database_path)
    procedure_id = machine_procedure_id(database_path)
    stale = plan_appointment(REQUESTED_DAY, procedure_id, database_path=database_path)["result"].recommendation
    confirm_slot(database_path, start=stale.start_minute, cabin=stale.cabin_id, procedure_id=procedure_id)

    with pytest.raises(AgendaValidationError, match="ya no está disponible"):
        confirm_slot(database_path, start=stale.start_minute, cabin=stale.cabin_id, procedure_id=procedure_id)


def test_day_snapshot_is_used_after_global_and_procedure_configuration_changes(database_path):
    prepare_ready_configuration(database_path)
    procedure_id = non_machine_procedure_id(database_path)
    selected = plan_appointment(REQUESTED_DAY, procedure_id, database_path=database_path)["result"].recommendation
    confirm_slot(
        database_path,
        start=selected.start_minute,
        cabin=selected.cabin_id,
        procedure_id=procedure_id,
    )

    save_parameters(
        {
            "apertura": "09:00",
            "cierre": "18:00",
            "k": "3",
            "delta": "4",
            "grilla_g": "10",
        },
        database_path,
    )
    procedure = next(
        item for item in configuracion_repository.list_procedures(database_path)
        if item["id"] == procedure_id
    )
    original_mu = procedure["mu"]
    update_procedure(
        procedure_id,
        {
            "nombre": procedure["nombre"],
            "categoria": procedure["categoria"],
            "mu": "90",
            "sigma": "7",
            "rho": "8",
            "requiere_maquina": False,
            "activo": True,
        },
        database_path,
    )

    plan = plan_appointment(REQUESTED_DAY, procedure_id, database_path=database_path)
    assert plan["uses_snapshot"] is True
    assert plan["opening"] == "08:00"
    assert plan["result"].block.mu_minutes == original_mu
    assert plan["result"].block.reserved_minutes == original_mu


def test_cancelling_a_confirmed_appointment_releases_its_resources(database_path):
    prepare_ready_configuration(database_path)
    procedure_id = machine_procedure_id(database_path)
    original = plan_appointment(REQUESTED_DAY, procedure_id, database_path=database_path)["result"].recommendation
    appointment_id = confirm_slot(
        database_path,
        start=original.start_minute,
        cabin=original.cabin_id,
        procedure_id=procedure_id,
    )

    cancel_appointment(appointment_id, database_path)
    agenda = get_day_agenda(REQUESTED_DAY, database_path)
    cancelled = agenda["appointments"][0]
    assert cancelled["estado"] == "cancelada"

    new_plan = plan_appointment(REQUESTED_DAY, procedure_id, database_path=database_path)["result"]
    assert new_plan.recommendation.start_minute == original.start_minute
    assert new_plan.recommendation.cabin_id == original.cabin_id


def test_cancelled_appointment_cannot_be_cancelled_twice(database_path):
    prepare_ready_configuration(database_path)
    procedure_id = non_machine_procedure_id(database_path)
    plan = plan_appointment(REQUESTED_DAY, procedure_id, database_path=database_path)["result"].recommendation
    appointment_id = confirm_slot(
        database_path,
        start=plan.start_minute,
        cabin=plan.cabin_id,
        procedure_id=procedure_id,
    )
    cancel_appointment(appointment_id, database_path)
    with pytest.raises(AgendaValidationError, match="ya no está confirmada"):
        cancel_appointment(appointment_id, database_path)


def test_buffer_is_respected_by_agenda_engine_adapter(database_path):
    prepare_ready_configuration(database_path)
    create_buffer(
        {"etiqueta": "Almuerzo", "inicio_hora": "08:00", "fin_hora": "09:00"},
        database_path,
    )
    procedure_id = non_machine_procedure_id(database_path)
    plan = plan_appointment(REQUESTED_DAY, procedure_id, database_path=database_path)
    assert plan["result"].recommendation.start_minute >= 60


def test_machine_is_shared_across_all_three_cabins(database_path):
    prepare_ready_configuration(database_path)
    procedure_id = machine_procedure_id(database_path)
    first = plan_appointment(REQUESTED_DAY, procedure_id, database_path=database_path)["result"].recommendation
    confirm_slot(database_path, start=first.start_minute, cabin=first.cabin_id, procedure_id=procedure_id)

    second_plan = plan_appointment(REQUESTED_DAY, procedure_id, database_path=database_path)["result"]
    assert second_plan.recommendation is not None
    assert second_plan.recommendation.start_minute >= first.end_minute


def test_customer_name_is_required_before_confirmation(database_path):
    prepare_ready_configuration(database_path)
    procedure_id = non_machine_procedure_id(database_path)
    chosen = plan_appointment(REQUESTED_DAY, procedure_id, database_path=database_path)["result"].recommendation
    with pytest.raises(AgendaValidationError, match="nombre del cliente"):
        confirm_appointment(
            REQUESTED_DAY,
            customer_name="  ",
            customer_phone="3001234567",
            procedure_id=procedure_id,
            selected_start_minute=chosen.start_minute,
            selected_cabin_id=chosen.cabin_id,
            database_path=database_path,
        )


def test_suggest_next_available_uses_explicit_horizon(database_path):
    prepare_ready_configuration(database_path)
    create_buffer(
        {"etiqueta": "Bloqueo de jornada", "inicio_hora": "08:00", "fin_hora": "17:00"},
        database_path,
    )
    procedure_id = non_machine_procedure_id(database_path)
    with pytest.raises(AgendaValidationError, match="entero positivo"):
        suggest_next_available(REQUESTED_DAY, procedure_id, 0, database_path=database_path)
    suggestions = suggest_next_available(
        REQUESTED_DAY, procedure_id, 2, database_path=database_path
    )
    assert suggestions == []


def test_open_jornada_with_confirmed_appointments_is_reported_for_configuration_warning(database_path):
    prepare_ready_configuration(database_path)
    procedure_id = non_machine_procedure_id(database_path)
    selected = plan_appointment(
        REQUESTED_DAY, procedure_id, database_path=database_path
    )["result"].recommendation
    confirm_slot(
        database_path,
        start=selected.start_minute,
        cabin=selected.cabin_id,
        procedure_id=procedure_id,
    )

    with database_connection(database_path) as connection:
        open_jornadas = agenda_repository.list_open_jornadas_with_appointments(
            connection
        )
    assert len(open_jornadas) == 1
    assert open_jornadas[0]["fecha"] == REQUESTED_DAY.isoformat()
    assert open_jornadas[0]["citas_registradas"] == 1
    assert open_jornadas[0]["citas_confirmadas"] == 1


def test_snapshot_preserves_buffers_for_existing_day_after_configuration_change(database_path):
    prepare_ready_configuration(database_path)
    create_buffer(
        {"etiqueta": "Pausa mañana", "inicio_hora": "10:00", "fin_hora": "10:30"},
        database_path,
    )
    procedure_id = non_machine_procedure_id(database_path)
    selected = plan_appointment(
        REQUESTED_DAY, procedure_id, database_path=database_path
    )["result"].recommendation
    confirm_slot(
        database_path,
        start=selected.start_minute,
        cabin=selected.cabin_id,
        procedure_id=procedure_id,
    )

    with database_connection(database_path) as connection:
        connection.execute("DELETE FROM bloques_buffer")

    day_agenda = get_day_agenda(REQUESTED_DAY, database_path)
    assert day_agenda["uses_snapshot"] is True
    assert day_agenda["snapshot"]["buffers"][0]["etiqueta"] == "Pausa mañana"
    same_day_plan = plan_appointment(
        REQUESTED_DAY, procedure_id, database_path=database_path
    )
    # The saved buffer remains part of the day's effective planning calendar.
    assert same_day_plan["snapshot"]["buffers"][0]["inicio_hora"] == "10:00"


def test_open_jornada_with_only_cancelled_appointments_keeps_snapshot_warning(database_path):
    prepare_ready_configuration(database_path)
    procedure_id = non_machine_procedure_id(database_path)
    selected = plan_appointment(
        REQUESTED_DAY, procedure_id, database_path=database_path
    )["result"].recommendation
    appointment_id = confirm_slot(
        database_path,
        start=selected.start_minute,
        cabin=selected.cabin_id,
        procedure_id=procedure_id,
    )
    cancel_appointment(appointment_id, database_path)

    with database_connection(database_path) as connection:
        open_jornadas = agenda_repository.list_open_jornadas_with_appointments(connection)
    assert len(open_jornadas) == 1
    assert open_jornadas[0]["citas_registradas"] == 1
    assert open_jornadas[0]["citas_confirmadas"] == 0


def test_daily_numbers_restart_and_survive_cancellation(database_path):
    from datetime import timedelta
    from repositories.ejecucion_repository import list_day_executions

    prepare_ready_configuration(database_path)
    first = confirm_slot(database_path)
    other_day = REQUESTED_DAY + timedelta(days=1)
    other = confirm_appointment(
        other_day, customer_name="Otro día", customer_phone="3001234567",
        procedure_id=machine_procedure_id(database_path),
        selected_start_minute=0, selected_cabin_id=1, database_path=database_path,
    )
    second = confirm_slot(database_path, start=300)
    cancel_appointment(first, database_path=database_path)
    with database_connection(database_path) as connection:
        rows = agenda_repository.list_day_appointments(connection, REQUESTED_DAY)
        assert {r["id"]: r["numero_dia"] for r in rows} == {first: 1, second: 2}
        rows = agenda_repository.list_day_appointments(connection, other_day)
        assert [(r["id"], r["numero_dia"]) for r in rows] == [(other, 1)]
        rows = list_day_executions(connection, REQUESTED_DAY)
        assert {r["cita_id"]: r["numero_dia"] for r in rows} == {first: 1, second: 2}
