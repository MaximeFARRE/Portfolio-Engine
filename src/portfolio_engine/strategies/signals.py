"""Systematic alpha and trend signals for quantitative portfolio strategies."""

from __future__ import annotations

from typing import Any, Literal

import pandas as pd

SignalType = Literal[
    "none",
    "sma_trend",
    "sma_crossover",
    "time_series_momentum",
    "cross_sectional_momentum",
]


def compute_sma_trend_signal(
    prices: pd.DataFrame,
    lookback: int = 200,
) -> pd.DataFrame:
    """Compute moving average trend filter (Price > SMA(lookback)).

    At each timestamp t, returns 1.0 if Price(t) > SMA(lookback, t), else 0.0.
    Uses strictly point-in-time historical prices with zero look-ahead bias.
    """
    if lookback < 2:
        raise ValueError("lookback must be at least 2 periods")
    if prices.empty:
        return pd.DataFrame(index=prices.index, columns=prices.columns, dtype=float)

    sma = prices.rolling(window=lookback, min_periods=lookback).mean()
    signal = (prices > sma).astype(float)
    # Periods before lookback are set to 0.0 (or NaN if incomplete)
    signal[sma.isna()] = 0.0
    return signal


def compute_sma_crossover_signal(
    prices: pd.DataFrame,
    fast_lookback: int = 50,
    slow_lookback: int = 200,
) -> pd.DataFrame:
    """Compute Golden Cross moving average crossover signal (Fast SMA > Slow SMA).

    At each timestamp t, returns 1.0 if SMA_fast(t) > SMA_slow(t), else 0.0.
    """
    if fast_lookback >= slow_lookback:
        raise ValueError(
            f"fast_lookback ({fast_lookback}) must be strictly less than "
            f"slow_lookback ({slow_lookback})"
        )
    if fast_lookback < 2:
        raise ValueError("fast_lookback must be at least 2 periods")
    if prices.empty:
        return pd.DataFrame(index=prices.index, columns=prices.columns, dtype=float)

    sma_fast = prices.rolling(window=fast_lookback, min_periods=fast_lookback).mean()
    sma_slow = prices.rolling(window=slow_lookback, min_periods=slow_lookback).mean()
    signal = (sma_fast > sma_slow).astype(float)
    signal[sma_slow.isna()] = 0.0
    return signal


def compute_time_series_momentum_signal(
    prices: pd.DataFrame,
    lookback: int = 252,
    threshold: float = 0.0,
) -> pd.DataFrame:
    """Compute Absolute (Time-Series) Momentum signal: Return(t-L -> t) > threshold.

    Returns 1.0 if cumulative return over lookback window > threshold, else 0.0.
    """
    if lookback < 2:
        raise ValueError("lookback must be at least 2 periods")
    if prices.empty:
        return pd.DataFrame(index=prices.index, columns=prices.columns, dtype=float)

    past_prices = prices.shift(lookback)
    returns = (prices - past_prices) / past_prices
    signal = (returns > threshold).astype(float)
    signal[past_prices.isna()] = 0.0
    return signal


def compute_cross_sectional_momentum_signal(
    prices: pd.DataFrame,
    lookback: int = 252,
    skip_recent: int = 21,
    top_k: int = 3,
) -> pd.DataFrame:
    """Compute Relative (Cross-Sectional) Momentum ranking top_k assets.

    Measures total return from t - lookback to t - skip_recent (to avoid short-term
    1-month reversal effects). Ranks assets cross-sectionally and assigns 1.0 to
    the top_k momentum assets, 0.0 to the rest.
    """
    if lookback <= skip_recent:
        raise ValueError(
            f"lookback ({lookback}) must be strictly greater than "
            f"skip_recent ({skip_recent})"
        )
    if top_k < 1:
        raise ValueError("top_k must be at least 1")
    if prices.empty:
        return pd.DataFrame(index=prices.index, columns=prices.columns, dtype=float)

    p_end = prices.shift(skip_recent) if skip_recent > 0 else prices
    p_start = prices.shift(lookback)
    returns = (p_end - p_start) / p_start

    signal = pd.DataFrame(0.0, index=prices.index, columns=prices.columns)

    for dt, row in returns.iterrows():
        valid_row = row.dropna()
        if len(valid_row) >= top_k:
            ranked = valid_row.nlargest(top_k).index
            signal.loc[dt, ranked] = 1.0
        elif len(valid_row) > 0:
            signal.loc[dt, valid_row.index] = 1.0

    return signal


def evaluate_signal_point_in_time(
    signal_type: str,
    prices_history: pd.DataFrame,
    parameters: dict[str, Any] | None = None,
) -> pd.Series[float]:
    """Evaluate point-in-time signal vector at the latest timestamp of prices_history.

    Returns a Series of weights/multipliers in [0.0, 1.0] for each asset.
    """
    params = parameters or {}
    st = signal_type.strip().lower()
    assets = list(prices_history.columns)

    if st in ("none", "none_signal", ""):
        return pd.Series(1.0, index=assets, dtype=float)

    if st == "sma_trend":
        lb = int(params.get("lookback", 200))
        sig_df = compute_sma_trend_signal(prices_history, lookback=lb)
        return sig_df.iloc[-1] if not sig_df.empty else pd.Series(1.0, index=assets)

    if st == "sma_crossover":
        fast_lb = int(params.get("fast_lookback", 50))
        slow_lb = int(params.get("slow_lookback", 200))
        sig_df = compute_sma_crossover_signal(
            prices_history, fast_lookback=fast_lb, slow_lookback=slow_lb
        )
        return sig_df.iloc[-1] if not sig_df.empty else pd.Series(1.0, index=assets)

    if st in ("time_series_momentum", "ts_momentum", "absolute_momentum"):
        lb = int(params.get("lookback", 252))
        thresh = float(params.get("threshold", 0.0))
        sig_df = compute_time_series_momentum_signal(
            prices_history, lookback=lb, threshold=thresh
        )
        return sig_df.iloc[-1] if not sig_df.empty else pd.Series(1.0, index=assets)

    if st in ("cross_sectional_momentum", "cs_momentum", "relative_momentum"):
        lb = int(params.get("lookback", 252))
        skip = int(params.get("skip_recent", 21))
        top_k = int(params.get("top_k", max(1, len(assets) // 2)))
        sig_df = compute_cross_sectional_momentum_signal(
            prices_history, lookback=lb, skip_recent=skip, top_k=top_k
        )
        return sig_df.iloc[-1] if not sig_df.empty else pd.Series(1.0, index=assets)

    raise ValueError(f"Unknown signal type: '{signal_type}'")
