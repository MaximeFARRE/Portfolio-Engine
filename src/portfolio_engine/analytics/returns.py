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


@overload
def cagr(wealth: pd.Series[float], days_per_year: float = 365.0) -> float: ...


@overload
def cagr(wealth: pd.Series[int], days_per_year: float = 365.0) -> float: ...


def cagr(
    wealth: pd.Series[float] | pd.Series[int], days_per_year: float = 365.0
) -> float:
    r"""Calculate compound annual growth rate from wealth values.

    Given positive wealth values :math:`W_0` and :math:`W_T`, CAGR is
    :math:`(W_T / W_0)^{1/Y} - 1`, where :math:`Y` is the elapsed time in
    years between their timestamps. A year contains ``days_per_year`` days,
    so this calculation uses actual elapsed time rather than observation count.

    Args:
        wealth: Positive, finite wealth or index values with at least two
            timestamps. Missing values are rejected; no value is filled or
            skipped when selecting the observation period.
        days_per_year: Day-count convention used to convert elapsed time into
            years. The default is 365.0 and must be set explicitly when a
            different convention is required.

    Returns:
        The geometrically compounded annual return.

    Raises:
        TypeError: If ``wealth`` is not a numeric Series with a DatetimeIndex.
        ValueError: If values are invalid, missing, insufficient, or span no
            positive elapsed time; or if ``days_per_year`` is not positive and
            finite.
    """
    _validate_timestamped_numeric_series(wealth, "wealth")
    _validate_prices(wealth)
    _validate_positive_finite(days_per_year, "days_per_year")

    if wealth.isna().any():
        raise ValueError("wealth must not contain missing values")
    if len(wealth) < 2:
        raise ValueError("wealth must contain at least two observations")

    elapsed_seconds = float((wealth.index[-1] - wealth.index[0]).total_seconds())
    if elapsed_seconds <= 0.0:
        raise ValueError("wealth observations must span positive elapsed time")

    years = elapsed_seconds / (86_400.0 * days_per_year)
    start_value = float(wealth.iloc[0])
    end_value = float(wealth.iloc[-1])
    return float((end_value / start_value) ** (1.0 / years) - 1.0)


def annualized_arithmetic_return(
    returns: pd.Series[float], periods_per_year: float = 252.0
) -> float:
    r"""Calculate the arithmetic annualized return of periodic simple returns.

    For periodic simple returns :math:`r`, the arithmetic annualized return is
    :math:`\bar{r} \times N`, where :math:`N` is ``periods_per_year``. This is
    not CAGR: it does not compound returns and must not be substituted for a
    geometrically annualized result.

    Args:
        returns: Finite, complete simple returns sampled at a known regular
            period. Missing values are rejected rather than silently omitted.
        periods_per_year: Number of return periods represented by one year.
            The default 252.0 is a configurable trading-day convention; set it
            explicitly for weekly, monthly, or other periodic data.

    Returns:
        The arithmetic mean return multiplied by ``periods_per_year``.

    Raises:
        TypeError: If ``returns`` is not a numeric Series with a DatetimeIndex.
        ValueError: If returns are missing, invalid, or empty; or if
            ``periods_per_year`` is not positive and finite.
    """
    _validate_timestamped_numeric_series(returns, "returns")
    _validate_positive_finite(periods_per_year, "periods_per_year")

    if returns.isna().any():
        raise ValueError("returns must not contain missing values")
    if returns.empty:
        raise ValueError("returns must not be empty")
    if (returns.to_numpy(dtype=float) < -1.0).any():
        raise ValueError("returns must not be less than -100%")

    return float(returns.mean()) * periods_per_year


def annualized_volatility(
    returns: pd.Series[float], periods_per_year: float = 252.0
) -> float:
    """Calculate sample volatility annualized from periodic simple returns.

    The calculation is ``std(returns, ddof=1) * sqrt(periods_per_year)``.
    It therefore requires at least two complete return observations.
    """
    _validate_complete_simple_returns(returns)
    _validate_positive_finite(periods_per_year, "periods_per_year")
    if len(returns) < 2:
        raise ValueError("returns must contain at least two observations")

    return float(returns.std(ddof=1)) * float(np.sqrt(periods_per_year))


