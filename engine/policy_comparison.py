"""Comparación determinista de políticas con observaciones históricas."""
from dataclasses import asdict

from engine.executor import build_real_execution, simulate_execution
from engine.models import PreferredWindow, ScheduledAppointment
from engine.assignment_slots import recommend_slots
from engine.simulation import SimulationMetrics

POLICIES = {
    "best_fit": "Best-Fit + Least-Loaded",
    "first_fit": "First-Fit",
    "earliest_fit": "Earliest-Fit",
    "least_loaded": "Least-Loaded",
    "worst_fit": "Worst-Fit",
}


def compare(observations, windows, *, procedures, parameters, buffers, tolerance, weights):
    active = [o for o in observations if o.final_status != "cancelada_previa"]
    real = build_real_execution(observations, horizon_minutes=parameters.horizon_minutes, weights=weights)
    results = []
    for policy, label in POLICIES.items():
        placements, missing = [], []
        for observation in active:
            procedure = procedures[observation.procedure_id]
            start, end = windows[observation.appointment_id]
            result = recommend_slots(procedure=procedure, parameters=parameters,
                appointments=placements, buffers=buffers, preferred_window=PreferredWindow(start, end),
                policy=policy, reserved_minutes=observation.original_reserved_minutes)
            slot = result.recommendation
            if slot is None:
                missing.append(observation.appointment_id)
                continue
            placements.append(ScheduledAppointment(appointment_id=observation.appointment_id,
                procedure_id=observation.procedure_id, start_minute=slot.start_minute,
                reserved_minutes=observation.original_reserved_minutes, cabin_id=slot.cabin_id,
                requires_machine=observation.requires_machine))
        metrics = None
        if not missing:
            execution = simulate_execution(placements, observations, horizon_minutes=parameters.horizon_minutes,
                tolerance_minutes=tolerance, machine_margin_minutes=parameters.delta_minutes,
                weights=weights, buffers=buffers)
            metrics = asdict(SimulationMetrics.from_execution(execution))
        results.append(dict(policy=label, placements=[asdict(p) for p in placements], missing=missing, metrics=metrics))
    return dict(real=asdict(SimulationMetrics.from_execution(real)), results=results,
                excluded=len(observations)-len(active), total=len(active))
