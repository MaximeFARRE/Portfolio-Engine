"""Tests for Monte Carlo simulation and block bootstrap."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.validation.simulation import (
    block_bootstrap_returns,
    bootstrap_portfolio_metrics,
    monte_carlo_multivariate_returns,
    monte_carlo_portfolio_trajectories,
)


@pytest.fixture
def sample_series() -> pd.Series[float]:
    dates = pd.date_range("2020-01-01", periods=100, freq="B")
    np.random.seed(42)
    return pd.Series(np.random.normal(0.0005, 0.01, size=100), index=dates)


@pytest.fixture
def sample_df() -> pd.DataFrame:
    dates = pd.date_range("2020-01-01", periods=100, freq="B")
    np.random.seed(42)
    return pd.DataFrame(
        {
            "A": np.random.normal(0.0005, 0.01, size=100),
            "B": np.random.normal(0.0003, 0.012, size=100),
        },
        index=dates,
    )


def test_block_bootstrap_returns_shape(
    sample_series: pd.Series[float], sample_df: pd.DataFrame
) -> None:
    # 1D Series
    sim_series = block_bootstrap_returns(
        sample_series, num_simulations=50, block_size=10, seed=123
    )
    assert sim_series.shape == (50, 100)

    # 2D DataFrame
    sim_df = block_bootstrap_returns(
        sample_df, num_simulations=30, block_size=15, seed=123
    )
    assert sim_df.shape == (30, 100, 2)


def test_block_bootstrap_reproducibility(
    sample_series: pd.Series[float],
) -> None:
    res1 = block_bootstrap_returns(
        sample_series, num_simulations=20, block_size=10, seed=999
    )
    res2 = block_bootstrap_returns(
        sample_series, num_simulations=20, block_size=10, seed=999
    )
    assert np.allclose(res1, res2)


def test_bootstrap_portfolio_metrics(sample_series: pd.Series[float]) -> None:
    df_metrics = bootstrap_portfolio_metrics(
        sample_series, num_simulations=100, block_size=10, seed=42
    )
    assert isinstance(df_metrics, pd.DataFrame)
    expected_metrics = {
        "CAGR",
        "Max Drawdown",
        "Annualized Volatility",
        "Sharpe Ratio",
    }
    assert set(df_metrics.index) == expected_metrics
    for col in ["mean", "std", "p5", "p50", "p95"]:
        assert col in df_metrics.columns
    # Check percentile ordering
    for _, row in df_metrics.iterrows():
        assert row["p1"] <= row["p5"] <= row["p50"] <= row["p95"] <= row["p99"]


def test_monte_carlo_multivariate_normal() -> None:
    mu = np.array([0.001, 0.0005])
    cov = np.array([[0.0004, 0.0001], [0.0001, 0.0002]])

    sims = monte_carlo_multivariate_returns(
        mu, cov, num_periods=10_000, num_simulations=1, seed=42
    )
    assert sims.shape == (1, 10_000, 2)

    sample_mu = np.mean(sims[0], axis=0)
    sample_cov = np.cov(sims[0], rowvar=False)

    assert np.allclose(sample_mu, mu, atol=1e-3)
    assert np.allclose(sample_cov, cov, atol=5e-5)


def test_monte_carlo_student_t_fat_tails() -> None:
    mu = np.array([0.0])
    cov = np.array([[0.0004]])

    sims = monte_carlo_multivariate_returns(
        mu,
        cov,
        num_periods=50_000,
        num_simulations=1,
        degrees_of_freedom=4.0,
        seed=42,
    )
    assert sims.shape == (1, 50_000, 1)

    # Compute sample excess kurtosis directly: E[(X-mu)^4]/sigma^4 - 3
    data = sims[0, :, 0]
    mean_val = np.mean(data)
    std_val = np.std(data)
    excess_kurtosis = float(np.mean(((data - mean_val) / std_val) ** 4) - 3.0)

    assert excess_kurtosis > 1.0  # Significant fat tails


def test_monte_carlo_portfolio_trajectories() -> None:
    weights = pd.Series({"A": 0.6, "B": 0.4})
    mu = pd.Series({"A": 0.0004, "B": 0.0002})
    cov = pd.DataFrame(
        {"A": [0.0002, 0.00005], "B": [0.00005, 0.0001]},
        index=["A", "B"],
    )

    traj = monte_carlo_portfolio_trajectories(
        weights,
        mu,
        cov,
        num_periods=50,
        num_simulations=200,
        initial_value=10_000.0,
        seed=42,
    )
    assert isinstance(traj, pd.DataFrame)
    assert len(traj) == 51  # period 0 to 50
    assert traj.loc[0, "mean"] == 10_000.0
    assert traj.loc[0, "std"] == 0.0

    # Ensure percentile monotonicity across all periods
    for period in range(len(traj)):
        row = traj.loc[period]
        assert (
            row["p1"]
            <= row["p5"]
            <= row["p25"]
            <= row["p50"]
            <= row["p75"]
            <= row["p95"]
            <= row["p99"]
        )
