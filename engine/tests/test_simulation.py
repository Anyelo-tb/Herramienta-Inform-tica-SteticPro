"""Pruebas del motor de simulación. Todos los números son SOLO DE PRUEBA."""

from engine.models import BufferBlock, PlanningParameters, Procedure, ScheduledAppointment, TimeInterval
from engine.objective import ObjectiveWeights
from engine.executor import AppointmentObservation, simulate_execution
from engine.simulation import build_random_order_schedule, run_simulation


WEIGHTS_TEST = ObjectiveWeights(w1=1, w2=1, w3=1)
PARAMETERS_TEST = PlanningParameters(
    horizon_minutes=120,
    k=0,
    delta_minutes=5,
    grid_minutes=5,
)
PROCEDURE_TEST = Procedure(
    procedure_id=1,
    name="Facial de prueba",
    mu_minutes=20,
    sigma_minutes=0,
    rho_minutes=0,
    requires_machine=False,
)
LASER_TEST = Procedure(
    procedure_id=2,
    name="Láser de prueba",
    mu_minutes=10,
    sigma_minutes=0,
    rho_minutes=0,
    requires_machine=True,
)


def attended_observation(
    appointment_id: int,
    start: int,
    cabin: int,
    *,
    procedure_id: int = 1,
    requires_machine: bool = False,
    duration: float = 15,
    lateness: float = 0,
    reserved: int = 20,
) -> AppointmentObservation:
    arrival = start + lateness
    actual_start = max(arrival, start)
    return AppointmentObservation(
        appointment_id=appointment_id,
        procedure_id=procedure_id,
        original_start_minute=start,
        original_reserved_minutes=reserved,
        original_cabin_id=cabin,
        requires_machine=requires_machine,
        final_status="atendida",
        actual_arrival_minute=arrival,
        actual_start_minute=actual_start,
        actual_finish_minute=actual_start + duration,
        lateness_minutes=lateness,
        service_duration_minutes=duration,
    )


def test_same_seed_produces_identical_random_order_simulation():
    observations = (
        attended_observation(1, 0, 1, duration=12),
        attended_observation(2, 20, 2, duration=18),
        attended_observation(3, 40, 3, duration=16),
    )
    kwargs = dict(
        observations=observations,
        procedures={1: PROCEDURE_TEST},
        parameters=PARAMETERS_TEST,
        buffers=(),
        tolerance_minutes=20,
        weights=WEIGHTS_TEST,
        n_replicas=8,
        seed=441,
    )
    first = run_simulation(**kwargs)
    second = run_simulation(**kwargs)
    assert first == second
    assert first.completed_replicas == 8
    assert first.incomplete_replicas == 0


def test_random_order_agenda_is_feasible_and_contains_all_bookings():
    observations = (
        attended_observation(1, 0, 1, duration=12),
        attended_observation(2, 20, 2, duration=18),
        attended_observation(3, 40, 3, duration=16),
    )
    buffers = (BufferBlock(TimeInterval(60, 70), "Buffer de prueba"),)
    schedule = build_random_order_schedule(
        observations,
        procedures={1: PROCEDURE_TEST},
        parameters=PARAMETERS_TEST,
        buffers=buffers,
        seed=123,
    )
    assert schedule.unplaced_ids == ()
    assert {item.appointment_id for item in schedule.placements} == {1, 2, 3}
    # Prueba de propiedad con 100 seeds distintos: cada agenda generada sigue
    # siendo factible y no cruza buffers, límites, cabinas ni la máquina.
    for seed in range(100):
        generated = build_random_order_schedule(
            observations,
            procedures={1: PROCEDURE_TEST},
            parameters=PARAMETERS_TEST,
            buffers=buffers,
            seed=seed,
        )
        assert generated.unplaced_ids == ()
        assert {item.appointment_id for item in generated.placements} == {1, 2, 3}
        assert all(item.interval.end_minute <= 120 for item in generated.placements)
        for item in generated.placements:
            assert not any(item.interval.overlaps(buffer.interval) for buffer in buffers)
        for cabin_id in (1, 2, 3):
            cabin_items = sorted(
                (item for item in generated.placements if item.cabin_id == cabin_id),
                key=lambda item: item.start_minute,
            )
            assert all(not a.interval.overlaps(b.interval) for a, b in zip(cabin_items, cabin_items[1:]))
        simulated = simulate_execution(
            generated.placements,
            observations,
            horizon_minutes=120,
            tolerance_minutes=20,
            machine_margin_minutes=5,
            weights=WEIGHTS_TEST,
            buffers=buffers,
        )
        assert len(simulated.appointments) == 3


