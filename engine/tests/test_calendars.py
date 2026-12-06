"""Pruebas de calendarios, intervalos y restricciones de factibilidad."""

import pytest

from engine.calendars import free_gaps
from engine.models import (
    BufferBlock,
    EngineValidationError,
    PlanningParameters,
    ScheduledAppointment,
    TimeInterval,
)
from engine.planner import recommend_slots


def test_lunch_blocks_only_its_cabin(test_non_machine_procedure, test_parameters):
    pauses = (
        BufferBlock(TimeInterval(0, 120), "Almuerzo", cabin_id=1),
        BufferBlock(TimeInterval(0, 120), "Almuerzo", cabin_id=2),
    )
    result = recommend_slots(procedure=test_non_machine_procedure, parameters=test_parameters, appointments=(), buffers=pauses)
    assert result.recommendation is not None
    assert all(slot.cabin_id == 3 for slot in result.options)


def test_free_gaps_respect_day_boundaries_and_merge_busy_intervals():
    gaps = free_gaps(
        100,
        [
            TimeInterval(20, 30),
            TimeInterval(30, 40),
            TimeInterval(60, 70),
        ],
    )
    assert gaps == (TimeInterval(0, 20), TimeInterval(40, 60), TimeInterval(70, 100))


def test_planned_slots_never_overlap_cabin_appointments_or_buffers(
    test_non_machine_procedure, test_parameters
):
    appointments = (
        ScheduledAppointment("TEST-A1", "TEST-OLD", 20, 20, 1, False),
        ScheduledAppointment("TEST-A2", "TEST-OLD", 55, 20, 2, False),
    )
    buffers = (BufferBlock(TimeInterval(40, 50), "Buffer de prueba"),)
    result = recommend_slots(
        procedure=test_non_machine_procedure,
        parameters=test_parameters,
        appointments=appointments,
        buffers=buffers,
    )

    assert result.recommendation is not None
    for slot in result.options:
        interval = TimeInterval(slot.start_minute, slot.end_minute)
        assert interval.end_minute <= test_parameters.horizon_minutes
        assert not any(interval.overlaps(buffer.interval) for buffer in buffers)
        assert not any(
            appointment.cabin_id == slot.cabin_id and interval.overlaps(appointment.interval)
            for appointment in appointments
        )


def test_machine_appointments_cannot_overlap_across_different_cabins(
    test_machine_procedure, test_parameters
):
    existing = (
        ScheduledAppointment("TEST-L1", "TEST-LASER", 0, 20, 1, True),
        ScheduledAppointment("TEST-L2", "TEST-LASER", 10, 20, 2, True),
    )
    with pytest.raises(EngineValidationError, match="máquina láser"):
        recommend_slots(
            procedure=test_machine_procedure,
            parameters=test_parameters,
            appointments=existing,
        )


def test_existing_appointment_cannot_overlap_buffer(
    test_non_machine_procedure, test_parameters
):
    existing = (ScheduledAppointment("TEST-A1", "TEST-OLD", 10, 20, 1, False),)
    buffers = (BufferBlock(TimeInterval(20, 30), "Buffer de prueba"),)
    with pytest.raises(EngineValidationError, match="pausa"):
        recommend_slots(
            procedure=test_non_machine_procedure,
            parameters=test_parameters,
            appointments=existing,
            buffers=buffers,
        )


def test_preferred_window_contains_entire_reserved_block(
    test_non_machine_procedure, test_parameters
):
    from engine.models import PreferredWindow

    result = recommend_slots(
        procedure=test_non_machine_procedure,
        parameters=test_parameters,
        appointments=(),
        preferred_window=PreferredWindow(start_minute=22, end_minute=50),
    )
    assert result.recommendation is not None
    assert result.recommendation.start_minute == 22
    assert result.recommendation.end_minute == 35


def test_invalid_preferred_window_is_rejected(test_non_machine_procedure, test_parameters):
    from engine.models import PreferredWindow

    with pytest.raises(EngineValidationError, match="dentro de la jornada"):
        recommend_slots(
            procedure=test_non_machine_procedure,
            parameters=test_parameters,
            appointments=(),
            preferred_window=PreferredWindow(start_minute=110, end_minute=130),
        )


def test_overlapping_buffer_blocks_are_rejected(test_non_machine_procedure, test_parameters):
    buffers = (
        BufferBlock(TimeInterval(10, 30), "Buffer de prueba A"),
        BufferBlock(TimeInterval(20, 40), "Buffer de prueba B"),
    )
    with pytest.raises(EngineValidationError, match="pausas.*se solapan"):
        recommend_slots(
            procedure=test_non_machine_procedure,
            parameters=test_parameters,
            appointments=(),
            buffers=buffers,
        )
