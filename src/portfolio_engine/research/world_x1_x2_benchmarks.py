"""Strategy-compatible USD benchmarks for the World x1/x2 research universe.

The module deliberately accepts total-return levels rather than downloading data.
Data provenance and the construction of the World x2 proxy remain explicit in the
calling research run.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, cast

import numpy as np
import pandas as pd

from portfolio_engine.backtest import ExecutionConfig, run_backtest
from portfolio_engine.backtest.types import BacktestResult
from portfolio_engine.core import Instrument
from portfolio_engine.portfolio import Allocation

BenchmarkState = Literal["D", "M", "O", "A"]
RebalanceFrequency = Literal["weekly", "biweekly", "monthly", "quarterly"]

WORLD_X1 = "WORLD_X1"
WORLD_X2 = "WORLD_X2"
USD_TBILL_3M = "USD_TBILL_3M"

STATE_WEIGHTS: Mapping[BenchmarkState, Mapping[str, float]] = {
    "D": {WORLD_X1: 0.70, WORLD_X2: 0.00, USD_TBILL_3M: 0.30},
    "M": {WORLD_X1: 0.30, WORLD_X2: 0.40, USD_TBILL_3M: 0.30},
    "O": {WORLD_X1: 0.00, WORLD_X2: 0.70, USD_TBILL_3M: 0.30},
    "A": {WORLD_X1: 0.00, WORLD_X2: 1.00, USD_TBILL_3M: 0.00},
}


@dataclass(frozen=True, slots=True)
class WorldBenchmarkSet:
    """B1, B2 and the four static allocations under identical execution rules."""

    results: Mapping[str, BacktestResult]
    total_return_levels: pd.DataFrame


def rolling_three_month_treasury_bill_levels(
    calendar: pd.DatetimeIndex,
    discount_rates_percent: pd.Series[float],
    *,
    maturity_days: float = 91.0,
    initial_level: float = 100.0,
) -> pd.Series[float]:
    """Build a rolling three-month U.S. Treasury-bill total-return proxy.

    ``discount_rates_percent`` must be a published discount-basis annual rate
    (such as FRED ``DTB3``), dated at the fixing observation. The rate is aligned
    as-of to the supplied valuation calendar: no future fixing fills a gap. A
    bill bought at a constant ``maturity_days`` is marked with its shorter
    remaining maturity at the next valuation date, then rolled into a new bill.
    This captures both carry and the small price effect of rate moves.
    """
    _validate_calendar(calendar)
    if not np.isfinite(maturity_days) or not 0.0 < maturity_days <= 365.0:
        raise ValueError("maturity_days must be finite and in (0, 365]")
    if not np.isfinite(initial_level) or initial_level <= 0.0:
        raise ValueError("initial_level must be finite and positive")

    annual_discount = _align_discount_rates_asof(
        calendar, discount_rates_percent.astype(float).div(100.0)
    )
    if (annual_discount * maturity_days / 360.0 >= 1.0).any():
        raise ValueError("discount rate implies a non-positive Treasury bill price")

    elapsed_days = pd.Series(calendar, index=calendar).diff().dt.total_seconds().div(
        86_400.0
    )
    prior_discount = annual_discount.shift(1)
    remaining_days = maturity_days - elapsed_days
    if (remaining_days.iloc[1:] < 0.0).any():
        raise ValueError("calendar gaps cannot exceed maturity_days")

    purchase_price = 1.0 - prior_discount * maturity_days / 360.0
    marked_price = 1.0 - annual_discount * remaining_days / 360.0
    returns = marked_price / purchase_price - 1.0
    returns.iloc[0] = 0.0
    result = initial_level * (1.0 + returns).cumprod()
    result.name = USD_TBILL_3M
    return result.astype(float)


def build_world_x1_x2_benchmarks(
    world_x1_levels: pd.Series[float],
    world_x2_levels: pd.Series[float],
    reserve_levels: pd.Series[float],
    *,
    rebalance_frequency: RebalanceFrequency = "weekly",
    initial_cash: float = 100.0,
    execution_config: ExecutionConfig | None = None,
) -> WorldBenchmarkSet:
    """Build B1, B2 and static D/M/O/A using next-observation execution.

    Inputs are USD total-return levels on exactly the same calendar. The x2
    series must already include its financing and any intended wrapper fee.
    Consequently this function never adds leverage financing or ETF fees.
    Static states are signalled at the selected period close and execute on the
    following available observation; between rebalances their actual weights
    drift naturally in the shared backtest engine.
    """
    levels = _validated_levels(world_x1_levels, world_x2_levels, reserve_levels)
    if not np.isfinite(initial_cash) or initial_cash <= 0.0:
        raise ValueError("initial_cash must be finite and positive")

    instruments = {
        symbol: Instrument(symbol, currency="USD") for symbol in levels.columns
    }
    state_allocations = {
        state: Allocation(
            {
                instruments[symbol]: weight
                for symbol, weight in weights.items()
                if weight > 0.0
            }
        )
        for state, weights in STATE_WEIGHTS.items()
    }
    config = execution_config or ExecutionConfig()
    level_dates = cast(pd.DatetimeIndex, levels.index)
    initial_signal_date = level_dates[0]
    periodic_signal_dates = _rebalance_signal_dates(level_dates, rebalance_frequency)

    results: dict[str, BacktestResult] = {
        "B1_WORLD_X1": run_backtest(
            levels,
            {initial_signal_date: Allocation({instruments[WORLD_X1]: 1.0})},
            initial_cash,
            config,
        ),
        "B2_WORLD_X2": run_backtest(
            levels,
            {initial_signal_date: Allocation({instruments[WORLD_X2]: 1.0})},
            initial_cash,
            config,
        ),
    }
    for state, allocation in state_allocations.items():
        signals = {initial_signal_date: allocation} | {
            date: allocation for date in periodic_signal_dates
        }
        results[f"B3_STATIC_{state}"] = run_backtest(
            levels, signals, initial_cash, config
        )
    return WorldBenchmarkSet(results=results, total_return_levels=levels)


def _rebalance_signal_dates(
    index: pd.DatetimeIndex, frequency: RebalanceFrequency
) -> pd.DatetimeIndex:
    if frequency not in {"weekly", "biweekly", "monthly", "quarterly"}:
        raise ValueError(
            "rebalance_frequency must be weekly, biweekly, monthly, or quarterly"
        )
    period_rule = {
        "weekly": "W-FRI",
        "biweekly": "W-FRI",
        "monthly": "ME",
        "quarterly": "QE",
    }[frequency]
    period_ends = pd.Series(index, index=index).resample(period_rule).last().dropna()
    dates = pd.DatetimeIndex(period_ends.to_numpy())
    if frequency == "biweekly":
        dates = dates[::2]
    return dates[(dates != index[0]) & (dates != index[-1])]


def _validated_levels(
    world_x1: pd.Series[float], world_x2: pd.Series[float], reserve: pd.Series[float]
) -> pd.DataFrame:
    levels = pd.concat(
        {WORLD_X1: world_x1, WORLD_X2: world_x2, USD_TBILL_3M: reserve}, axis=1
    )
    _validate_calendar(cast(pd.DatetimeIndex, levels.index))
    if len(levels) < 2 or levels.isna().any().any():
        raise ValueError("all benchmark levels must be complete on one common calendar")
    values = levels.to_numpy(dtype=float)
    if not np.isfinite(values).all() or (values <= 0.0).any():
        raise ValueError("benchmark levels must be finite and strictly positive")
    return levels.astype(float)


def _validate_calendar(calendar: pd.DatetimeIndex) -> None:
    if not isinstance(calendar, pd.DatetimeIndex):
        raise TypeError("calendar must be a DatetimeIndex")
    if (
        len(calendar) < 2
        or not calendar.is_monotonic_increasing
        or not calendar.is_unique
    ):
        raise ValueError("calendar must contain at least two unique increasing dates")


def _align_discount_rates_asof(
    calendar: pd.DatetimeIndex, rate_observations: pd.Series[float]
) -> pd.Series[float]:
    """As-of align T-Bill discount rates, which may legitimately be negative."""
    if not isinstance(rate_observations.index, pd.DatetimeIndex):
        raise TypeError("discount_rates_percent must have a DatetimeIndex")
    rates = rate_observations.astype(float)
    if (
        rates.empty
        or rates.isna().any()
        or not rates.index.is_unique
        or not rates.index.is_monotonic_increasing
    ):
        raise ValueError("discount_rates_percent must be complete and increasing")
    if not np.isfinite(rates.to_numpy()).all():
        raise ValueError("discount_rates_percent must be finite")
    aligned = rates.reindex(rates.index.union(calendar)).sort_index().ffill()
    result = aligned.reindex(calendar)
    if result.isna().any():
        raise ValueError("discount_rates_percent must start on or before calendar")
    return result
