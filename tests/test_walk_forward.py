"""Tests for refitted chronological out-of-sample evaluation."""

from __future__ import annotations

import pandas as pd
import pytest

from portfolio_engine.validation_splits import walk_forward_splits
from portfolio_engine.walk_forward import walk_forward_evaluate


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
