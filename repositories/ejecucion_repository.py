"""Persistencia de registros de ejecución de jornadas y auditoría de cierre."""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any


def get_jornada(connection: sqlite3.Connection, requested_day: date) -> dict[str, Any] | None:
    row = connection.execute(
        "SELECT * FROM jornadas WHERE fecha = ?", (requested_day.isoformat(),)
    ).fetchone()
    return dict(row) if row else None


def list_day_executions(
    connection: sqlite3.Connection, requested_day: date
) -> list[dict[str, Any]]:
    rows = connection.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM citas AS numbered
             WHERE numbered.jornada_id = c.jornada_id AND numbered.id <= c.id) AS numero_dia,
            c.id AS cita_id,
            c.jornada_id,
            c.cliente_id,
            c.procedimiento_id,
            c.s_n,
            c.c_n,
            c.delta_reservado,
            c.estado AS cita_estado,
            c.origen,
            c.registro_decision,
            cl.nombre AS cliente_nombre,
            cl.telefono AS cliente_telefono,
            e.id AS ejecucion_id,
            e.llegada_real,
            e.inicio_real,
            e.fin_real,
            e.cabina_real,
            e.estado_final,
            e.notas,
            e.registrado_en,
            e.actualizado_en
        FROM citas AS c
        JOIN jornadas AS j ON j.id = c.jornada_id
        JOIN clientes AS cl ON cl.id = c.cliente_id
        LEFT JOIN ejecuciones AS e ON e.cita_id = c.id
        WHERE j.fecha = ?
        ORDER BY c.s_n, c.c_n, c.id
        """,
        (requested_day.isoformat(),),
    ).fetchall()
    result = [dict(row) for row in rows]
    for item in result:
        if item["cita_estado"] == "cancelada" and item["estado_final"] is None:
            item["estado_final"] = "cancelada_previa"
    return result


def get_execution_for_appointment(
    connection: sqlite3.Connection, appointment_id: int
) -> dict[str, Any] | None:
    row = connection.execute(
        "SELECT * FROM ejecuciones WHERE cita_id = ?", (appointment_id,)
    ).fetchone()
    return dict(row) if row else None


def upsert_execution(
    connection: sqlite3.Connection,
    *,
    appointment_id: int,
    arrival: str | None,
    start: str | None,
    finish: str | None,
    cabin_id: int | None,
    final_status: str | None,
    notes: str | None,
) -> None:
    connection.execute(
        """
        INSERT INTO ejecuciones (
            cita_id, llegada_real, inicio_real, fin_real, cabina_real,
            estado_final, notas
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(cita_id) DO UPDATE SET
            llegada_real = excluded.llegada_real,
            inicio_real = excluded.inicio_real,
            fin_real = excluded.fin_real,
            cabina_real = excluded.cabina_real,
            estado_final = excluded.estado_final,
            notas = excluded.notas,
            actualizado_en = CURRENT_TIMESTAMP
        """,
        (
            appointment_id,
            arrival,
            start,
            finish,
            cabin_id,
            final_status,
            notes,
        ),
    )


def set_jornada_in_execution(connection: sqlite3.Connection, jornada_id: int) -> None:
    connection.execute(
        """
        UPDATE jornadas SET estado = 'en_ejecucion'
        WHERE id = ? AND estado = 'abierta'
        """,
        (jornada_id,),
    )


def create_prior_cancellation_records(connection: sqlite3.Connection, jornada_id: int) -> None:
    """Materializa como final las citas que se cancelaron antes de la ejecución."""
    connection.execute(
        """
        INSERT INTO ejecuciones (cita_id, estado_final, notas)
        SELECT c.id, 'cancelada_previa', 'Cancelada previamente desde Agenda.'
        FROM citas AS c
        LEFT JOIN ejecuciones AS e ON e.cita_id = c.id
        WHERE c.jornada_id = ? AND c.estado = 'cancelada' AND e.id IS NULL
        """,
        (jornada_id,),
    )


def close_jornada(connection: sqlite3.Connection, jornada_id: int) -> None:
    connection.execute(
        """
        UPDATE jornadas
        SET estado = 'cerrada', cerrada_en = CURRENT_TIMESTAMP
        WHERE id = ? AND estado IN ('abierta', 'en_ejecucion')
        """,
        (jornada_id,),
    )


def reopen_jornada(connection: sqlite3.Connection, jornada_id: int) -> None:
    connection.execute(
        """
        UPDATE jornadas
        SET estado = 'en_ejecucion', cerrada_en = NULL,
            reabierta_en = CURRENT_TIMESTAMP, reaperturas = reaperturas + 1
        WHERE id = ? AND estado = 'cerrada'
        """,
        (jornada_id,),
    )
