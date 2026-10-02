"""Strict chronological splits for train/test and out-of-sample validation."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True, slots=True)
class TimeSplit:
    """A disjoint chronological train and test period."""

    train_index: pd.DatetimeIndex
    test_index: pd.DatetimeIndex

    def __post_init__(self) -> None:
        _validate_index(self.train_index, "train_index")
        _validate_index(self.test_index, "test_index")
        if self.train_index[-1] >= self.test_index[0]:
            raise ValueError("train period must end before the test period begins")


def train_test_split(index: pd.DatetimeIndex, train_size: int) -> TimeSplit:
    """Split one chronological index into a train prefix and test suffix."""
    _validate_index(index, "index")
    if not 0 < train_size < len(index):
        raise ValueError("train_size must leave at least one test observation")
    return TimeSplit(index[:train_size], index[train_size:])


def walk_forward_splits(
    index: pd.DatetimeIndex,
    train_size: int,
    test_size: int,
    step_size: int | None = None,
    expanding: bool = False,
) -> tuple[TimeSplit, ...]:
    """Create sequential train/test folds with strictly future test windows.

    Fixed-size train windows roll forward by default. Set ``expanding=True``
    to retain every prior training observation. ``step_size`` defaults to the
    test size, producing non-overlapping out-of-sample windows.
    """
    _validate_index(index, "index")
    if train_size <= 0 or test_size <= 0:
        raise ValueError("train_size and test_size must be positive")
    effective_step = test_size if step_size is None else step_size
    if effective_step <= 0:
        raise ValueError("step_size must be positive")

    splits: list[TimeSplit] = []
    train_end = train_size
    while train_end + test_size <= len(index):
        train_start = 0 if expanding else train_end - train_size
        splits.append(
            TimeSplit(
                index[train_start:train_end], index[train_end : train_end + test_size]
            )
        )
        train_end += effective_step
    if not splits:
        raise ValueError("index is too short for one walk-forward fold")
    return tuple(splits)


def rolling_oos_splits(
    index: pd.DatetimeIndex, train_size: int, test_size: int
) -> tuple[TimeSplit, ...]:
    """Create rolling fixed-window, non-overlapping out-of-sample folds."""
    return walk_forward_splits(index, train_size, test_size, expanding=False)


def _validate_index(index: pd.DatetimeIndex, name: str) -> None:
    if not isinstance(index, pd.DatetimeIndex):
        raise TypeError(f"{name} must be a DatetimeIndex")
    if index.empty:
        raise ValueError(f"{name} must not be empty")
    if index.hasnans or index.has_duplicates or not index.is_monotonic_increasing:
        raise ValueError(f"{name} must be strictly increasing, unique, and non-missing")
