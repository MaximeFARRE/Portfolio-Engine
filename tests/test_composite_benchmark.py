"""Tests for Composite/Blended Benchmark Engine and Relative Diagnostics."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.portfolio.benchmark import (
    CompositeBenchmarkSpec,
    build_composite_benchmark_nav,
    compute_benchmark_comparison_metrics,
)


def test_composite_benchmark_spec_validation() -> None:
    # 1. Valid 60/40 spec
    spec = CompositeBenchmarkSpec(
        name="60/40 Equity/Bonds",
        components={"SPY": 0.60, "BND": 0.40},
        rebalance_frequency="monthly",
    )
    assert spec.name == "60/40 Equity/Bonds"
    assert spec.components["SPY"] == pytest.approx(0.60)
    assert spec.to_dict()["rebalance_frequency"] == "monthly"

    # From dict
    spec_from_d = CompositeBenchmarkSpec.from_dict(spec.to_dict())
    assert spec_from_d.name == spec.name

    # 2. Invalid non-summing weights
    with pytest.raises(ValueError, match="must sum to 1.0"):
        CompositeBenchmarkSpec(
            name="Bad",
            components={"SPY": 0.5, "BND": 0.3},
        )

    # 3. Negative weight
    with pytest.raises(ValueError, match="must be non-negative"):
        CompositeBenchmarkSpec(
            name="Bad Negative",
            components={"SPY": 1.2, "BND": -0.2},
        )

    # 4. Empty name
    with pytest.raises(ValueError, match="cannot be empty"):
        CompositeBenchmarkSpec(
            name="   ",
            components={"SPY": 1.0},
        )


def test_build_composite_benchmark_nav_single_and_composite() -> None:
    dates = pd.date_range("2023-01-01", periods=100, freq="B")
    np.random.seed(42)
    r_spy = 0.0005 + 0.01 * np.random.randn(len(dates))
    r_bnd = 0.0001 + 0.003 * np.random.randn(len(dates))

    p_spy = 100.0 * np.cumprod(1.0 + r_spy)
    p_bnd = 100.0 * np.cumprod(1.0 + r_bnd)

    df_prices = pd.DataFrame({"SPY": p_spy, "BND": p_bnd}, index=dates)

    # 1. Single asset string
    nav_single = build_composite_benchmark_nav("SPY", df_prices, initial_nav=100.0)
    assert len(nav_single) == 100
    assert nav_single.iloc[0] == pytest.approx(100.0)
    assert (nav_single > 0.0).all()

    # 2. Composite 60/40 with monthly rebalancing
    spec = CompositeBenchmarkSpec(
        name="60/40 Balanced",
        components={"SPY": 0.60, "BND": 0.40},
        rebalance_frequency="monthly",
    )
    nav_comp = build_composite_benchmark_nav(spec, df_prices, initial_nav=100.0)
    assert len(nav_comp) == 100
    assert nav_comp.iloc[0] == pytest.approx(100.0)
    assert nav_comp.name == "60/40 Balanced"
    # Benchmark volatility should be lower than pure SPY
    ret_comp = nav_comp.pct_change().dropna()
    ret_spy = nav_single.pct_change().dropna()
    assert ret_comp.std() < ret_spy.std()


def test_compute_benchmark_comparison_metrics() -> None:
    dates = pd.date_range("2023-01-01", periods=150, freq="B")
    np.random.seed(42)
    # Benchmark return
    r_bench = 0.0004 + 0.008 * np.random.randn(len(dates))
    # Portfolio has beta ~1.1 and some alpha
    r_port = 0.0001 + 1.1 * r_bench + 0.003 * np.random.randn(len(dates))

    nav_bench = pd.Series(100.0 * np.cumprod(1.0 + r_bench), index=dates)
    nav_port = pd.Series(100.0 * np.cumprod(1.0 + r_port), index=dates)

    metrics = compute_benchmark_comparison_metrics(
        portfolio_nav=nav_port,
        benchmark_nav=nav_bench,
        benchmark_name="Composite 60/40",
    )

    assert metrics.benchmark_name == "Composite 60/40"
    assert metrics.beta == pytest.approx(1.1, abs=0.15)
    assert metrics.correlation > 0.80
    assert metrics.tracking_error > 0.0
    assert metrics.r_squared > 0.60
    assert metrics.up_capture_ratio is not None
    assert metrics.down_capture_ratio is not None
