"""Tests for local P1 indicators derived from the USD price contract."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pandas.testing as pdt
import pytest

from portfolio_engine.analytics import calculate_price_indicators


def _prices(length: int, *, world: bool = False) -> pd.Series[float]:
    index = pd.date_range("2020-01-02", periods=length, freq="B", tz="UTC")
    steps = np.arange(length, dtype=float)
    returns = (
        0.0004 + 0.008 * np.sin(steps / 8.0)
        if not world
        else 0.0002 + 0.006 * np.cos(steps / 11.0)
    )
    return pd.Series(100.0 * np.cumprod(1.0 + returns), index=index)


def test_p1_price_indicators_follow_documented_conventions() -> None:
    prices = _prices(420)
    world = _prices(420, world=True)
    result = calculate_price_indicators(prices, world, include_p1=True)
    last = result.iloc[-1]

    expected_columns = {
        "ema_12d",
        "ema_26d",
        "ema_50d",
        "ema_200d",
        "sma_200_slope_20d",
        "sma_200_slope_60d",
        "momentum_12_1m",
        "ma_cross_50_200",
        "downside_volatility_20d",
        "downside_volatility_60d",
        "volatility_of_volatility_20d",
        "volatility_of_volatility_60d",
        "ewma_volatility_lambda_094",
        "risk_adjusted_momentum_63d",
        "risk_adjusted_momentum_126d",
        "momentum_acceleration_20d",
        "momentum_acceleration_60d",
        "bollinger_zscore_20d",
        "distance_high_252d",
    }
    for window in (60, 120, 252):
        expected_columns.update({
            f"correlation_world_{window}d",
            f"beta_world_{window}d",
        })
    assert expected_columns <= set(result.columns)

    expected_ema = prices.ewm(span=12, adjust=False, min_periods=12).mean().iloc[-1]
    assert last["ema_12d"] == pytest.approx(expected_ema)
    assert last["sma_200_slope_20d"] == pytest.approx(
        result["sma_200d"].iloc[-1] / result["sma_200d"].iloc[-21] - 1.0
    )
    assert last["momentum_12_1m"] == pytest.approx(
        prices.iloc[-22] / prices.iloc[-253] - 1.0
    )
    assert last["ma_cross_50_200"] == pytest.approx(
        result["sma_50d"].iloc[-1] / result["sma_200d"].iloc[-1] - 1.0
    )

    returns = prices.pct_change()
    expected_downside = math.sqrt(
        float(returns.iloc[-20:].clip(upper=0.0).pow(2).mean())
    ) * math.sqrt(252)
    assert last["downside_volatility_20d"] == pytest.approx(expected_downside)
    assert last["volatility_of_volatility_20d"] == pytest.approx(
        result["realized_volatility_20d"].iloc[-20:].std(ddof=1)
    )

    aligned = pd.concat([returns, world.pct_change()], axis=1).iloc[-60:]
    assert last["correlation_world_60d"] == pytest.approx(
        aligned.iloc[:, 0].corr(aligned.iloc[:, 1])
    )
    assert last["beta_world_60d"] == pytest.approx(
        aligned.iloc[:, 0].cov(aligned.iloc[:, 1]) / aligned.iloc[:, 1].var(ddof=1)
    )

    squared = returns.dropna().pow(2).to_numpy()
    ewma_variance = float(squared[:20].mean())
    for value in squared[20:]:
        ewma_variance = 0.94 * ewma_variance + 0.06 * value
    assert last["ewma_volatility_lambda_094"] == pytest.approx(
        math.sqrt(ewma_variance * 252)
    )
    assert last["distance_high_252d"] == last["drawdown_252d"]


def test_p1_price_indicators_are_invariant_to_future_prices() -> None:
    prices = _prices(420)
    world = _prices(420, world=True)
    cut = 320

    full = calculate_price_indicators(prices, world, include_p1=True)
    as_of = calculate_price_indicators(
        prices.iloc[: cut + 1], world.iloc[: cut + 1], include_p1=True
    )

    pdt.assert_series_equal(full.iloc[cut], as_of.iloc[-1])


def test_p1_world_statistics_require_common_calendar_without_fill() -> None:
    prices = _prices(360)
    world = _prices(360, world=True).drop(_prices(360, world=True).index[100])

    result = calculate_price_indicators(prices, world, include_p1=True)

    missing_date = prices.index[100]
    assert pd.isna(result.loc[missing_date, "correlation_world_60d"])
    assert pd.isna(result.loc[missing_date, "beta_world_60d"])


def test_p1_price_indicators_do_not_change_default_p0_output() -> None:
    prices = _prices(260)

    default = calculate_price_indicators(prices)
    with_p1 = calculate_price_indicators(prices, include_p1=True)

    assert set(with_p1.columns) > set(default.columns)
    pdt.assert_frame_equal(default, with_p1.loc[:, default.columns])
