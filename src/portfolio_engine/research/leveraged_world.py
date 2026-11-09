"""Reproducible research helpers for a daily-reset World x2 proxy."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from portfolio_engine.analytics.returns import annualized_volatility, cagr, maximum_drawdown, simple_returns


@dataclass(frozen=True)
class LeveragedWorldAssumptions:
    leverage: float = 2.0
    annual_financing_rate: float = 0.03
    annual_fee_rate: float = 0.006
    days_per_year: float = 365.0


def daily_reset_leveraged_proxy(
    total_return_levels: pd.Series[float], assumptions: LeveragedWorldAssumptions
) -> pd.Series[float]:
    """Simulate a daily-reset leveraged index, including daily financing and fees."""
    levels = total_return_levels.dropna().astype(float)
    if len(levels) < 2 or (levels <= 0.0).any():
        raise ValueError("total_return_levels must contain at least two positive observations")
    returns = levels.pct_change().fillna(0.0)
    daily_cost = (assumptions.annual_financing_rate + assumptions.annual_fee_rate) / assumptions.days_per_year
    daily_returns = assumptions.leverage * returns - (assumptions.leverage - 1.0) * daily_cost
    if (daily_returns <= -1.0).any():
        raise ValueError("Daily leveraged return reaches or exceeds -100%")
    return (1.0 + daily_returns).cumprod() * float(levels.iloc[0])


def monthly_rotation_backtest(
    world: pd.Series[float],
    world_x2: pd.Series[float],
    bonds: pd.Series[float],
    *,
    momentum_days: int,
    drawdown_floor: float,
    bond_weight: float,
    transaction_cost_bps: float = 10.0,
) -> pd.DataFrame:
    """Monthly x2/x1/bond rotation; signal at close, allocation effective next session."""
    prices = pd.concat({"world": world, "world_x2": world_x2, "bonds": bonds}, axis=1).dropna()
    momentum = prices["world"].pct_change(momentum_days)
    drawdown = prices["world"] / prices["world"].cummax() - 1.0
    naive_index = prices.index.tz_localize(None) if prices.index.tz is not None else prices.index
    monthly_signal = prices.index.to_series().groupby(naive_index.to_period("M")).transform("max").eq(prices.index)
    weights = pd.DataFrame(index=prices.index, columns=prices.columns, data=np.nan)
    prior = pd.Series({"world": 1.0, "world_x2": 0.0, "bonds": 0.0})
    for position, timestamp in enumerate(prices.index):
        if monthly_signal.iloc[position] and position + 1 < len(prices):
            if momentum.iloc[position] > 0.0 and drawdown.iloc[position] >= drawdown_floor:
                prior = pd.Series({"world": 0.0, "world_x2": 1.0, "bonds": 0.0})
            elif momentum.iloc[position] > 0.0:
                prior = pd.Series({"world": 1.0 - bond_weight, "world_x2": 0.0, "bonds": bond_weight})
            else:
                prior = pd.Series({"world": 0.70, "world_x2": 0.0, "bonds": 0.30})
        weights.iloc[position] = prior
    weights = weights.ffill().fillna(prior)
    returns = prices.pct_change().fillna(0.0)
    turnover = weights.diff().abs().sum(axis=1).fillna(0.0)
    net_returns = (weights.shift(1).fillna(weights.iloc[0]) * returns).sum(axis=1) - turnover * transaction_cost_bps / 10_000.0
    result = pd.DataFrame({"net_return": net_returns, "nav": (1.0 + net_returns).cumprod()})
    return result.join(weights.add_prefix("weight_"))


def score_backtest(result: pd.DataFrame) -> dict[str, float]:
    """Return descriptive performance metrics without implying investability."""
    returns = result["net_return"].dropna()
    return {
        "cagr": cagr(result["nav"], days_per_year=252.0),
        "volatility": annualized_volatility(returns),
        "max_drawdown": maximum_drawdown(returns),
        "sharpe_zero_rf": float(returns.mean() / returns.std(ddof=1) * np.sqrt(252)) if returns.std(ddof=1) else np.nan,
        "turnover": float(result.filter(like="weight_").diff().abs().sum(axis=1).sum()),
    }
