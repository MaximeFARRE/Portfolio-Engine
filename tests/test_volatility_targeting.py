"""Unit tests for volatility targeting and exposure scaling."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.strategies.volatility_targeting import (
    apply_volatility_targeting,
    compute_realized_volatility,
)


@pytest.fixture
def sample_volatile_history() -> pd.DataFrame:
    """Generate prices with known volatility."""
    np.random.seed(42)
    dates = pd.date_range(start="2023-01-01", periods=100, freq="B")
    # Daily returns ~ N(0, 0.02) => Annualized vol ~ 0.02 * sqrt(252) ~ 31.7%
    ret = np.random.normal(0.0, 0.02, 100)
    prices = 100.0 * np.exp(np.cumsum(ret))
    return pd.DataFrame({"SPY": prices}, index=dates)


def test_compute_realized_volatility(sample_volatile_history: pd.DataFrame) -> None:
    """Test realized portfolio volatility estimation."""
    rets = sample_volatile_history.pct_change().dropna()
    vol = compute_realized_volatility(rets, {"SPY": 1.0}, method="sample")
    assert 0.20 <= vol <= 0.45


def test_apply_volatility_targeting_scaling(
    sample_volatile_history: pd.DataFrame,
) -> None:
    """Test scaling down weights when realized vol > target vol."""
    # Target 10% annualized vol when realized is ~30%
    scaled_w, scale = apply_volatility_targeting(
        target_weights={"SPY": 1.0},
        prices_history=sample_volatile_history,
        target_volatility=0.10,
        lookback_periods=50,
        max_leverage=1.0,
    )
    # Scale should be roughly 0.10 / 0.30 ~ 0.33
    assert 0.15 <= scale <= 0.60
    assert scaled_w["SPY"] == pytest.approx(scale, rel=1e-3)


def test_apply_volatility_targeting_max_leverage(
    sample_volatile_history: pd.DataFrame,
) -> None:
    """Test max leverage constraint is strictly respected."""
    scaled_w, scale = apply_volatility_targeting(
        target_weights={"SPY": 1.0},
        prices_history=sample_volatile_history,
        target_volatility=0.90,  # High target
        lookback_periods=50,
        max_leverage=1.0,  # Cap at 1.0
    )
    assert scale == 1.0
    assert scaled_w["SPY"] == 1.0
