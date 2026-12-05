"""Pruebas del objetivo matemático con datos exclusivamente sintéticos."""

from math import isclose

import pytest

from engine.models import EngineValidationError
from engine.objective import (
    ExecutedAppointment,
    ObjectiveWeights,
    calculate_objective,
)


@pytest.fixture
def test_weights():
    # Pesos sintéticos del test; no son parámetros de negocio de SteticPro.
    return ObjectiveWeights(w1=2.0, w2=3.0, w3=0.5)


def test_objective_matches_hand_calculation(test_weights):
    """Cálculo manual: Z1=5; Z2=0; Z3=(440+450+480)/3."""
    appointments = [
        ExecutedAppointment(
            appointment_id=1,
            cabin_id=1,
            scheduled_start_minute=60,
            arrival_minute=60,
            service_start_minute=65,
            service_finish_minute=105,
            final_status="atendida",
        ),
        ExecutedAppointment(
            appointment_id=2,
            cabin_id=2,
            scheduled_start_minute=120,
            arrival_minute=125,
            service_start_minute=130,
            service_finish_minute=160,
            final_status="atendida",
        ),
        ExecutedAppointment(
            appointment_id=3,
            cabin_id=3,
            scheduled_start_minute=180,
            final_status="no_asistio",
        ),
        ExecutedAppointment(
            appointment_id=4,
            cabin_id=1,
            scheduled_start_minute=240,
            arrival_minute=260,
            final_status="cancelada_tolerancia",
        ),
    ]

    result = calculate_objective(
        appointments, horizon_minutes=480, weights=test_weights
    )

    expected_z3 = (440 + 450 + 480) / 3
    expected_total = 2 * 5 + 0.5 * expected_z3
    assert result.attended_count == 2
    assert result.no_show_count == 1
    assert result.tolerance_cancelled_count == 1
    assert result.z1_waiting_minutes == 5
    assert result.z2_overtime_minutes == 0
    assert isclose(result.z3_idle_minutes, expected_z3)
    assert result.weighted_z1 == 10
    assert result.weighted_z2 == 0
    assert isclose(result.weighted_z3, 0.5 * expected_z3)
    assert isclose(result.z_total, expected_total)
    assert [item.last_finish_minute for item in result.cabins] == [105, 160, 0]
    assert [item.workload_minutes for item in result.cabins] == [40, 30, 0]


def test_empty_cabin_counts_full_horizon_as_idle(test_weights):
    appointments = [
        ExecutedAppointment(
            appointment_id=1,
            cabin_id=1,
            scheduled_start_minute=0,
            arrival_minute=0,
            service_start_minute=0,
            service_finish_minute=30,
            final_status="atendida",
        )
    ]
    result = calculate_objective(
        appointments, horizon_minutes=480, weights=test_weights
    )
    empty_cabin = result.cabins[2]
    assert empty_cabin.last_finish_minute == 0
    assert empty_cabin.workload_minutes == 0
    assert empty_cabin.idle_minutes == 480


def test_no_attended_appointments_has_undefined_z1_and_total(test_weights):
    appointments = [
        ExecutedAppointment(
            appointment_id=1,
            cabin_id=1,
            scheduled_start_minute=30,
            final_status="no_asistio",
        ),
        ExecutedAppointment(
            appointment_id=2,
            cabin_id=2,
            scheduled_start_minute=60,
            final_status="cancelada_previa",
        ),
    ]
    result = calculate_objective(
        appointments, horizon_minutes=480, weights=test_weights
    )
    assert result.z1_waiting_minutes is None
    assert result.z_total is None
    assert result.z2_overtime_minutes == 0
    assert result.z3_idle_minutes == 480
    assert result.warnings


def test_negative_idle_is_preserved_and_warned(test_weights):
    appointment = ExecutedAppointment(
        appointment_id=1,
        cabin_id=1,
        scheduled_start_minute=0,
        arrival_minute=0,
        service_start_minute=0,
        service_finish_minute=500,
        final_status="atendida",
    )
    result = calculate_objective(
        [appointment], horizon_minutes=480, weights=test_weights
    )
    assert result.cabins[0].idle_minutes == -20
    assert result.z3_idle_minutes == ( -20 + 480 + 480) / 3
    assert any("inactividad se conserva negativa" in item for item in result.warnings)
    assert result.z2_overtime_minutes == 20 / 3


def test_early_arrival_does_not_create_wait_until_scheduled_start(test_weights):
    appointment = ExecutedAppointment(
        appointment_id=1,
        cabin_id=1,
        scheduled_start_minute=60,
        arrival_minute=45,
        service_start_minute=60,
        service_finish_minute=90,
        final_status="atendida",
    )
    result = calculate_objective(
        [appointment], horizon_minutes=480, weights=test_weights
    )
    assert result.appointments[0].waiting_minutes == 0
    assert result.appointments[0].lateness_minutes == -15


def test_attended_appointment_requires_coherent_actual_times():
    with pytest.raises(EngineValidationError, match="anterior a la llegada"):
        ExecutedAppointment(
            appointment_id=1,
            cabin_id=1,
            scheduled_start_minute=60,
            arrival_minute=65,
            service_start_minute=64,
            service_finish_minute=90,
            final_status="atendida",
        )


def test_non_attended_appointment_cannot_have_service_times():
    with pytest.raises(EngineValidationError, match="no atendida"):
        ExecutedAppointment(
            appointment_id=1,
            cabin_id=1,
            scheduled_start_minute=60,
            service_start_minute=65,
            service_finish_minute=90,
            final_status="no_asistio",
        )


def test_weights_must_be_finite_and_non_negative():
    with pytest.raises(EngineValidationError, match="no puede ser negativo"):
        ObjectiveWeights(w1=-1, w2=0, w3=0)
    with pytest.raises(EngineValidationError, match="finito"):
        ObjectiveWeights(w1=float("nan"), w2=0, w3=0)


def test_duplicate_appointment_ids_are_rejected(test_weights):
    duplicate = ExecutedAppointment(
        appointment_id="same",
        cabin_id=1,
        scheduled_start_minute=0,
        arrival_minute=0,
        service_start_minute=0,
        service_finish_minute=10,
        final_status="atendida",
    )
    with pytest.raises(EngineValidationError, match="duplicados"):
        calculate_objective(
            [duplicate, duplicate], horizon_minutes=480, weights=test_weights
        )
