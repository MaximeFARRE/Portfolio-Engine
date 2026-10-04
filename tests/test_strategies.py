"""Tests for systematic portfolio strategy abstractions."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.portfolio.state import Allocation
from portfolio_engine.strategies import OptimizationStrategy, PortfolioStrategy


@pytest.fixture
def sample_prices() -> pd.DataFrame:
    """Deterministic synthetic price series across 20 trading days."""
    dates = pd.date_range("2024-01-01", periods=20, freq="B")
    rng = np.random.default_rng(42)
    # Generate 3 correlated assets
    ret_spy = rng.normal(0.0005, 0.01, size=len(dates))
    ret_tlt = rng.normal(0.0002, 0.008, size=len(dates))
    ret_gld = rng.normal(0.0003, 0.009, size=len(dates))

    p_spy = 100.0 * np.cumprod(1.0 + ret_spy)
    p_tlt = 100.0 * np.cumprod(1.0 + ret_tlt)
    p_gld = 100.0 * np.cumprod(1.0 + ret_gld)

    return pd.DataFrame(
        {"SPY": p_spy, "TLT": p_tlt, "GLD": p_gld},
        index=dates,
    )


def test_optimization_strategy_implements_protocol() -> None:
    strat = OptimizationStrategy(name="EW", method="equal_weight")
    assert isinstance(strat, PortfolioStrategy)
    assert strat.name == "EW"


def test_optimization_strategy_equal_weight(sample_prices: pd.DataFrame) -> None:
    strat = OptimizationStrategy(
        name="EqualWeight", method="equal_weight", lookback_periods=10
    )
    rebalance_dates = [sample_prices.index[9], sample_prices.index[14]]
    signals = strat.generate_signals(sample_prices, rebalance_dates)

    assert len(signals) == 2
    for t in rebalance_dates:
        assert t in signals
        alloc = signals[t]
        assert isinstance(alloc, Allocation)
        assert len(alloc.weights) == 3
        for w in alloc.weights.values():
            assert pytest.approx(w, abs=1e-5) == 1.0 / 3.0


def test_optimization_strategy_erc(sample_prices: pd.DataFrame) -> None:
    strat = OptimizationStrategy(
        name="ERC",
        method="equal_risk_contribution",
        lookback_periods=15,
        covariance_estimator="ledoit_wolf",
    )
    rebalance_dates = [sample_prices.index[14], sample_prices.index[18]]
    signals = strat.generate_signals(sample_prices, rebalance_dates)

    assert len(signals) == 2
    for t in rebalance_dates:
        alloc = signals[t]
        assert pytest.approx(sum(alloc.weights.values()), abs=1e-5) == 1.0
        assert all(w > 0.0 for w in alloc.weights.values())


def test_optimization_strategy_hrp(sample_prices: pd.DataFrame) -> None:
    strat = OptimizationStrategy(
        name="HRP",
        method="hierarchical_risk_parity",
        lookback_periods=15,
    )
    rebalance_dates = [sample_prices.index[15]]
    signals = strat.generate_signals(sample_prices, rebalance_dates)
    alloc = signals[sample_prices.index[15]]
    assert pytest.approx(sum(alloc.weights.values()), abs=1e-5) == 1.0


def test_optimization_strategy_fixed_allocation(sample_prices: pd.DataFrame) -> None:
    strat = OptimizationStrategy(
        name="60_40",
        method="fixed_allocation",
        fixed_weights={"SPY": 0.60, "TLT": 0.40},
    )
    signals = strat.generate_signals(sample_prices, [sample_prices.index[5]])
    alloc = signals[sample_prices.index[5]]
    weights_dict = {inst.symbol: w for inst, w in alloc.weights.items()}
    assert weights_dict["SPY"] == pytest.approx(0.60, abs=1e-5)
    assert weights_dict["TLT"] == pytest.approx(0.40, abs=1e-5)
