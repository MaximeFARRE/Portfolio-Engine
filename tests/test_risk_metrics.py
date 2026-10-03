"""Reference tests for historical and covariance-based risk metrics."""

from __future__ import annotations

import math

import pandas as pd
import pytest

from portfolio_engine.risk_metrics import (
    component_risk_contribution,
    historical_cvar,
    historical_var,
    marginal_risk_contribution,
    portfolio_volatility,
    risk_contributions,
)


def _returns(values: list[float]) -> pd.Series[float]:
    return pd.Series(
        values,
        index=pd.date_range("2024-01-02", periods=len(values), freq="B"),
        dtype=float,
    )


def _weights_and_covariance() -> tuple[pd.Series[float], pd.DataFrame]:
    weights = pd.Series([0.6, 0.4], index=["A", "B"], dtype=float)
    covariance = pd.DataFrame(
        [[0.04, 0.01], [0.01, 0.09]], index=["A", "B"], columns=["A", "B"]
    )
    return weights, covariance


def test_historical_var_and_cvar_match_discrete_loss_reference() -> None:
    returns = _returns([0.1, -0.1, -0.2, 0.0])

    assert historical_var(returns, confidence=0.5) == pytest.approx(0.1)
    assert historical_cvar(returns, confidence=0.5) == pytest.approx(0.15)
    assert historical_var(returns, confidence=0.75) == pytest.approx(0.2)
    assert historical_cvar(returns, confidence=0.75) == pytest.approx(0.2)


def test_covariance_risk_decomposition_matches_euler_reference() -> None:
    weights, covariance = _weights_and_covariance()
    volatility = math.sqrt(0.0336)

    assert portfolio_volatility(weights, covariance) == pytest.approx(volatility)
    assert marginal_risk_contribution(weights, covariance).tolist() == pytest.approx(
        [0.028 / volatility, 0.042 / volatility]
    )
    assert component_risk_contribution(weights, covariance).tolist() == pytest.approx(
        [0.6 * 0.028 / volatility, 0.4 * 0.042 / volatility]
    )
    assert risk_contributions(weights, covariance).tolist() == pytest.approx([0.5, 0.5])


@pytest.mark.parametrize("confidence", [0.0, 1.0, math.nan])
def test_historical_risk_rejects_invalid_confidence(confidence: float) -> None:
    with pytest.raises(ValueError, match="confidence"):
        historical_var(_returns([0.0, 0.01]), confidence)


def test_risk_decomposition_rejects_label_mismatch_and_zero_volatility() -> None:
    weights, covariance = _weights_and_covariance()
    with pytest.raises(ValueError, match="labels"):
        portfolio_volatility(weights.rename({"A": "C"}), covariance)
    with pytest.raises(ValueError, match="zero"):
        risk_contributions(
            pd.Series([1.0], index=["A"]),
            pd.DataFrame([[0.0]], index=["A"], columns=["A"]),
        )


def test_risk_decomposition_rejects_indefinite_covariance() -> None:
    weights = pd.Series([0.5, 0.5], index=["A", "B"])
    indefinite = pd.DataFrame(
        [[1.0, 2.0], [2.0, 1.0]], index=weights.index, columns=weights.index
    )

    with pytest.raises(ValueError, match="positive semidefinite"):
        portfolio_volatility(weights, indefinite)
