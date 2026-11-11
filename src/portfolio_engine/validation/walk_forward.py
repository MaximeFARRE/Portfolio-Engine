"""Generic walk-forward fitting and out-of-sample evaluation."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from portfolio_engine.validation.splits import TimeSplit

if TYPE_CHECKING:
    from portfolio_engine.backtest.execution import ExecutionConfig
    from portfolio_engine.backtest.types import BacktestResult
    from portfolio_engine.strategies.strategy import PortfolioStrategy


@dataclass(frozen=True, slots=True)
class WalkForwardResult:
    """Out-of-sample returns produced by chronological refitting."""

    folds: tuple[TimeSplit, ...]
    out_of_sample_returns: pd.Series[float]


def walk_forward_evaluate[ModelT](
    data: pd.DataFrame,
    folds: Sequence[TimeSplit],
    fit: Callable[[pd.DataFrame], ModelT],
    evaluate: Callable[[ModelT, pd.DataFrame], pd.Series[float]],
) -> WalkForwardResult:
    """Refit on every train fold and evaluate only the subsequent test fold.

    ``evaluate`` must return one complete simple-return observation for every
    timestamp in its test fold. Overlapping test folds are rejected so that no
    observation can be counted twice as out-of-sample performance.
    """
    _validate_data(data)
    if not folds:
        raise ValueError("folds must not be empty")

    out_of_sample: list[pd.Series[float]] = []
    seen_test_timestamps: set[pd.Timestamp] = set()
    previous_test_end: pd.Timestamp | None = None
    for fold in folds:
        if (
            not fold.train_index.isin(data.index).all()
            or not fold.test_index.isin(data.index).all()
        ):
            raise ValueError("fold timestamps must be present in data")
        if seen_test_timestamps.intersection(fold.test_index):
            raise ValueError("test folds must not overlap")
        if previous_test_end is not None and fold.test_index[0] <= previous_test_end:
            raise ValueError("test folds must be supplied in chronological order")
        seen_test_timestamps.update(fold.test_index)
        previous_test_end = fold.test_index[-1]

        model = fit(data.loc[fold.train_index].copy())
        returns = evaluate(model, data.loc[fold.test_index].copy())
        _validate_fold_returns(returns, fold.test_index)
        out_of_sample.append(returns)

    return WalkForwardResult(
        folds=tuple(folds),
        out_of_sample_returns=pd.concat(out_of_sample),
    )


def walk_forward_backtest(
    prices: pd.DataFrame,
    strategy: PortfolioStrategy,
    folds: Sequence[TimeSplit],
    initial_cash: float,
    execution_config: ExecutionConfig | None = None,
    *,
    total_return_prices: pd.DataFrame | None = None,
    rebalance_frequency: str = "monthly",
) -> BacktestResult:
    """Run an end-to-end continuous backtest across sequential out-of-sample folds.

    For each chronological fold, signals are generated strictly from data available
    on or before each rebalance date. At fold inception, a signal is issued on the
    final bar of the train fold to execute on the first bar of the test fold.
    The backtest carries cash, positions, and fees continuously across fold boundaries
    without artificial cash resets.
    """
    from portfolio_engine.backtest.engine import run_backtest
    from portfolio_engine.portfolio.state import Allocation

    _validate_data(prices)
    if not folds:
        raise ValueError("folds must not be empty")

    seen_test_timestamps: set[pd.Timestamp] = set()
    previous_test_end: pd.Timestamp | None = None
    for fold in folds:
        if (
            not fold.train_index.isin(prices.index).all()
            or not fold.test_index.isin(prices.index).all()
        ):
            raise ValueError("fold timestamps must be present in prices")
        if seen_test_timestamps.intersection(fold.test_index):
            raise ValueError("test folds must not overlap")
        if previous_test_end is not None and fold.test_index[0] <= previous_test_end:
            raise ValueError("test folds must be supplied in chronological order")
        seen_test_timestamps.update(fold.test_index)
        previous_test_end = fold.test_index[-1]

    freq_code = {
        "monthly": "M",
        "quarterly": "Q",
        "annual": "Y",
    }.get(rebalance_frequency.lower())

    all_signals: dict[pd.Timestamp, Allocation] = {}
    for fold in folds:
        fold_rebalance_dates: list[pd.Timestamp] = [fold.train_index[-1]]
        if freq_code is not None:
            test_idx = fold.test_index
            period_ends = (
                pd.Series(test_idx, index=test_idx)
                .groupby(test_idx.to_period(freq_code))
                .last()
            )
            for pe in period_ends:
                ts = pd.Timestamp(pe)
                if ts < test_idx[-1]:
                    fold_rebalance_dates.append(ts)

        for signal_date in fold_rebalance_dates:
            history = prices.loc[:signal_date]
            all_signals.update(strategy.generate_signals(history, [signal_date]))

    eval_start_ts = folds[0].train_index[-1]
    eval_end_ts = folds[-1].test_index[-1]
    eval_mask = (prices.index >= eval_start_ts) & (prices.index <= eval_end_ts)
    eval_prices = prices.loc[eval_mask]
    eval_tr_prices = (
        total_return_prices.loc[eval_mask] if total_return_prices is not None else None
    )

    return run_backtest(
        prices=eval_prices,
        signals=all_signals,
        initial_cash=initial_cash,
        execution_config=execution_config,
        total_return_prices=eval_tr_prices,
    )


def _validate_data(data: pd.DataFrame) -> None:
    if not isinstance(data, pd.DataFrame):
        raise TypeError("data must be a pandas DataFrame")
    if not isinstance(data.index, pd.DatetimeIndex):
        raise TypeError("data must have a DatetimeIndex")
    if data.index.empty:
        raise ValueError("data must not be empty")
    if (
        data.index.hasnans
        or data.index.has_duplicates
        or not data.index.is_monotonic_increasing
    ):
        raise ValueError(
            "data index must be strictly increasing, unique, and non-missing"
        )


def _validate_fold_returns(
    returns: pd.Series[float], expected_index: pd.DatetimeIndex
) -> None:
    if not isinstance(returns, pd.Series):
        raise TypeError("evaluate must return a pandas Series")
    if not returns.index.equals(expected_index):
        raise ValueError("evaluated returns must match the test fold index exactly")
    if returns.isna().any() or not np.isfinite(returns.to_numpy(dtype=float)).all():
        raise ValueError("evaluated returns must be complete and finite")
    if (returns.to_numpy(dtype=float) < -1.0).any():
        raise ValueError("evaluated returns must not be less than -100%")
