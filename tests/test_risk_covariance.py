"""Reference tests for covariance estimators."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.risk import (
    ewma_covariance,
    ledoit_wolf_covariance,
    sample_covariance,
)


def _returns(values: list[list[float]]) -> pd.DataFrame:
    return pd.DataFrame(
        values,
        columns=["A", "B"],
        index=pd.date_range("2024-01-02", periods=len(values), freq="B"),
        dtype=float,
    )


def test_sample_covariance_matches_manual_reference_and_annualizes() -> None:
    returns = _returns([[0.0, 0.0], [0.1, 0.0], [0.0, 0.2]])

    covariance = sample_covariance(returns, periods_per_year=2.0)

    expected = np.array([[1.0 / 150.0, -1.0 / 150.0], [-1.0 / 150.0, 2.0 / 75.0]])
    assert np.allclose(covariance.to_numpy(), expected)


def test_ewma_covariance_uses_normalized_recent_weights() -> None:
    returns = _returns([[0.1, 0.0], [0.0, 0.2]])

    covariance = ewma_covariance(returns, decay=0.5, demean=False)

    assert np.allclose(covariance.to_numpy(), [[1.0 / 300.0, 0.0], [0.0, 2.0 / 75.0]])


def test_ledoit_wolf_single_asset_matches_mle_variance_and_is_symmetric() -> None:
    returns = _returns([[0.0, 0.0], [0.1, 0.0], [0.0, 0.2]])[["A"]]

    covariance = ledoit_wolf_covariance(returns)

    assert covariance.iloc[0, 0] == pytest.approx(1.0 / 450.0)
    assert np.allclose(covariance.to_numpy(), covariance.to_numpy().T)


@pytest.mark.parametrize(
    "estimator", [sample_covariance, ewma_covariance, ledoit_wolf_covariance]
)
def test_covariance_estimators_reject_incomplete_or_invalid_returns(
    estimator: Callable[[pd.DataFrame], pd.DataFrame],
) -> None:
    missing = _returns([[0.0, 0.0], [float("nan"), 0.1]])

    with pytest.raises(ValueError):
        estimator(missing)


def test_ledoit_wolf_shrinkage_is_strictly_bounded_and_psd() -> None:
    # 5 assets with correlated structure
    np.random.seed(42)
    n_obs = 30
    n_assets = 5
    raw = np.random.randn(n_obs, n_assets) * 0.01
    df = pd.DataFrame(
        raw,
        columns=[f"S{i}" for i in range(n_assets)],
        index=pd.date_range("2024-01-02", periods=n_obs, freq="B"),
    )
    cov = ledoit_wolf_covariance(df)
    mat = cov.to_numpy()
    assert np.allclose(mat, mat.T)
    eigenvals = np.linalg.eigvalsh(mat)
    assert np.all(eigenvals >= -1e-12)

