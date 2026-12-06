"""Reglas de negocio del módulo de configuración."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from repositories import configuracion_repository as repository
from services.validation import (
    ValidationError,
    clock_to_minutes,
    parse_optional_number,
    validate_buffer_interval,
    validate_clock_time,
    validate_working_hours,
)


def save_parameters(
    raw_values: dict[str, object], database_path: str | Path | None = None
) -> None:
    """Guarda configuración parcial; los campos vacíos se mantienen como NULL."""
    opening = validate_clock_time(raw_values.get("apertura"), "Apertura")
    closing = validate_clock_time(raw_values.get("cierre"), "Cierre")
    validate_working_hours(opening, closing)

    # No permitir que un cambio del horario general deje buffers ya registrados por fuera.
    for buffer in repository.list_buffers(database_path):
        validate_buffer_interval(
            buffer["inicio_hora"], buffer["fin_hora"], opening, closing
        )

    values: dict[str, Any] = {
        "apertura": opening,
        "cierre": closing,
        "k": parse_optional_number(raw_values.get("k"), "Factor k", minimum=0),
        "delta": parse_optional_number(raw_values.get("delta"), "Margen δ", minimum=0),
        "tau": parse_optional_number(raw_values.get("tau"), "Tolerancia τ", minimum=0),
        "grilla_g": parse_optional_number(
            raw_values.get("grilla_g"), "Grilla g", strictly_greater_than=0, integer=True
        ),
        "w1": parse_optional_number(raw_values.get("w1"), "Peso w1", minimum=0),
        "w2": parse_optional_number(raw_values.get("w2"), "Peso w2", minimum=0),
        "w3": parse_optional_number(raw_values.get("w3"), "Peso w3", minimum=0),
    }
    repository.save_global_parameters(values, database_path)


def _validate_buffer_values(
    raw_values: dict[str, object],
    database_path: str | Path | None,
    *,
    exclude_id: int | None = None,
) -> dict[str, object]:
    label = str(raw_values.get("etiqueta", "")).strip()
    if not label:
        raise ValidationError("El nombre o etiqueta de la pausa es obligatorio.")
    opening = validate_clock_time(raw_values.get("inicio_hora"), "Inicio de la pausa")
    closing = validate_clock_time(raw_values.get("fin_hora"), "Fin de la pausa")
    if opening is None or closing is None:
        raise ValidationError("Debes indicar la hora inicial y final de la pausa.")

    cabin_id = raw_values.get("cabina_id")
    if cabin_id is not None and (isinstance(cabin_id, bool) or cabin_id not in [c["id"] for c in repository.list_cabins(database_path)]):
        raise ValidationError("Selecciona una cabina válida para la pausa.")
    parameters = repository.get_global_parameters(database_path)
    validate_buffer_interval(
        opening, closing, parameters.get("apertura"), parameters.get("cierre")
    )

    start_minute = clock_to_minutes(opening)
    end_minute = clock_to_minutes(closing)
    for existing in repository.list_buffers(database_path):
        if exclude_id is not None and existing["id"] == exclude_id:
            continue
        if cabin_id is not None and existing.get("cabina_id") not in (None, cabin_id):
            continue
        other_start = clock_to_minutes(existing["inicio_hora"])
        other_end = clock_to_minutes(existing["fin_hora"])
        if start_minute < other_end and other_start < end_minute:
            raise ValidationError(
                f"La pausa se cruza con «{existing['etiqueta']}» "
                f"({existing['inicio_hora']}–{existing['fin_hora']})."
            )
    return {"etiqueta": label, "inicio_hora": opening, "fin_hora": closing, "cabina_id": cabin_id}


def create_buffer(
    raw_values: dict[str, object], database_path: str | Path | None = None
) -> int:
    values = _validate_buffer_values(raw_values, database_path)
    return repository.create_buffer(values, database_path)


def update_buffer(
    buffer_id: int,
    raw_values: dict[str, object],
    database_path: str | Path | None = None,
) -> None:
    values = _validate_buffer_values(raw_values, database_path, exclude_id=buffer_id)
    repository.update_buffer(buffer_id, values, database_path)


def delete_buffer(buffer_id: int, database_path: str | Path | None = None) -> None:
    repository.delete_buffer(buffer_id, database_path)


def _procedure_values(raw_values: dict[str, object]) -> dict[str, Any]:
    name = str(raw_values.get("nombre", "")).strip()
    category = str(raw_values.get("categoria", "")).strip()
    if not name:
        raise ValidationError("El nombre del procedimiento es obligatorio.")
    if not category:
        raise ValidationError("La categoría del procedimiento es obligatoria.")

    mu = parse_optional_number(
        raw_values.get("mu"), "Duración nominal μ", strictly_greater_than=0
    )
    if mu is None:
        raise ValidationError("La duración nominal μ es obligatoria y debe ser mayor que cero.")

    sigma = parse_optional_number(raw_values.get("sigma"), "Desviación estándar σ", minimum=0)
    rho = parse_optional_number(raw_values.get("rho"), "Alistamiento y bioseguridad ρ", minimum=0)
    requires_machine_raw = raw_values.get("requiere_maquina")
    if requires_machine_raw is None or requires_machine_raw == "":
        raise ValidationError("Indica si el procedimiento requiere la máquina láser.")
    return {
        "nombre": name,
        "categoria": category,
        "mu": mu,
        "sigma": sigma,
        "rho": rho,
        "requiere_maquina": int(bool(requires_machine_raw)),
        "activo": int(bool(raw_values.get("activo", True))),
    }


def create_procedure(
    raw_values: dict[str, object], database_path: str | Path | None = None
) -> int:
    values = _procedure_values(raw_values)
    try:
        return repository.create_procedure(values, database_path)
    except sqlite3.IntegrityError as exc:
        raise ValidationError(
            "Ya existe un procedimiento con ese nombre y categoría."
        ) from exc


def update_procedure(
    procedure_id: int,
    raw_values: dict[str, object],
    database_path: str | Path | None = None,
) -> None:
    values = _procedure_values(raw_values)
    try:
        repository.update_procedure(procedure_id, values, database_path)
    except sqlite3.IntegrityError as exc:
        raise ValidationError(
            "Ya existe un procedimiento con ese nombre y categoría."
        ) from exc


def update_cabin(
    cabin_id: int,
    name: str,
    staff_name: str,
    database_path: str | Path | None = None,
) -> None:
    clean_name = name.strip()
    clean_staff = staff_name.strip() or None
    if not clean_name:
        raise ValidationError("El nombre de la cabina es obligatorio.")
    try:
        repository.update_cabin(cabin_id, clean_name, clean_staff, database_path)
    except sqlite3.IntegrityError as exc:
        raise ValidationError("Ya existe otra cabina con ese nombre.") from exc


def list_configuration(database_path: str | Path | None = None) -> dict[str, Any]:
    return {
        "parameters": repository.get_global_parameters(database_path),
        "buffers": repository.list_buffers(database_path),
        "procedures": repository.list_procedures(database_path),
        "cabins": repository.list_cabins(database_path),
    }


def delta_preview(
    procedure: dict[str, Any], parameters: dict[str, Any]
) -> float | None:
    """Calcula Δ solo cuando todos sus componentes están definidos; no inventa valores."""
    required_values = (procedure.get("rho"), procedure.get("mu"), procedure.get("sigma"), parameters.get("k"))
    if any(value is None for value in required_values):
        return None
    machine_margin = parameters.get("delta") if procedure.get("requiere_maquina") else 0
    if machine_margin is None:
        return None
    return float(procedure["rho"]) + float(procedure["mu"]) + (
        float(parameters["k"]) * float(procedure["sigma"])
    ) + float(machine_margin)
