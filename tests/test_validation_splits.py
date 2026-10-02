"""Tests for chronological validation splits."""

from __future__ import annotations

import pandas as pd
import pytest

from portfolio_engine.validation_splits import (
    rolling_oos_splits,
    train_test_split,
    walk_forward_splits,
)


def _index(periods: int = 10) -> pd.DatetimeIndex:
    return pd.date_range("2024-01-02", periods=periods, freq="B")


def test_train_test_split_is_strictly_chronological() -> None:
    index = _index()

    split = train_test_split(index, train_size=6)

    assert split.train_index.equals(index[:6])
    assert split.test_index.equals(index[6:])
    assert split.train_index[-1] < split.test_index[0]


def test_walk_forward_splits_keep_test_data_strictly_after_train_data() -> None:
    index = _index()

    splits = walk_forward_splits(index, train_size=4, test_size=2)

    assert [(len(split.train_index), len(split.test_index)) for split in splits] == [
        (4, 2),
        (4, 2),
        (4, 2),
    ]
    assert [split.test_index[0] for split in splits] == [index[4], index[6], index[8]]
    assert all(split.train_index[-1] < split.test_index[0] for split in splits)


def test_expanding_and_rolling_oos_windows_have_explicit_semantics() -> None:
    index = _index()

    expanding = walk_forward_splits(index, train_size=4, test_size=2, expanding=True)
    rolling = rolling_oos_splits(index, train_size=4, test_size=2)

    assert [len(split.train_index) for split in expanding] == [4, 6, 8]
    assert [len(split.train_index) for split in rolling] == [4, 4, 4]


@pytest.mark.parametrize("train_size", [0, 10])
def test_train_test_split_rejects_invalid_sizes(train_size: int) -> None:
    with pytest.raises(ValueError):
        train_test_split(_index(), train_size)


def test_walk_forward_rejects_a_too_short_or_invalid_index() -> None:
    with pytest.raises(ValueError, match="too short"):
        walk_forward_splits(_index(5), train_size=4, test_size=2)
    with pytest.raises(ValueError, match="increasing"):
        walk_forward_splits(pd.to_datetime(["2024-01-03", "2024-01-02"]), 1, 1)
