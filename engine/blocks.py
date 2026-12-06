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
    """Calcula Δ = ρ + μ + m·δ y redondea el total al minuto entero superior."""
    required = {
        "ρ del procedimiento": procedure.rho_minutes,
        "μ del procedimiento": procedure.mu_minutes,
    }
    missing = [label for label, value in required.items() if value is None]
    if procedure.requires_machine and parameters.delta_minutes is None:
        missing.append("limpieza y preparación de la máquina depiladora láser después de cada uso (δ)")
    if missing:
        raise MissingPlanningParameters(
            "No se puede calcular el bloque reservado. Faltan: " + ", ".join(missing) + "."
        )

    # Los valores entran desde formularios/BD como números decimales; Decimal(str())
    # evita errores binarios al redondear, por ejemplo, minutos enteros exactos.
    rho = Decimal(str(procedure.rho_minutes))
    mu = Decimal(str(procedure.mu_minutes))
    machine_margin = (
        Decimal(str(parameters.delta_minutes)) if procedure.requires_machine else Decimal("0")
    )

    raw = rho + mu + machine_margin
    if raw <= 0:
        raise EngineValidationError("El bloque reservado calculado debe ser positivo.")
    reserved = int(raw.to_integral_value(rounding=ROUND_CEILING))
    reserved_decimal = Decimal(reserved)

    return BlockCalculation(
        rho_minutes=float(rho),
        mu_minutes=float(mu),
        machine_margin_minutes=float(machine_margin),
        raw_minutes=float(raw),
        reserved_minutes=reserved,
        rounding_minutes=float(reserved_decimal - raw),
    )
