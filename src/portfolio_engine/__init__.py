"""Portfolio Research Engine package."""

from portfolio_engine.backtest import run_backtest
from portfolio_engine.backtest_types import BacktestResult, ExecutedFill
from portfolio_engine.data import load_yahoo_adjusted_close
from portfolio_engine.execution import (
    ExecutionConfig,
    Fill,
    apply_financing,
    execute_orders,
)
from portfolio_engine.instruments import Instrument
from portfolio_engine.logging import configure_logging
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
from portfolio_engine.valuation import portfolio_nav_series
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
from portfolio_engine.walk_forward import WalkForwardResult, walk_forward_evaluate

__all__ = [
    "annualized_arithmetic_return",
    "annualized_volatility",
    "Allocation",
    "apply_financing",
    "BacktestResult",
    "BenchmarkComparison",
    "calmar_ratio",
    "cagr",
    "configure_logging",
    "compare_to_benchmark",
    "cumulative_returns",
    "drawdown_series",
    "ExecutedFill",
    "execute_orders",
    "ExecutionConfig",
    "Fill",
    "Instrument",
    "load_yahoo_adjusted_close",
    "log_returns",
    "maximum_drawdown",
    "Order",
    "orders_for_target",
    "Portfolio",
    "Position",
    "portfolio_nav_series",
    "parameter_sensitivity",
    "rebalance",
    "rolling_oos_splits",
    "robustness_report",
    "RobustnessReport",
    "run_backtest",
    "sharpe_ratio",
    "simple_returns",
    "sortino_ratio",
    "TimeSplit",
    "train_test_split",
    "walk_forward_evaluate",
    "WalkForwardResult",
    "walk_forward_splits",
]
