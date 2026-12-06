from __future__ import annotations

import pytest

from database.connection import database_connection, initialize_database
from repositories import configuracion_repository as repository
from services.completitud_service import can_schedule_procedure, get_completion_status
from services.configuracion_service import (
    create_buffer,
    create_procedure,
    delta_preview,
    save_parameters,
    update_buffer,
    update_cabin,
    update_procedure,
)
from services.validation import ValidationError


def test_legacy_safety_parameters_are_not_used_in_new_snapshots(database_path):
    from repositories.agenda_repository import read_current_configuration
    with database_connection(database_path) as connection:
        connection.execute("UPDATE parametros SET k = 9")
        connection.execute("UPDATE procedimientos SET sigma = 90, rho = 5")
        snapshot = read_current_configuration(connection)
    assert "k" not in snapshot["parameters"]
    assert all("sigma" not in item for item in snapshot["procedures"])
    procedure = {"mu": 20, "rho": 5, "sigma": 90, "requiere_maquina": False}
    assert delta_preview(procedure, {"k": 9}) == 25


def test_lunch_breaks_can_overlap_only_in_different_cabins(database_path):
    save_parameters({"apertura": "08:00", "cierre": "17:00"}, database_path)
    for cabin_id in (1, 2):
        create_buffer({"etiqueta": "Almuerzo", "inicio_hora": "12:00", "fin_hora": "13:00", "cabina_id": cabin_id}, database_path)
    assert [b["cabina_id"] for b in repository.list_buffers(database_path)] == [1, 2]
    from repositories.agenda_repository import read_current_configuration
    with database_connection(database_path) as connection:
        assert [b["cabina_id"] for b in read_current_configuration(connection)["buffers"]] == [1, 2]
    for cabin_id in (None, 1):
        with pytest.raises(ValidationError, match="cruza"):
            create_buffer({"etiqueta": "Pausa", "inicio_hora": "12:30", "fin_hora": "13:30", "cabina_id": cabin_id}, database_path)
    with pytest.raises(ValidationError, match="cabina válida"):
        create_buffer({"etiqueta": "Almuerzo", "inicio_hora": "14:00", "fin_hora": "15:00", "cabina_id": 99}, database_path)


def test_global_parameters_can_be_saved_partially_without_filling_blanks(database_path):
    save_parameters(
        {"apertura": "08:00", "cierre": "17:00", "k": "", "delta": "", "tau": "", "grilla_g": "5", "w1": "", "w2": "", "w3": ""},
        database_path,
    )
    parameters = repository.get_global_parameters(database_path)

    assert parameters["apertura"] == "08:00"
    assert parameters["cierre"] == "17:00"
    assert parameters["grilla_g"] == 5
    assert parameters["k"] is None
    assert parameters["delta"] is None
    assert parameters["tau"] is None
    assert parameters["w1"] is None


def test_global_parameters_accept_comma_decimal_and_validate_ranges(database_path):
    save_parameters(
        {"apertura": "08:00", "cierre": "17:00", "k": "1,5", "delta": "2,5", "tau": "10", "grilla_g": "5", "w1": "1", "w2": "0", "w3": "2"},
        database_path,
    )
    parameters = repository.get_global_parameters(database_path)
    assert parameters["k"] is None
    assert parameters["delta"] == 2.5
    assert parameters["w2"] == 0

    with pytest.raises(ValidationError, match="posterior"):
        save_parameters({"apertura": "17:00", "cierre": "08:00"}, database_path)
    with pytest.raises(ValidationError, match="entero"):
        save_parameters({"grilla_g": "2,5"}, database_path)
    with pytest.raises(ValidationError, match="mayor que 0"):
        save_parameters({"grilla_g": "0"}, database_path)


def test_global_parameters_reject_invalid_clock_format(database_path):
    with pytest.raises(ValidationError, match="HH:mm"):
        save_parameters({"apertura": "8:00"}, database_path)


