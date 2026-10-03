"""Tests for factor risk decomposition and systematic vs idiosyncratic breakdown."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.factors.risk import factor_risk_decomposition


@pytest.fixture
def sample_factor_risk_inputs() -> tuple[
    pd.Series[float], pd.DataFrame, pd.DataFrame, pd.Series[float]
]:
    weights = pd.Series({"AAPL": 0.6, "MSFT": 0.4})
    loadings = pd.DataFrame(
        {
            "MKT": [1.2, 1.0],
            "TECH": [0.8, 0.6],
        },
        index=["AAPL", "MSFT"],
    )
    factor_cov = pd.DataFrame(
        {
            "MKT": [0.0004, 0.0001],
            "TECH": [0.0001, 0.0003],
        },
        index=["MKT", "TECH"],
    )
    idio_var = pd.Series({"AAPL": 0.0001, "MSFT": 0.00008})
    return weights, loadings, factor_cov, idio_var


def test_factor_risk_decomposition_additivity(
    sample_factor_risk_inputs: tuple[
        pd.Series[float], pd.DataFrame, pd.DataFrame, pd.Series[float]
    ],
) -> None:
    weights, loadings, factor_cov, idio_var = sample_factor_risk_inputs

    decomp = factor_risk_decomposition(
        weights, loadings, factor_cov, idio_var, periods_per_year=252.0
    )

    # Check that systematic + idiosyncratic = total
    assert np.isclose(
        decomp.systematic_variance + decomp.idiosyncratic_variance,
        decomp.total_variance,
    )
    assert np.isclose(decomp.systematic_ratio + decomp.idiosyncratic_ratio, 1.0)

    # Check factor variance contributions sum to systematic variance
    sum_factor_contribs = float(decomp.factor_variance_contributions.sum())
    assert np.isclose(sum_factor_contribs, decomp.systematic_variance)

    # Check portfolio betas: 0.6 * [1.2, 0.8] + 0.4 * [1.0, 0.6] = [1.12, 0.72]
    expected_betas = pd.Series({"MKT": 1.12, "TECH": 0.72})
    assert np.allclose(decomp.portfolio_betas, expected_betas)


def test_factor_risk_decomposition_validation(
    sample_factor_risk_inputs: tuple[
        pd.Series[float], pd.DataFrame, pd.DataFrame, pd.Series[float]
    ],
) -> None:
    weights, loadings, factor_cov, idio_var = sample_factor_risk_inputs

    with pytest.raises(ValueError, match="missing idiosyncratic variances for assets"):
        factor_risk_decomposition(
            weights, loadings, factor_cov, pd.Series({"AAPL": 0.0001})
        )

    with pytest.raises(ValueError, match="missing factor loadings for assets"):
        bad_loadings = loadings.drop(index="MSFT")
        factor_risk_decomposition(weights, bad_loadings, factor_cov, idio_var)
