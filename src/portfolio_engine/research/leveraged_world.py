"""Reproducible research helpers for a daily-reset World x2 proxy."""
from __future__ import annotations

from dataclasses import dataclass
from typing import cast

import numpy as np
import pandas as pd

from portfolio_engine.analytics.returns import (
    annualized_volatility,
    cagr,
    maximum_drawdown,
)


@dataclass(frozen=True)
class LeveragedWorldAssumptions:
    leverage: float = 2.0
    annual_financing_rate: float | pd.Series[float] = 0.0
    annual_fee_rate: float = 0.0
    financing_day_count: float = 360.0
    fee_day_count: float = 365.0


def daily_reset_leveraged_proxy(
    total_return_levels: pd.Series[float], assumptions: LeveragedWorldAssumptions
) -> pd.Series[float]:
    """Simulate a daily-reset leveraged total-return index.

    The calculation follows the published MSCI leveraged-daily convention:
    ``g * R - (g - 1) * r_f[t-1] * T / 360``, where ``T`` is the elapsed
    calendar days. ``annual_fee_rate`` is deliberately separate: it is an
    ETF-wrapper assumption and is accrued on an Act/365 basis.

    A financing-rate Series must be available on every level date after the
    first. It is never forward-filled, so a proxy cannot accidentally use a
    subsequently published rate.
    """
    levels = _validated_levels(total_return_levels, "total_return_levels")
    index = cast(pd.DatetimeIndex, levels.index)
    if not np.isfinite(assumptions.leverage) or assumptions.leverage <= 1.0:
        raise ValueError("leverage must be finite and greater than one")
    if (
        not np.isfinite(assumptions.annual_fee_rate)
        or assumptions.annual_fee_rate < 0.0
    ):
        raise ValueError("annual_fee_rate must be finite and non-negative")
    if (
        not np.isfinite(assumptions.financing_day_count)
        or assumptions.financing_day_count <= 0.0
    ):
        raise ValueError("financing_day_count must be finite and positive")
    if (
        not np.isfinite(assumptions.fee_day_count)
        or assumptions.fee_day_count <= 0.0
    ):
        raise ValueError("fee_day_count must be finite and positive")

    calendar_days = pd.Series(index, index=index).diff().dt.total_seconds().div(86_400.0)
    financing_rates = _financing_rates(index, assumptions.annual_financing_rate)
    returns = levels.pct_change().fillna(0.0)
    elapsed = calendar_days.fillna(0.0)
    financing_cost = (
        (assumptions.leverage - 1.0)
        * financing_rates.shift(1).fillna(0.0)
        * elapsed
        / assumptions.financing_day_count
    )
    fee_cost = assumptions.annual_fee_rate * elapsed / assumptions.fee_day_count
    daily_returns = assumptions.leverage * returns - financing_cost - fee_cost
    if (daily_returns <= -1.0).any():
        raise ValueError("Daily leveraged return reaches or exceeds -100%")
    result = (1.0 + daily_returns).cumprod() * float(levels.iloc[0])
    result.name = total_return_levels.name
    return result


