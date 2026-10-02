"""Reference tests for sensitivity, robustness, and benchmark analysis."""

from __future__ import annotations

from collections.abc import Mapping

import pandas as pd
import pytest

from portfolio_engine.validation_analysis import (
    compare_to_benchmark,
    parameter_sensitivity,
    robustness_report,
)


def _returns(values: list[float]) -> pd.Series[float]:
    return pd.Series(
        values,
        index=pd.date_range("2024-01-02", periods=len(values), freq="B"),
        dtype=float,
    )


def test_parameter_sensitivity_evaluates_the_full_deterministic_grid() -> None:
    observed_parameters: list[dict[str, float]] = []

    def evaluator(parameters: Mapping[str, float]) -> pd.Series[float]:
        observed_parameters.append(dict(parameters))
        return _returns([parameters["lookback"] / 100.0, parameters["threshold"]])

    result = parameter_sensitivity(
        {"lookback": [10.0, 20.0], "threshold": [0.01, 0.02]},
        evaluator,
        lambda returns: float(returns.sum()),
    )

    assert len(result) == 4
    assert observed_parameters == [
        {"lookback": 10.0, "threshold": 0.01},
        {"lookback": 10.0, "threshold": 0.02},
        {"lookback": 20.0, "threshold": 0.01},
        {"lookback": 20.0, "threshold": 0.02},
    ]
    assert result["metric"].tolist() == pytest.approx([0.11, 0.12, 0.21, 0.22])


def test_robustness_report_matches_manual_metric_distribution() -> None:
    report = robustness_report(pd.DataFrame({"metric": [-0.1, 0.0, 0.2]}))

    assert report.observations == 3
    assert report.minimum == pytest.approx(-0.1)
    assert report.median == pytest.approx(0.0)
    assert report.maximum == pytest.approx(0.2)
    assert report.positive_fraction == pytest.approx(1.0 / 3.0)


def test_benchmark_comparison_matches_manual_compounded_reference() -> None:
    strategy = _returns([0.1, -0.1])
    benchmark = _returns([0.05, 0.0])

    comparison = compare_to_benchmark(strategy, benchmark)

    assert comparison.strategy_total_return == pytest.approx(-0.01)
    assert comparison.benchmark_total_return == pytest.approx(0.05)
    assert comparison.relative_return == pytest.approx(0.99 / 1.05 - 1.0)
    assert comparison.active_returns.tolist() == pytest.approx([0.05, -0.1])


def test_benchmark_comparison_rejects_misaligned_or_zero_wealth_benchmark() -> None:
    strategy = _returns([0.01, 0.02])
    shifted_benchmark = pd.Series(
        [0.01, 0.02], index=pd.date_range("2024-01-03", periods=2, freq="B")
    )

    with pytest.raises(ValueError, match="identical"):
        compare_to_benchmark(strategy, shifted_benchmark)
    with pytest.raises(ValueError, match="zero"):
        compare_to_benchmark(strategy, _returns([-1.0, 0.0]))
