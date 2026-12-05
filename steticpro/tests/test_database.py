from __future__ import annotations

import sqlite3

from database.connection import database_connection, initialize_database
from database.seed import INITIAL_PROCEDURES, seed_initial_data


def test_database_creates_initial_tables(database_path):
    with database_connection(database_path) as connection:
        table_names = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }

    assert {"parametros", "procedimientos", "cabinas"}.issubset(table_names)


def test_seed_contains_only_procedure_data_from_spec(database_path):
    with database_connection(database_path) as connection:
        rows = connection.execute(
            """
            SELECT nombre, categoria, mu, sigma, rho, requiere_maquina, activo
            FROM procedimientos
            ORDER BY id
            """
        ).fetchall()

    assert len(rows) == len(INITIAL_PROCEDURES)
    actual = [
        (row["nombre"], row["categoria"], row["mu"], row["requiere_maquina"])
        for row in rows
    ]
    assert actual == list(INITIAL_PROCEDURES)
    assert all(row["sigma"] is None for row in rows)
    assert all(row["rho"] is None for row in rows)
    assert all(row["activo"] == 1 for row in rows)


def test_global_model_parameters_start_empty(database_path):
    with database_connection(database_path) as connection:
        row = connection.execute(
            """
            SELECT apertura, cierre, k, delta, tau, grilla_g, w1, w2, w3
            FROM parametros
            """
        ).fetchone()

    assert row is not None
    assert all(value is None for value in row)


def test_three_cabins_exist_without_assigned_staff(database_path):
    with database_connection(database_path) as connection:
        rows = connection.execute(
            "SELECT id, nombre, colaboradora FROM cabinas ORDER BY id"
        ).fetchall()

    assert [(row["id"], row["nombre"]) for row in rows] == [
        (1, "Cabina 1"),
        (2, "Cabina 2"),
        (3, "Cabina 3"),
    ]
    assert all(row["colaboradora"] is None for row in rows)


def test_seed_is_idempotent(database_path):
    seed_initial_data(database_path)
    seed_initial_data(database_path)

    with database_connection(database_path) as connection:
        procedure_count = connection.execute(
            "SELECT COUNT(*) FROM procedimientos"
        ).fetchone()[0]
        parameter_count = connection.execute(
            "SELECT COUNT(*) FROM parametros"
        ).fetchone()[0]
        cabin_count = connection.execute(
            "SELECT COUNT(*) FROM cabinas"
        ).fetchone()[0]

    assert procedure_count == len(INITIAL_PROCEDURES)
    assert parameter_count == 1
    assert cabin_count == 3


def test_foreign_keys_are_enabled(database_path):
    with database_connection(database_path) as connection:
        enabled = connection.execute("PRAGMA foreign_keys").fetchone()[0]
    assert enabled == 1


def test_initialize_database_can_be_repeated(tmp_path):
    path = tmp_path / "repeat.sqlite3"
    initialize_database(path)
    initialize_database(path)
    seed_initial_data(path)

    with database_connection(path) as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
    assert version == 3


def test_all_migrations_create_buffer_and_agenda_tables(database_path):
    with database_connection(database_path) as connection:
        table_names = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        version = connection.execute("PRAGMA user_version").fetchone()[0]

    assert {"bloques_buffer", "clientes", "jornadas", "citas"}.issubset(table_names)
    assert version == 3
