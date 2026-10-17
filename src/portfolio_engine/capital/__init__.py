"""Capital flows, staged entry, and tactical savings deployment models."""

from portfolio_engine.capital.metrics import (
    CapitalPerformanceMetrics,
    calculate_twr_series,
    calculate_xirr,
    evaluate_capital_performance,
)
from portfolio_engine.capital.schedule import (
    CapitalFlowSchedule,
    SavingsPlanConfig,
    StagedEntryConfig,
)

__all__ = [
    "CapitalFlowSchedule",
    "CapitalPerformanceMetrics",
    "SavingsPlanConfig",
    "StagedEntryConfig",
    "calculate_twr_series",
    "calculate_xirr",
    "evaluate_capital_performance",
]
