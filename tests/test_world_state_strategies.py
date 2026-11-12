"""Tests for dynamic World state signals and walk-forward selection."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.backtest import ExecutionConfig
from portfolio_engine.research.world_state_signals import build_state_signals
from portfolio_engine.research.world_state_strategies import (
    WorldStateConfig,
    calculate_world_state_features,
    default_world_state_candidates,
)
from portfolio_engine.research.world_walk_forward import (
    run_world_holdout,
    run_world_walk_forward,
)


def _levels() -> pd.DataFrame:
    dates = pd.date_range("2012-01-02", "2016-12-30", freq="B")
    x1_returns = np.full(len(dates), 0.0003)
    x2_returns = np.full(len(dates), 0.0007)
    return pd.DataFrame(
        {
            "WORLD_X1": 100.0 * np.cumprod(1.0 + x1_returns),
            "WORLD_X2": 100.0 * np.cumprod(1.0 + x2_returns),
            "USD_TBILL_3M": np.full(len(dates), 100.0),
        },
        index=dates,
    )


def test_default_grid_contains_45_frozen_candidates() -> None:
    candidates = default_world_state_candidates()

    assert len(candidates) == 45
    counts = {
        family: sum(c.family == family for c in candidates)
        for family in ("S01", "S02", "S03", "S04")
    }
    assert counts == {
        "S01": 12,
        "S02": 9,
        "S03": 8,
        "S04": 16,
    }


def test_trend_signals_are_weekly_and_use_only_trailing_data() -> None:
    levels = _levels()
    config = WorldStateConfig("S01", 100, 0.0)
    cutoff = pd.Timestamp("2014-12-31")
    features = calculate_world_state_features(levels["WORLD_X1"])
    original = build_state_signals(levels, features, config, levels.index[0], cutoff)

    changed = levels.copy()
    changed.loc[changed.index > cutoff, "WORLD_X1"] *= 10.0
    changed_features = calculate_world_state_features(changed["WORLD_X1"])
    repeated = build_state_signals(
        changed, changed_features, config, changed.index[0], cutoff
    )

    assert original == repeated
    assert original
    assert all(timestamp.weekday() <= 4 for timestamp in original)
    last = original[max(original)]
    exposure = sum(
        weight * (2.0 if instrument.symbol == "WORLD_X2" else 1.0)
        for instrument, weight in last.weights.items()
        if instrument.symbol != "USD_TBILL_3M"
    )
    assert exposure == pytest.approx(2.0)


def test_walk_forward_and_holdout_freeze_train_selected_rules() -> None:
    levels = _levels()
    candidates = (
        WorldStateConfig("S01", 100, 0.0),
        WorldStateConfig("S01", 100, 0.05),
    )
    execution = ExecutionConfig(transaction_cost_rate=0.0005)

    walk_forward = run_world_walk_forward(
        levels,
        candidates,
        first_test_year=2014,
        last_test_year=2015,
        train_years=1,
        execution_config=execution,
    )
    holdout = run_world_holdout(
        levels,
        candidates,
        train_start=pd.Timestamp("2013-01-01"),
        train_end=pd.Timestamp("2015-12-31"),
        holdout_start=pd.Timestamp("2016-01-01"),
        holdout_end=pd.Timestamp("2016-12-31"),
        execution_config=execution,
    )

    assert set(walk_forward.selections) == {2014, 2015}
    assert walk_forward.metrics.cagr > 0.0
    assert holdout.selections[2016] in candidates
    assert holdout.backtest.nav.index.min().year == 2016


def test_configurable_frequency_and_state_changes() -> None:
    levels = _levels()
    features = calculate_world_state_features(levels["WORLD_X1"])
    config = WorldStateConfig("S01", 250, 0.02)
    start, end = pd.Timestamp("2014-01-01"), pd.Timestamp("2014-03-31")
    daily = build_state_signals(levels, features, config, start, end, frequency="daily")
    monthly = build_state_signals(levels, features, config, start, end, frequency="monthly")
    changes = build_state_signals(
        levels, features, config, start, end, frequency="daily", changes_only=True
    )
    assert len(daily) > len(monthly) == 3
    assert list(monthly) == [pd.Timestamp("2014-01-31"), pd.Timestamp("2014-02-28"), end]
    assert len(changes) == 1
    with pytest.raises(ValueError, match="unsupported signal frequency"):
        build_state_signals(levels, features, config, start, end, frequency="invalid")  # type: ignore[arg-type]


def test_momentum_supports_asymmetric_thresholds() -> None:
    from portfolio_engine.research.world_state_strategies import state_for_date

    dates = pd.date_range("2020-01-01", periods=5)
    levels = pd.Series(100.0, index=dates)
    features = pd.DataFrame({"momentum_252": [0.21, 0.10, -0.05, -0.10, -0.20]}, index=dates)
    config = WorldStateConfig("S02", 252, 0.20, lower_threshold=-0.10)
    assert [state_for_date(config, date, levels, features) for date in dates] == [
        "A", "O", "M", "D", "D"
    ]
    assert "lower-0.1" in config.key


def test_daily_state_change_executes_on_next_observation() -> None:
    from portfolio_engine.backtest import run_backtest

    levels = _levels().loc["2013-01-01":"2014-06-30"]
    features = calculate_world_state_features(levels["WORLD_X1"])
    signals = build_state_signals(
        levels, features, WorldStateConfig("S01", 250, 0.02),
        levels.index[0], levels.index[-1], frequency="daily", changes_only=True,
    )
    first_signal = min(signals)
    result = run_backtest(levels, signals, initial_cash=100.0)
    assert result.fills
    assert min(fill.timestamp for fill in result.fills) == levels.index[
        levels.index.get_loc(first_signal) + 1
    ]


def test_holdout_supports_daily_decisions() -> None:
    levels = _levels()
    result = run_world_holdout(
        levels, (WorldStateConfig("S01", 100, 0.02),),
        train_start=pd.Timestamp("2013-01-01"),
        train_end=pd.Timestamp("2015-12-31"),
        holdout_start=pd.Timestamp("2016-01-01"),
        holdout_end=pd.Timestamp("2016-12-31"),
        frequency="daily", changes_only=True,
    )
    assert result.backtest.fills


def test_state_signals_accept_nasdaq_instruments() -> None:
    levels = _levels().rename(columns={
        "WORLD_X1": "NASDAQ_X1", "WORLD_X2": "NASDAQ_X2", "USD_TBILL_3M": "RESERVE"
    })
    features = calculate_world_state_features(levels["NASDAQ_X1"])
    signals = build_state_signals(
        levels, features, WorldStateConfig("S02", 252, 0.20, lower_threshold=-0.10),
        levels.index[0], levels.index[-1], frequency="daily", changes_only=True,
        x1_symbol="NASDAQ_X1", x2_symbol="NASDAQ_X2", reserve_symbol="RESERVE",
    )
    assert signals
    assert {instrument.symbol for allocation in signals.values() for instrument in allocation.weights} <= {
        "NASDAQ_X1", "NASDAQ_X2", "RESERVE"
    }
    with pytest.raises(ValueError, match="distinct columns"):
        build_state_signals(
            levels, features, WorldStateConfig("S01", 250, 0.02),
            levels.index[0], levels.index[-1], x1_symbol="NASDAQ_X1",
            x2_symbol="NASDAQ_X1", reserve_symbol="RESERVE",
        )
