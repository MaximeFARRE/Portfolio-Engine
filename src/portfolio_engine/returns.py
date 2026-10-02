"""Canonical return calculations for supplied timestamped price levels.

This module does not adjust prices or infer total returns. Its outputs are
returns of exactly the supplied levels. Investment-performance callers must
provide an explicitly documented adjusted-price or total-return series when
distributions, splits, or other corporate actions must be reflected.
"""

from __future__ import annotations

from typing import overload

import numpy as np
import pandas as pd


@overload
def simple_returns(prices: pd.Series[float]) -> pd.Series[float]: ...


@overload
def simple_returns(prices: pd.Series[int]) -> pd.Series[float]: ...


def simple_returns(
    prices: pd.Series[float] | pd.Series[int],
) -> pd.Series[float]:
    """Calculate simple returns from prices.

    For an observed price series :math:`P`, the return at time :math:`t` is
    :math:`r_t = P_t / P_{t-1} - 1`. The first result is ``NaN`` because no
    preceding observed price exists. Missing prices propagate to the return at
    that timestamp and its immediately following return; prices are never
    forward-filled.

    Args:
        prices: Positive, finite prices indexed by strictly increasing,
            unique timestamps. ``NaN`` marks a missing observation.

    Returns:
        Simple returns with the same index as ``prices``.

    Raises:
        TypeError: If the input is not a numeric Series with a DatetimeIndex.
        ValueError: If timestamps are not strictly increasing and unique, or
            an observed price is non-finite, zero, or negative.
    """
    _validate_timestamped_numeric_series(prices, "prices")
    _validate_prices(prices)
    return prices / prices.shift(1) - 1.0


@overload
def log_returns(prices: pd.Series[float]) -> pd.Series[float]: ...


@overload
def log_returns(prices: pd.Series[int]) -> pd.Series[float]: ...


def log_returns(prices: pd.Series[float] | pd.Series[int]) -> pd.Series[float]:
    r"""Calculate logarithmic returns from prices.

    For an observed price series :math:`P`, the return at time :math:`t` is
    :math:`\log(r_t + 1) = \log(P_t / P_{t-1})`. The first result is ``NaN``
    because no preceding observed price exists. Missing prices propagate; no
    price is forward-filled.

    Args:
        prices: Positive, finite prices indexed by strictly increasing,
            unique timestamps. ``NaN`` marks a missing observation.

    Returns:
        Logarithmic returns with the same index as ``prices``.

    Raises:
        TypeError: If the input is not a numeric Series with a DatetimeIndex.
        ValueError: If timestamps are not strictly increasing and unique, or
            an observed price is non-finite, zero, or negative.
    """
    _validate_timestamped_numeric_series(prices, "prices")
    _validate_prices(prices)
    return (prices / prices.shift(1)).map(np.log)


def cumulative_returns(returns: pd.Series[float]) -> pd.Series[float]:
    r"""Compound simple returns into cumulative returns.

    Given simple returns :math:`r`, the cumulative return at time :math:`t` is
    :math:`R_t = \prod_{i=1}^{t}(1 + r_i) - 1`. Leading ``NaN`` values, such
    as the first return produced from prices, remain ``NaN``. An interior
    ``NaN`` makes the cumulative return at that timestamp and every later
    timestamp ``NaN`` because the compounded path is incomplete.

    Args:
        returns: Finite simple returns indexed by strictly increasing, unique
            timestamps. ``NaN`` marks a missing return.

    Returns:
        Cumulative simple returns with the same index as ``returns``.

    Raises:
        TypeError: If the input is not a numeric Series with a DatetimeIndex.
        ValueError: If timestamps are not strictly increasing and unique, or
            an observed return is non-finite or less than -100%.
    """
    _validate_timestamped_numeric_series(returns, "returns")
    observed_returns = returns.dropna().to_numpy(dtype=float)
    if (observed_returns < -1.0).any():
        raise ValueError("returns must not be less than -100%")

    cumulative = (1.0 + returns).cumprod(skipna=True) - 1.0
    missing_positions = np.flatnonzero(returns.isna().to_numpy())
    observed_positions = np.flatnonzero(returns.notna().to_numpy())

    if missing_positions.size and observed_positions.size:
        first_observed = observed_positions[0]
        interior_missing = missing_positions[missing_positions > first_observed]
        if interior_missing.size:
            cumulative.iloc[interior_missing[0] :] = np.nan

    return cumulative


def _validate_timestamped_numeric_series(
    series: pd.Series[float] | pd.Series[int], name: str
) -> None:
    if not isinstance(series, pd.Series):
        raise TypeError(f"{name} must be a pandas Series")
    if not isinstance(series.index, pd.DatetimeIndex):
        raise TypeError(f"{name} must have a DatetimeIndex")
    if series.index.hasnans:
        raise ValueError(f"{name} index must not contain NaT")
    if pd.api.types.is_bool_dtype(series.dtype) or not pd.api.types.is_numeric_dtype(
        series.dtype
    ):
        raise TypeError(f"{name} must have a numeric dtype")
    if series.index.has_duplicates or not series.index.is_monotonic_increasing:
        raise ValueError(f"{name} index must be strictly increasing and unique")

    observed_values = series.dropna().to_numpy(dtype=float)
    if not np.isfinite(observed_values).all():
        raise ValueError(f"{name} must not contain infinite values")


def _validate_prices(prices: pd.Series[float] | pd.Series[int]) -> None:
    observed_prices = prices.dropna().to_numpy(dtype=float)
    if (observed_prices <= 0.0).any():
        raise ValueError("prices must be strictly positive")