def test_buffers_are_created_updated_and_deleted_with_overlap_validation(database_path):
    first_id = create_buffer(
        {"etiqueta": "Almuerzo", "inicio_hora": "12:00", "fin_hora": "13:00"},
        database_path,
    )
    assert len(repository.list_buffers(database_path)) == 1

    with pytest.raises(ValidationError, match="cruza"):
        create_buffer(
            {"etiqueta": "Pausa", "inicio_hora": "12:30", "fin_hora": "13:30"},
            database_path,
        )

    update_buffer(
        first_id,
        {"etiqueta": "Almuerzo actualizado", "inicio_hora": "13:00", "fin_hora": "14:00"},
        database_path,
    )
    assert repository.list_buffers(database_path)[0]["inicio_hora"] == "13:00"

    with pytest.raises(ValidationError, match="posterior"):
        update_buffer(
            first_id,
            {"etiqueta": "Inválido", "inicio_hora": "14:00", "fin_hora": "13:00"},
            database_path,
        )

    from services.configuracion_service import delete_buffer
    delete_buffer(first_id, database_path)
    assert repository.list_buffers(database_path) == []


def test_buffer_must_fit_inside_defined_working_hours(database_path):
    save_parameters({"apertura": "08:00", "cierre": "17:00"}, database_path)
    with pytest.raises(ValidationError, match="antes de la apertura"):
        create_buffer(
            {"etiqueta": "Temprano", "inicio_hora": "07:30", "fin_hora": "08:30"},
            database_path,
        )
    with pytest.raises(ValidationError, match="después del cierre"):
        create_buffer(
            {"etiqueta": "Tarde", "inicio_hora": "16:30", "fin_hora": "17:30"},
            database_path,
        )


def test_procedure_crud_preserves_empty_sigma_and_rho(database_path):
    procedure_id = create_procedure(
        {
            "nombre": "Procedimiento de prueba",
            "categoria": "Pruebas",
            "mu": "30",
            "sigma": "",
            "rho": "",
            "requiere_maquina": False,
            "activo": True,
        },
        database_path,
    )
    procedure = next(
        row for row in repository.list_procedures(database_path) if row["id"] == procedure_id
    )
    assert procedure["mu"] == 30
    assert procedure["sigma"] is None
    assert procedure["rho"] is None

    update_procedure(
        procedure_id,
        {
            "nombre": "Procedimiento de prueba editado",
            "categoria": "Pruebas",
            "mu": "35",
            "sigma": "4",
            "rho": "5",
            "requiere_maquina": True,
            "activo": False,
        },
        database_path,
    )
    updated = next(
        row for row in repository.list_procedures(database_path) if row["id"] == procedure_id
    )
    assert updated["nombre"] == "Procedimiento de prueba editado"
    assert updated["mu"] == 35
    assert updated["sigma"] is None
    assert updated["rho"] == 5
    assert updated["requiere_maquina"] == 1
    assert updated["activo"] == 0


def test_procedure_requires_positive_mu_and_unique_name_category(database_path):
    values = {
        "nombre": "Duplicado",
        "categoria": "Pruebas",
        "mu": "20",
        "sigma": "",
        "rho": "",
        "requiere_maquina": False,
        "activo": True,
    }
    create_procedure(values, database_path)
    with pytest.raises(ValidationError, match="Ya existe"):
        create_procedure(values, database_path)
    values["nombre"] = "Duración cero"
    values["mu"] = "0"
    with pytest.raises(ValidationError, match="mayor que 0"):
        create_procedure(values, database_path)


def test_cabin_names_and_staff_can_be_edited(database_path):
    update_cabin(1, "Cabina Principal", "Colaboradora A", database_path)
    cabin = repository.list_cabins(database_path)[0]
    assert cabin["nombre"] == "Cabina Principal"
    assert cabin["colaboradora"] == "Colaboradora A"

    update_cabin(1, "Cabina Principal", "", database_path)
    assert repository.list_cabins(database_path)[0]["colaboradora"] is None


