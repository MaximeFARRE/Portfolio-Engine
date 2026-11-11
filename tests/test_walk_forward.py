"""Tests for refitted chronological out-of-sample evaluation."""

from __future__ import annotations

import pandas as pd
import pytest

from portfolio_engine.validation import (
    walk_forward_evaluate,
    walk_forward_splits,
)


def _data() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "value": range(8),
            "returns": [0.01, 0.02, -0.01, 0.0, 0.03, -0.02, 0.01, 0.02],
        },
        index=pd.date_range("2024-01-02", periods=8, freq="B"),
    )


def test_walk_forward_fit_never_receives_its_future_test_data() -> None:
    data = _data()
    folds = walk_forward_splits(pd.DatetimeIndex(data.index), train_size=3, test_size=2)
    fitted_end_dates: list[pd.Timestamp] = []
    evaluated_start_dates: list[pd.Timestamp] = []

    def fit(train: pd.DataFrame) -> float:
        fitted_end_dates.append(train.index[-1])
        return float(train["value"].mean())

    def evaluate(model: float, test: pd.DataFrame) -> pd.Series[float]:
        del model
        evaluated_start_dates.append(test.index[0])
        return test["returns"]

    result = walk_forward_evaluate(data, folds, fit, evaluate)

    assert all(
        train_end < test_start
        for train_end, test_start in zip(
            fitted_end_dates, evaluated_start_dates, strict=True
        )
    )
    assert result.out_of_sample_returns.index.equals(data.index[3:7])


def test_walk_forward_rejects_overlapping_test_folds() -> None:
    data = _data()
    folds = walk_forward_splits(
        pd.DatetimeIndex(data.index), train_size=3, test_size=3, step_size=1
    )

    with pytest.raises(ValueError, match="overlap"):
        walk_forward_evaluate(
            data,
            folds,
            lambda train: train,
            lambda _model, test: test["returns"],
        )


def test_walk_forward_rejects_reverse_chronological_fold_order() -> None:
    data = _data()
    folds = walk_forward_splits(pd.DatetimeIndex(data.index), train_size=3, test_size=2)

    with pytest.raises(ValueError, match="chronological order"):
        walk_forward_evaluate(
            data,
            tuple(reversed(folds)),
            lambda train: train,
            lambda _model, test: test["returns"],
        )


def test_walk_forward_rejects_incomplete_or_misaligned_evaluation_returns() -> None:
    data = _data()
    folds = walk_forward_splits(pd.DatetimeIndex(data.index), train_size=3, test_size=2)

    with pytest.raises(ValueError, match="match"):
        walk_forward_evaluate(
            data,
            folds,
            lambda train: train,
            lambda _model, test: test["returns"].iloc[1:],
        )


def test_walk_forward_backtest_continuous_execution() -> None:
    from portfolio_engine.backtest.execution import ExecutionConfig
    from portfolio_engine.strategies import OptimizationStrategy
    from portfolio_engine.validation import walk_forward_backtest

    dates = pd.date_range("2024-01-01", periods=60, freq="B")
    prices = pd.DataFrame(
        {
            "SPY": [100.0 + i * 0.5 for i in range(60)],
            "TLT": [100.0 - i * 0.2 for i in range(60)],
        },
        index=dates,
    )

    strategy = OptimizationStrategy(name="Equal Weight", method="equal_weight")
    folds = walk_forward_splits(dates, train_size=20, test_size=10, step_size=10)
    assert len(folds) >= 3

    exec_config = ExecutionConfig(
        transaction_cost_rate=0.001,
        slippage_rate=0.0005,
    )

    result = walk_forward_backtest(
        prices=prices,
        strategy=strategy,
        folds=folds,
        initial_cash=10_000.0,
        execution_config=exec_config,
        rebalance_frequency="monthly",
    )

    # Starts on the first evaluation bar (the train end of fold 0)
    assert result.nav.index[0] == folds[0].train_index[-1]
    assert result.nav.index[-1] == folds[-1].test_index[-1]
    # Check that fills happened and fees were accounted for
    assert len(result.fills) > 0
    total_costs = sum(f.fill.transaction_cost for f in result.fills)
    assert total_costs > 0
    # Portfolio NAV is positive and continuously tracked
    assert (result.nav > 0).all()


def test_walk_forward_backtest_validates_folds() -> None:
    from portfolio_engine.strategies import OptimizationStrategy
    from portfolio_engine.validation import TimeSplit, walk_forward_backtest

    dates = pd.date_range("2024-01-01", periods=30, freq="B")
    prices = pd.DataFrame({"A": range(30)}, index=dates)
    strategy = OptimizationStrategy(name="Equal Weight", method="equal_weight")

    # Empty folds
    with pytest.raises(ValueError, match="empty"):
        walk_forward_backtest(prices, strategy, [], 10_000.0)

    # Overlapping folds: fold1 test is dates[10:16], fold2 test is dates[14:20]
    fold1 = TimeSplit(dates[:10], dates[10:16])
    fold2 = TimeSplit(dates[5:14], dates[14:20])
    with pytest.raises(ValueError, match="overlap"):
        walk_forward_backtest(prices, strategy, [fold1, fold2], 10_000.0)

    # Reversed fold order
    fold_a = TimeSplit(dates[:10], dates[10:15])
    fold_b = TimeSplit(dates[10:20], dates[20:25])
    with pytest.raises(ValueError, match="chronological"):
        walk_forward_backtest(prices, strategy, [fold_b, fold_a], 10_000.0)


def test_walk_forward_strategy_receives_only_available_history() -> None:
    from portfolio_engine.validation import TimeSplit, walk_forward_backtest

    class InspectStrategy:
        def generate_signals(self, prices, rebalance_dates):
            assert len(rebalance_dates) == 1
            assert prices.index[-1] == rebalance_dates[0]
            return {}

    dates = pd.date_range("2024-01-01", periods=10, freq="D")
    prices = pd.DataFrame({"SPY": [100.0] * len(dates)}, index=dates)
    fold = TimeSplit(dates[:5], dates[5:])
    walk_forward_backtest(prices, InspectStrategy(), [fold], 1000.0)
