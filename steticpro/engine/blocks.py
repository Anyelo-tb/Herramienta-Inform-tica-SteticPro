"""Cálculo puro del bloque reservado Δ de cada procedimiento."""

from __future__ import annotations

from decimal import Decimal, ROUND_CEILING

from engine.models import (
    BlockCalculation,
    EngineValidationError,
    MissingPlanningParameters,
    PlanningParameters,
    Procedure,
)


def calculate_reserved_block(
    procedure: Procedure, parameters: PlanningParameters
) -> BlockCalculation:
    """Calcula Δ = ρ + μ + k·σ + m·δ y lo redondea hacia arriba a g.

    El ajuste a la grilla se hace sobre la duración, no sobre los componentes
    individuales. Los inicios candidatos también se alinean a múltiplos de g
    desde t=0 (apertura).
    """
    required = {
        "ρ del procedimiento": procedure.rho_minutes,
        "μ del procedimiento": procedure.mu_minutes,
        "σ del procedimiento": procedure.sigma_minutes,
        "k": parameters.k,
        "grilla g": parameters.grid_minutes,
    }
    missing = [label for label, value in required.items() if value is None]
    if procedure.requires_machine and parameters.delta_minutes is None:
        missing.append("margen de higienización δ")
    if missing:
        raise MissingPlanningParameters(
            "No se puede calcular el bloque reservado. Faltan: " + ", ".join(missing) + "."
        )

    # Los valores entran desde formularios/BD como números decimales; Decimal(str())
    # evita errores binarios al redondear, por ejemplo, múltiplos exactos de la grilla.
    rho = Decimal(str(procedure.rho_minutes))
    mu = Decimal(str(procedure.mu_minutes))
    k = Decimal(str(parameters.k))
    sigma = Decimal(str(procedure.sigma_minutes))
    machine_margin = (
        Decimal(str(parameters.delta_minutes)) if procedure.requires_machine else Decimal("0")
    )
    grid = Decimal(str(parameters.grid_minutes))

    k_sigma = k * sigma
    raw = rho + mu + k_sigma + machine_margin
    if raw <= 0:
        raise EngineValidationError("El bloque reservado calculado debe ser positivo.")
    reserved = int((raw / grid).to_integral_value(rounding=ROUND_CEILING) * grid)
    reserved_decimal = Decimal(reserved)

    return BlockCalculation(
        rho_minutes=float(rho),
        mu_minutes=float(mu),
        k=float(k),
        sigma_minutes=float(sigma),
        k_sigma_minutes=float(k_sigma),
        machine_margin_minutes=float(machine_margin),
        raw_minutes=float(raw),
        reserved_minutes=reserved,
        grid_rounding_minutes=float(reserved_decimal - raw),
    )
