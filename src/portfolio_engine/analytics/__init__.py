"""Financial returns, risk-adjusted performance, and regional equity analytics."""

from portfolio_engine.analytics.regional_equity import (
    RegionalEquityMonitorResult,
    RegionalEquityProfile,
    RegionalRelativeSpread,
    calculate_percentile_vs_history,
    calculate_zscore_vs_history,
    classify_cli_cycle_phase,
    compute_cli_dynamics,
    compute_regional_equity_monitor,
    compute_relative_spreads,
    expanding_percentile,
    expanding_zscore,
)
from portfolio_engine.analytics.returns import (
    annualized_arithmetic_return,
    annualized_volatility,
    cagr,
    calmar_ratio,
    cumulative_returns,
    drawdown_series,
    log_returns,
    maximum_drawdown,
    sharpe_ratio,
    simple_returns,
    sortino_ratio,
)

__all__ = [
    "RegionalEquityMonitorResult",
    "RegionalEquityProfile",
    "RegionalRelativeSpread",
    "annualized_arithmetic_return",
    "annualized_volatility",
    "cagr",
    "calculate_percentile_vs_history",
    "calculate_zscore_vs_history",
    "calmar_ratio",
    "classify_cli_cycle_phase",
    "compute_cli_dynamics",
    "compute_regional_equity_monitor",
    "compute_relative_spreads",
    "cumulative_returns",
    "drawdown_series",
    "expanding_percentile",
    "expanding_zscore",
    "log_returns",
    "maximum_drawdown",
    "sharpe_ratio",
    "simple_returns",
    "sortino_ratio",
]

