"""Deterministic backtesting engine, execution models, and order generation."""

from portfolio_engine.backtest.engine import (
    annualized_turnover,
    run_backtest,
    total_transaction_cost,
)
from portfolio_engine.backtest.execution import (
    ExecutionConfig,
    Fill,
    apply_financing,
    execute_orders,
)
from portfolio_engine.backtest.orders import Order, orders_for_target
from portfolio_engine.backtest.types import BacktestResult, ExecutedFill

__all__ = [
    "apply_financing",
    "BacktestResult",
    "ExecutedFill",
    "execute_orders",
    "ExecutionConfig",
    "Fill",
    "Order",
    "orders_for_target",
    "run_backtest",
    "annualized_turnover",
    "total_transaction_cost",
]
