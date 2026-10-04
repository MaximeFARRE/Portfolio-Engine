"""Validation splits, walk-forward, stress testing, and simulations."""

from portfolio_engine.validation.analysis import (
    compare_to_benchmark,
    parameter_sensitivity,
    robustness_report,
)
from portfolio_engine.validation.cost_sensitivity import (
    evaluate_cost_sensitivity,
    find_breakeven_cost,
)
from portfolio_engine.validation.simulation import (
    block_bootstrap_returns,
    bootstrap_portfolio_metrics,
    monte_carlo_multivariate_returns,
    monte_carlo_portfolio_trajectories,
)
from portfolio_engine.validation.splits import (
    TimeSplit,
    rolling_oos_splits,
    train_test_split,
    walk_forward_splits,
)
from portfolio_engine.validation.stress import (
    HISTORICAL_SCENARIOS,
    HistoricalScenario,
    factor_stress_test,
    historical_stress_test,
    hypothetical_stress_test,
)
from portfolio_engine.validation.types import BenchmarkComparison, RobustnessReport
from portfolio_engine.validation.walk_forward import (
    WalkForwardResult,
    walk_forward_backtest,
    walk_forward_evaluate,
)

__all__ = [
    "HISTORICAL_SCENARIOS",
    "BenchmarkComparison",
    "HistoricalScenario",
    "RobustnessReport",
    "TimeSplit",
    "WalkForwardResult",
    "block_bootstrap_returns",
    "bootstrap_portfolio_metrics",
    "compare_to_benchmark",
    "evaluate_cost_sensitivity",
    "factor_stress_test",
    "find_breakeven_cost",
    "historical_stress_test",
    "hypothetical_stress_test",
    "monte_carlo_multivariate_returns",
    "monte_carlo_portfolio_trajectories",
    "parameter_sensitivity",
    "robustness_report",
    "rolling_oos_splits",
    "train_test_split",
    "walk_forward_backtest",
    "walk_forward_evaluate",
    "walk_forward_splits",
]
