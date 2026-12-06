"""Consultas y escrituras SQLite para jornadas, clientes y citas.

Este módulo no contiene la heurística ni decide si una franja es factible.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date
from typing import Any


def read_current_configuration(connection: sqlite3.Connection) -> dict[str, Any]:
    parameters_row = connection.execute(
        "SELECT * FROM parametros ORDER BY version DESC LIMIT 1"
    ).fetchone()
    parameters = dict(parameters_row) if parameters_row else {}
    # Las columnas antiguas se conservan en SQLite para respaldos históricos.
    # Las jornadas nuevas registran únicamente los parámetros del modelo vigente.
    parameters.pop("k", None)
    parameters.pop("grilla_g", None)
    procedures = [
        dict(row)
        for row in connection.execute(
            "SELECT * FROM procedimientos ORDER BY id"
        ).fetchall()
    ]
    for procedure in procedures:
        procedure.pop("sigma", None)
    buffers = [
        dict(row)
        for row in connection.execute(
            "SELECT id, etiqueta, inicio_hora, fin_hora, cabina_id FROM bloques_buffer "
            "ORDER BY inicio_hora, fin_hora, id"
        ).fetchall()
    ]
    cabins = [
        dict(row)
        for row in connection.execute(
            "SELECT id, nombre, colaboradora FROM cabinas ORDER BY id"
        ).fetchall()
    ]
    return {
        "parameters": parameters,
        "procedures": procedures,
        "buffers": buffers,
        "cabins": cabins,
    }


def get_jornada_by_date(
    connection: sqlite3.Connection, day: date
) -> dict[str, Any] | None:
    row = connection.execute(
        "SELECT * FROM jornadas WHERE fecha = ?", (day.isoformat(),)
    ).fetchone()
    return dict(row) if row else None


def create_jornada(
    connection: sqlite3.Connection, day: date, snapshot: dict[str, Any]
) -> int:
    cursor = connection.execute(
        "INSERT INTO jornadas (fecha, estado, snapshot_json) VALUES (?, 'abierta', ?)",
        (day.isoformat(), json.dumps(snapshot, ensure_ascii=False, sort_keys=True)),
    )
    return int(cursor.lastrowid)


def list_day_appointments(
    connection: sqlite3.Connection, day: date, *, confirmed_only: bool = False
) -> list[dict[str, Any]]:
    conditions = ["j.fecha = ?"]
    values: list[Any] = [day.isoformat()]
    if confirmed_only:
        conditions.append("c.estado = 'confirmada'")
    rows = connection.execute(
        f"""
        SELECT
            (SELECT COUNT(*) FROM citas AS numbered
             WHERE numbered.jornada_id = c.jornada_id AND numbered.id <= c.id) AS numero_dia,
            c.id, c.jornada_id, c.cliente_id, c.procedimiento_id,
            c.s_n, c.c_n, c.delta_reservado, c.estado, c.origen,
            c.registro_decision, c.creada_en, c.cancelada_en,
            cl.nombre AS cliente_nombre, cl.telefono AS cliente_telefono
        FROM citas AS c
        JOIN jornadas AS j ON j.id = c.jornada_id
        JOIN clientes AS cl ON cl.id = c.cliente_id
        WHERE {' AND '.join(conditions)}
        ORDER BY c.s_n, c.c_n, c.id
        """,
        values,
    ).fetchall()
    return [dict(row) for row in rows]


def insert_client(
    connection: sqlite3.Connection, name: str, phone: str | None
) -> int:
    cursor = connection.execute(
        "INSERT INTO clientes (nombre, telefono) VALUES (?, ?)", (name, phone)
    )
    return int(cursor.lastrowid)


def insert_appointment(
    connection: sqlite3.Connection,
    *,
    jornada_id: int,
    cliente_id: int,
    procedure_id: int,
    start_minute: int,
    cabin_id: int,
    reserved_minutes: int,
    origin: str,
    decision_record: dict[str, Any],
) -> int:
    cursor = connection.execute(
        """
        INSERT INTO citas (
            jornada_id, cliente_id, procedimiento_id, s_n, c_n,
            delta_reservado, estado, origen, registro_decision
        ) VALUES (?, ?, ?, ?, ?, ?, 'confirmada', ?, ?)
        """,
        (
            jornada_id,
            cliente_id,
            procedure_id,
            start_minute,
            cabin_id,
            reserved_minutes,
            origin,
            json.dumps(decision_record, ensure_ascii=False, sort_keys=True),
        ),
    )
    return int(cursor.lastrowid)


def cancel_appointment(connection: sqlite3.Connection, appointment_id: int) -> bool:
    cursor = connection.execute(
        """
        UPDATE citas
        SET estado = 'cancelada', cancelada_en = CURRENT_TIMESTAMP
        WHERE id = ? AND estado = 'confirmada'
        """,
        (appointment_id,),
    )
    return cursor.rowcount == 1


def list_open_jornadas_with_appointments(
    connection: sqlite3.Connection,
) -> list[dict[str, Any]]:
    """Jornadas abiertas con historial de citas y snapshot que debe conservarse."""
    rows = connection.execute(
        """
        SELECT
            j.id,
            j.fecha,
            COUNT(c.id) AS citas_registradas,
            SUM(CASE WHEN c.estado = 'confirmada' THEN 1 ELSE 0 END) AS citas_confirmadas
        FROM jornadas AS j
        JOIN citas AS c ON c.jornada_id = j.id
        WHERE j.estado = 'abierta'
        GROUP BY j.id, j.fecha
        ORDER BY j.fecha
        """
    ).fetchall()
    return [dict(row) for row in rows]
