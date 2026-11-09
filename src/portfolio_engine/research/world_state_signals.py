"""Scheduled portfolio signals for World state strategies."""

from __future__ import annotations

from collections.abc import Mapping
from typing import cast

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
) -> dict[pd.Timestamp, Allocation]:
    """Build Friday-close signals; the shared engine executes next observation."""
    dates = cast(pd.DatetimeIndex, levels.index)
    weekly = pd.Series(dates, index=dates).resample("W-FRI").last().dropna()
    signal_dates = pd.DatetimeIndex(weekly.to_numpy())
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
    for timestamp in selected_dates:
        state = state_for_date(config, timestamp, world, features)
        if state is not None:
            signals[timestamp] = allocations[state]
    return signals
