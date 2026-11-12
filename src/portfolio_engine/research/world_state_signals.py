"""Scheduled portfolio signals for World state strategies."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal, cast

import pandas as pd

from portfolio_engine.core import Instrument
from portfolio_engine.portfolio import Allocation
from portfolio_engine.research.world_state_strategies import (
    WorldStateConfig,
    state_for_date,
)
from portfolio_engine.research.world_x1_x2_benchmarks import STATE_WEIGHTS


def build_state_signals(
    levels: pd.DataFrame,
    features: pd.DataFrame,
    config: WorldStateConfig,
    start: pd.Timestamp,
    end: pd.Timestamp,
    *,
    frequency: Literal["daily", "weekly", "monthly"] = "weekly",
    changes_only: bool = False,
) -> dict[pd.Timestamp, Allocation]:
    """Build close signals for execution on the next available observation.

    Weekly and monthly decisions use the last available observation in each
    period. With changes_only, unchanged states do not generate new orders.
    """
    dates = cast(pd.DatetimeIndex, levels.index)
    if frequency == "daily":
        signal_dates = dates
    elif frequency in ("weekly", "monthly"):
        periods = dates.to_period("W-FRI" if frequency == "weekly" else "M")
        signal_dates = dates[~periods.duplicated(keep="last")]
    else:
        raise ValueError(f"unsupported signal frequency: {frequency}")
    instruments = {symbol: Instrument(symbol, "USD") for symbol in levels.columns}
    allocations: Mapping[str, Allocation] = {
        state: Allocation(
            {
                instruments[symbol]: weight
                for symbol, weight in weights.items()
                if weight
            }
        )
        for state, weights in STATE_WEIGHTS.items()
    }
    signals: dict[pd.Timestamp, Allocation] = {}
    world = levels["WORLD_X1"]
    selected_dates = signal_dates[(signal_dates >= start) & (signal_dates <= end)]
    previous_state: str | None = None
    for timestamp in selected_dates:
        state = state_for_date(config, timestamp, world, features)
        if state is not None and (not changes_only or state != previous_state):
            signals[timestamp] = allocations[state]
        if state is not None:
            previous_state = state
    return signals
