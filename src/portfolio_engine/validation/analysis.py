"""Parameter robustness and benchmark comparison for simple returns."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from itertools import product
from math import isfinite

import numpy as np
import pandas as pd

from portfolio_engine.validation.types import BenchmarkComparison, RobustnessReport


def parameter_sensitivity(
    parameter_grid: Mapping[str, Sequence[float]],
    evaluator: Callable[[Mapping[str, float]], pd.Series[float]],
    metric: Callable[[pd.Series[float]], float],
) -> pd.DataFrame:
    """Evaluate every finite parameter combination with one explicit metric."""
    names = list(parameter_grid)
    if not names:
        raise ValueError("parameter_grid must not be empty")
    values = [tuple(parameter_grid[name]) for name in names]
    if any(not candidates for candidates in values):
        raise ValueError("each parameter must have at least one candidate")
    if any(not isinstance(name, str) or not name for name in names):
        raise ValueError("parameter names must be non-empty strings")

    rows: list[dict[str, float]] = []
    for candidate_values in product(*values):
        parameters = dict(zip(names, candidate_values, strict=True))
        if any(not isfinite(value) for value in parameters.values()):
            raise ValueError("parameter values must be finite")
        returns = evaluator(parameters)
        _validate_returns(returns, "evaluator returns")
        score = metric(returns)
        if not isfinite(score):
            raise ValueError("metric must return a finite value")
        rows.append(parameters | {"metric": score})
    return pd.DataFrame(rows, columns=[*names, "metric"], dtype=float)


def robustness_report(sensitivity: pd.DataFrame) -> RobustnessReport:
    """Summarize the finite ``metric`` values of a sensitivity analysis."""
    if not isinstance(sensitivity, pd.DataFrame) or "metric" not in sensitivity:
        raise ValueError("sensitivity must be a DataFrame with a metric column")
    if sensitivity.empty:
        raise ValueError("sensitivity must not be empty")
    try:
        metrics = sensitivity["metric"].to_numpy(dtype=float)
    except (TypeError, ValueError) as error:
        raise ValueError("metric values must be numeric") from error
    if not np.isfinite(metrics).all():
        raise ValueError("metric values must be finite")
    return RobustnessReport(
        observations=len(metrics),
        minimum=float(metrics.min()),
        median=float(np.median(metrics)),
        maximum=float(metrics.max()),
        positive_fraction=float(np.mean(metrics > 0.0)),
    )


def compare_to_benchmark(
    strategy_returns: pd.Series[float], benchmark_returns: pd.Series[float]
) -> BenchmarkComparison:
    """Compare complete, identically indexed simple-return series.

    Relative return is strategy terminal wealth divided by benchmark terminal
    wealth, minus one. It is undefined when the benchmark loses 100%.
    """
    _validate_returns(strategy_returns, "strategy_returns")
    _validate_returns(benchmark_returns, "benchmark_returns")
    if not strategy_returns.index.equals(benchmark_returns.index):
        raise ValueError("strategy and benchmark returns must have identical indexes")

    strategy_wealth = float(np.prod(1.0 + strategy_returns.to_numpy(dtype=float)))
    benchmark_wealth = float(np.prod(1.0 + benchmark_returns.to_numpy(dtype=float)))
    if benchmark_wealth == 0.0:
        raise ValueError("relative return is undefined for a zero benchmark wealth")
    return BenchmarkComparison(
        strategy_total_return=strategy_wealth - 1.0,
        benchmark_total_return=benchmark_wealth - 1.0,
        relative_return=strategy_wealth / benchmark_wealth - 1.0,
        active_returns=strategy_returns - benchmark_returns,
    )


def _validate_returns(returns: pd.Series[float], name: str) -> None:
    if not isinstance(returns, pd.Series):
        raise TypeError(f"{name} must be a pandas Series")
    if not isinstance(returns.index, pd.DatetimeIndex):
        raise TypeError(f"{name} must have a DatetimeIndex")
    if returns.empty or returns.isna().any():
        raise ValueError(f"{name} must be complete and non-empty")
    if (
        returns.index.hasnans
        or returns.index.has_duplicates
        or not returns.index.is_monotonic_increasing
    ):
        raise ValueError(
            f"{name} index must be strictly increasing, unique, and non-missing"
        )
    try:
        values = returns.to_numpy(dtype=float)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{name} must be numeric") from error
    if not np.isfinite(values).all() or (values < -1.0).any():
        raise ValueError(f"{name} must be finite and no less than -100%")
