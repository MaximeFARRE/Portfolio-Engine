"""Discrete D/M/O/A signals for the USD World x1/x2 research universe."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, cast

import numpy as np
import pandas as pd

StrategyFamily = Literal["S01", "S02", "S03", "S04"]


@dataclass(frozen=True, slots=True)
class WorldStateConfig:
    """One candidate rule mapping observable World data to D/M/O/A."""

    family: StrategyFamily
    primary_window: int
    threshold: float
    secondary_window: int | None = None
    lower_threshold: float | None = None

    @property
    def key(self) -> str:
        secondary = "" if self.secondary_window is None else f"_{self.secondary_window}"
        lower = "" if self.lower_threshold is None else f"_lower{self.lower_threshold:g}"
        return f"{self.family}_{self.primary_window}{secondary}_{self.threshold:g}{lower}"


def default_world_state_candidates() -> tuple[WorldStateConfig, ...]:
    """Return the frozen 45-candidate first-pass grid from the protocol."""
    candidates: list[WorldStateConfig] = []
    for window in (100, 150, 200, 250):
        for distance in (0.0, 0.02, 0.05):
            candidates.append(WorldStateConfig("S01", window, distance))
    for window in (63, 126, 252):
        for threshold in (0.0, 0.05, 0.10):
            candidates.append(WorldStateConfig("S02", window, threshold))
    for window in (20, 60):
        for target in (0.12, 0.18, 0.25, 0.30):
            candidates.append(WorldStateConfig("S03", window, target))
    for trend_window in (150, 200):
        for volatility_window in (20, 60):
            for threshold in (0.15, 0.20, 0.25, 0.30):
                candidates.append(
                    WorldStateConfig(
                        "S04", trend_window, threshold, volatility_window
                    )
                )
    return tuple(candidates)


def calculate_world_state_features(world_levels: pd.Series[float]) -> pd.DataFrame:
    """Calculate only trailing features required by the frozen candidate grid."""
    if not isinstance(world_levels.index, pd.DatetimeIndex):
        raise TypeError("world_levels must have a DatetimeIndex")
    world = world_levels.astype(float)
    if world.isna().any() or (world <= 0.0).any():
        raise ValueError("world_levels must be complete and strictly positive")
    features = pd.DataFrame(index=world.index)
    returns = world.pct_change()
    for window in (100, 150, 200, 250):
        features[f"sma_{window}"] = world.rolling(window).mean()
    for window in (63, 126, 252):
        features[f"momentum_{window}"] = world.pct_change(window)
    for window in (20, 60):
        features[f"volatility_{window}"] = (
            returns.rolling(window).std(ddof=1) * np.sqrt(252.0)
        )
    return features


def state_for_date(
    config: WorldStateConfig,
    timestamp: pd.Timestamp,
    world_levels: pd.Series[float],
    features: pd.DataFrame,
) -> str | None:
    """Return a state using data at or before ``timestamp``, or None in warm-up."""
    if config.family == "S01":
        average = _scalar(features.at[timestamp, f"sma_{config.primary_window}"])
        if pd.isna(average):
            return None
        distance = float(_scalar(world_levels.at[timestamp]) / average - 1.0)
        if distance > config.threshold:
            return "A"
        if distance > 0.0:
            return "O"
        return "M" if distance > -config.threshold else "D"
    if config.family == "S02":
        momentum = _scalar(
            features.at[timestamp, f"momentum_{config.primary_window}"]
        )
        if pd.isna(momentum):
            return None
        if momentum > config.threshold:
            return "A"
        if momentum > 0.0:
            return "O"
        lower = -config.threshold if config.lower_threshold is None else config.lower_threshold
        return "M" if momentum > lower else "D"
    if config.family == "S03":
        volatility = _scalar(
            features.at[timestamp, f"volatility_{config.primary_window}"]
        )
        if pd.isna(volatility) or volatility <= 0.0:
            return None
        target_exposure = float(np.clip(config.threshold / volatility, 0.70, 2.00))
        exposures = {"D": 0.70, "M": 1.10, "O": 1.40, "A": 2.00}
        return min(exposures, key=lambda state: abs(exposures[state] - target_exposure))
    if config.secondary_window is None:
        raise ValueError("S04 requires a secondary volatility window")
    average = _scalar(features.at[timestamp, f"sma_{config.primary_window}"])
    volatility = _scalar(
        features.at[timestamp, f"volatility_{config.secondary_window}"]
    )
    if pd.isna(average) or pd.isna(volatility):
        return None
    positive_trend = _scalar(world_levels.at[timestamp]) > average
    low_volatility = volatility < config.threshold
    if positive_trend:
        return "A" if low_volatility else "O"
    return "M" if low_volatility else "D"


def _scalar(value: object) -> float:
    return float(cast(float, value))
