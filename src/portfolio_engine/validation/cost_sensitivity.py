"""Transaction cost sensitivity analysis and breakeven cost estimation."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from math import isfinite
from typing import Literal

import pandas as pd

from portfolio_engine.analytics.returns import (
    annualized_volatility,
    cagr,
    calmar_ratio,
    maximum_drawdown,
    sharpe_ratio,
)
from portfolio_engine.backtest.engine import run_backtest
from portfolio_engine.backtest.execution import ExecutionConfig
from portfolio_engine.portfolio.state import Allocation


def evaluate_cost_sensitivity(
    prices: pd.DataFrame,
    signals: Mapping[pd.Timestamp, Allocation],
    initial_cash: float,
    *,
    cost_bps_grid: Sequence[float] = (0.0, 5.0, 10.0, 20.0, 30.0, 50.0, 75.0, 100.0),
    execution_config_base: ExecutionConfig | None = None,
    total_return_prices: pd.DataFrame | None = None,
    risk_free_rate: float = 0.0,
) -> pd.DataFrame:
    """Evaluate strategy performance across a grid of transaction costs.

    Args:
        prices: Executable price DataFrame with DatetimeIndex.
        signals: Signal allocations mapping timestamp -> Allocation.
        initial_cash: Starting cash for the backtest.
        cost_bps_grid: Sequence of transaction costs in basis points (1 bp = 0.0001).
        execution_config_base: Base execution configuration.
        total_return_prices: Optional adjusted/total-return price DataFrame.
        risk_free_rate: Annual risk-free rate for Sharpe calculation.

    Returns:
        pd.DataFrame containing performance metrics and cost drag per cost level.
    """
    if not cost_bps_grid:
        raise ValueError("cost_bps_grid must not be empty")

    base_config = execution_config_base or ExecutionConfig()
    results: list[dict[str, float]] = []

    for bps in cost_bps_grid:
        if not isfinite(bps) or bps < 0.0:
            raise ValueError(f"cost_bps must be finite and non-negative, got {bps}")

        cost_rate = bps * 1e-4
        config = replace(base_config, transaction_cost_rate=cost_rate)

        bt_res = run_backtest(
            prices=prices,
            signals=signals,
            initial_cash=initial_cash,
            execution_config=config,
            total_return_prices=total_return_prices,
        )

        nav_series = bt_res.nav
        ret_series = nav_series.pct_change().dropna()

        cagr_val = (
            float(cagr(nav_series, days_per_year=365.25))
            if len(nav_series) > 1
            else 0.0
        )
        sharpe_val = (
            float(
                sharpe_ratio(
                    ret_series,
                    periods_per_year=config.periods_per_year,
                    annual_risk_free_rate=risk_free_rate,
                )
            )
            if len(ret_series) > 1
            else 0.0
        )
        max_dd_val = float(maximum_drawdown(ret_series)) if len(ret_series) > 0 else 0.0
        vol_val = (
            float(
                annualized_volatility(
                    ret_series, periods_per_year=config.periods_per_year
                )
            )
            if len(ret_series) > 1
            else 0.0
        )
        calmar_val = (
            float(calmar_ratio(ret_series, periods_per_year=config.periods_per_year))
            if len(ret_series) > 1 and max_dd_val < 0.0
            else 0.0
        )

        total_fees = float(
            sum(executed_fill.fill.transaction_cost for executed_fill in bt_res.fills)
        )
        total_turnover = float(
            sum(
                abs(executed_fill.fill.order.quantity)
                * executed_fill.fill.execution_price
                for executed_fill in bt_res.fills
            )
        )

        results.append(
            {
                "cost_bps": float(bps),
                "transaction_cost_rate": cost_rate,
                "cagr": cagr_val,
                "sharpe_ratio": sharpe_val,
                "max_drawdown": max_dd_val,
                "annualized_volatility": vol_val,
                "calmar_ratio": calmar_val,
                "total_fees_paid": total_fees,
                "total_trade_volume": total_turnover,
                "final_nav": (
                    float(nav_series.iloc[-1]) if not nav_series.empty else initial_cash
                ),
            }
        )

    res_df = pd.DataFrame(results).set_index("cost_bps")
    return res_df


def find_breakeven_cost(
    prices: pd.DataFrame,
    signals: Mapping[pd.Timestamp, Allocation],
    initial_cash: float,
    *,
    target_metric: Literal["cagr", "sharpe_ratio", "final_nav"] = "cagr",
    target_value: float = 0.0,
    max_cost_bps: float = 500.0,
    tolerance_bps: float = 0.1,
    max_iterations: int = 50,
    execution_config_base: ExecutionConfig | None = None,
    total_return_prices: pd.DataFrame | None = None,
    risk_free_rate: float = 0.0,
) -> float | None:
    """Find the transaction cost (in bps) at which performance equals target_value.

    Uses bisection search on monotonic cost drag.

    Args:
        prices: Executable price DataFrame.
        signals: Signal allocations mapping.
        initial_cash: Initial cash.
        target_metric: Metric to match ("cagr", "sharpe_ratio", "final_nav").
        target_value: Target threshold value (e.g. 0.0 for 0% CAGR).
        max_cost_bps: Upper bound of cost search in basis points.
        tolerance_bps: Search precision in basis points.
        max_iterations: Maximum bisection iterations.
        execution_config_base: Base execution config.
        total_return_prices: Optional adjusted price DataFrame.
        risk_free_rate: Annual risk-free rate.

    Returns:
        float: Breakeven cost in basis points, or None if target is never reached.
    """
    if not isfinite(max_cost_bps) or max_cost_bps <= 0.0:
        raise ValueError("max_cost_bps must be positive and finite")
    if tolerance_bps <= 0.0:
        raise ValueError("tolerance_bps must be positive")

    base_config = execution_config_base or ExecutionConfig()

    def _eval(bps: float) -> float:
        cfg = replace(base_config, transaction_cost_rate=bps * 1e-4)
        bt = run_backtest(
            prices=prices,
            signals=signals,
            initial_cash=initial_cash,
            execution_config=cfg,
            total_return_prices=total_return_prices,
        )
        nav = bt.nav
        if target_metric == "final_nav":
            return float(nav.iloc[-1])
        if target_metric == "cagr":
            return float(cagr(nav, days_per_year=365.25)) if len(nav) > 1 else 0.0
        if target_metric == "sharpe_ratio":
            ret = nav.pct_change().dropna()
            return (
                float(
                    sharpe_ratio(
                        ret,
                        periods_per_year=cfg.periods_per_year,
                        annual_risk_free_rate=risk_free_rate,
                    )
                )
                if len(ret) > 1
                else 0.0
            )
        raise ValueError(f"unsupported target_metric: {target_metric}")

    val_low = _eval(0.0)
    if val_low < target_value:
        # Strategy already underperforms at 0 cost
        return 0.0

    val_high = _eval(max_cost_bps)
    if val_high >= target_value:
        # Strategy still exceeds target at maximum tested cost
        return None

    low = 0.0
    high = max_cost_bps

    for _ in range(max_iterations):
        mid = (low + high) / 2.0
        val_mid = _eval(mid)

        if abs(high - low) <= tolerance_bps or abs(val_mid - target_value) < 1e-6:
            return round(mid, 4)

        if val_mid >= target_value:
            low = mid
        else:
            high = mid

    return round((low + high) / 2.0, 4)
