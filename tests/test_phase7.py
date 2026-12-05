from __future__ import annotations

import csv
import json
import io
import sqlite3
import statistics
import zipfile
from pathlib import Path

import pytest

from database.connection import CURRENT_SCHEMA_VERSION, PROJECT_ROOT, database_connection, initialize_database
from repositories import configuracion_repository
from services.backup_service import BackupValidationError, create_database_backup, restore_database_backup
from services.duracion_service import (
    DurationSuggestionError,
    apply_duration_suggestion,
    get_duration_suggestions,
)
from services.export_service import export_jornada_csv, export_jornada_xlsx
from services.historial_service import get_jornada_bundle, list_history


def _insert_closed_jornada_with_observations(database_path: Path) -> tuple[int, int]:
    procedure = configuracion_repository.list_procedures(database_path)[0]
    procedure_id = int(procedure["id"])
    appointment_ids: list[int] = []
    with database_connection(database_path) as connection:
        for day in ("2026-11-01", "2026-11-02"):
            snapshot = {
                "parameters": {"apertura": "08:00", "cierre": "17:00"},
                "procedures": [procedure],
                "cabins": [{"id": 1, "nombre": "Cabina 1", "colaboradora": None}],
            }
            cursor = connection.execute(
                "INSERT INTO jornadas (fecha, estado, snapshot_json) VALUES (?, 'cerrada', ?)",
                (day, json.dumps(snapshot)),
            )
            jornada_id = int(cursor.lastrowid)
            client_cursor = connection.execute(
                "INSERT INTO clientes (nombre, telefono) VALUES (?, ?)",
                (f"Cliente {day}", "3001234567"),
            )
            client_id = int(client_cursor.lastrowid)
            cita_cursor = connection.execute(
                """
                INSERT INTO citas (
                    jornada_id, cliente_id, procedimiento_id, s_n, c_n,
                    delta_reservado, estado, origen, registro_decision
                ) VALUES (?, ?, ?, 0, 1, 45, 'confirmada', 'recomendada', '{}')
                """,
                (jornada_id, client_id, procedure_id),
            )
            cita_id = int(cita_cursor.lastrowid)
            appointment_ids.append(cita_id)
            start, finish = ("08:00", "08:30") if day.endswith("01") else ("09:00", "09:50")
            connection.execute(
                """
                INSERT INTO ejecuciones (
                    cita_id, llegada_real, inicio_real, fin_real,
                    cabina_real, estado_final
                ) VALUES (?, ?, ?, ?, 1, 'atendida')
                """,
                (cita_id, start, start, finish),
            )

        # Una atención en jornada abierta no debe formar parte de la estimación.
        cursor = connection.execute(
            "INSERT INTO jornadas (fecha, estado, snapshot_json) VALUES ('2026-11-03', 'en_ejecucion', '{}')"
        )
        open_jornada_id = int(cursor.lastrowid)
        client_cursor = connection.execute(
            "INSERT INTO clientes (nombre) VALUES ('Cliente jornada abierta')"
        )
        open_cita = connection.execute(
            """
            INSERT INTO citas (
                jornada_id, cliente_id, procedimiento_id, s_n, c_n,
                delta_reservado, estado, origen, registro_decision
            ) VALUES (?, ?, ?, 0, 1, 45, 'confirmada', 'recomendada', '{}')
            """,
            (open_jornada_id, int(client_cursor.lastrowid), procedure_id),
        )
        connection.execute(
            """
            INSERT INTO ejecuciones (
                cita_id, llegada_real, inicio_real, fin_real,
                cabina_real, estado_final
            ) VALUES (?, '10:00', '10:00', '11:00', 1, 'atendida')
            """,
            (int(open_cita.lastrowid),),
        )
    return procedure_id, appointment_ids[0]


def test_duration_suggestions_use_only_closed_attended_real_services(database_path):
    procedure_id, _ = _insert_closed_jornada_with_observations(database_path)
    suggestion = next(
        item for item in get_duration_suggestions(database_path)
        if item["procedure_id"] == procedure_id
    )
    assert suggestion["sample_size"] == 2
    assert suggestion["observed_mu"] == 40
    assert suggestion["observed_sigma"] == pytest.approx(statistics.stdev([30, 50]))
    assert suggestion["sigma_method"] == "Desviación estándar muestral (n−1)"


def test_duration_suggestion_does_not_apply_without_explicit_action(database_path):
    procedure_id, _ = _insert_closed_jornada_with_observations(database_path)
    before = next(
        item for item in configuracion_repository.list_procedures(database_path)
        if item["id"] == procedure_id
    )
    suggestions = next(
        item for item in get_duration_suggestions(database_path)
        if item["procedure_id"] == procedure_id
    )
    assert suggestions["observed_mu"] == 40
    after = next(
        item for item in configuracion_repository.list_procedures(database_path)
        if item["id"] == procedure_id
    )
    assert after["mu"] == before["mu"]
    assert after["sigma"] == before["sigma"]


