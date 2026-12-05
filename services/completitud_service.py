"""Determina qué partes de la configuración están listas para cada operación."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from repositories import configuracion_repository as repository

GLOBAL_SCHEDULING_FIELDS = {
    "apertura": "Hora de apertura",
    "cierre": "Hora de cierre",
    "k": "Factor de seguridad k",
    "grilla_g": "Grilla de tiempo g",
    # τ también es necesario para clasificar la puntualidad en la ejecución real.
    "tau": "Tolerancia de impuntualidad τ (necesaria para ejecutar la jornada)",
}
EVALUATION_FIELDS = {
    "tau": "Tolerancia de impuntualidad τ",
    "w1": "Peso w1 (espera)",
    "w2": "Peso w2 (tiempo extra)",
    "w3": "Peso w3 (inactividad)",
}
PROCEDURE_FIELDS = {
    "mu": "Duración nominal μ",
    "sigma": "Desviación estándar σ",
    "rho": "Alistamiento y bioseguridad ρ",
}


def get_completion_status(database_path: str | Path | None = None) -> dict[str, Any]:
    parameters = repository.get_global_parameters(database_path)
    procedures = repository.list_procedures(database_path, include_inactive=False)

    scheduling_missing = [
        label for field, label in GLOBAL_SCHEDULING_FIELDS.items()
        if parameters.get(field) is None
    ]
    if any(procedure["requiere_maquina"] for procedure in procedures) and parameters.get("delta") is None:
        scheduling_missing.append("Margen de higienización de máquina δ")

    procedure_status = []
    for procedure in procedures:
        missing_fields = [
            label for field, label in PROCEDURE_FIELDS.items()
            if procedure.get(field) is None
        ]
        procedure_status.append(
            {
                "id": procedure["id"],
                "nombre": procedure["nombre"],
                "categoria": procedure["categoria"],
                "requiere_maquina": bool(procedure["requiere_maquina"]),
                "missing": missing_fields,
                "ready": not missing_fields,
            }
        )

    evaluation_missing = [
        label for field, label in EVALUATION_FIELDS.items()
        if parameters.get(field) is None
    ]
    return {
        "parameters": parameters,
        "scheduling_missing": scheduling_missing,
        "procedures": procedure_status,
        "evaluation_missing": evaluation_missing,
        "scheduling_global_ready": not scheduling_missing,
        "evaluation_ready": not evaluation_missing,
    }


def can_schedule_procedure(
    procedure_id: int, database_path: str | Path | None = None
) -> tuple[bool, list[str]]:
    status = get_completion_status(database_path)
    reasons = list(status["scheduling_missing"])
    selected = next((item for item in status["procedures"] if item["id"] == procedure_id), None)
    if selected is None:
        return False, ["El procedimiento no existe o está inactivo."]
    reasons.extend(selected["missing"])
    return not reasons, reasons
