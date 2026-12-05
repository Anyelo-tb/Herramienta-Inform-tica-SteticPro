"""Planificación de citas y búsqueda de fechas alternativas."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date

from engine.assignment_slots import recommend_slots
from engine.models import (
    AvailableDateSuggestion,
    BufferBlock,
    EngineValidationError,
    PlanningParameters,
    PreferredWindow,
    Procedure,
    ScheduledAppointment,
)


def suggest_next_available_days(
    *,
    procedure: Procedure,
    parameters: PlanningParameters,
    requested_day: date,
    candidate_days: Sequence[date],
    appointments_by_day: Mapping[date, Sequence[ScheduledAppointment]],
    buffers: Sequence[BufferBlock] = (),
    preferred_window: PreferredWindow | None = None,
    max_suggestions: int,
) -> tuple[AvailableDateSuggestion, ...]:
    """Busca fechas futuras con cupo dentro de la lista recibida.

    No consulta calendario ni reloj del sistema. El llamador entrega explícitamente
    las fechas a revisar (hasta el horizonte configurable de búsqueda) y las citas
    confirmadas de cada fecha.
    """
    if isinstance(max_suggestions, bool) or not isinstance(max_suggestions, int) or max_suggestions <= 0:
        raise EngineValidationError("max_suggestions debe ser un entero positivo.")

    suggestions: list[AvailableDateSuggestion] = []
    for day in sorted(set(candidate_days)):
        if day <= requested_day:
            continue
        result = recommend_slots(
            procedure=procedure,
            parameters=parameters,
            appointments=appointments_by_day.get(day, ()),
            buffers=buffers,
            preferred_window=preferred_window,
        )
        if result.recommendation is not None:
            suggestions.append(AvailableDateSuggestion(day=day, planning_result=result))
            if len(suggestions) >= max_suggestions:
                break
    return tuple(suggestions)
