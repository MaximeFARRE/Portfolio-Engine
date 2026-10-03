"""Analytical and independent-reference tests for Black-Litterman estimation."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.black_litterman import (
    black_litterman_posterior,
    equilibrium_returns,
    view_uncertainty_from_confidences,
)
from portfolio_engine.optimization_weights import mean_variance


def _inputs() -> tuple[pd.Series[float], pd.DataFrame, pd.DataFrame, pd.Series[float]]:
    covariance = pd.DataFrame(
        [[0.04, 0.01], [0.01, 0.09]], index=["A", "B"], columns=["A", "B"]
    )
    prior = pd.Series([0.07, 0.105], index=["A", "B"])
    view_matrix = pd.DataFrame(
        [[1.0, -1.0]], index=["A_outperforms_B"], columns=["A", "B"]
    )
    view_returns = pd.Series([0.03], index=view_matrix.index)
    return prior, covariance, view_matrix, view_returns


def _precision_form_reference(
    prior: np.ndarray,
    covariance: np.ndarray,
    view_matrix: np.ndarray,
    view_returns: np.ndarray,
    uncertainty: np.ndarray,
    tau: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Independent precision-form Black-Litterman implementation for testing."""
    prior_mean_covariance = tau * covariance
    posterior_mean_covariance = np.linalg.inv(
        np.linalg.inv(prior_mean_covariance)
        + view_matrix.T @ np.linalg.inv(uncertainty) @ view_matrix
    )
    posterior_returns = posterior_mean_covariance @ (
        np.linalg.solve(prior_mean_covariance, prior)
        + view_matrix.T @ np.linalg.solve(uncertainty, view_returns)
    )
    return (
        posterior_returns,
        posterior_mean_covariance,
        covariance + posterior_mean_covariance,
    )


def test_equilibrium_returns_match_reverse_optimization_formula() -> None:
    _, covariance, _, _ = _inputs()
    market_weights = pd.Series([0.60, 0.40], index=["A", "B"])

    prior = equilibrium_returns(covariance, market_weights, risk_aversion=2.5)

    assert prior.tolist() == pytest.approx([0.07, 0.105])


def test_confidence_conversion_matches_idzorek_diagonal_formula() -> None:
    _, covariance, view_matrix, _ = _inputs()
    confidences = pd.Series([0.50], index=view_matrix.index)

    uncertainty = view_uncertainty_from_confidences(
        view_matrix, covariance, confidences, tau=0.05
    )

    # At 50% confidence, (1 - c) / c = 1, so Omega equals P tau Sigma P'.
    assert uncertainty.iloc[0, 0] == pytest.approx(0.0055)


def test_posterior_matches_independent_precision_form_implementation() -> None:
    prior, covariance, view_matrix, view_returns = _inputs()
    uncertainty = pd.Series([0.0025], index=view_matrix.index)

    result = black_litterman_posterior(
        prior,
        covariance,
        view_matrix,
        view_returns,
        uncertainty,
        tau=0.05,
    )
    reference_returns, reference_mean_covariance, reference_return_covariance = (
        _precision_form_reference(
            prior.to_numpy(),
            covariance.to_numpy(),
            view_matrix.to_numpy(),
            view_returns.to_numpy(),
            np.diag(uncertainty.to_numpy()),
            tau=0.05,
        )
    )

    assert result.posterior_returns.to_numpy() == pytest.approx(reference_returns)
    assert result.posterior_mean_covariance.to_numpy() == pytest.approx(
        reference_mean_covariance
    )
    assert result.posterior_return_covariance.to_numpy() == pytest.approx(
        reference_return_covariance
    )
    assert result.posterior_returns["A"] - result.posterior_returns["B"] > (
        prior["A"] - prior["B"]
    )


def test_posterior_estimates_are_compatible_with_existing_optimizers() -> None:
    prior, covariance, view_matrix, view_returns = _inputs()
    result = black_litterman_posterior(
        prior,
        covariance,
        view_matrix,
        view_returns,
        pd.Series([0.0025], index=view_matrix.index),
        tau=0.05,
    )

    weights = mean_variance(
        result.posterior_returns,
        result.posterior_return_covariance,
        risk_aversion=3.0,
    )

    assert weights.index.equals(prior.index)
    assert weights.sum() == pytest.approx(1.0)


def test_black_litterman_rejects_misaligned_or_invalid_inputs() -> None:
    prior, covariance, view_matrix, view_returns = _inputs()

    with pytest.raises(ValueError, match="match exactly"):
        black_litterman_posterior(
            prior,
            covariance,
            view_matrix,
            pd.Series([0.03], index=["other_view"]),
            pd.Series([0.0025], index=view_matrix.index),
            tau=0.05,
        )
    with pytest.raises(ValueError, match="strictly between"):
        view_uncertainty_from_confidences(
            view_matrix,
            covariance,
            pd.Series([1.0], index=view_matrix.index),
            tau=0.05,
        )
    with pytest.raises(ValueError, match="positive"):
        black_litterman_posterior(
            prior,
            covariance,
            view_matrix,
            view_returns,
            pd.Series([0.0], index=view_matrix.index),
            tau=0.05,
        )
