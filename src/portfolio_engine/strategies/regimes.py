"""Regime-switching overlays and dynamic market condition detection."""

from __future__ import annotations

from typing import Literal

import numpy as np
import pandas as pd

from portfolio_engine.analytics.returns import drawdown_series, simple_returns

RegimeType = Literal["none", "volatility_filter", "drawdown_filter"]


def detect_drawdown_regime(
    prices: pd.DataFrame | pd.Series[float],
    drawdown_threshold: float = -0.10,
) -> bool:
    """Detect if market asset is in severe drawdown regime (drawdown < threshold).

    At point-in-time t, computes drawdown from historical peak.
    Returns True if current drawdown is strictly worse than drawdown_threshold.
    """
    if prices.empty or len(prices) < 2:
        return False

    series = prices.iloc[:, 0] if isinstance(prices, pd.DataFrame) else prices
    dd = drawdown_series(series)
    if dd.empty:
        return False
    current_dd = float(dd.iloc[-1])
    return current_dd < drawdown_threshold


def detect_volatility_regime(
    prices: pd.DataFrame | pd.Series[float],
    lookback_window: int = 21,
    annualized_vol_threshold: float = 0.25,
    trading_days: int = 252,
) -> bool:
    """Detect if reference asset is in a high-volatility regime.

    At point-in-time t, calculates rolling annualized sample volatility.
    Returns True if annualized volatility exceeds annualized_vol_threshold.
    """
    if prices.empty or len(prices) < lookback_window:
        return False

    series = prices.iloc[:, 0] if isinstance(prices, pd.DataFrame) else prices
    returns = simple_returns(series).tail(lookback_window).dropna()
    if len(returns) < 2:
        return False

    vol = float(returns.std(ddof=1) * np.sqrt(trading_days))
    return vol > annualized_vol_threshold


def apply_regime_overlay(
    target_weights: dict[str, float],
    is_defensive_regime: bool,
    defensive_deleveraging_factor: float = 0.50,
) -> dict[str, float]:
    """Apply regime risk reduction overlay.

    If is_defensive_regime is True, risky asset weights are scaled by
    (1 - defensive_deleveraging_factor), allocating remainder to cash.
    """
    if not is_defensive_regime or defensive_deleveraging_factor <= 0.0:
        return dict(target_weights)

    scale = max(0.0, 1.0 - defensive_deleveraging_factor)
    return {sym: w * scale for sym, w in target_weights.items()}
