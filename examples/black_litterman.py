"""Run a small, manually verifiable Black-Litterman estimation example."""

from __future__ import annotations

import pandas as pd

from portfolio_engine import (
    black_litterman_posterior,
    equilibrium_returns,
    mean_variance,
    view_uncertainty_from_confidences,
)


def main() -> None:
    assets = pd.Index(["A", "B"])
    covariance = pd.DataFrame(
        [[0.04, 0.01], [0.01, 0.09]], index=assets, columns=assets
    )
    market_weights = pd.Series([0.60, 0.40], index=assets)
    prior_returns = equilibrium_returns(covariance, market_weights, risk_aversion=2.5)
    view_matrix = pd.DataFrame([[1.0, -1.0]], index=["A outperforms B"], columns=assets)
    view_returns = pd.Series([0.03], index=view_matrix.index)
    view_uncertainty = view_uncertainty_from_confidences(
        view_matrix,
        covariance,
        confidences=pd.Series([0.50], index=view_matrix.index),
        tau=0.05,
    )
    result = black_litterman_posterior(
        prior_returns,
        covariance,
        view_matrix,
        view_returns,
        view_uncertainty,
        tau=0.05,
    )
    weights = mean_variance(
        result.posterior_returns,
        result.posterior_return_covariance,
        risk_aversion=3.0,
    )

    print("BLACK-LITTERMAN EXAMPLE")
    print("Prior: equilibrium excess returns = 2.5 * Sigma * [60%, 40%]")
    print("View: A outperforms B by 3.00%; confidence: 50%; tau: 0.05\n")
    print("Equilibrium prior returns")
    print((prior_returns * 100.0).round(2).to_string())
    print("\nView uncertainty Omega")
    print(view_uncertainty.round(6).to_string())
    print("\nPosterior expected returns")
    print((result.posterior_returns * 100.0).round(2).to_string())
    print("\nPosterior predictive covariance")
    print(result.posterior_return_covariance.round(6).to_string())
    print("\nMean-variance weights from posterior estimates")
    print((weights * 100.0).round(2).to_string())


if __name__ == "__main__":
    main()