def implied_financing_rates(
    underlying_total_return_levels: pd.Series[float],
    leveraged_total_return_levels: pd.Series[float],
    *,
    leverage: float = 2.0,
    day_count: float = 360.0,
) -> pd.Series[float]:
    """Infer annual financing rates implied by observed daily leveraged levels.

    The output is a diagnostic for an index with no wrapper fee. A fund NAV
    also embeds tracking difference and fund costs, so its result is an all-in
    implied carry rate rather than the index financing rate.
    """
    underlying = _validated_levels(
        underlying_total_return_levels, "underlying_total_return_levels"
    )
    leveraged = _validated_levels(
        leveraged_total_return_levels, "leveraged_total_return_levels"
    )
    if not np.isfinite(leverage) or leverage <= 1.0:
        raise ValueError("leverage must be finite and greater than one")
    if not np.isfinite(day_count) or day_count <= 0.0:
        raise ValueError("day_count must be finite and positive")

    levels = pd.concat(
        {"underlying": underlying, "leveraged": leveraged}, axis=1
    ).dropna()
    if len(levels) < 2:
        raise ValueError("series must have at least two overlapping observations")
    index = cast(pd.DatetimeIndex, levels.index)
    calendar_days = pd.Series(index, index=index).diff().dt.total_seconds().div(86_400.0)
    if (calendar_days.iloc[1:] <= 0.0).any():
        raise ValueError("timestamps must be strictly increasing")
    implied = (
        leverage * levels["underlying"].pct_change() - levels["leveraged"].pct_change()
    ) * day_count / ((leverage - 1.0) * calendar_days)
    implied.name = "implied_annual_financing_rate"
    return implied


def align_financing_rates_asof(
    level_dates: pd.DatetimeIndex, rate_observations: pd.Series[float]
) -> pd.Series[float]:
    """Align a published overnight-rate history without using future rates.

    Funding rates accrue until the next published fixing. Therefore a World
    calculation date without a new USD fixing uses the latest earlier fixing;
    leading gaps are rejected rather than backfilled from the future.
    """
    if not isinstance(level_dates, pd.DatetimeIndex):
        raise TypeError("level_dates must be a DatetimeIndex")
    if not level_dates.is_unique or not level_dates.is_monotonic_increasing:
        raise ValueError("level_dates must be unique and increasing")
    rates = _validated_rates(rate_observations)
    aligned = rates.reindex(rates.index.union(level_dates)).sort_index().ffill()
    result = aligned.reindex(level_dates)
    if result.isna().any():
        raise ValueError("rate_observations must start on or before level_dates")
    return result


def _validated_levels(levels: pd.Series[float], name: str) -> pd.Series[float]:
    if not isinstance(levels.index, pd.DatetimeIndex):
        raise TypeError(f"{name} must have a DatetimeIndex")
    result = levels.astype(float)
    if (
        len(result) < 2
        or result.isna().any()
        or not result.index.is_unique
        or not result.index.is_monotonic_increasing
    ):
        raise ValueError(
            f"{name} must contain at least two complete, increasing observations"
        )
    if not np.isfinite(result.to_numpy()).all() or (result <= 0.0).any():
        raise ValueError(f"{name} must contain only positive finite values")
    return result


def _validated_rates(rates: pd.Series[float]) -> pd.Series[float]:
    if not isinstance(rates.index, pd.DatetimeIndex):
        raise TypeError("rate_observations must have a DatetimeIndex")
    result = rates.astype(float)
    if result.empty or result.isna().any() or not result.index.is_unique:
        raise ValueError(
            "rate_observations must be complete and have unique timestamps"
        )
    if not result.index.is_monotonic_increasing:
        raise ValueError("rate_observations must be increasing")
    if not np.isfinite(result.to_numpy()).all() or (result < 0.0).any():
        raise ValueError("rate_observations must be finite and non-negative")
    return result


def _financing_rates(
    index: pd.DatetimeIndex, value: float | pd.Series[float]
) -> pd.Series[float]:
    if isinstance(value, pd.Series):
        rates = value.reindex(index)
        if rates.isna().any():
            raise ValueError("annual_financing_rate is missing an observation date")
        result = rates.astype(float)
    else:
        result = pd.Series(float(value), index=index)
    if not np.isfinite(result.to_numpy()).all() or (result < 0.0).any():
        raise ValueError("annual_financing_rate must be finite and non-negative")
    return result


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
    index = cast(pd.DatetimeIndex, prices.index)
    naive_index = index.tz_localize(None) if index.tz is not None else index
    monthly_signal = (
        pd.Series(index, index=index)
        .groupby(naive_index.to_period("M"))
        .transform("max")
        .eq(pd.Series(index, index=index))
    )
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
