"""Respaldo y restauración validada de la base SQLite local."""

from __future__ import annotations

import os
import sqlite3
import tempfile
import uuid
from datetime import datetime
from pathlib import Path

from database.connection import CURRENT_SCHEMA_VERSION, get_database_path, initialize_database

_REQUIRED_TABLES = {
    "parametros",
    "procedimientos",
    "cabinas",
    "bloques_buffer",
    "clientes",
    "jornadas",
    "citas",
    "ejecuciones",
    "evaluaciones_jornada",
    "corridas_simulacion",
}


class BackupValidationError(ValueError):
    """El archivo de respaldo no es una base SteticPro válida o compatible."""


def _backup_sqlite_to_path(source_path: Path, destination_path: Path) -> None:
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(source_path) as source:
        with sqlite3.connect(destination_path) as destination:
            source.backup(destination)
            result = destination.execute("PRAGMA integrity_check").fetchone()
            if not result or result[0] != "ok":
                raise BackupValidationError("No fue posible verificar la integridad del respaldo.")


def create_database_backup(database_path: str | Path | None = None) -> bytes:
    """Devuelve una copia consistente de SQLite, incluyendo datos confirmados."""
    source_path = Path(database_path) if database_path is not None else get_database_path()
    source_path = source_path.expanduser().resolve()
    if not source_path.is_file():
        raise BackupValidationError("La base de datos todavía no existe; no hay nada que respaldar.")

    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(prefix="steticpro_backup_", suffix=".sqlite3", delete=False) as handle:
            temporary_path = Path(handle.name)
        _backup_sqlite_to_path(source_path, temporary_path)
        return temporary_path.read_bytes()
    except sqlite3.Error as exc:
        raise BackupValidationError(f"No se pudo crear el respaldo SQLite: {exc}") from exc
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def _validate_and_migrate_backup(temporary_path: Path) -> int:
    try:
        with temporary_path.open("rb") as header_handle:
            header = header_handle.read(16)
        if header != b"SQLite format 3\x00":
            raise BackupValidationError("El archivo seleccionado no tiene formato SQLite válido.")
        with sqlite3.connect(temporary_path) as connection:
            integrity = connection.execute("PRAGMA integrity_check").fetchone()
            if not integrity or integrity[0] != "ok":
                raise BackupValidationError("La base de datos del archivo está dañada.")
            source_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            if source_version < 1:
                raise BackupValidationError("El archivo no contiene un esquema reconocido de SteticPro.")
            if source_version > CURRENT_SCHEMA_VERSION:
                raise BackupValidationError(
                    "El respaldo fue creado con una versión más reciente de SteticPro. "
                    "Actualiza la aplicación antes de restaurarlo."
                )
    except BackupValidationError:
        raise
    except (sqlite3.Error, OSError, ValueError) as exc:
        raise BackupValidationError(f"No se pudo leer el respaldo: {exc}") from exc

    try:
        if source_version < CURRENT_SCHEMA_VERSION:
            initialize_database(temporary_path)
        with sqlite3.connect(temporary_path) as connection:
            connection.execute("PRAGMA foreign_keys = ON")
            integrity = connection.execute("PRAGMA integrity_check").fetchone()
            version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                ).fetchall()
            }
            foreign_key_errors = connection.execute("PRAGMA foreign_key_check").fetchall()
            missing = sorted(_REQUIRED_TABLES - tables)
            if not integrity or integrity[0] != "ok":
                raise BackupValidationError("La base restaurada no supera la comprobación de integridad.")
            if version != CURRENT_SCHEMA_VERSION:
                raise BackupValidationError("No fue posible actualizar el esquema del respaldo.")
            if missing:
                raise BackupValidationError(
                    "El archivo no contiene todas las tablas de SteticPro: " + ", ".join(missing)
                )
            if foreign_key_errors:
                raise BackupValidationError(
                    "La base del respaldo contiene referencias entre registros inconsistentes."
                )
    except BackupValidationError:
        raise
    except Exception as exc:
        raise BackupValidationError(f"No fue posible preparar el respaldo para restauración: {exc}") from exc
    return source_version


def restore_database_backup(
    file_bytes: bytes,
    database_path: str | Path | None = None,
) -> dict[str, str | int | None]:
    """Valida, migra y reemplaza SQLite de forma atómica.

    Antes de reemplazar una base existente, conserva una copia automática en
    `data/backups/` (o en la carpeta de la base indicada para pruebas).
    """
    if not isinstance(file_bytes, bytes) or not file_bytes:
        raise BackupValidationError("Selecciona un archivo de respaldo no vacío.")

    target_path = Path(database_path) if database_path is not None else get_database_path()
    target_path = target_path.expanduser().resolve()
    target_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = target_path.with_name(f".{target_path.name}.restore-{uuid.uuid4().hex}.tmp")
    automatic_backup: Path | None = None

    try:
        temporary_path.write_bytes(file_bytes)
        source_version = _validate_and_migrate_backup(temporary_path)

        if target_path.is_file():
            backup_dir = target_path.parent / "backups"
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            automatic_backup = backup_dir / f"{target_path.stem}_antes_restauracion_{stamp}.sqlite3"
            _backup_sqlite_to_path(target_path, automatic_backup)

        # La app usa conexiones breves; se eliminan posibles restos de WAL antes
        # del reemplazo atómico del archivo principal.
        Path(str(target_path) + "-wal").unlink(missing_ok=True)
        Path(str(target_path) + "-shm").unlink(missing_ok=True)
        os.replace(temporary_path, target_path)
        return {
            "version_origen": source_version,
            "version_restaurada": CURRENT_SCHEMA_VERSION,
            "respaldo_previo": str(automatic_backup) if automatic_backup else None,
        }
    except BackupValidationError:
        raise
    except (OSError, sqlite3.Error) as exc:
        raise BackupValidationError(f"No se pudo restaurar la base de datos: {exc}") from exc
    finally:
        temporary_path.unlink(missing_ok=True)
