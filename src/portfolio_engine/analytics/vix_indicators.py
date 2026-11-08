"""Point-in-time derivatives of the Cboe VIX closing series."""

from __future__ import annotations

import numpy as np
import pandas as pd

from portfolio_engine.analytics.returns import simple_returns

_TRADING_DAYS_PER_YEAR = 252.0


def calculate_vix_indicators(
    vix: pd.Series[float] | pd.Series[int],
    sp500_prices: pd.Series[float] | pd.Series[int],
) -> pd.DataFrame:
    """Calculate trailing VIX percentiles and VIX-to-S&P-500-RV20.

    VIX values are annualized volatility points. The ratio converts them to a
    decimal before dividing by S&P 500 realized volatility, calculated from
    the previous 20 simple daily returns with ``ddof=1`` and ``sqrt(252)``.
    Both inputs must contain only levels available at their timestamps. Missing
    observations and non-common dates remain unavailable; they are never filled.
    """
    _validate_nonempty(vix, "vix")
    sp500_returns = simple_returns(sp500_prices)
    if sp500_returns.empty:
        raise ValueError("sp500_prices must not be empty")

    indicators = pd.DataFrame(index=vix.index, dtype=float)
    for window in (252, 756):
        indicators[f"vix_percentile_{window}d"] = vix.rolling(
            window=window, min_periods=window
        ).apply(_percentile_of_last, raw=True)

    realized_volatility = (
        sp500_returns.rolling(window=20, min_periods=20).std(ddof=1)
        * np.sqrt(_TRADING_DAYS_PER_YEAR)
    )
    aligned = pd.concat([vix, realized_volatility], axis=1, join="inner")
    aligned.columns = ["vix", "sp500_rv20"]
    ratio = (aligned["vix"] / 100.0) / aligned["sp500_rv20"]
    indicators["vix_to_sp500_rv20"] = ratio.replace([np.inf, -np.inf], np.nan).reindex(
        indicators.index
    )
    return indicators


def calculate_vix_curve_indicators(
    vix: pd.Series[float] | pd.Series[int],
    vix9d: pd.Series[float] | pd.Series[int],
    vix3m: pd.Series[float] | pd.Series[int],
) -> pd.DataFrame:
    """Calculate VIX term-structure ratios only on common closing dates."""
    _validate_nonempty(vix, "vix")
    _validate_nonempty(vix9d, "vix9d")
    _validate_nonempty(vix3m, "vix3m")

    aligned = pd.concat([vix, vix9d, vix3m], axis=1, join="inner")
    aligned.columns = ["vix", "vix9d", "vix3m"]
    ratios = pd.DataFrame(index=aligned.index, dtype=float)
    ratios["vix9d_to_vix"] = (
        aligned["vix9d"] / aligned["vix"].replace(0.0, np.nan)
    )
    ratios["vix_to_vix3m"] = (
        aligned["vix"] / aligned["vix3m"].replace(0.0, np.nan)
    )
    return ratios.replace([np.inf, -np.inf], np.nan)


def _validate_nonempty(series: pd.Series[float] | pd.Series[int], name: str) -> None:
    if simple_returns(series).empty:
        raise ValueError(f"{name} must not be empty")


def _percentile_of_last(window: np.ndarray) -> float:
    return float(np.count_nonzero(window <= window[-1]) / len(window) * 100.0)
