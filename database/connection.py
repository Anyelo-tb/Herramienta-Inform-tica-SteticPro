"""Conexión, migraciones y creación del esquema SQLite de SteticPro."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE_PATH = PROJECT_ROOT / "data" / "steticpro.sqlite3"
CURRENT_SCHEMA_VERSION = 8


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


def initialize_database(database_path: str | Path | None = None) -> None:
    """Crea el esquema base y aplica migraciones pendientes de forma idempotente."""
    schema_path = PROJECT_ROOT / "database" / "schema.sql"
    if not schema_path.is_file():
        raise FileNotFoundError(f"No se encontró el esquema SQLite: {schema_path}")

    with database_connection(database_path) as connection:
        schema = schema_path.read_text(encoding="utf-8")
        connection.executescript(schema)

        current_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        if current_version < 1:
            connection.execute("PRAGMA user_version = 1")
            current_version = 1

        migrations = (
            (2, PROJECT_ROOT / "database" / "migrations" / "002_bloques_buffer.sql"),
            (3, PROJECT_ROOT / "database" / "migrations" / "003_agenda.sql"),
            (4, PROJECT_ROOT / "database" / "migrations" / "004_ejecucion.sql"),
            (5, PROJECT_ROOT / "database" / "migrations" / "005_evaluacion.sql"),
            (6, PROJECT_ROOT / "database" / "migrations" / "006_simulaciones.sql"),
            (7, PROJECT_ROOT / "database" / "migrations" / "007_politicas.sql"),
            (8, PROJECT_ROOT / "database" / "migrations" / "008_pausas_cabina.sql"),
        )
        for target_version, migration_path in migrations:
            if current_version >= target_version:
                continue
            if not migration_path.is_file():
                raise FileNotFoundError(f"No se encontró la migración: {migration_path}")
            connection.executescript(migration_path.read_text(encoding="utf-8"))
            connection.execute(f"PRAGMA user_version = {target_version}")
            current_version = target_version

        if current_version != CURRENT_SCHEMA_VERSION:
            raise RuntimeError(
                "La versión del esquema SQLite no coincide con la versión soportada: "
                f"{current_version} != {CURRENT_SCHEMA_VERSION}"
            )
