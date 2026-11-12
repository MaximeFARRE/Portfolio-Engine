"""Strict rolling selection and holdout evaluation for World state strategies."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, cast
import pandas as pd

from portfolio_engine.analytics.returns import cagr
from portfolio_engine.backtest import ExecutionConfig, run_backtest
from portfolio_engine.backtest.types import BacktestResult
from portfolio_engine.portfolio import Allocation
from portfolio_engine.research.world_state_signals import build_state_signals
from portfolio_engine.research.world_state_strategies import (
    WorldStateConfig,
    calculate_world_state_features,
)
from portfolio_engine.research.world_strategy_metrics import (
    WorldStrategyMetrics,
    world_strategy_metrics,
)

@dataclass(frozen=True, slots=True)
class WorldWalkForwardResult:
    backtest: BacktestResult
    selections: dict[int, WorldStateConfig]
    metrics: WorldStrategyMetrics


def run_world_walk_forward(
    levels: pd.DataFrame,
    candidates: Sequence[WorldStateConfig],
    *,
    first_test_year: int,
    last_test_year: int,
    train_years: int = 5,
    family: str | None = None,
    execution_config: ExecutionConfig | None = None,
    frequency: Literal["daily", "weekly", "monthly"] = "weekly",
    changes_only: bool = False,
) -> WorldWalkForwardResult:
    """Select on each trailing train window and concatenate untouched test years."""
    if train_years < 1 or first_test_year > last_test_year:
        raise ValueError("walk-forward years are invalid")
    pool = tuple(
        candidate
        for candidate in candidates
        if family is None or candidate.family == family
    )
    if not pool:
        raise ValueError("candidate pool must not be empty")
    features = calculate_world_state_features(levels["WORLD_X1"])
    config = execution_config or ExecutionConfig()
    selections: dict[int, WorldStateConfig] = {}
    combined_signals = {}
    for test_year in range(first_test_year, last_test_year + 1):
        train_start = pd.Timestamp(f"{test_year - train_years}-01-01")
        train_end = pd.Timestamp(f"{test_year - 1}-12-31")
        selected = select_world_config(
            levels, features, pool, train_start, train_end, config,
            frequency=frequency, changes_only=changes_only,
        )
        selections[test_year] = selected
        combined_signals.update(
            build_state_signals(
                levels,
                features,
                selected,
                pd.Timestamp(f"{test_year}-01-01"),
                pd.Timestamp(f"{test_year}-12-31"),
                frequency=frequency, changes_only=changes_only,
            )
        )
    level_dates = cast(pd.DatetimeIndex, levels.index)
    test_levels = levels.loc[
        (level_dates >= pd.Timestamp(f"{first_test_year}-01-01"))
        & (level_dates <= pd.Timestamp(f"{last_test_year}-12-31"))
    ]
    result = _run_period(test_levels, combined_signals, config)
    metrics = world_strategy_metrics(result.nav)
    return WorldWalkForwardResult(result, selections, metrics)


def run_world_holdout(
    levels: pd.DataFrame,
    candidates: Sequence[WorldStateConfig],
    *,
    train_start: pd.Timestamp,
    train_end: pd.Timestamp,
    holdout_start: pd.Timestamp,
    holdout_end: pd.Timestamp,
    family: str | None = None,
    execution_config: ExecutionConfig | None = None,
    frequency: Literal["daily", "weekly", "monthly"] = "weekly",
    changes_only: bool = False,
) -> WorldWalkForwardResult:
    """Freeze one train-selected rule for an untouched final holdout."""
    pool = tuple(
        candidate
        for candidate in candidates
        if family is None or candidate.family == family
    )
    if not pool:
        raise ValueError("candidate pool must not be empty")
    features = calculate_world_state_features(levels["WORLD_X1"])
    config = execution_config or ExecutionConfig()
    selected = select_world_config(
        levels, features, pool, train_start, train_end, config,
        frequency=frequency, changes_only=changes_only,
    )
    signals = build_state_signals(
        levels, features, selected, holdout_start, holdout_end,
        frequency=frequency, changes_only=changes_only,
    )
    holdout_levels = levels.loc[holdout_start:holdout_end]
    result = _run_period(holdout_levels, signals, config)
    metrics = world_strategy_metrics(result.nav)
    return WorldWalkForwardResult(result, {holdout_start.year: selected}, metrics)


def select_world_config(
    levels: pd.DataFrame,
    features: pd.DataFrame,
    candidates: Sequence[WorldStateConfig],
    start: pd.Timestamp,
    end: pd.Timestamp,
    execution_config: ExecutionConfig,
    *,
    frequency: Literal["daily", "weekly", "monthly"] = "weekly",
    changes_only: bool = False,
) -> WorldStateConfig:
    """Select the highest net train CAGR with deterministic key tie-breaking."""
    train_levels = levels.loc[start:end]
    if len(train_levels) < 2:
        raise ValueError("training period has insufficient observations")
    scores: list[tuple[float, str, WorldStateConfig]] = []
    for candidate in candidates:
        signals = build_state_signals(
            levels, features, candidate, start, end,
            frequency=frequency, changes_only=changes_only,
        )
        result = _run_period(train_levels, signals, execution_config)
        scores.append(
            (float(cagr(result.nav, days_per_year=365.25)), candidate.key, candidate)
        )
    return max(scores, key=lambda item: (item[0], item[1]))[2]


def _run_period(
    levels: pd.DataFrame,
    signals: dict[pd.Timestamp, Allocation],
    execution_config: ExecutionConfig,
) -> BacktestResult:
    valid_signals = {
        timestamp: allocation
        for timestamp, allocation in signals.items()
        if timestamp in levels.index and timestamp != levels.index[-1]
    }
    return run_backtest(
        levels,
        valid_signals,
        initial_cash=100.0,
        execution_config=execution_config,
    )
