"""Independent audit regressions for financial discrepancies found before Phase 7."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from sklearn.covariance import ledoit_wolf  # type: ignore[import-untyped]

from portfolio_engine.optimization_weights import minimum_variance
from portfolio_engine.returns import calmar_ratio, drawdown_series, maximum_drawdown
from portfolio_engine.risk_covariance import (
    ledoit_wolf_covariance,
    sample_covariance,
)


def test_drawdown_includes_initial_wealth_peak() -> None:
    returns = pd.Series(
        [-0.20, 0.10],
        index=pd.date_range("2024-01-02", periods=2, freq="B"),
        dtype=float,
    )

    assert drawdown_series(returns).tolist() == pytest.approx([-0.20, -0.12])
    assert maximum_drawdown(returns) == pytest.approx(-0.20)
    assert calmar_ratio(returns, periods_per_year=2.0) == pytest.approx(-0.60)


def test_ledoit_wolf_matches_sklearn_reference() -> None:
    golden_returns = pd.DataFrame(
        [
            [0.010, 0.020, -0.010],
            [-0.020, 0.010, 0.030],
            [0.015, -0.010, 0.000],
            [0.005, 0.025, -0.020],
            [-0.010, -0.005, 0.015],
            [0.020, 0.000, -0.005],
        ],
        index=pd.date_range("2024-01-02", periods=6, freq="B"),
        columns=["A", "B", "C"],
    )
    rng = np.random.default_rng(42)
    wide_returns = pd.DataFrame(
        rng.normal(0.0003, 0.02, size=(10, 20)),
        index=pd.date_range("2024-01-02", periods=10, freq="B"),
    )

    for returns in (golden_returns, wide_returns):
        expected, _ = ledoit_wolf(returns.to_numpy(dtype=float))
        np.testing.assert_allclose(
            ledoit_wolf_covariance(returns).to_numpy(),
            expected,
            rtol=1e-12,
            atol=1e-15,
        )


def test_sample_covariance_matches_pandas_independent_implementation() -> None:
    returns = pd.DataFrame(
        [[0.01, -0.02], [0.03, 0.01], [-0.01, 0.04], [0.02, -0.01]],
        index=pd.date_range("2024-01-02", periods=4, freq="B"),
        columns=["A", "B"],
    )

    observed = sample_covariance(returns, periods_per_year=252.0)
    expected = returns.cov() * 252.0

    np.testing.assert_allclose(observed.to_numpy(), expected.to_numpy(), rtol=1e-14)


def test_minimum_variance_matches_closed_form_when_solution_is_long_only() -> None:
    covariance = pd.DataFrame(
        [[0.04, 0.01], [0.01, 0.09]], index=["A", "B"], columns=["A", "B"]
    )
    inverse_times_one = np.linalg.solve(covariance.to_numpy(), np.ones(2))
    expected = inverse_times_one / inverse_times_one.sum()

    observed = minimum_variance(covariance)

    np.testing.assert_allclose(observed.to_numpy(), expected, rtol=0.0, atol=1e-7)
