"""Heurística constructiva de asignación en línea con buffer y máquina compartida."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date

from engine.blocks import calculate_reserved_block
from engine.calendars import (
    CABIN_IDS,
    cabin_busy_intervals,
    free_gaps,
    machine_busy_intervals,
    validate_calendar_inputs,
)
from engine.models import (
    AvailableDateSuggestion,
    BufferBlock,
    CandidateSlot,
    EngineValidationError,
    PlanningParameters,
    PlanningResult,
    PreferredWindow,
    Procedure,
    ScheduledAppointment,
    TimeInterval,
)


def _validate_window(window: PreferredWindow, horizon: int) -> tuple[int, int]:
    start = 0 if window.start_minute is None else window.start_minute
    end = horizon if window.end_minute is None else window.end_minute
    if start < 0 or end > horizon or end <= start:
        raise EngineValidationError("La ventana preferida debe estar dentro de la jornada [0,T].")
    return start, end


def _first_grid_point_at_or_after(minute: int, grid: int) -> int:
    return ((minute + grid - 1) // grid) * grid


def _candidate_is_machine_free(
    interval: TimeInterval, machine_intervals: Sequence[TimeInterval]
) -> bool:
    return not any(interval.overlaps(busy) for busy in machine_intervals)


def _selection_rule(candidates: Sequence[CandidateSlot]) -> str:
    """Describe la secuencia de reglas que resolvió la selección."""
    best_slack = min(candidate.gap_slack_minutes for candidate in candidates)
    remaining = [c for c in candidates if c.gap_slack_minutes == best_slack]
    if len(remaining) == 1:
        return "Best-Fit"

    rules: list[str] = ["Best-Fit (empate)"]
    best_load = min(candidate.cabin_load_minutes for candidate in remaining)
    least_loaded = [c for c in remaining if c.cabin_load_minutes == best_load]
    if len(least_loaded) < len(remaining):
        rules.append("Least-Loaded")
    remaining = least_loaded
    if len(remaining) == 1:
        return " → ".join(rules)

    earliest_start = min(candidate.start_minute for candidate in remaining)
    earliest = [c for c in remaining if c.start_minute == earliest_start]
    if len(earliest) < len(remaining):
        rules.append("Inicio más temprano")
    remaining = earliest
    if len(remaining) == 1:
        return " → ".join(rules)

    rules.append("Menor número de cabina")
    return " → ".join(rules)


def recommend_slots(
    *,
    procedure: Procedure,
    parameters: PlanningParameters,
    appointments: Sequence[ScheduledAppointment],
    buffers: Sequence[BufferBlock] = (),
    preferred_window: PreferredWindow | None = None,
    policy: str = "best_fit",
    reserved_minutes: int | None = None,
) -> PlanningResult:
    """Devuelve la recomendación Best-Fit/Least-Loaded y alternativas factibles.

    `appointments` debe contener únicamente citas confirmadas no canceladas.
    La función no modifica citas, buffers, parámetros ni otras entradas.
    """
    if not procedure.active:
        raise EngineValidationError("No se puede planear un procedimiento inactivo.")

    block = calculate_reserved_block(procedure, parameters)
    validate_calendar_inputs(parameters, appointments, buffers)

    window = preferred_window or PreferredWindow()
    window_start, window_end = _validate_window(window, parameters.horizon_minutes)
    grid = parameters.grid_minutes
    # calculate_reserved_block ya comprueba que g esté definido.
    assert grid is not None

    machine_intervals = machine_busy_intervals(appointments) if procedure.requires_machine else ()
    cabin_loads = {
        cabin_id: sum(
            appointment.reserved_minutes
            for appointment in appointments
            if appointment.cabin_id == cabin_id
        )
        for cabin_id in CABIN_IDS
    }

    evaluated: list[CandidateSlot] = []
    duration = block.reserved_minutes if reserved_minutes is None else reserved_minutes
    if isinstance(duration, bool) or not isinstance(duration, int) or duration <= 0:
        raise EngineValidationError("La duración reservada debe ser un entero positivo.")

    for cabin_id in CABIN_IDS:
        gaps = free_gaps(
            parameters.horizon_minutes,
            cabin_busy_intervals(cabin_id, appointments, buffers),
        )
        for gap in gaps:
            if gap.duration_minutes < duration:
                continue

            earliest_start = max(gap.start_minute, window_start)
            latest_start = min(gap.end_minute - duration, window_end - duration)
            start = _first_grid_point_at_or_after(earliest_start, grid)

            while start <= latest_start:
                interval = TimeInterval(start, start + duration)
                if (
                    not procedure.requires_machine
                    or _candidate_is_machine_free(interval, machine_intervals)
                ):
                    evaluated.append(
                        CandidateSlot(
                            start_minute=start,
                            end_minute=start + duration,
                            cabin_id=cabin_id,
                            gap_start_minute=gap.start_minute,
                            gap_end_minute=gap.end_minute,
                            gap_slack_minutes=gap.duration_minutes - duration,
                            cabin_load_minutes=cabin_loads[cabin_id],
                        )
                    )
                start += grid

    keys = {
        "best_fit": lambda candidate: (
            candidate.gap_slack_minutes,
            candidate.cabin_load_minutes,
            candidate.start_minute,
            candidate.cabin_id,
        ),
        "first_fit": lambda c: (c.cabin_id, c.start_minute),
        "earliest_fit": lambda c: (c.start_minute, c.cabin_id),
        "least_loaded": lambda c: (c.cabin_load_minutes, c.cabin_id, c.start_minute),
        "worst_fit": lambda c: (-c.gap_slack_minutes, c.start_minute, c.cabin_id),
    }
    if policy not in keys:
        raise EngineValidationError("Política de asignación desconocida.")
    evaluated.sort(key=keys[policy])

    # La especificación pide que las alternativas tengan horas de inicio distintas.
    # Para cada hora se conserva la mejor cabina según el mismo orden de prioridad.
    unique_by_start: list[CandidateSlot] = []
    seen_starts: set[int] = set()
    for candidate in evaluated:
        if candidate.start_minute in seen_starts:
            continue
        unique_by_start.append(candidate)
        seen_starts.add(candidate.start_minute)

    options = tuple(unique_by_start)
    rule = (_selection_rule(evaluated) if policy == "best_fit" else policy) if evaluated else None
    return PlanningResult(
        block=block,
        feasible_slots_count=len(evaluated),
        options=options,
        decision_rule=rule,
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
