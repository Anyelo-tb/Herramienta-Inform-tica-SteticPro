"""Fixtures numéricas marcadas como solo de prueba; no son datos de negocio."""

from __future__ import annotations

import pytest

from engine.models import PlanningParameters, Procedure


# SOLO DE PRUEBA: no representan parámetros aprobados para Punto Láser Center.
TEST_ONLY_HORIZON_MINUTES = 120
TEST_ONLY_K = 1.0
TEST_ONLY_DELTA_MINUTES = 5.0
TEST_ONLY_GRID_MINUTES = 5
TEST_ONLY_MU_MINUTES = 10.0
TEST_ONLY_SIGMA_MINUTES = 2.0
TEST_ONLY_RHO_MINUTES = 3.0


@pytest.fixture
def test_parameters() -> PlanningParameters:
    return PlanningParameters(
        horizon_minutes=TEST_ONLY_HORIZON_MINUTES,
        k=TEST_ONLY_K,
        delta_minutes=TEST_ONLY_DELTA_MINUTES,
        grid_minutes=TEST_ONLY_GRID_MINUTES,
    )


@pytest.fixture
def test_non_machine_procedure() -> Procedure:
    return Procedure(
        procedure_id="TEST-PROC-NO-MACHINE",
        name="Procedimiento de prueba sin máquina",
        mu_minutes=TEST_ONLY_MU_MINUTES,
        sigma_minutes=TEST_ONLY_SIGMA_MINUTES,
        rho_minutes=TEST_ONLY_RHO_MINUTES,
        requires_machine=False,
    )


@pytest.fixture
def test_machine_procedure() -> Procedure:
    return Procedure(
        procedure_id="TEST-PROC-MACHINE",
        name="Procedimiento de prueba con máquina",
        mu_minutes=TEST_ONLY_MU_MINUTES,
        sigma_minutes=TEST_ONLY_SIGMA_MINUTES,
        rho_minutes=TEST_ONLY_RHO_MINUTES,
        requires_machine=True,
    )
