"""Motor matemático puro de SteticPro.

No importa Streamlit, SQLite, servicios externos ni el reloj del sistema.
"""

from engine.blocks import calculate_reserved_block
from engine.models import (
    AvailableDateSuggestion,
    BlockCalculation,
    BufferBlock,
    CandidateSlot,
    EngineValidationError,
    MissingPlanningParameters,
    PlanningParameters,
    PlanningResult,
    PreferredWindow,
    Procedure,
    ScheduledAppointment,
    TimeInterval,
)
from engine.planner import recommend_slots, suggest_next_available_days
from engine.objective import (
    AppointmentObjectiveDetail,
    CabinObjectiveDetail,
    ExecutedAppointment,
    ObjectiveResult,
    ObjectiveWeights,
    calculate_objective,
)

__all__ = [
    "AvailableDateSuggestion",
    "AppointmentObjectiveDetail",
    "CabinObjectiveDetail",
    "ExecutedAppointment",
    "ObjectiveResult",
    "ObjectiveWeights",
    "calculate_objective",
    "BlockCalculation",
    "BufferBlock",
    "CandidateSlot",
    "EngineValidationError",
    "MissingPlanningParameters",
    "PlanningParameters",
    "PlanningResult",
    "PreferredWindow",
    "Procedure",
    "ScheduledAppointment",
    "TimeInterval",
    "calculate_reserved_block",
    "recommend_slots",
    "suggest_next_available_days",
]
