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
from portfolio_engine.capital.tactical import (
    DrawdownDipIndicator,
    TacticalDeploymentPolicy,
    TrendExtensionIndicator,
    ValuationIndicator,
)

__all__ = [
    "CapitalFlowSchedule",
    "CapitalPerformanceMetrics",
    "DrawdownDipIndicator",
    "SavingsPlanConfig",
    "StagedEntryConfig",
    "TacticalDeploymentPolicy",
    "TrendExtensionIndicator",
    "ValuationIndicator",
    "calculate_twr_series",
    "calculate_xirr",
    "evaluate_capital_performance",
]
