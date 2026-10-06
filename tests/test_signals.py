"""Unit tests for systematic trend and momentum signals."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.strategies.signals import (
    compute_cross_sectional_momentum_signal,
    compute_sma_crossover_signal,
    compute_sma_trend_signal,
    compute_time_series_momentum_signal,
    evaluate_signal_point_in_time,
)


@pytest.fixture
def sample_price_history() -> pd.DataFrame:
    """Generate synthetic prices for 3 assets over 300 trading days."""
    dates = pd.date_range(start="2023-01-01", periods=300, freq="B")
    # Asset A: steady upward trend
    p_a = np.linspace(100.0, 200.0, 300)
    # Asset B: steady downward trend
    p_b = np.linspace(200.0, 100.0, 300)
    # Asset C: cyclical / mean reverting
    p_c = 150.0 + 10.0 * np.sin(np.linspace(0, 4 * np.pi, 300))

    return pd.DataFrame({"AAPL": p_a, "TSLA": p_b, "MSFT": p_c}, index=dates)


def test_sma_trend_signal(sample_price_history: pd.DataFrame) -> None:
    """Test Price > SMA(lookback) trend filter."""
    sig = compute_sma_trend_signal(sample_price_history, lookback=50)
    assert isinstance(sig, pd.DataFrame)
    assert set(sig.columns) == {"AAPL", "TSLA", "MSFT"}

    # At the end of period, AAPL (upward) must be 1.0, TSLA (downward) must be 0.0
    assert sig.iloc[-1]["AAPL"] == 1.0
    assert sig.iloc[-1]["TSLA"] == 0.0

    # Incomplete initial window must be 0.0
    assert sig.iloc[10]["AAPL"] == 0.0


def test_sma_crossover_signal(sample_price_history: pd.DataFrame) -> None:
    """Test Fast SMA > Slow SMA crossover filter."""
    sig = compute_sma_crossover_signal(
        sample_price_history, fast_lookback=20, slow_lookback=60
    )
    # Upward asset should have fast > slow => 1.0
    assert sig.iloc[-1]["AAPL"] == 1.0
    # Downward asset should have fast < slow => 0.0
    assert sig.iloc[-1]["TSLA"] == 0.0

    with pytest.raises(ValueError, match="must be strictly less"):
        compute_sma_crossover_signal(
            sample_price_history, fast_lookback=60, slow_lookback=20
        )


def test_time_series_momentum_signal(sample_price_history: pd.DataFrame) -> None:
    """Test Absolute Momentum: Return > 0.0."""
    sig = compute_time_series_momentum_signal(sample_price_history, lookback=100)
    assert sig.iloc[-1]["AAPL"] == 1.0
    assert sig.iloc[-1]["TSLA"] == 0.0


def test_cross_sectional_momentum_signal(sample_price_history: pd.DataFrame) -> None:
    """Test Relative Momentum ranking top K assets."""
    sig = compute_cross_sectional_momentum_signal(
        sample_price_history, lookback=100, skip_recent=10, top_k=1
    )
    # Only the #1 momentum asset (AAPL) must be selected (1.0)
    assert sig.iloc[-1]["AAPL"] == 1.0
    assert sig.iloc[-1]["TSLA"] == 0.0
    assert sig.iloc[-1]["MSFT"] == 0.0


def test_evaluate_signal_point_in_time(sample_price_history: pd.DataFrame) -> None:
    """Test point-in-time evaluator dispatch."""
    res_none = evaluate_signal_point_in_time("none", sample_price_history)
    assert (res_none == 1.0).all()

    res_sma = evaluate_signal_point_in_time(
        "sma_trend", sample_price_history, {"lookback": 50}
    )
    assert res_sma["AAPL"] == 1.0
    assert res_sma["TSLA"] == 0.0
