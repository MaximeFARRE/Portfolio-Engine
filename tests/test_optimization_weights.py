"""Reference tests for baseline portfolio optimizers."""

from __future__ import annotations

import pandas as pd
import pytest

from portfolio_engine.optimization_weights import equal_weight, minimum_variance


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