def test_duration_suggestion_fields_are_applied_separately(database_path):
    procedure_id, _ = _insert_closed_jornada_with_observations(database_path)
    applied_mu = apply_duration_suggestion(procedure_id, "mu", database_path)
    procedure = next(
        item for item in configuracion_repository.list_procedures(database_path)
        if item["id"] == procedure_id
    )
    assert applied_mu == 40
    assert procedure["mu"] == 40
    assert procedure["sigma"] is None

    applied_sigma = apply_duration_suggestion(procedure_id, "sigma", database_path)
    procedure = next(
        item for item in configuracion_repository.list_procedures(database_path)
        if item["id"] == procedure_id
    )
    assert applied_sigma == pytest.approx(statistics.stdev([30, 50]))
    assert procedure["sigma"] == pytest.approx(applied_sigma)


def test_sigma_requires_at_least_two_observations(database_path):
    procedure_id, _ = _insert_closed_jornada_with_observations(database_path)
    with database_connection(database_path) as connection:
        connection.execute(
            "DELETE FROM ejecuciones WHERE cita_id IN (SELECT id FROM citas WHERE jornada_id = 2)"
        )
    suggestion = next(
        item for item in get_duration_suggestions(database_path)
        if item["procedure_id"] == procedure_id
    )
    assert suggestion["sample_size"] == 1
    assert suggestion["observed_mu"] == 30
    assert suggestion["observed_sigma"] is None
    with pytest.raises(DurationSuggestionError, match="al menos dos"):
        apply_duration_suggestion(procedure_id, "sigma", database_path)


def test_history_lists_counts_without_simulation_join_duplication(database_path):
    procedure_id, _ = _insert_closed_jornada_with_observations(database_path)
    rows = list_history(database_path)
    closed = [item for item in rows if item["estado"] == "cerrada"]
    assert len(closed) == 2
    assert all(item["total_citas"] == 1 for item in closed)
    assert all(item["atendidas"] == 1 for item in closed)


def test_export_csv_and_excel_include_journey_data(database_path):
    _procedure_id, _ = _insert_closed_jornada_with_observations(database_path)
    with database_connection(database_path) as connection:
        jornada_id = int(connection.execute(
            "SELECT id FROM jornadas WHERE fecha = '2026-11-01'"
        ).fetchone()[0])

    csv_bytes = export_jornada_csv(jornada_id, "Citas", database_path)
    csv_text = csv_bytes.decode("utf-8-sig")
    parsed = list(csv.DictReader(io.StringIO(csv_text)))
    assert len(parsed) == 1
    assert parsed[0]["Cliente"] == "Cliente 2026-11-01"
    assert parsed[0]["Inicio programado"] == "08:00"

    xlsx_bytes = export_jornada_xlsx(jornada_id, database_path)
    workbook = zipfile.ZipFile(io.BytesIO(xlsx_bytes))
    workbook_xml = workbook.read("xl/workbook.xml").decode("utf-8")
    assert "Resumen jornada" in workbook_xml
    assert "Citas" in workbook_xml
    assert "Ejecuciones" in workbook_xml
    assert "Evaluación" in workbook_xml
    assert "Simulaciones" in workbook_xml


def test_backup_and_restore_preserve_database_and_make_pre_restore_copy(tmp_path, database_path):
    backup_bytes = create_database_backup(database_path)
    target_path = tmp_path / "target.sqlite3"
    initialize_database(target_path)
    with database_connection(target_path) as connection:
        connection.execute("INSERT INTO parametros (version) VALUES (2)")

    metadata = restore_database_backup(backup_bytes, target_path)
    assert metadata["version_restaurada"] == CURRENT_SCHEMA_VERSION
    assert metadata["respaldo_previo"] is not None
    assert Path(metadata["respaldo_previo"]).is_file()
    with database_connection(target_path) as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        procedures = connection.execute("SELECT COUNT(*) FROM procedimientos").fetchone()[0]
        parameter_versions = connection.execute("SELECT COUNT(*) FROM parametros").fetchone()[0]
    assert version == CURRENT_SCHEMA_VERSION
    assert procedures == 9
    assert parameter_versions == 1
    with sqlite3.connect(metadata["respaldo_previo"]) as previous:
        assert previous.execute("SELECT version FROM parametros").fetchone()[0] == 2


def test_restore_migrates_older_supported_backup(tmp_path, database_path):
    source = tmp_path / "old_version.sqlite3"
    connection = sqlite3.connect(source)
    connection.executescript(
        (PROJECT_ROOT / "database" / "schema.sql").read_text(encoding="utf-8")
    )
    connection.execute("PRAGMA user_version = 1")
    for migration_name, version in (
        ("002_bloques_buffer.sql", 2),
        ("003_agenda.sql", 3),
        ("004_ejecucion.sql", 4),
        ("005_evaluacion.sql", 5),
    ):
        connection.executescript(
            (PROJECT_ROOT / "database" / "migrations" / migration_name).read_text(encoding="utf-8")
        )
        connection.execute(f"PRAGMA user_version = {version}")
    connection.commit()
    connection.close()

    target = tmp_path / "restored.sqlite3"
    metadata = restore_database_backup(source.read_bytes(), target)
    assert metadata["version_origen"] == 5
    assert metadata["version_restaurada"] == 7
    with database_connection(target) as restored:
        assert restored.execute("PRAGMA user_version").fetchone()[0] == 7
        assert restored.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='corridas_simulacion'"
        ).fetchone() is not None


