"""Datos iniciales autorizados por la sección 5.2 de SPEC.md."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from pathlib import Path

from database.connection import database_connection

# Se conserva la agrupación de nombres tal como aparece en la Tabla 1 de SPEC.md.
# La especificación permite editar y dividir posteriormente estos procedimientos.
INITIAL_PROCEDURES: Sequence[tuple[str, str, float, int]] = (
    ("Zona Mini", "Depilación láser", 5, 1),
    ("Zonas pequeñas", "Depilación láser", 10, 1),
    ("Zonas medianas", "Depilación láser", 20, 1),
    ("Zonas grandes", "Depilación láser", 60, 1),
    ("Limpieza facial, Hydrafacial", "Tratamientos faciales", 45, 0),
    ("Plasma, Tensaglow", "Tratamientos faciales", 60, 0),
    ("Relajante localizado y espalda completa", "Masajes", 40, 0),
    ("Relajante cuerpo entero", "Masajes", 60, 0),
    ("Tensalipo, Curvylipo, Celuglow, Tensamax", "Tratamientos corporales", 60, 0),
)


def seed_initial_data(database_path: str | Path | None = None) -> None:
    """Inserta configuración vacía, tres cabinas y catálogo inicial de procedimientos.

    La operación es idempotente: volver a ejecutarla no duplica registros.
    No se asignan valores a sigma, rho ni a parámetros globales.
    """
    with database_connection(database_path) as connection:
        _seed_parameters(connection)
        _seed_cabins(connection)
        _seed_procedures(connection)


def _seed_parameters(connection: sqlite3.Connection) -> None:
    exists = connection.execute("SELECT 1 FROM parametros LIMIT 1").fetchone()
    if exists is None:
        connection.execute(
            "INSERT INTO parametros (version) VALUES (?)",
            (1,),
        )


def _seed_cabins(connection: sqlite3.Connection) -> None:
    for cabin_id in range(1, 4):
        connection.execute(
            "INSERT OR IGNORE INTO cabinas (id, nombre, colaboradora) VALUES (?, ?, NULL)",
            (cabin_id, f"Cabina {cabin_id}"),
        )


def _seed_procedures(connection: sqlite3.Connection) -> None:
    for name, category, mu, requires_machine in INITIAL_PROCEDURES:
        connection.execute(
            """
            INSERT OR IGNORE INTO procedimientos
                (nombre, categoria, mu, sigma, rho, requiere_maquina, activo)
            VALUES (?, ?, ?, NULL, NULL, ?, 1)
            """,
            (name, category, mu, requires_machine),
        )
