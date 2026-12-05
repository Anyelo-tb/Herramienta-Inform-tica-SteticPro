from __future__ import annotations

import json
from datetime import date

import pytest

from database.connection import database_connection
from repositories import configuracion_repository
from services.agenda_service import confirm_appointment, plan_appointment
from services.configuracion_service import save_parameters, update_procedure
from services.ejecucion_service import close_jornada, mark_no_show, save_execution_times
from services.simulacion_service import (
    SimulationValidationError,
    list_simulations_for_day,
    run_simulation_for_day,
)

DAY = date(2026, 12, 23)


def prepare_simulation_configuration(database_path):
    # Datos numéricos sintéticos SOLO PARA PRUEBAS.
    save_parameters(
        {
            "apertura": "08:00",
            "cierre": "17:00",
            "k": "0",
            "delta": "5",
            "tau": "10",
            "grilla_g": "5",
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


def book_one(database_path):
    procedure = next(
        item
        for item in configuracion_repository.list_procedures(database_path)
        if not item["requiere_maquina"]
    )
    plan = plan_appointment(DAY, int(procedure["id"]), database_path=database_path)
    chosen = plan["result"].recommendation
    appointment_id = confirm_appointment(
        DAY,
        customer_name="Cliente simulado",
        customer_phone="3001234567",
        procedure_id=int(procedure["id"]),
        selected_start_minute=chosen.start_minute,
        selected_cabin_id=chosen.cabin_id,
        database_path=database_path,
    )
    return appointment_id, procedure


def test_run_simulation_persists_only_summary_and_reproduces_same_seed(database_path):
    prepare_simulation_configuration(database_path)
    appointment_id, _procedure = book_one(database_path)
    save_execution_times(
        appointment_id,
        arrival="08:02",
        start="08:05",
        finish="08:45",
        database_path=database_path,
    )
    close_jornada(DAY, database_path)

    first = run_simulation_for_day(DAY, n_replicas=12, seed=8721, database_path=database_path)
    second = run_simulation_for_day(DAY, n_replicas=12, seed=8721, database_path=database_path)

    assert first["seed"] == 8721
    assert first["n_replicas"] == 12
    assert first["replicas_completas"] == 12
    assert first["replicas_incompletas"] == 0
    assert first["summary"] == second["summary"]
    assert first["summary"]["real"]["z1_waiting_minutes"] == 3
    assert first["summary"]["planned_reproduced"]["z1_waiting_minutes"] == 0
    assert first["summary"]["random_order_average"]["z1_waiting_minutes"] == 0

    with database_connection(database_path) as connection:
        stored = connection.execute(
            "SELECT COUNT(*) FROM corridas_simulacion"
        ).fetchone()[0]
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(corridas_simulacion)")
        }
        raw = connection.execute(
            "SELECT resumen_json, insumos_json FROM corridas_simulacion ORDER BY id DESC LIMIT 1"
        ).fetchone()
    assert stored == 2
    assert "resultado_por_replica_json" not in columns
    assert "Cliente simulado" not in raw[0]
    assert "Cliente simulado" not in raw[1]
    history = list_simulations_for_day(DAY, database_path)
    assert len(history) == 2
    assert history[0]["summary"] == second["summary"]


def test_simulation_rejects_open_jornada(database_path):
    prepare_simulation_configuration(database_path)
    book_one(database_path)
    with pytest.raises(SimulationValidationError, match="cerradas"):
        run_simulation_for_day(DAY, n_replicas=2, seed=7, database_path=database_path)


def test_simulation_requires_saved_evaluation(database_path):
    prepare_simulation_configuration(database_path)
    appointment_id, _procedure = book_one(database_path)
    mark_no_show(appointment_id, database_path=database_path)
    close_jornada(DAY, database_path)
    with database_connection(database_path) as connection:
        connection.execute("DELETE FROM evaluaciones_jornada")

    with pytest.raises(SimulationValidationError, match="evaluación guardada"):
        run_simulation_for_day(DAY, n_replicas=2, seed=7, database_path=database_path)


def test_simulation_uses_weights_stored_with_evaluation_not_current_configuration(database_path):
    prepare_simulation_configuration(database_path)
    appointment_id, _procedure = book_one(database_path)
    save_execution_times(
        appointment_id,
        arrival="08:00",
        start="08:00",
        finish="08:30",
        database_path=database_path,
    )
    close_jornada(DAY, database_path)

    # Cambiar parámetros globales no altera el objetivo guardado de la jornada.
    save_parameters({"w1": "100", "w2": "200", "w3": "300"}, database_path)
    result = run_simulation_for_day(DAY, n_replicas=3, seed=1, database_path=database_path)
    assert result["inputs"]["weights"] == {"w1": 1.0, "w2": 1.0, "w3": 1.0}


def test_simulation_inputs_do_not_store_client_names_or_phones(database_path):
    # La persistencia de simulación conserva IDs e insumos matemáticos, no PII.
    prepare_simulation_configuration(database_path)
    appointment_id, _procedure = book_one(database_path)
    save_execution_times(
        appointment_id,
        arrival="08:00",
        start="08:00",
        finish="08:30",
        database_path=database_path,
    )
    close_jornada(DAY, database_path)
    run = run_simulation_for_day(DAY, n_replicas=2, seed=99, database_path=database_path)
    input_json = json.dumps(run["inputs"], ensure_ascii=False)
    assert "Cliente simulado" not in input_json
    assert run["summary"]["completed_replicas"] == 2


def _clock_offset(clock: str, offset: int) -> str:
    hour, minute = (int(part) for part in clock.split(":"))
    absolute = hour * 60 + minute + offset
    return f"{absolute // 60:02d}:{absolute % 60:02d}"


def test_machine_laser_simulation_replays_observed_duration_and_delta(database_path):
    prepare_simulation_configuration(database_path)
    laser = next(
        item
        for item in configuracion_repository.list_procedures(database_path)
        if item["requiere_maquina"]
    )

    appointment_ids = []
    starts = []
    for index in range(2):
        planned = plan_appointment(DAY, int(laser["id"]), database_path=database_path)
        chosen = planned["result"].recommendation
        assert chosen is not None
        appointment_id = confirm_appointment(
            DAY,
            customer_name=f"Cliente láser {index + 1}",
            customer_phone="3001234567",
            procedure_id=int(laser["id"]),
            selected_start_minute=chosen.start_minute,
            selected_cabin_id=chosen.cabin_id,
            database_path=database_path,
        )
        appointment_ids.append(appointment_id)
        starts.append(chosen.start_minute)

    assert starts[1] >= starts[0] + 10  # Δ de la cita de prueba incluye δ.
    for index, appointment_id in enumerate(appointment_ids):
        scheduled_clock = _clock_offset("08:00", starts[index])
        # La primera atención real dura más que su bloque reservado; la segunda
        # debe esperar a que termine el servicio y transcurra δ.
        if index == 0:
            actual_start = scheduled_clock
            actual_finish = _clock_offset(actual_start, 15)
        else:
            actual_start = "08:20"
            actual_finish = "08:30"
        save_execution_times(
            appointment_id,
            arrival=scheduled_clock,
            start=actual_start,
            finish=actual_finish,
            database_path=database_path,
        )
    close_jornada(DAY, database_path)

    run = run_simulation_for_day(DAY, n_replicas=5, seed=777, database_path=database_path)
    assert run["summary"]["planned_reproduced"]["z1_waiting_minutes"] is not None
    assert run["summary"]["random_order_average"] is not None
    assert run["summary"]["completed_replicas"] == 5
