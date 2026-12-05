"""Casos de uso del historial y recuperación de jornadas."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from database.connection import database_connection
from repositories import historial_repository


def list_history(database_path: str | Path | None = None) -> list[dict[str, Any]]:
    with database_connection(database_path) as connection:
        rows = historial_repository.list_jornadas(connection)
    return rows


def get_jornada_bundle(
    jornada_id: int, database_path: str | Path | None = None
) -> dict[str, Any] | None:
    with database_connection(database_path) as connection:
        return historial_repository.get_jornada_bundle(connection, jornada_id)
