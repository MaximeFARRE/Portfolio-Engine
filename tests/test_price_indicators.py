"""Tests for point-in-time local price indicators."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pandas.testing as pdt
import pytest

from portfolio_engine.analytics import calculate_price_indicators


def _prices(values: list[float]) -> pd.Series[float]:
    index = pd.date_range("2024-01-02", periods=len(values), freq="B", tz="UTC")
    return pd.Series(values, index=index, dtype=float)


def test_calculate_price_indicators_returns_all_p0_columns() -> None:
    prices = _prices([100.0 + float(i) for i in range(260)])
    world_prices = _prices([200.0 + 0.5 * float(i) for i in range(260)])

    result = calculate_price_indicators(prices, world_prices)

    assert result.columns.tolist() == [
        "return_1d",
        "return_5d",
        "return_20d",
        "return_60d",
        "return_126d",
        "return_252d",
        "sma_20d",
        "sma_50d",
        "sma_100d",
        "sma_150d",
        "sma_200d",
        "sma_250d",
        "distance_sma_50d",
        "distance_sma_150d",
        "distance_sma_200d",
        "distance_sma_250d",
        "absolute_momentum_21d",
        "absolute_momentum_63d",
        "absolute_momentum_126d",
        "absolute_momentum_252d",
        "realized_volatility_10d",
        "realized_volatility_20d",
        "realized_volatility_60d",
        "realized_volatility_126d",
        "efficiency_ratio_20d",
        "efficiency_ratio_60d",
        "rsi_14d",
        "zscore_60d",
        "zscore_120d",
        "drawdown_ath",
        "drawdown_252d",
        "relative_momentum_world_21d",
        "relative_momentum_world_63d",
        "relative_momentum_world_126d",
        "relative_momentum_world_252d",
    ]

    last = result.iloc[-1]
    assert last["return_5d"] == pytest.approx(prices.iloc[-1] / prices.iloc[-6] - 1.0)
    assert last["sma_20d"] == pytest.approx(float(prices.iloc[-20:].mean()))
    assert last["distance_sma_50d"] == pytest.approx(
        prices.iloc[-1] / prices.iloc[-50:].mean() - 1.0
    )
    assert last["absolute_momentum_21d"] == pytest.approx(
        prices.iloc[-1] / prices.iloc[-22] - 1.0
    )
    expected_volatility = prices.pct_change().iloc[-10:].std(ddof=1) * math.sqrt(252)
    assert last["realized_volatility_10d"] == pytest.approx(expected_volatility)
    expected_relative = (
        (prices.iloc[-1] / prices.iloc[-22])
        / (world_prices.iloc[-1] / world_prices.iloc[-22])
        - 1.0
    )
    assert last["relative_momentum_world_21d"] == pytest.approx(expected_relative)
    assert last["drawdown_ath"] == 0.0
    assert last["drawdown_252d"] == 0.0


def test_calculate_price_indicators_uses_wilder_rsi() -> None:
    changes = [
        1.0, 1.0, 1.0, -1.0, -1.0, 1.0, 1.0, -1.0, 1.0, -1.0,
        1.0, 1.0, -1.0, 1.0, -1.0,
    ]
    prices = _prices([100.0, *(100.0 + np.cumsum(changes, dtype=float))])

    result = calculate_price_indicators(prices)

    initial_returns = prices.pct_change().iloc[1:15]
    average_gain = float(initial_returns.clip(lower=0.0).mean())
    average_loss = float((-initial_returns.clip(upper=0.0)).mean())
    initial_rsi = 100.0 - 100.0 / (1.0 + average_gain / average_loss)
    next_return = float(prices.iloc[15] / prices.iloc[14] - 1.0)
    average_gain = (average_gain * 13.0 + max(next_return, 0.0)) / 14.0
    average_loss = (average_loss * 13.0 + max(-next_return, 0.0)) / 14.0
    expected_next_rsi = 100.0 - 100.0 / (1.0 + average_gain / average_loss)
    assert result["rsi_14d"].iloc[13] != result["rsi_14d"].iloc[13]
    assert result["rsi_14d"].iloc[14] == pytest.approx(initial_rsi)
    assert result["rsi_14d"].iloc[15] == pytest.approx(expected_next_rsi)


def test_calculate_price_indicators_does_not_fill_missing_levels_or_calendars() -> None:
    prices = _prices([100.0 + float(i) for i in range(80)])
    prices.iloc[30] = np.nan
    world_prices = _prices([200.0 + float(i) for i in range(80)])
    world_prices = world_prices.drop(world_prices.index[50])

    result = calculate_price_indicators(prices, world_prices)

    assert pd.isna(result["return_1d"].iloc[30])
    assert pd.isna(result["return_1d"].iloc[31])
    assert pd.isna(result["sma_20d"].iloc[30:50]).all()
    assert pd.isna(result["relative_momentum_world_21d"].iloc[50])


def test_calculate_price_indicators_is_invariant_to_future_prices() -> None:
    prices = _prices([100.0 + float(i) for i in range(260)])
    world_prices = _prices([150.0 + 0.25 * float(i) for i in range(260)])
    cut = 220

    full = calculate_price_indicators(prices, world_prices)
    as_of = calculate_price_indicators(
        prices.iloc[: cut + 1], world_prices.iloc[: cut + 1]
    )

    pdt.assert_series_equal(full.iloc[cut], as_of.iloc[-1], check_names=False)


def test_indicators_require_enough_history_and_nonempty_series() -> None:
    prices = _prices([100.0 + float(i) for i in range(251)])

    result = calculate_price_indicators(prices)

    assert pd.isna(result["return_252d"].iloc[-1])
    assert pd.isna(result["drawdown_252d"].iloc[-1])
    assert pd.isna(result["zscore_120d"].iloc[118])
    assert result["zscore_120d"].iloc[119] == pytest.approx(
        (prices.iloc[119] - prices.iloc[:120].mean()) / prices.iloc[:120].std(ddof=1)
    )
    with pytest.raises(ValueError, match="prices must not be empty"):
        calculate_price_indicators(_prices([]))
    with pytest.raises(ValueError, match="world_prices must not be empty"):
        calculate_price_indicators(prices, _prices([]))


def test_calculate_price_indicators_returns_nan_for_constant_rsi_and_zscore() -> None:
    prices = _prices([100.0] * 260)

    result = calculate_price_indicators(prices)

    assert pd.isna(result["rsi_14d"].iloc[-1])
    assert pd.isna(result["zscore_60d"].iloc[-1])
    assert result["realized_volatility_10d"].iloc[-1] == 0.0


def test_long_averages_and_efficiency_ratio() -> None:
    prices = _prices([100.0 + float(i) for i in range(260)])
    result = calculate_price_indicators(prices)
    assert result["sma_250d"].iloc[-1] == pytest.approx(prices.iloc[-250:].mean())
    assert result["distance_sma_250d"].iloc[-1] == pytest.approx(
        prices.iloc[-1] / prices.iloc[-250:].mean() - 1
    )
    assert result["efficiency_ratio_20d"].iloc[-1] == pytest.approx(1.0)
    flat = calculate_price_indicators(_prices([100.0] * 260))
    assert pd.isna(flat["efficiency_ratio_20d"].iloc[-1])
