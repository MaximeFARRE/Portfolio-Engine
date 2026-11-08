"""Indicators requiring OHLC bars coherent with a total-return close."""

from __future__ import annotations

import numpy as np
import pandas as pd


def calculate_adjusted_ohlc_indicators(
    adjusted_ohlc: pd.DataFrame, *, period: int = 14
) -> pd.DataFrame:
    """Calculate Wilder ADX and ATR percentage from coherent adjusted OHLC."""
    _validate_ohlc(adjusted_ohlc, period)
    ohlc = adjusted_ohlc.loc[:, ["open", "high", "low", "close"]].astype(float)
    high = ohlc["high"]
    low = ohlc["low"]
    close = ohlc["close"]

    previous_close = close.shift(1)
    true_range = (high - low).copy()
    valid_after_first = (
        high.notna() & low.notna() & close.notna() & previous_close.notna()
    )
    range_candidates = pd.concat(
        [high - low, (high - previous_close).abs(), (low - previous_close).abs()],
        axis=1,
    )
    true_range.loc[valid_after_first] = range_candidates.loc[valid_after_first].max(
        axis=1
    )
    true_range.loc[~(high.notna() & low.notna() & close.notna())] = np.nan

    upward_move = high.diff()
    downward_move = -low.diff()
    valid_directional = upward_move.notna() & downward_move.notna()
    plus_dm = pd.Series(np.nan, index=ohlc.index, dtype=float)
    minus_dm = pd.Series(np.nan, index=ohlc.index, dtype=float)
    plus_dm.loc[valid_directional] = np.where(
        (upward_move.loc[valid_directional] > downward_move.loc[valid_directional])
        & (upward_move.loc[valid_directional] > 0.0),
        upward_move.loc[valid_directional],
        0.0,
    )
    minus_dm.loc[valid_directional] = np.where(
        (downward_move.loc[valid_directional] > upward_move.loc[valid_directional])
        & (downward_move.loc[valid_directional] > 0.0),
        downward_move.loc[valid_directional],
        0.0,
    )
    if not ohlc.empty and true_range.iloc[0] == true_range.iloc[0]:
        plus_dm.iloc[0] = 0.0
        minus_dm.iloc[0] = 0.0

    atr = _wilder_average(true_range, period)
    smoothed_plus_dm = _wilder_average(plus_dm, period)
    smoothed_minus_dm = _wilder_average(minus_dm, period)
    plus_di = 100.0 * smoothed_plus_dm / atr.replace(0.0, np.nan)
    minus_di = 100.0 * smoothed_minus_dm / atr.replace(0.0, np.nan)
    dx = 100.0 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0.0, np.nan)

    result = pd.DataFrame(index=ohlc.index, dtype=float)
    result[f"atr_pct_{period}d"] = atr / close.replace(0.0, np.nan)
    result[f"adx_{period}d"] = _wilder_average(dx, period)
    return result.replace([np.inf, -np.inf], np.nan)


def _wilder_average(values: pd.Series[float], period: int) -> pd.Series[float]:
    result = pd.Series(np.nan, index=values.index, dtype=float)
    observations: list[float] = []
    average: float | None = None

    for position, value in enumerate(values):
        if pd.isna(value):
            observations = []
            average = None
            continue
        observations.append(float(value))
        if len(observations) < period:
            continue
        if len(observations) == period:
            average = float(np.mean(observations))
        else:
            assert average is not None
            average = (average * (period - 1) + float(value)) / period
        result.iloc[position] = average
    return result


def _validate_ohlc(ohlc: pd.DataFrame, period: int) -> None:
    required_columns = {"open", "high", "low", "close"}
    if period < 2:
        raise ValueError("period must be at least 2")
    if ohlc.empty or not required_columns.issubset(ohlc.columns):
        raise ValueError("adjusted_ohlc must contain non-empty open, high, low and close")
    observed = ohlc.loc[:, ["open", "high", "low", "close"]].dropna()
    if observed.empty or (observed["high"] < observed["low"]).any():
        raise ValueError("adjusted_ohlc must have high greater than or equal to low")
    if (observed <= 0.0).any().any() or not np.isfinite(observed.to_numpy()).all():
        raise ValueError("adjusted_ohlc observations must be finite and positive")
