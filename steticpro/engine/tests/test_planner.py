"""Pruebas de Best-Fit, Least-Loaded, alternativas y fechas disponibles."""

from datetime import date, timedelta

from engine.models import (
    BufferBlock,
    PlanningParameters,
    Procedure,
    ScheduledAppointment,
    TimeInterval,
)
from engine.planner import recommend_slots, suggest_next_available_days


def test_machine_slot_is_blocked_until_machine_reservation_releases(
    test_machine_procedure,
):
    # Solo prueba: la máquina está ocupada [0,20); la cabina 2 está disponible.
    parameters = PlanningParameters(60, k=1.0, delta_minutes=5.0, grid_minutes=5)
    machine_busy = (
        ScheduledAppointment("TEST-LASER", "TEST-OTHER", 0, 20, 1, True),
    )
    result = recommend_slots(
        procedure=test_machine_procedure,
        parameters=parameters,
        appointments=machine_busy,
    )
    assert result.recommendation is not None
    assert result.recommendation.start_minute == 20
    assert all(slot.start_minute >= 20 for slot in result.options)

    released = recommend_slots(
        procedure=test_machine_procedure,
        parameters=parameters,
        appointments=(),
    )
    assert released.recommendation is not None
    assert released.recommendation.start_minute == 0


def test_best_fit_chooses_the_cabin_gap_with_smallest_slack(
    test_non_machine_procedure,
):
    # Solo prueba: cabina 1 deja un hueco exacto de 15 min; otras cabinas tienen 120 min.
    parameters = PlanningParameters(120, k=1.0, delta_minutes=None, grid_minutes=5)
    existing = (ScheduledAppointment("TEST-DIVIDER", "TEST-OLD", 15, 20, 1, False),)
    result = recommend_slots(
        procedure=test_non_machine_procedure,
        parameters=parameters,
        appointments=existing,
    )
    recommended = result.recommendation
    assert recommended is not None
    assert recommended.cabin_id == 1
    assert recommended.start_minute == 0
    assert recommended.gap_slack_minutes == 0
    assert result.decision_rule == "Best-Fit"


def test_least_loaded_breaks_equal_best_fit_slack(
    test_non_machine_procedure,
):
    # Solo prueba: buffers dejan el hueco [40,90) igual en las cabinas.
    # Cabina 1 ya reserva 10 min; cabinas 2 y 3 no tienen carga previa.
    parameters = PlanningParameters(100, k=1.0, delta_minutes=None, grid_minutes=5)
    buffers = (
        BufferBlock(TimeInterval(10, 40), "Buffer de prueba A"),
        BufferBlock(TimeInterval(90, 100), "Buffer de prueba B"),
    )
    existing = (ScheduledAppointment("TEST-LOAD", "TEST-OLD", 0, 10, 1, False),)
    result = recommend_slots(
        procedure=test_non_machine_procedure,
        parameters=parameters,
        appointments=existing,
        buffers=buffers,
    )
    recommended = result.recommendation
    assert recommended is not None
    assert recommended.start_minute == 40
    assert recommended.cabin_id == 2
    assert recommended.cabin_load_minutes == 0
    assert result.decision_rule == "Best-Fit (empate) → Least-Loaded → Inicio más temprano → Menor número de cabina"


def test_tie_break_uses_earliest_start_then_lowest_cabin(
    test_non_machine_procedure,
):
    # Solo prueba: todas las cabinas tienen huecos equivalentes y carga idéntica.
    parameters = PlanningParameters(60, k=1.0, delta_minutes=None, grid_minutes=5)
    result = recommend_slots(
        procedure=test_non_machine_procedure,
        parameters=parameters,
        appointments=(),
    )
    assert result.recommendation is not None
    assert result.recommendation.start_minute == 0
    assert result.recommendation.cabin_id == 1
    assert result.decision_rule == "Best-Fit (empate) → Inicio más temprano → Menor número de cabina"


def test_same_inputs_produce_identical_recommendation(test_non_machine_procedure, test_parameters):
    arguments = {
        "procedure": test_non_machine_procedure,
        "parameters": test_parameters,
        "appointments": (),
        "buffers": (),
    }
    first = recommend_slots(**arguments)
    second = recommend_slots(**arguments)
    assert first == second


def test_alternatives_have_distinct_start_times(test_non_machine_procedure, test_parameters):
    result = recommend_slots(
        procedure=test_non_machine_procedure,
        parameters=test_parameters,
        appointments=(),
    )
    starts = [slot.start_minute for slot in result.options]
    assert starts == sorted(starts)
    assert len(starts) == len(set(starts))
    assert len(result.options) > 1


def test_planning_does_not_modify_confirmed_appointments(test_non_machine_procedure, test_parameters):
    existing = (ScheduledAppointment("TEST-LOCKED", "TEST-OLD", 0, 20, 1, False),)
    before = existing
    recommend_slots(
        procedure=test_non_machine_procedure,
        parameters=test_parameters,
        appointments=existing,
    )
    assert existing == before
    assert existing[0].start_minute == 0


def test_no_availability_and_next_available_day_suggestions(
    test_non_machine_procedure,
):
    parameters = PlanningParameters(15, k=1.0, delta_minutes=None, grid_minutes=5)
    requested_day = date(2026, 12, 4)
    first_future_day = requested_day + timedelta(days=1)
    second_future_day = requested_day + timedelta(days=2)
    fully_booked = tuple(
        ScheduledAppointment(
            f"TEST-FULL-{cabin}", "TEST-OLD", 0, 15, cabin, False
        )
        for cabin in (1, 2, 3)
    )

    no_slot = recommend_slots(
        procedure=test_non_machine_procedure,
        parameters=parameters,
        appointments=fully_booked,
    )
    assert no_slot.recommendation is None
    assert no_slot.feasible_slots_count == 0

    suggestions = suggest_next_available_days(
        procedure=test_non_machine_procedure,
        parameters=parameters,
        requested_day=requested_day,
        candidate_days=[second_future_day, first_future_day],
        appointments_by_day={first_future_day: fully_booked, second_future_day: ()},
        max_suggestions=1,
    )
    assert len(suggestions) == 1
    assert suggestions[0].day == second_future_day
    assert suggestions[0].planning_result.recommendation is not None