def test_invalid_restore_does_not_replace_current_database(tmp_path, database_path):
    target = tmp_path / "existing.sqlite3"
    initialize_database(target)
    before = target.read_bytes()
    with pytest.raises(BackupValidationError):
        restore_database_backup(b"not a sqlite file", target)
    assert target.read_bytes() == before


def test_backup_bytes_are_a_valid_sqlite_file(database_path):
    data = create_database_backup(database_path)
    assert data[:16] == b"SQLite format 3\x00"
    connection = sqlite3.connect(":memory:")
    try:
        connection.deserialize(data)
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        connection.close()


def test_history_and_export_include_evaluation_and_simulation_summaries(database_path):
    _procedure_id, _ = _insert_closed_jornada_with_observations(database_path)
    with database_connection(database_path) as connection:
        jornada_id = int(connection.execute(
            "SELECT id FROM jornadas WHERE fecha = '2026-11-01'"
        ).fetchone()[0])
        connection.execute(
            """
            INSERT INTO evaluaciones_jornada (
                jornada_id, z1, z2, z3, z_total, w1, w2, w3,
                fuente_pesos, insumos_json, resultado_json, advertencias_json
            ) VALUES (?, 0, 0, 510, 510, 1, 1, 1, 'snapshot', '{}', ?, '[]')
            """,
            (jornada_id, json.dumps({
                "appointments": [{"appointment_id": 1, "cabin_id": 1,
                                  "final_status": "atendida", "waiting_minutes": 0}],
                "cabins": [{"cabin_id": 1, "service_count": 1,
                            "workload_minutes": 30, "overtime_minutes": 0,
                            "idle_minutes": 510, "last_finish_minute": 30}],
            })),
        )
        summary = {
            "real": {"z1_waiting_minutes": 0, "z2_overtime_minutes": 0,
                     "z3_idle_minutes": 510, "z_total": 510},
            "planned_reproduced": {"z1_waiting_minutes": 0, "z2_overtime_minutes": 0,
                                   "z3_idle_minutes": 510, "z_total": 510},
            "random_order_average": {"z1_waiting_minutes": 2, "z2_overtime_minutes": 0,
                                     "z3_idle_minutes": 500, "z_total": 502},
        }
        for seed in (11, 12):
            connection.execute(
                """
                INSERT INTO corridas_simulacion (
                    jornada_id, seed, n_replicas, replicas_completas,
                    replicas_incompletas, resumen_json, insumos_json
                ) VALUES (?, ?, 3, 3, 0, ?, '{}')
                """,
                (jornada_id, str(seed), json.dumps(summary)),
            )

    history_row = next(item for item in list_history(database_path) if item["id"] == jornada_id)
    assert history_row["z_total"] == 510
    assert history_row["corridas_simulacion"] == 2
    bundle = get_jornada_bundle(jornada_id, database_path)
    assert bundle is not None
    assert bundle["evaluacion"]["result"]["cabins"][0]["idle_minutes"] == 510
    assert len(bundle["simulaciones"]) == 2

    sim_csv = export_jornada_csv(jornada_id, "Simulaciones", database_path).decode("utf-8-sig")
    assert "H · Heurística con orden aleatorio (promedio)" in sim_csv
    assert "502" in sim_csv
    eval_csv = export_jornada_csv(jornada_id, "Evaluación", database_path).decode("utf-8-sig")
    assert "Fuente de pesos" in eval_csv
    assert "snapshot" in eval_csv


def test_restore_rejects_database_from_future_schema(tmp_path, database_path):
    source = tmp_path / "future.sqlite3"
    with sqlite3.connect(database_path) as original, sqlite3.connect(source) as future:
        original.backup(future)
        future.execute(f"PRAGMA user_version = {CURRENT_SCHEMA_VERSION + 1}")
    target = tmp_path / "target_future.sqlite3"
    with pytest.raises(BackupValidationError, match="más reciente"):
        restore_database_backup(source.read_bytes(), target)
    assert not target.exists()


def test_csv_export_neutralizes_formula_like_client_text(database_path):
    _procedure_id, _ = _insert_closed_jornada_with_observations(database_path)
    with database_connection(database_path) as connection:
        jornada_id = int(connection.execute(
            "SELECT id FROM jornadas WHERE fecha = '2026-11-01'"
        ).fetchone()[0])
        connection.execute(
            "UPDATE clientes SET nombre = '=HYPERLINK(\"https://example.invalid\",\"clic\")' "
            "WHERE nombre = 'Cliente 2026-11-01'"
        )
    csv_text = export_jornada_csv(jornada_id, "Citas", database_path).decode("utf-8-sig")
    assert "'=HYPERLINK" in csv_text