def test_machine_release_includes_delta_and_cabin_release_is_service_finish():
    observations = (
        attended_observation(1, 0, 1, procedure_id=2, requires_machine=True, duration=20, reserved=15),
        attended_observation(2, 15, 2, procedure_id=2, requires_machine=True, duration=10, reserved=15),
    )
    placements = (
        ScheduledAppointment(1, 2, 0, 15, 1, True),
        ScheduledAppointment(2, 2, 15, 15, 2, True),
    )
    simulated = simulate_execution(
        placements,
        observations,
        horizon_minutes=120,
        tolerance_minutes=30,
        machine_margin_minutes=5,
        weights=WEIGHTS_TEST,
    )
    by_id = {item.appointment_id: item for item in simulated.appointments}
    assert by_id[1].service_start_minute == 0
    assert by_id[1].service_finish_minute == 20
    assert by_id[2].service_start_minute == 25
    assert by_id[2].service_finish_minute == 35


def test_no_show_and_tolerance_cancellation_remain_cancelled_in_every_plan():
    attended = attended_observation(1, 0, 1)
    no_show = AppointmentObservation(
        appointment_id=2,
        procedure_id=1,
        original_start_minute=20,
        original_reserved_minutes=20,
        original_cabin_id=2,
        requires_machine=False,
        final_status="no_asistio",
    )
    tolerance_cancel = AppointmentObservation(
        appointment_id=3,
        procedure_id=1,
        original_start_minute=40,
        original_reserved_minutes=20,
        original_cabin_id=3,
        requires_machine=False,
        final_status="cancelada_tolerancia",
        actual_arrival_minute=65,
        lateness_minutes=25,
    )
    observations = (attended, no_show, tolerance_cancel)
    placements = tuple(
        ScheduledAppointment(item.appointment_id, 1, start, 20, cabin, False)
        for item, start, cabin in zip(observations, (0, 20, 40), (1, 2, 3))
    )
    simulated = simulate_execution(
        placements,
        observations,
        horizon_minutes=120,
        tolerance_minutes=20,
        machine_margin_minutes=5,
        weights=WEIGHTS_TEST,
    )
    by_id = {item.appointment_id: item for item in simulated.appointments}
    assert by_id[2].final_status == "no_asistio"
    assert by_id[3].final_status == "cancelada_tolerancia"
    assert by_id[3].service_start_minute is None
    assert simulated.objective.no_show_count == 1
    assert simulated.objective.tolerance_cancelled_count == 1


def test_prior_cancellation_is_not_replanned_or_blocking_resources():
    attended = attended_observation(1, 0, 1)
    prior_cancel = AppointmentObservation(
        appointment_id=2,
        procedure_id=1,
        original_start_minute=0,
        original_reserved_minutes=20,
        original_cabin_id=1,
        requires_machine=False,
        final_status="cancelada_previa",
    )
    schedule = build_random_order_schedule(
        (attended, prior_cancel),
        procedures={1: PROCEDURE_TEST},
        parameters=PARAMETERS_TEST,
        buffers=(),
        seed=5,
    )
    assert [item.appointment_id for item in schedule.placements] == [1]
    simulated = simulate_execution(
        schedule.placements,
        (attended, prior_cancel),
        horizon_minutes=120,
        tolerance_minutes=20,
        machine_margin_minutes=5,
        weights=WEIGHTS_TEST,
    )
    assert simulated.objective.prior_cancelled_count == 1