def test_delta_preview_requires_every_component_and_does_not_invent_values():
    procedure = {"mu": 20, "sigma": None, "rho": 5, "requiere_maquina": False}
    parameters = {"k": 2, "delta": None}
    assert delta_preview(procedure, parameters) == 25

    procedure["sigma"] = 3
    assert delta_preview(procedure, parameters) == 25

    procedure["requiere_maquina"] = True
    assert delta_preview(procedure, parameters) is None
    parameters["delta"] = 4
    assert delta_preview(procedure, parameters) == 29


def test_completion_panel_distinguishes_scheduling_and_evaluation_requirements(database_path):
    status = get_completion_status(database_path)
    assert not status["scheduling_global_ready"]
    assert not status["evaluation_ready"]
    assert "Factor de seguridad k" not in status["scheduling_missing"]
    assert "Tolerancia de impuntualidad τ" in status["evaluation_missing"]

    procedure = repository.list_procedures(database_path)[0]
    allowed, reasons = can_schedule_procedure(procedure["id"], database_path)
    assert not allowed
    assert reasons


def test_existing_version_one_database_migrates_to_version_five(tmp_path):
    old_path = tmp_path / "old.sqlite3"
    from database.connection import PROJECT_ROOT
    import sqlite3

    connection = sqlite3.connect(old_path)
    connection.executescript((PROJECT_ROOT / "database" / "schema.sql").read_text(encoding="utf-8"))
    connection.execute("PRAGMA user_version = 1")
    connection.commit()
    connection.close()

    initialize_database(old_path)
    with database_connection(old_path) as migrated:
        version = migrated.execute("PRAGMA user_version").fetchone()[0]
        tables = {
            row[0] for row in migrated.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
    assert version == 8
    assert {"bloques_buffer", "clientes", "jornadas", "citas", "ejecuciones", "evaluaciones_jornada"}.issubset(tables)


def test_working_hours_cannot_be_narrowed_past_existing_buffer(database_path):
    save_parameters({"apertura": "08:00", "cierre": "17:00"}, database_path)
    create_buffer(
        {"etiqueta": "Almuerzo", "inicio_hora": "12:00", "fin_hora": "13:00"},
        database_path,
    )
    with pytest.raises(ValidationError, match="después del cierre"):
        save_parameters({"apertura": "08:00", "cierre": "12:30"}, database_path)


def test_active_procedure_completeness_and_machine_delta_dependency(database_path):
    save_parameters(
        {"apertura": "08:00", "cierre": "17:00", "k": "1", "grilla_g": "5"},
        database_path,
    )
    status = get_completion_status(database_path)
    assert "Margen de higienización de máquina δ" in status["scheduling_missing"]

    # Completar los procedimientos precargados para comprobar el cambio de estado.
    for procedure in repository.list_procedures(database_path):
        update_procedure(
            procedure["id"],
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
    save_parameters(
        {"apertura": "08:00", "cierre": "17:00", "k": "1", "delta": "0", "tau": "10", "grilla_g": "5"},
        database_path,
    )
    status = get_completion_status(database_path)
    assert status["scheduling_global_ready"]
    assert all(procedure["ready"] for procedure in status["procedures"])


def test_evaluation_completion_requires_tau_and_three_weights(database_path):
    save_parameters(
        {"tau": "15", "w1": "1", "w2": "2", "w3": "3"},
        database_path,
    )
    status = get_completion_status(database_path)
    assert status["evaluation_ready"]
    assert status["evaluation_missing"] == []


def test_new_procedure_requires_explicit_machine_flag(database_path):
    with pytest.raises(ValidationError, match="requiere la máquina"):
        create_procedure(
            {
                "nombre": "Máquina sin definir",
                "categoria": "Pruebas",
                "mu": "20",
                "sigma": "",
                "rho": "",
                "requiere_maquina": None,
                "activo": True,
            },
            database_path,
        )
