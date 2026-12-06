"""Calendarios de cabina y de máquina para la planeación."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from engine.models import (
    BufferBlock,
    EngineValidationError,
    PlanningParameters,
    ScheduledAppointment,
    TimeInterval,
)

CABIN_IDS: tuple[int, int, int] = (1, 2, 3)


def merge_intervals(intervals: Iterable[TimeInterval]) -> tuple[TimeInterval, ...]:
    """Une intervalos solapados o contiguos y los devuelve ordenados."""
    ordered = sorted(intervals, key=lambda item: (item.start_minute, item.end_minute))
    if not ordered:
        return ()

    merged: list[TimeInterval] = []
    current_start = ordered[0].start_minute
    current_end = ordered[0].end_minute
    for interval in ordered[1:]:
        if interval.start_minute <= current_end:
            current_end = max(current_end, interval.end_minute)
        else:
            merged.append(TimeInterval(current_start, current_end))
            current_start, current_end = interval.start_minute, interval.end_minute
    merged.append(TimeInterval(current_start, current_end))
    return tuple(merged)


def free_gaps(
    horizon_minutes: int, occupied: Iterable[TimeInterval]
) -> tuple[TimeInterval, ...]:
    """Calcula huecos libres dentro de [0,T], usando buffers como ocupación."""
    if isinstance(horizon_minutes, bool) or not isinstance(horizon_minutes, int):
        raise EngineValidationError("T debe ser un entero de minutos.")
    if horizon_minutes <= 0:
        raise EngineValidationError("T debe ser positivo.")

    intervals = tuple(occupied)
    for interval in intervals:
        if interval.start_minute < 0 or interval.end_minute > horizon_minutes:
            raise EngineValidationError("Hay un intervalo ocupado fuera de la jornada [0,T].")

    merged = merge_intervals(intervals)
    gaps: list[TimeInterval] = []
    cursor = 0
    for interval in merged:
        if cursor < interval.start_minute:
            gaps.append(TimeInterval(cursor, interval.start_minute))
        cursor = max(cursor, interval.end_minute)
    if cursor < horizon_minutes:
        gaps.append(TimeInterval(cursor, horizon_minutes))
    return tuple(gaps)


def cabin_busy_intervals(
    cabin_id: int,
    appointments: Sequence[ScheduledAppointment],
    buffers: Sequence[BufferBlock],
) -> tuple[TimeInterval, ...]:
    """Bloques que impiden usar una cabina: citas confirmadas y buffers."""
    appointment_intervals = [
        appointment.interval
        for appointment in appointments
        if appointment.cabin_id == cabin_id
    ]
    return tuple(appointment_intervals + [buffer.interval for buffer in buffers if buffer.cabin_id in (None, cabin_id)])


def machine_busy_intervals(
    appointments: Sequence[ScheduledAppointment],
) -> tuple[TimeInterval, ...]:
    """La máquina se reserva durante Δ completo de cada cita que la requiere."""
    return tuple(
        appointment.interval
        for appointment in appointments
        if appointment.requires_machine
    )


def validate_calendar_inputs(
    parameters: PlanningParameters,
    appointments: Sequence[ScheduledAppointment],
    buffers: Sequence[BufferBlock],
) -> None:
    """Rechaza calendarios existentes inconsistentes; nunca los corrige en silencio."""
    horizon = parameters.horizon_minutes
    ordered_buffers = sorted(
        buffers, key=lambda item: (item.interval.start_minute, item.interval.end_minute)
    )
    for buffer in ordered_buffers:
        if buffer.interval.end_minute > horizon:
            raise EngineValidationError(
                f"La pausa «{buffer.label}» termina después del cierre de la jornada."
            )
    for i, previous in enumerate(ordered_buffers):
        for current in ordered_buffers[i + 1:]:
            if (previous.cabin_id is None or current.cabin_id is None or previous.cabin_id == current.cabin_id) and previous.interval.overlaps(current.interval):
                raise EngineValidationError("Hay pausas que se solapan en una misma cabina.")

    for appointment in appointments:
        if appointment.interval.end_minute > horizon:
            raise EngineValidationError(
                f"La cita {appointment.appointment_id!r} termina después del cierre."
            )
        for buffer in buffers:
            if buffer.cabin_id in (None, appointment.cabin_id) and appointment.interval.overlaps(buffer.interval):
                raise EngineValidationError(
                    f"La cita {appointment.appointment_id!r} se cruza con la pausa «{buffer.label}»."
                )

    for cabin_id in CABIN_IDS:
        cabin_appointments = sorted(
            (item for item in appointments if item.cabin_id == cabin_id),
            key=lambda item: item.start_minute,
        )
        for previous, current in zip(cabin_appointments, cabin_appointments[1:]):
            if previous.interval.overlaps(current.interval):
                raise EngineValidationError(
                    f"Las citas {previous.appointment_id!r} y {current.appointment_id!r} "
                    f"se solapan en la cabina {cabin_id}."
                )

    machine_appointments = sorted(
        (item for item in appointments if item.requires_machine),
        key=lambda item: item.start_minute,
    )
    for previous, current in zip(machine_appointments, machine_appointments[1:]):
        if previous.interval.overlaps(current.interval):
            raise EngineValidationError(
                f"Las citas {previous.appointment_id!r} y {current.appointment_id!r} "
                "se solapan en el calendario de la máquina láser."
            )
