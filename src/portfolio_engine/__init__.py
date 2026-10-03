"""Portfolio Research Engine package."""

from portfolio_engine.backtest import run_backtest
from portfolio_engine.backtest_types import BacktestResult, ExecutedFill
from portfolio_engine.black_litterman import (
    BlackLittermanResult,
    black_litterman_posterior,
    equilibrium_returns,
    view_uncertainty_from_confidences,
)
from portfolio_engine.data import load_yahoo_adjusted_close, load_yahoo_close
from portfolio_engine.execution import (
    ExecutionConfig,
    Fill,
    apply_financing,
    execute_orders,
)
from portfolio_engine.instruments import Instrument
from portfolio_engine.logging import configure_logging
from portfolio_engine.optimization_weights import (
    equal_risk_contribution,
    equal_weight,
    maximum_diversification,
    maximum_sharpe,
    mean_variance,
    minimum_variance,
)
from portfolio_engine.orders import Order, orders_for_target
from portfolio_engine.portfolio import Allocation, Portfolio, Position, rebalance
from portfolio_engine.returns import (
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
from portfolio_engine.risk_covariance import (
    ewma_covariance,
    ledoit_wolf_covariance,
    sample_covariance,
)
from portfolio_engine.risk_metrics import (
    component_risk_contribution,
    historical_cvar,
    historical_var,
    marginal_risk_contribution,
    portfolio_volatility,
    risk_contributions,
)
from portfolio_engine.validation_analysis import (
    compare_to_benchmark,
    parameter_sensitivity,
    robustness_report,
)
from portfolio_engine.validation_splits import (
    TimeSplit,
    rolling_oos_splits,
    train_test_split,
    walk_forward_splits,
)
from portfolio_engine.validation_types import BenchmarkComparison, RobustnessReport
from portfolio_engine.valuation import portfolio_nav_series
from portfolio_engine.walk_forward import WalkForwardResult, walk_forward_evaluate

__all__ = [
    "annualized_arithmetic_return",
    "annualized_volatility",
    "Allocation",
    "apply_financing",
    "BacktestResult",
    "black_litterman_posterior",
    "BlackLittermanResult",
    "BenchmarkComparison",
    "calmar_ratio",
    "cagr",
    "component_risk_contribution",
    "configure_logging",
    "compare_to_benchmark",
    "cumulative_returns",
    "drawdown_series",
    "equal_risk_contribution",
    "equal_weight",
    "equilibrium_returns",
    "ewma_covariance",
    "ExecutedFill",
    "execute_orders",
    "ExecutionConfig",
    "Fill",
    "historical_cvar",
    "historical_var",
    "Instrument",
    "load_yahoo_adjusted_close",
    "load_yahoo_close",
    "log_returns",
    "ledoit_wolf_covariance",
    "marginal_risk_contribution",
    "maximum_drawdown",
    "maximum_diversification",
    "maximum_sharpe",
    "mean_variance",
    "minimum_variance",
    "Order",
    "orders_for_target",
    "Portfolio",
    "Position",
    "portfolio_nav_series",
    "portfolio_volatility",
    "parameter_sensitivity",
    "rebalance",
    "rolling_oos_splits",
    "robustness_report",
    "RobustnessReport",
    "risk_contributions",
    "run_backtest",
    "sharpe_ratio",
    "sample_covariance",
    "simple_returns",
    "sortino_ratio",
    "TimeSplit",
    "train_test_split",
    "walk_forward_evaluate",
    "WalkForwardResult",
    "walk_forward_splits",
    "view_uncertainty_from_confidences",
]
