"""Result types for validation analysis."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True, slots=True)
class RobustnessReport:
    """Summary of a parameter-sensitivity metric distribution."""

    observations: int
    minimum: float
    median: float
    maximum: float
    positive_fraction: float


@dataclass(frozen=True, slots=True)
class BenchmarkComparison:
    """Performance comparison of aligned strategy and benchmark returns."""

    strategy_total_return: float
    benchmark_total_return: float
    relative_return: float
    active_returns: pd.Series[float]
