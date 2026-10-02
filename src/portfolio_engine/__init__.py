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

__all__ = [
    "annualized_arithmetic_return",
    "annualized_volatility",
    "Allocation",
    "apply_financing",
    "BacktestResult",
    "calmar_ratio",
    "cagr",
    "configure_logging",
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
    "rebalance",
    "run_backtest",
    "sharpe_ratio",
    "simple_returns",
    "sortino_ratio",
]
