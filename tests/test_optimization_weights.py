"""Reference tests for baseline portfolio optimizers."""

from __future__ import annotations

import pandas as pd
import pytest

from portfolio_engine.optimization_weights import (
    equal_risk_contribution,
    equal_weight,
    maximum_diversification,
    maximum_sharpe,
    mean_variance,
    minimum_variance,
)
from portfolio_engine.risk_metrics import component_risk_contribution


def test_equal_weight_assigns_every_asset_the_same_weight() -> None:
    weights = equal_weight(pd.Index(["A", "B", "C"]))

    assert weights.tolist() == pytest.approx([1.0 / 3.0] * 3)
    assert weights.sum() == pytest.approx(1.0)


def test_minimum_variance_matches_diagonal_analytic_solution() -> None:
    covariance = pd.DataFrame(
        [[0.04, 0.0], [0.0, 0.09]], index=["A", "B"], columns=["A", "B"]
    )

    weights = minimum_variance(covariance)

    assert weights.tolist() == pytest.approx([0.09 / 0.13, 0.04 / 0.13], abs=1e-8)
    assert weights.sum() == pytest.approx(1.0)


def test_mean_variance_matches_analytic_quadratic_utility_solution() -> None:
    covariance = pd.DataFrame(
        [[0.04, 0.0], [0.0, 0.09]], index=["A", "B"], columns=["A", "B"]
    )
    expected_returns = pd.Series([0.08, 0.06], index=["A", "B"])

    weights = mean_variance(expected_returns, covariance, risk_aversion=1.0)

    # From Sigma w - mu + lambda 1 = 0 and 1' w = 1.
    assert weights.tolist() == pytest.approx([11.0 / 13.0, 2.0 / 13.0], abs=2e-8)
    assert weights.sum() == pytest.approx(1.0)


def test_mean_variance_target_return_matches_two_asset_analytic_solution() -> None:
    covariance = pd.DataFrame(
        [[0.04, 0.0], [0.0, 0.09]], index=["A", "B"], columns=["A", "B"]
    )
    expected_returns = pd.Series([0.08, 0.04], index=["A", "B"])

    weights = mean_variance(expected_returns, covariance, target_return=0.065)

    # Full investment and the exact target uniquely imply 62.5% in A.
    assert weights.tolist() == pytest.approx([0.625, 0.375], abs=1e-8)
    assert float(weights.to_numpy() @ expected_returns.to_numpy()) == pytest.approx(
        0.065
    )


def test_mean_variance_respects_per_asset_bounds() -> None:
    covariance = pd.DataFrame(
        [[0.04, 0.0], [0.0, 0.09]], index=["A", "B"], columns=["A", "B"]
    )
    expected_returns = pd.Series([0.08, 0.06], index=["A", "B"])

    weights = mean_variance(
        expected_returns,
        covariance,
        upper_bounds=pd.Series([0.60, 1.0], index=["A", "B"]),
    )

    assert weights.tolist() == pytest.approx([0.60, 0.40], abs=1e-8)


def test_mean_variance_supports_fully_fixed_feasible_bounds() -> None:
    covariance = pd.DataFrame(
        [[0.04, 0.0], [0.0, 0.09]], index=["A", "B"], columns=["A", "B"]
    )
    expected_returns = pd.Series([0.08, 0.06], index=["A", "B"])
    fixed_weights = pd.Series([0.60, 0.40], index=["A", "B"])

    weights = mean_variance(
        expected_returns,
        covariance,
        lower_bounds=fixed_weights,
        upper_bounds=fixed_weights,
    )

    assert weights.tolist() == pytest.approx([0.60, 0.40], abs=1e-8)


def test_maximum_sharpe_matches_analytic_tangency_portfolio() -> None:
    covariance = pd.DataFrame(
        [[0.04, 0.0], [0.0, 0.09]], index=["A", "B"], columns=["A", "B"]
    )
    expected_returns = pd.Series([0.08, 0.06], index=["A", "B"])

    weights = maximum_sharpe(expected_returns, covariance, risk_free_rate=0.0)

    # Long-only tangency weights are proportional to Sigma^-1 mu.
    assert weights.tolist() == pytest.approx([0.75, 0.25], abs=1e-8)
    assert weights.sum() == pytest.approx(1.0)


def test_maximum_sharpe_respects_bounds() -> None:
    covariance = pd.DataFrame(
        [[0.04, 0.0], [0.0, 0.09]], index=["A", "B"], columns=["A", "B"]
    )
    expected_returns = pd.Series([0.08, 0.06], index=["A", "B"])

    weights = maximum_sharpe(expected_returns, covariance, upper_bounds=0.60)

    assert weights.tolist() == pytest.approx([0.60, 0.40], abs=1e-8)


