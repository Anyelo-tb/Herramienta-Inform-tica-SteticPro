"""Estimaciones sugeridas de μ a partir de atenciones reales cerradas."""

from __future__ import annotations

import math
import statistics
from pathlib import Path
from typing import Any

from repositories import configuracion_repository
from services.validation import clock_to_minutes


class DurationSuggestionError(ValueError):
    """No hay observaciones suficientes o válidas para aplicar una sugerencia."""


def get_duration_suggestions(
    database_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Calcula la duración media sin cambiar la configuración.

    Solo considera ejecuciones atendidas de jornadas cerradas.
    """
    raw_rows = configuracion_repository.get_duration_observations(database_path)
    grouped: dict[int, dict[str, Any]] = {}
    for row in raw_rows:
        procedure_id = int(row["procedimiento_id"])
        group = grouped.setdefault(
            procedure_id,
            {
                "procedure_id": procedure_id,
                "name": row["nombre"],
                "category": row["categoria"],
                "current_mu": row["mu_configurada"],
                "durations": [],
            },
        )
        if row.get("inicio_real") and row.get("fin_real"):
            try:
                duration = clock_to_minutes(row["fin_real"]) - clock_to_minutes(row["inicio_real"])
            except (TypeError, ValueError):
                continue
            if duration > 0 and math.isfinite(float(duration)):
                group["durations"].append(float(duration))

    results: list[dict[str, Any]] = []
    for procedure_id in sorted(grouped):
        item = grouped[procedure_id]
        durations = item.pop("durations")
        sample_size = len(durations)
        item["sample_size"] = sample_size
        item["observed_mu"] = statistics.fmean(durations) if sample_size else None
        results.append(item)
    return results


def apply_duration_suggestion(
    procedure_id: int,
    field: str,
    database_path: str | Path | None = None,
) -> float:
    """Aplica μ observada solo tras una acción explícita del usuario."""
    if field != "mu":
        raise DurationSuggestionError("El campo debe ser μ.")
    suggestions = {
        int(item["procedure_id"]): item
        for item in get_duration_suggestions(database_path)
    }
    suggestion = suggestions.get(int(procedure_id))
    if suggestion is None:
        raise DurationSuggestionError("No se encontró el procedimiento seleccionado.")
    key = "observed_mu"
    value = suggestion.get(key)
    if value is None:
        raise DurationSuggestionError("No hay duraciones reales válidas para estimar μ.")
    configuracion_repository.update_procedure_duration_field(
        int(procedure_id), field, float(value), database_path
    )
    return float(value)
