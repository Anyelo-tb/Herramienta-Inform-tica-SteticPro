from __future__ import annotations

import json
from datetime import date
from math import isclose

import pytest

from database.connection import database_connection
from repositories import agenda_repository, configuracion_repository, ejecucion_repository
from services.agenda_service import confirm_appointment, plan_appointment
from services.configuracion_service import save_parameters, update_procedure
from services.ejecucion_service import (
    close_jornada,
    mark_no_show,
    reopen_jornada,
    save_execution_times,
)
from services.evaluacion_service import (
    EvaluationValidationError,
    evaluate_closed_jornada,
    get_evaluation_for_day,
    list_closed_jornadas,
)


DAY = date(2026, 12, 22)


def prepare_evaluation_configuration(database_path, *, include_weights=True):
    values = {
        "apertura": "08:00",
        "cierre": "17:00",
        "k": "0",
        "delta": "0",
        "tau": "10",
        "grilla_g": "5",
    }
    if include_weights:
        # Pesos de prueba; no se usan como valores de negocio.
        values.update({"w1": "2", "w2": "3", "w3": "0.5"})
    save_parameters(values, database_path)
    procedures = configuracion_repository.list_procedures(database_path)
    for procedure in procedures:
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


def book_one(database_path, *, name="Cliente de evaluación"):
    procedure = next(
        item
        for item in configuracion_repository.list_procedures(database_path)
        if not item["requiere_maquina"]
    )
    result = plan_appointment(DAY, int(procedure["id"]), database_path=database_path)
    candidate = result["result"].recommendation
    assert candidate is not None
    appointment_id = confirm_appointment(
        DAY,
        customer_name=name,
        customer_phone="3001234567",
        procedure_id=int(procedure["id"]),
        selected_start_minute=candidate.start_minute,
        selected_cabin_id=candidate.cabin_id,
        database_path=database_path,
    )
    return appointment_id, candidate


def test_phase_five_migration_adds_evaluation_table(database_path):
    with database_connection(database_path) as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(evaluaciones_jornada)")
        }
    assert version == 7
    assert {
        "jornada_id", "z1", "z2", "z3", "z_total", "w1", "w2", "w3",
        "fuente_pesos", "insumos_json", "resultado_json", "advertencias_json",
    }.issubset(columns)


def test_closing_jornada_calculates_and_persists_objective(database_path):
    prepare_evaluation_configuration(database_path)
    appointment_id, candidate = book_one(database_path)
    save_execution_times(
        appointment_id,
        arrival="08:02",
        start="08:05",
        finish="08:45",
        database_path=database_path,
    )

    warnings = close_jornada(DAY, database_path)
    evaluation = get_evaluation_for_day(DAY, database_path)

    assert warnings == []
    assert evaluation is not None
    assert evaluation["fuente_pesos"] == "snapshot de la jornada"
    assert evaluation["w1"] == 2
    assert evaluation["w2"] == 3
    assert evaluation["w3"] == 0.5
    assert evaluation["z1"] == 3
    assert evaluation["z2"] == 0
    # T=540; U1=40, U2=U3=0; Z3=(500+540+540)/3.
    expected_z3 = (500 + 540 + 540) / 3
    assert isclose(evaluation["z3"], expected_z3)
    assert isclose(evaluation["z_total"], 2 * 3 + 0.5 * expected_z3)
    assert evaluation["result"]["appointments"][0]["waiting_minutes"] == 3
    assert evaluation["result"]["cabins"][candidate.cabin_id - 1]["workload_minutes"] == 40
    assert evaluation["inputs"]["horizon_minutes"] == 540


def test_no_attended_appointments_preserves_undefined_z1_and_total(database_path):
    prepare_evaluation_configuration(database_path)
    appointment_id, _candidate = book_one(database_path)
    mark_no_show(appointment_id, database_path=database_path)
    close_jornada(DAY, database_path)

    evaluation = get_evaluation_for_day(DAY, database_path)
    assert evaluation is not None
    assert evaluation["z1"] is None
    assert evaluation["z_total"] is None
    assert evaluation["z2"] == 0
    assert evaluation["z3"] == 540
    assert any("No hubo citas atendidas" in item for item in evaluation["warnings"])


def test_reopening_jornada_invalidates_previous_evaluation(database_path):
    prepare_evaluation_configuration(database_path)
    appointment_id, _candidate = book_one(database_path)
    mark_no_show(appointment_id, database_path=database_path)
    close_jornada(DAY, database_path)
    assert get_evaluation_for_day(DAY, database_path) is not None

    reopen_jornada(DAY, confirmed=True, database_path=database_path)
    assert get_evaluation_for_day(DAY, database_path) is None


def test_closed_jornada_without_snapshot_weights_requires_explicit_authorization(database_path):
    prepare_evaluation_configuration(database_path, include_weights=False)
    appointment_id, _candidate = book_one(database_path)
    mark_no_show(appointment_id, database_path=database_path)
    warnings = close_jornada(DAY, database_path)
    assert any("evaluación queda pendiente" in item for item in warnings)

    with pytest.raises(EvaluationValidationError, match="Faltan pesos"):
        evaluate_closed_jornada(DAY, database_path=database_path)

    # Configurar posteriormente no altera el snapshot original.
    save_parameters(
        {"w1": "2", "w2": "3", "w3": "0.5"}, database_path
    )
    with pytest.raises(EvaluationValidationError, match="Faltan pesos"):
        evaluate_closed_jornada(DAY, database_path=database_path)

    evaluation = evaluate_closed_jornada(
        DAY, allow_current_weights=True, database_path=database_path
    )
    assert evaluation["fuente_pesos"].startswith("configuración vigente")
    assert evaluation["w1"] == 2
    assert evaluation["z1"] is None

    with database_connection(database_path) as connection:
        jornada = ejecucion_repository.get_jornada(connection, DAY)
        snapshot = json.loads(jornada["snapshot_json"])
    assert snapshot["parameters"].get("w1") is None


def test_evaluation_is_reproducible_from_saved_inputs(database_path):
    prepare_evaluation_configuration(database_path)
    appointment_id, _candidate = book_one(database_path)
    save_execution_times(
        appointment_id,
        arrival="08:00",
        start="08:00",
        finish="08:30",
        database_path=database_path,
    )
    close_jornada(DAY, database_path)
    first = get_evaluation_for_day(DAY, database_path)
    assert first is not None

    rebuilt = evaluate_closed_jornada(DAY, database_path=database_path)
    assert rebuilt["result"] == first["result"]
    assert rebuilt["inputs"] == first["inputs"]


def test_closed_jornadas_list_includes_evaluation_status(database_path):
    prepare_evaluation_configuration(database_path)
    appointment_id, _candidate = book_one(database_path)
    mark_no_show(appointment_id, database_path=database_path)
    close_jornada(DAY, database_path)

    records = list_closed_jornadas(database_path)
    assert len(records) == 1
    assert records[0]["fecha"] == DAY.isoformat()
    assert records[0]["evaluacion_id"] is not None
