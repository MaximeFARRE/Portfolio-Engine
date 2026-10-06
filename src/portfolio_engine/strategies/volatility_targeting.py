"""Volatility targeting overlay for risk-managed systematic portfolio strategies."""

from __future__ import annotations

import numpy as np
import pandas as pd

from portfolio_engine.analytics.returns import simple_returns
from portfolio_engine.risk.covariance import (
    ewma_covariance,
    ledoit_wolf_covariance,
    sample_covariance,
)


def compute_realized_volatility(
    returns: pd.DataFrame,
    weights: pd.Series[float] | dict[str, float],
    annualization_factor: float = np.sqrt(252.0),
    method: str = "sample",
) -> float:
    """Compute realized annualized portfolio volatility from historical asset returns.

    Args:
        returns: Asset return DataFrame over the rolling estimation window.
        weights: Portfolio asset allocation weights.
        annualization_factor: Sqrt of trading days per year (default sqrt(252)).
        method: Covariance estimator ('sample', 'ewma', 'ledoit_wolf').

    Returns:
        Estimated annualized portfolio volatility.
    """
    if returns.empty or len(returns) < 2:
        return 0.0

    assets = list(returns.columns)
    w_series = (
        weights
        if isinstance(weights, pd.Series)
        else pd.Series(weights).reindex(assets, fill_value=0.0)
    )
    w_arr = w_series.to_numpy(dtype=float)

    if float(np.sum(np.abs(w_arr))) == 0.0:
        return 0.0

    if method == "ewma":
        cov = ewma_covariance(returns)
    elif method == "ledoit_wolf":
        cov = ledoit_wolf_covariance(returns)
    else:
        cov = sample_covariance(returns)

    var = float(w_arr @ cov.to_numpy(dtype=float) @ w_arr)
    if var <= 0.0 or not np.isfinite(var):
        return 0.0

    return float(np.sqrt(var) * annualization_factor)


def apply_volatility_targeting(
    target_weights: pd.Series[float] | dict[str, float],
    prices_history: pd.DataFrame,
    target_volatility: float = 0.10,
    lookback_periods: int = 21,
    max_leverage: float = 1.0,
    volatility_estimator: str = "sample",
    trading_days: int = 252,
) -> tuple[dict[str, float], float]:
    """Scale portfolio weights to maintain constant target annualized volatility.

    If realized volatility exceeds target, weights are scaled down and capital is
    allocated to cash (deleveraging / de-risking).

    Returns:
        tuple (adjusted_weights_dict, scaling_factor)
    """
    if target_volatility <= 0.0:
        raise ValueError("target_volatility must be strictly positive")
    if lookback_periods < 2:
        raise ValueError("lookback_periods must be at least 2")
    if max_leverage <= 0.0:
        raise ValueError("max_leverage must be strictly positive")

    assets = list(prices_history.columns)
    clean_weights = {
        sym: float(target_weights.get(sym, 0.0))
        for sym in assets
        if float(target_weights.get(sym, 0.0)) > 0.0
    }

    tot_w = sum(clean_weights.values())
    if tot_w <= 0.0 or prices_history.empty:
        return clean_weights, 1.0

    # Compute historical returns over lookback
    recent_prices = prices_history.tail(lookback_periods + 1)
    returns = pd.DataFrame(
        {col: simple_returns(recent_prices[col]) for col in recent_prices.columns},
        index=recent_prices.index,
    ).dropna()

    if len(returns) < 2:
        return clean_weights, 1.0

    realized_vol = compute_realized_volatility(
        returns=returns,
        weights=clean_weights,
        annualization_factor=float(np.sqrt(trading_days)),
        method=volatility_estimator,
    )

    if realized_vol <= 1e-6:
        # Volatility near zero, keep baseline unscaled
        return clean_weights, 1.0

    raw_scale = target_volatility / realized_vol
    scale = float(min(raw_scale, max_leverage))

    scaled_weights = {sym: w * scale for sym, w in clean_weights.items()}
    return scaled_weights, scale