def test_incomplete_replicas_are_counted_and_not_included_in_mean():
    # Fixture de bin packing: una distribución original cabe (6+4, 6+4, 5+5),
    # pero el orden 5,5,6,6,4,4 puede fragmentar los huecos y dejar una cita sin ubicar.
    durations = (6, 6, 5, 5, 4, 4)
    original_slots = ((0, 1), (0, 2), (0, 3), (5, 3), (6, 1), (6, 2))
    observations = tuple(
        attended_observation(
            index + 1,
            start,
            cabin,
            procedure_id=duration,
            duration=duration,
            reserved=duration,
        )
        for index, (duration, (start, cabin)) in enumerate(zip(durations, original_slots))
    )
    params = PlanningParameters(horizon_minutes=10, k=0, delta_minutes=5, grid_minutes=1)
    procedures = {
        duration: Procedure(duration, f"Procedimiento {duration} de prueba", duration, 0, 0, False)
        for duration in set(durations)
    }
    result = run_simulation(
        observations,
        procedures=procedures,
        parameters=params,
        buffers=(),
        tolerance_minutes=2,
        weights=WEIGHTS_TEST,
        n_replicas=30,
        seed=3,
    )
    assert result.completed_replicas + result.incomplete_replicas == 30
    assert result.incomplete_replicas > 0
    assert result.completed_replicas > 0
    assert result.random_order_average is not None


def test_cancelled_prior_does_not_require_a_procedure_definition():
    prior_cancel = AppointmentObservation(
        appointment_id=99,
        procedure_id=999,
        original_start_minute=10,
        original_reserved_minutes=10,
        original_cabin_id=1,
        requires_machine=False,
        final_status="cancelada_previa",
    )
    active = attended_observation(1, 0, 1)
    result = run_simulation(
        (active, prior_cancel),
        procedures={1: PROCEDURE_TEST},
        parameters=PARAMETERS_TEST,
        buffers=(),
        tolerance_minutes=20,
        weights=WEIGHTS_TEST,
        n_replicas=2,
        seed=8,
    )
    assert result.completed_replicas == 2


def test_invalid_replica_count_or_seed_is_rejected():
    observations = (attended_observation(1, 0, 1),)
    common = dict(
        observations=observations,
        procedures={1: PROCEDURE_TEST},
        parameters=PARAMETERS_TEST,
        buffers=(),
        tolerance_minutes=20,
        weights=WEIGHTS_TEST,
    )
    import pytest
    from engine.models import EngineValidationError

    with pytest.raises(EngineValidationError):
        run_simulation(**common, n_replicas=0, seed=1)
    with pytest.raises(EngineValidationError):
        run_simulation(**common, n_replicas=1, seed=1.5)


def test_simulated_execution_rejects_buffer_collision():
    import pytest
    from engine.models import EngineValidationError

    observation = attended_observation(1, 0, 1)
    placement = ScheduledAppointment(1, 1, 0, 20, 1, False)
    with pytest.raises(EngineValidationError, match="pausa"):
        simulate_execution(
            (placement,),
            (observation,),
            horizon_minutes=120,
            tolerance_minutes=20,
            machine_margin_minutes=5,
            weights=WEIGHTS_TEST,
            buffers=(BufferBlock(TimeInterval(10, 15), "Almuerzo de prueba"),),
        )


def test_simulated_execution_allows_lunch_in_another_cabin():
    result = simulate_execution(
        (ScheduledAppointment(1, 1, 0, 20, 1, False),),
        (attended_observation(1, 0, 1),),
        horizon_minutes=120,
        tolerance_minutes=20,
        machine_margin_minutes=5,
        weights=WEIGHTS_TEST,
        buffers=(BufferBlock(TimeInterval(10, 15), "Almuerzo", cabin_id=2),),
    )
    assert result is not None
