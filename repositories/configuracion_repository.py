"""Acceso a datos del módulo de configuración. No contiene reglas de negocio."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from database.connection import database_connection


def get_global_parameters(database_path: str | Path | None = None) -> dict[str, Any]:
    with database_connection(database_path) as connection:
        row = connection.execute(
            "SELECT * FROM parametros ORDER BY version DESC LIMIT 1"
        ).fetchone()
    return dict(row) if row else {}


def save_global_parameters(
    values: dict[str, Any], database_path: str | Path | None = None
) -> None:
    allowed_columns = (
        "apertura", "cierre", "k", "delta", "tau", "grilla_g", "w1", "w2", "w3"
    )
    assignments = ", ".join(f"{column} = ?" for column in allowed_columns)
    params = [values.get(column) for column in allowed_columns]

    with database_connection(database_path) as connection:
        row = connection.execute(
            "SELECT id FROM parametros ORDER BY version DESC LIMIT 1"
        ).fetchone()
        if row is None:
            connection.execute(
                "INSERT INTO parametros (version) VALUES (1)"
            )
            row = connection.execute(
                "SELECT id FROM parametros ORDER BY version DESC LIMIT 1"
            ).fetchone()
        connection.execute(
            f"UPDATE parametros SET {assignments} WHERE id = ?",
            [*params, row["id"]],
        )


def list_buffers(database_path: str | Path | None = None) -> list[dict[str, Any]]:
    with database_connection(database_path) as connection:
        rows = connection.execute(
            "SELECT id, etiqueta, inicio_hora, fin_hora, cabina_id FROM bloques_buffer "
            "ORDER BY inicio_hora, fin_hora, id"
        ).fetchall()
    return [dict(row) for row in rows]


def create_buffer(
    values: dict[str, Any], database_path: str | Path | None = None
) -> int:
    with database_connection(database_path) as connection:
        cursor = connection.execute(
            "INSERT INTO bloques_buffer (etiqueta, inicio_hora, fin_hora, cabina_id) VALUES (?, ?, ?, ?)",
            (values["etiqueta"], values["inicio_hora"], values["fin_hora"], values.get("cabina_id")),
        )
        return int(cursor.lastrowid)


def update_buffer(
    buffer_id: int, values: dict[str, Any], database_path: str | Path | None = None
) -> None:
    with database_connection(database_path) as connection:
        connection.execute(
            "UPDATE bloques_buffer SET etiqueta = ?, inicio_hora = ?, fin_hora = ?, cabina_id = ? WHERE id = ?",
            (values["etiqueta"], values["inicio_hora"], values["fin_hora"], values.get("cabina_id"), buffer_id),
        )


def delete_buffer(buffer_id: int, database_path: str | Path | None = None) -> None:
    with database_connection(database_path) as connection:
        connection.execute("DELETE FROM bloques_buffer WHERE id = ?", (buffer_id,))


def list_procedures(
    database_path: str | Path | None = None, *, include_inactive: bool = True
) -> list[dict[str, Any]]:
    query = "SELECT * FROM procedimientos"
    if not include_inactive:
        query += " WHERE activo = 1"
    query += " ORDER BY categoria, nombre, id"
    with database_connection(database_path) as connection:
        rows = connection.execute(query).fetchall()
    return [dict(row) for row in rows]


def create_procedure(
    values: dict[str, Any], database_path: str | Path | None = None
) -> int:
    with database_connection(database_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO procedimientos
                (nombre, categoria, mu, sigma, rho, requiere_maquina, activo)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                values["nombre"], values["categoria"], values["mu"], values["sigma"],
                values["rho"], values["requiere_maquina"], values["activo"],
            ),
        )
        return int(cursor.lastrowid)


def update_procedure(
    procedure_id: int, values: dict[str, Any], database_path: str | Path | None = None
) -> None:
    with database_connection(database_path) as connection:
        connection.execute(
            """
            UPDATE procedimientos
            SET nombre = ?, categoria = ?, mu = ?, sigma = ?, rho = ?,
                requiere_maquina = ?, activo = ?
            WHERE id = ?
            """,
            (
                values["nombre"], values["categoria"], values["mu"], values["sigma"],
                values["rho"], values["requiere_maquina"], values["activo"], procedure_id,
            ),
        )


def list_cabins(database_path: str | Path | None = None) -> list[dict[str, Any]]:
    with database_connection(database_path) as connection:
        rows = connection.execute(
            "SELECT id, nombre, colaboradora FROM cabinas ORDER BY id"
        ).fetchall()
    return [dict(row) for row in rows]


def update_cabin(
    cabin_id: int, name: str, staff_name: str | None,
    database_path: str | Path | None = None,
) -> None:
    with database_connection(database_path) as connection:
        connection.execute(
            "UPDATE cabinas SET nombre = ?, colaboradora = ? WHERE id = ?",
            (name, staff_name, cabin_id),
        )


def get_duration_observations(
    database_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Devuelve duraciones atendidas de jornadas cerradas (solo operación real)."""
    with database_connection(database_path) as connection:
        rows = connection.execute(
            """
            SELECT
                p.id AS procedimiento_id, p.nombre, p.categoria,
                p.mu AS mu_configurada, p.sigma AS sigma_configurada,
                e.inicio_real, e.fin_real
            FROM procedimientos AS p
            LEFT JOIN citas AS c ON c.procedimiento_id = p.id
            LEFT JOIN jornadas AS j ON j.id = c.jornada_id AND j.estado = 'cerrada'
            LEFT JOIN ejecuciones AS e ON e.cita_id = c.id
                AND j.id IS NOT NULL
                AND e.estado_final = 'atendida'
                AND e.inicio_real IS NOT NULL AND e.fin_real IS NOT NULL
            ORDER BY p.categoria, p.nombre, j.fecha, c.id
            """
        ).fetchall()
    return [dict(row) for row in rows]


def update_procedure_duration_field(
    procedure_id: int,
    field: str,
    value: float,
    database_path: str | Path | None = None,
) -> None:
    """Aplica únicamente μ o σ; no altera ρ ni el resto del procedimiento."""
    if field not in {"mu", "sigma"}:
        raise ValueError("Solo se pueden actualizar μ o σ desde las sugerencias.")
    column = "mu" if field == "mu" else "sigma"
    with database_connection(database_path) as connection:
        connection.execute(
            f"UPDATE procedimientos SET {column} = ? WHERE id = ?",
            (float(value), int(procedure_id)),
        )
