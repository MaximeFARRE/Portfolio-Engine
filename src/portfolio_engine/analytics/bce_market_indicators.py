"""Point-in-time local indicators derived from qualified BCE series."""

from __future__ import annotations

import numpy as np
import pandas as pd

from portfolio_engine.analytics.returns import simple_returns

_FX_RETURN_WINDOWS = (1, 5, 20, 60, 126, 252)
_FX_VOLATILITY_WINDOWS = (20, 60, 126)
_RATE_CHANGE_WINDOWS = (5, 20, 60)
_TRADING_DAYS_PER_YEAR = 252.0


def calculate_bce_market_indicators(
    eur_usd: pd.Series[float] | pd.Series[int],
    estr: pd.Series[float] | pd.Series[int],
    euro_curve_2y: pd.Series[float] | pd.Series[int],
    euro_curve_10y: pd.Series[float] | pd.Series[int],
) -> pd.DataFrame:
    """Calculate P1 FX, €STR and euro-curve indicators without filling data.

    Inputs must already be filtered to their respective point-in-time
    availability. EUR/USD is USD per EUR; rate and curve levels are annual
    percentages. Rate changes are expressed in basis points.
    """
    _validate_nonempty(eur_usd, "eur_usd")
    _validate_nonempty(estr, "estr")
    _validate_nonempty(euro_curve_2y, "euro_curve_2y")
    _validate_nonempty(euro_curve_10y, "euro_curve_10y")

    index = eur_usd.index.union(estr.index).union(euro_curve_2y.index).union(
        euro_curve_10y.index
    ).sort_values()
    indicators = pd.DataFrame(index=index, dtype=float)

    fx_returns = simple_returns(eur_usd)
    for window in _FX_RETURN_WINDOWS:
        indicators[f"eurusd_return_{window}d"] = (
            eur_usd / eur_usd.shift(window) - 1.0
        )
    for window in _FX_VOLATILITY_WINDOWS:
        indicators[f"eurusd_realized_volatility_{window}d"] = (
            fx_returns.rolling(window=window, min_periods=window).std(ddof=1)
            * np.sqrt(_TRADING_DAYS_PER_YEAR)
        )

    indicators["estr_level"] = estr
    for window in _RATE_CHANGE_WINDOWS:
        indicators[f"estr_change_{window}d_bps"] = _basis_point_change(estr, window)

    curve = pd.concat([euro_curve_2y, euro_curve_10y], axis=1, join="inner")
    curve.columns = ["curve_2y", "curve_10y"]
    slope = curve["curve_10y"] - curve["curve_2y"]
    indicators["euro_curve_2y_level"] = curve["curve_2y"]
    indicators["euro_curve_10y_level"] = curve["curve_10y"]
    indicators["euro_curve_10y2y_level"] = slope
    for window in _RATE_CHANGE_WINDOWS:
        indicators[f"euro_curve_2y_change_{window}d_bps"] = _basis_point_change(
            curve["curve_2y"], window
        )
        indicators[f"euro_curve_10y_change_{window}d_bps"] = _basis_point_change(
            curve["curve_10y"], window
        )
        indicators[f"euro_curve_10y2y_change_{window}d_bps"] = _basis_point_change(
            slope, window
        )

    return indicators


def _basis_point_change(levels: pd.Series[float] | pd.Series[int], window: int) -> pd.Series[float]:
    return (levels - levels.shift(window)) * 100.0


def _validate_nonempty(
    series: pd.Series[float] | pd.Series[int], name: str
) -> None:
    if not isinstance(series, pd.Series) or series.empty:
        raise ValueError(f"{name} must not be empty")
