"""Conexión y creación del esquema SQLite de SteticPro."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE_PATH = PROJECT_ROOT / "data" / "steticpro.sqlite3"


def get_database_path() -> Path:
    """Devuelve la ruta de SQLite; permite aislar pruebas mediante variable de entorno."""
    configured_path = os.getenv("STETICPRO_DB_PATH")
    if configured_path:
        return Path(configured_path).expanduser().resolve()
    return DEFAULT_DATABASE_PATH


def connect(database_path: str | Path | None = None) -> sqlite3.Connection:
    """Abre una conexión SQLite con claves foráneas habilitadas."""
    path = Path(database_path) if database_path is not None else get_database_path()
    path = path.expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(path, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database(database_path: str | Path | None = None) -> None:
    """Crea las tablas iniciales si todavía no existen."""
    schema_path = PROJECT_ROOT / "database" / "schema.sql"
    if not schema_path.is_file():
        raise FileNotFoundError(f"No se encontró el esquema SQLite: {schema_path}")

    schema = schema_path.read_text(encoding="utf-8")
    with database_connection(database_path) as connection:
        connection.executescript(schema)
        connection.execute("PRAGMA user_version = 1")


@contextmanager
def database_connection(
    database_path: str | Path | None = None,
) -> Iterator[sqlite3.Connection]:
    """Abre una conexión, confirma o revierte la transacción y la cierra."""
    connection = connect(database_path)
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
