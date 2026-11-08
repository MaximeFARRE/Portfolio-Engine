"""Tests for Total Return index calculation."""

from __future__ import annotations

from datetime import UTC, datetime

import pandas as pd
import pytest

from portfolio_engine.data import adjust_ohlc_to_total_return, compute_total_return_series


def test_compute_total_return_without_actions() -> None:
    dates = pd.to_datetime(
        [
            datetime(2024, 1, 2, tzinfo=UTC),
            datetime(2024, 1, 3, tzinfo=UTC),
            datetime(2024, 1, 4, tzinfo=UTC),
        ]
    )
    raw_prices = pd.Series([100.0, 105.0, 110.0], index=dates, name="XYZ")

    tr = compute_total_return_series(raw_prices, initial_value=100.0)

    # Without dividends/splits, TR exactly tracks raw price percentage change
    assert tr.tolist() == pytest.approx([100.0, 105.0, 110.0])


def test_compute_total_return_with_dividend() -> None:
    dates = pd.to_datetime(
        [
            datetime(2024, 1, 2, tzinfo=UTC),
            datetime(2024, 1, 3, tzinfo=UTC),
            datetime(2024, 1, 4, tzinfo=UTC),
        ]
    )
    # Price drops from 100 to 98 on ex-date because a $3 dividend is detached
    # Return from day 1 to day 2 is (98 + 3) / 100 - 1 = +1%
    raw_prices = pd.Series([100.0, 98.0, 102.0], index=dates, name="XYZ")
    actions = pd.DataFrame(
        {
            "timestamp": [datetime(2024, 1, 3, tzinfo=UTC)],
            "action_type": ["dividend"],
            "value": [3.0],
        }
    )

    tr = compute_total_return_series(raw_prices, actions, initial_value=100.0)

    assert tr.iloc[0] == pytest.approx(100.0)
    assert tr.iloc[1] == pytest.approx(101.0)  # +1%
    # Day 3 return: 102 / 98 - 1 = +4.0816% -> TR = 101.0 * (102 / 98) = 105.1224
    assert tr.iloc[2] == pytest.approx(101.0 * (102.0 / 98.0))


def test_compute_total_return_with_stock_split() -> None:
    dates = pd.to_datetime(
        [
            datetime(2024, 1, 2, tzinfo=UTC),
            datetime(2024, 1, 3, tzinfo=UTC),
        ]
    )
    # 2:1 split: raw price halves from 100 to 50, but value is unchanged (+0% return)
    raw_prices = pd.Series([100.0, 50.0], index=dates, name="XYZ")
    actions = pd.DataFrame(
        {
            "timestamp": [datetime(2024, 1, 3, tzinfo=UTC)],
            "action_type": ["split"],
            "value": [2.0],
        }
    )

    tr = compute_total_return_series(raw_prices, actions, initial_value=100.0)

    assert tr.iloc[0] == pytest.approx(100.0)
    assert tr.iloc[1] == pytest.approx(100.0)


def test_compute_total_return_validates_inputs() -> None:
    with pytest.raises(TypeError, match="pandas Series"):
        compute_total_return_series([100.0, 105.0])  # type: ignore[arg-type]

    with pytest.raises(ValueError, match="DatetimeIndex"):
        compute_total_return_series(pd.Series([100.0, 105.0]))


def test_adjust_ohlc_to_total_return_keeps_components_on_close_scale() -> None:
    index = pd.to_datetime(
        [datetime(2024, 1, 2, tzinfo=UTC), datetime(2024, 1, 3, tzinfo=UTC)]
    )
    raw_ohlc = pd.DataFrame(
        {"open": [100.0, 99.0], "high": [102.0, 100.0], "low": [99.0, 97.0], "close": [100.0, 98.0]},
        index=index,
    )
    total_return = pd.Series([100.0, 101.0], index=index)

    adjusted = adjust_ohlc_to_total_return(raw_ohlc, total_return)

    assert adjusted["close"].tolist() == pytest.approx([100.0, 101.0])
    assert adjusted.iloc[1]["high"] == pytest.approx(100.0 * 101.0 / 98.0)
