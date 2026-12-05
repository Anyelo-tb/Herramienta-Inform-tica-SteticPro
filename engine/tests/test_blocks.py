"""Pruebas del cálculo de Δ con datos exclusivamente sintéticos."""

from dataclasses import replace

import pytest

from engine.blocks import calculate_reserved_block
from engine.models import MissingPlanningParameters


def test_delta_calculation_with_and_without_machine(
    test_machine_procedure, test_non_machine_procedure, test_parameters
):
    machine = calculate_reserved_block(test_machine_procedure, test_parameters)
    no_machine = calculate_reserved_block(test_non_machine_procedure, test_parameters)

    assert machine.raw_minutes == pytest.approx(20.0)  # ρ3 + μ10 + k1·σ2 + δ5
    assert machine.machine_margin_minutes == 5.0
    assert machine.reserved_minutes == 20
    assert no_machine.raw_minutes == pytest.approx(15.0)  # δ no aplica si m=0
    assert no_machine.machine_margin_minutes == 0.0
    assert no_machine.reserved_minutes == 15


def test_duration_rounds_up_to_next_grid_multiple(test_non_machine_procedure, test_parameters):
    # Solo prueba: ρ3 + μ11.1 + k1·σ2 = 16.1; grilla de prueba = 5.
    procedure = replace(test_non_machine_procedure, mu_minutes=11.1)
    result = calculate_reserved_block(procedure, test_parameters)

    assert result.raw_minutes == pytest.approx(16.1)
    assert result.reserved_minutes == 20
    assert result.grid_rounding_minutes == pytest.approx(3.9)


def test_missing_parameters_are_not_replaced_with_defaults(
    test_machine_procedure, test_parameters
):
    incomplete = replace(test_parameters, k=None)
    with pytest.raises(MissingPlanningParameters, match="k"):
        calculate_reserved_block(test_machine_procedure, incomplete)


def test_delta_is_required_only_for_machine_procedure(
    test_non_machine_procedure, test_parameters
):
    incomplete = replace(test_parameters, delta_minutes=None)
    result = calculate_reserved_block(test_non_machine_procedure, incomplete)
    assert result.machine_margin_minutes == 0.0
