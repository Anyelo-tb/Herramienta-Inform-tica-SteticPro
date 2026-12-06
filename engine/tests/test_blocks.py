"""Pruebas del cálculo de Δ con datos exclusivamente sintéticos."""

from dataclasses import replace

import pytest

from engine.blocks import calculate_reserved_block
from engine.models import MissingPlanningParameters


@pytest.mark.parametrize("duration,expected", [(14, 14), (14.01, 15), (14.99, 15)])
def test_reserved_minutes_always_round_up(duration, expected, test_non_machine_procedure, test_parameters):
    procedure = replace(test_non_machine_procedure, mu_minutes=duration, rho_minutes=0)
    result = calculate_reserved_block(procedure, test_parameters)
    assert result.reserved_minutes == expected


def test_decimal_components_do_not_add_an_extra_minute(test_machine_procedure, test_parameters):
    procedure = replace(test_machine_procedure, mu_minutes=1.1, rho_minutes=2.2)
    parameters = replace(test_parameters, delta_minutes=2.7)
    assert calculate_reserved_block(procedure, parameters).reserved_minutes == 6


def test_delta_calculation_with_and_without_machine(
    test_machine_procedure, test_non_machine_procedure, test_parameters
):
    machine = calculate_reserved_block(test_machine_procedure, test_parameters)
    no_machine = calculate_reserved_block(test_non_machine_procedure, test_parameters)

    assert machine.raw_minutes == pytest.approx(18.0)  # ρ3 + μ10 + δ5
    assert machine.machine_margin_minutes == 5.0
    assert machine.reserved_minutes == 18
    assert no_machine.raw_minutes == pytest.approx(13.0)  # δ no aplica si m=0
    assert no_machine.machine_margin_minutes == 0.0
    assert no_machine.reserved_minutes == 13


def test_duration_rounds_up_to_next_whole_minute(test_non_machine_procedure, test_parameters):
    # Solo prueba: ρ3 + μ11.1 = 14.1.
    procedure = replace(test_non_machine_procedure, mu_minutes=11.1)
    result = calculate_reserved_block(procedure, test_parameters)

    assert result.raw_minutes == pytest.approx(14.1)
    assert result.reserved_minutes == 15
    assert result.rounding_minutes == pytest.approx(0.9)


def test_missing_parameters_are_not_replaced_with_defaults(
    test_machine_procedure, test_parameters
):
    incomplete = replace(test_parameters, delta_minutes=None)
    with pytest.raises(MissingPlanningParameters, match="δ"):
        calculate_reserved_block(test_machine_procedure, incomplete)


def test_delta_is_required_only_for_machine_procedure(
    test_non_machine_procedure, test_parameters
):
    incomplete = replace(test_parameters, delta_minutes=None)
    result = calculate_reserved_block(test_non_machine_procedure, incomplete)
    assert result.machine_margin_minutes == 0.0
