"""Deterministic backtesting engine, execution models, and order generation."""

from portfolio_engine.backtest.engine import run_backtest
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
]