def drawdown_series(returns: pd.Series[float]) -> pd.Series[float]:
    """Calculate drawdowns from periodic simple returns.

    Initial wealth of 1.0 is included in the running peak before the first
    investable return. Drawdown at time ``t`` is current compounded wealth
    divided by its running peak, minus one. A drawdown is consequently always
    in ``[-1, 0]``.
    """
    _validate_complete_simple_returns(returns)

    wealth = (1.0 + returns).cumprod()
    running_peak = wealth.cummax().clip(lower=1.0)
    return wealth / running_peak - 1.0


def maximum_drawdown(returns: pd.Series[float]) -> float:
    """Return the most negative drawdown of periodic simple returns."""
    return float(drawdown_series(returns).min())


def sharpe_ratio(
    returns: pd.Series[float],
    periods_per_year: float = 252.0,
    annual_risk_free_rate: float = 0.0,
) -> float:
    """Calculate the annualized Sharpe ratio using sample volatility.

    ``annual_risk_free_rate`` is a scalar effective annual simple rate. It is
    converted to a per-period rate by geometric compounding before excess
    returns are calculated. A zero volatility excess-return series has no
    defined Sharpe ratio and raises ``ValueError``.
    """
    excess_returns = _excess_returns(returns, periods_per_year, annual_risk_free_rate)
    volatility = float(excess_returns.std(ddof=1))
    if volatility == 0.0:
        raise ValueError("Sharpe ratio is undefined for zero volatility")

    return float(excess_returns.mean()) / volatility * float(np.sqrt(periods_per_year))


def sortino_ratio(
    returns: pd.Series[float],
    periods_per_year: float = 252.0,
    annual_risk_free_rate: float = 0.0,
) -> float:
    """Calculate annualized Sortino ratio with all-period downside deviation.

    Downside deviation is ``sqrt(mean(min(excess_return, 0)^2))`` over every
    supplied period. The target is the scalar risk-free rate converted to a
    periodic effective rate. The ratio is undefined when there is no downside
    deviation.
    """
    excess_returns = _excess_returns(returns, periods_per_year, annual_risk_free_rate)
    downside_deviation = float(
        np.sqrt(np.mean(np.minimum(excess_returns.to_numpy(dtype=float), 0.0) ** 2))
    )
    if downside_deviation == 0.0:
        raise ValueError("Sortino ratio is undefined for zero downside deviation")

    return (
        float(excess_returns.mean())
        / downside_deviation
        * float(np.sqrt(periods_per_year))
    )


def calmar_ratio(returns: pd.Series[float], periods_per_year: float = 252.0) -> float:
    """Calculate annualized geometric return divided by absolute max drawdown.

    The annualized return assumes the supplied returns are evenly spaced at
    ``periods_per_year``. Calmar is undefined for a series with no drawdown.
    """
    _validate_complete_simple_returns(returns)
    _validate_positive_finite(periods_per_year, "periods_per_year")

    max_drawdown = maximum_drawdown(returns)
    if max_drawdown == 0.0:
        raise ValueError("Calmar ratio is undefined when maximum drawdown is zero")

    compounded_return = float(np.prod(1.0 + returns.to_numpy(dtype=float)))
    annualized_return = compounded_return ** (periods_per_year / len(returns)) - 1.0
    return float(annualized_return / abs(max_drawdown))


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


def _validate_complete_simple_returns(returns: pd.Series[float]) -> None:
    _validate_timestamped_numeric_series(returns, "returns")
    if returns.empty:
        raise ValueError("returns must not be empty")
    if returns.isna().any():
        raise ValueError("returns must not contain missing values")
    if (returns.to_numpy(dtype=float) < -1.0).any():
        raise ValueError("returns must not be less than -100%")


def _excess_returns(
    returns: pd.Series[float],
    periods_per_year: float,
    annual_risk_free_rate: float,
) -> pd.Series[float]:
    _validate_complete_simple_returns(returns)
    _validate_positive_finite(periods_per_year, "periods_per_year")
    if not np.isfinite(annual_risk_free_rate) or annual_risk_free_rate <= -1.0:
        raise ValueError("annual_risk_free_rate must be finite and greater than -100%")
    if len(returns) < 2:
        raise ValueError("returns must contain at least two observations")

    periodic_risk_free_rate = (1.0 + annual_risk_free_rate) ** (
        1.0 / periods_per_year
    ) - 1.0
    return pd.Series(
        returns.to_numpy(dtype=float) - periodic_risk_free_rate,
        index=returns.index,
        name=returns.name,
        dtype=float,
    )


def _validate_positive_finite(value: float, name: str) -> None:
    if not np.isfinite(value) or value <= 0.0:
        raise ValueError(f"{name} must be positive and finite")
