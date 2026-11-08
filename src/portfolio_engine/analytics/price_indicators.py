"""Point-in-time local indicators derived from qualified price levels."""

from __future__ import annotations

import numpy as np
import pandas as pd

from portfolio_engine.analytics.returns import simple_returns

_RETURN_WINDOWS = (1, 5, 20, 60, 126, 252)
_SMA_WINDOWS = (20, 50, 100, 200)
_MOMENTUM_WINDOWS = (21, 63, 126, 252)
_VOLATILITY_WINDOWS = (10, 20, 60, 126)
_ZSCORE_WINDOWS = (60, 120)
_TRADING_DAYS_PER_YEAR = 252.0


def calculate_price_indicators(
    prices: pd.Series[float] | pd.Series[int],
    world_prices: pd.Series[float] | pd.Series[int] | None = None,
) -> pd.DataFrame:
    """Calculate trailing P0 price indicators without filling observations.

    ``prices`` and, when supplied, ``world_prices`` must contain only levels
    available at each timestamp. Every output at ``t`` uses that observation
    and earlier observations only. Windows count supplied trading observations;
    missing levels make the affected result unavailable.

    The returned frame contains 25 asset-only columns and four relative World
    momentum columns when ``world_prices`` is supplied. Relative momentum is
    the excess gross return ``(1 + r_asset) / (1 + r_world) - 1`` over a
    common, unfilled calendar.
    """
    asset_returns = simple_returns(prices)
    if asset_returns.empty:
        raise ValueError("prices must not be empty")
    indicators = pd.DataFrame(index=prices.index, dtype=float)

    for window in _RETURN_WINDOWS:
        indicators[f"return_{window}d"] = _trailing_return(prices, window)

    for window in _SMA_WINDOWS:
        indicators[f"sma_{window}d"] = prices.rolling(
            window=window, min_periods=window
        ).mean()

    for window in (50, 200):
        sma = indicators[f"sma_{window}d"]
        indicators[f"distance_sma_{window}d"] = prices / sma - 1.0

    for window in _MOMENTUM_WINDOWS:
        indicators[f"absolute_momentum_{window}d"] = _trailing_return(
            prices, window
        )

    for window in _VOLATILITY_WINDOWS:
        indicators[f"realized_volatility_{window}d"] = (
            asset_returns.rolling(window=window, min_periods=window).std(ddof=1)
            * np.sqrt(_TRADING_DAYS_PER_YEAR)
        )

    indicators["rsi_14d"] = _wilder_rsi(asset_returns, period=14)

    for window in _ZSCORE_WINDOWS:
        rolling_prices = prices.rolling(window=window, min_periods=window)
        standard_deviation = rolling_prices.std(ddof=1).replace(0.0, np.nan)
        indicators[f"zscore_{window}d"] = (
            prices - rolling_prices.mean()
        ) / standard_deviation

    indicators["drawdown_ath"] = prices / prices.cummax() - 1.0
    rolling_high = prices.rolling(window=252, min_periods=252).max()
    indicators["drawdown_252d"] = prices / rolling_high - 1.0

    if world_prices is not None:
        if simple_returns(world_prices).empty:
            raise ValueError("world_prices must not be empty")
        _add_relative_momentum(indicators, prices, world_prices)

    return indicators


def _trailing_return(
    prices: pd.Series[float] | pd.Series[int], window: int
) -> pd.Series[float]:
    return prices / prices.shift(window) - 1.0


def _add_relative_momentum(
    indicators: pd.DataFrame,
    prices: pd.Series[float] | pd.Series[int],
    world_prices: pd.Series[float] | pd.Series[int],
) -> None:
    common_prices = pd.concat(
        [prices, world_prices], axis=1, join="inner"
    )
    common_prices.columns = ["asset", "world"]

    for window in _MOMENTUM_WINDOWS:
        asset_return = _trailing_return(common_prices["asset"], window)
        world_return = _trailing_return(common_prices["world"], window)
        relative_momentum = (1.0 + asset_return) / (1.0 + world_return) - 1.0
        indicators[f"relative_momentum_world_{window}d"] = relative_momentum.reindex(
            indicators.index
        )


def _wilder_rsi(returns: pd.Series[float], period: int) -> pd.Series[float]:
    gains = returns.clip(lower=0.0)
    losses = (-returns.clip(upper=0.0)).astype(float)
    result = pd.Series(np.nan, index=returns.index, dtype=float)

    average_gain: float | None = None
    average_loss: float | None = None
    contiguous_count = 0

    for position, (gain, loss) in enumerate(zip(gains, losses, strict=True)):
        if pd.isna(gain) or pd.isna(loss):
            average_gain = None
            average_loss = None
            contiguous_count = 0
            continue

        contiguous_count += 1
        if contiguous_count < period:
            continue
        if contiguous_count == period:
            start = position - period + 1
            average_gain = float(gains.iloc[start : position + 1].mean())
            average_loss = float(losses.iloc[start : position + 1].mean())
        else:
            assert average_gain is not None
            assert average_loss is not None
            average_gain = (average_gain * (period - 1) + float(gain)) / period
            average_loss = (average_loss * (period - 1) + float(loss)) / period

        result.iloc[position] = _rsi_from_averages(average_gain, average_loss)

    return result


def _rsi_from_averages(average_gain: float, average_loss: float) -> float:
    if average_gain == 0.0 and average_loss == 0.0:
        return float("nan")
    if average_loss == 0.0:
        return 100.0
    if average_gain == 0.0:
        return 0.0
    relative_strength = average_gain / average_loss
    return 100.0 - 100.0 / (1.0 + relative_strength)