def test_maximum_sharpe_rejects_an_undefined_zero_volatility_problem() -> None:
    covariance = pd.DataFrame(
        [[0.0, 0.0], [0.0, 0.0]], index=["A", "B"], columns=["A", "B"]
    )
    expected_returns = pd.Series([0.08, 0.06], index=["A", "B"])

    with pytest.raises(ValueError, match="positive volatility"):
        maximum_sharpe(expected_returns, covariance)


def test_equal_risk_contribution_equalizes_actual_component_contributions() -> None:
    covariance = pd.DataFrame(
        [[0.04, 0.012, 0.01], [0.012, 0.09, 0.018], [0.01, 0.018, 0.16]],
        index=["A", "B", "C"],
        columns=["A", "B", "C"],
    )

    weights = equal_risk_contribution(covariance)
    contributions = component_risk_contribution(weights, covariance)
    inverse_volatility = 1.0 / (covariance.to_numpy().diagonal() ** 0.5)
    inverse_volatility /= inverse_volatility.sum()
    inverse_volatility_contributions = component_risk_contribution(
        pd.Series(inverse_volatility, index=covariance.index), covariance
    )

    assert weights.sum() == pytest.approx(1.0)
    assert contributions.tolist() == pytest.approx(
        [float(contributions.mean())] * 3, abs=1e-6
    )
    assert (
        max(inverse_volatility_contributions) - min(inverse_volatility_contributions)
        > 1e-3
    )


def test_equal_risk_contribution_rejects_bounds_without_an_equal_risk_solution() -> (
    None
):
    covariance = pd.DataFrame(
        [[0.04, 0.0], [0.0, 0.09]], index=["A", "B"], columns=["A", "B"]
    )

    with pytest.raises(RuntimeError, match="infeasible"):
        equal_risk_contribution(
            covariance,
            upper_bounds=pd.Series([0.50, 1.0], index=["A", "B"]),
        )


def test_maximum_diversification_matches_diagonal_analytic_solution() -> None:
    covariance = pd.DataFrame(
        [[0.04, 0.0], [0.0, 0.09]], index=["A", "B"], columns=["A", "B"]
    )

    weights = maximum_diversification(covariance)
    individual_volatility = covariance.to_numpy().diagonal() ** 0.5
    diversification_ratio = float(
        weights.to_numpy()
        @ individual_volatility
        / (weights.to_numpy() @ covariance.to_numpy() @ weights.to_numpy()) ** 0.5
    )

    # For diagonal covariance, maximizing the ratio equalizes w_i * sigma_i.
    assert weights.tolist() == pytest.approx([0.60, 0.40], abs=5e-8)
    assert diversification_ratio == pytest.approx(2.0**0.5, abs=1e-8)


def test_maximum_diversification_respects_bounds() -> None:
    covariance = pd.DataFrame(
        [[0.04, 0.0], [0.0, 0.09]], index=["A", "B"], columns=["A", "B"]
    )

    weights = maximum_diversification(covariance, upper_bounds=0.50)

    assert weights.tolist() == pytest.approx([0.50, 0.50], abs=1e-8)


def test_optimizers_reject_invalid_asset_and_covariance_inputs() -> None:
    with pytest.raises(ValueError, match="unique"):
        equal_weight(pd.Index(["A", "A"]))
    with pytest.raises(ValueError, match="symmetric"):
        minimum_variance(
            pd.DataFrame([[1.0, 0.1], [0.2, 1.0]], index=["A", "B"], columns=["A", "B"])
        )
    with pytest.raises(ValueError, match="unique"):
        minimum_variance(
            pd.DataFrame([[1.0, 0.0], [0.0, 1.0]], index=["A", "A"], columns=["A", "A"])
        )


def test_constrained_optimizers_reject_misaligned_or_infeasible_inputs() -> None:
    covariance = pd.DataFrame(
        [[0.04, 0.0], [0.0, 0.09]], index=["A", "B"], columns=["A", "B"]
    )
    expected_returns = pd.Series([0.08, 0.06], index=["A", "B"])

    with pytest.raises(ValueError, match="exactly match"):
        mean_variance(pd.Series([0.08, 0.06], index=["B", "A"]), covariance)
    with pytest.raises(ValueError, match="infeasible"):
        mean_variance(expected_returns, covariance, target_return=0.10)
    with pytest.raises(ValueError, match="full-investment"):
        maximum_sharpe(expected_returns, covariance, upper_bounds=0.40)
    with pytest.raises(ValueError, match="positive"):
        mean_variance(expected_returns, covariance, risk_aversion=0.0)
    with pytest.raises(ValueError, match="non-negative"):
        equal_risk_contribution(covariance, lower_bounds=-0.10)
    with pytest.raises(ValueError, match="non-negative"):
        maximum_diversification(covariance, lower_bounds=-0.10)
