"""Manually calculated reference tests for canonical return calculations."""

from __future__ import annotations

import math
from typing import cast

import pandas as pd
import pytest

from portfolio_engine.returns import (
    annualized_arithmetic_return,
    cagr,
    cumulative_returns,
    log_returns,
    simple_returns,
)


def _prices(values: list[float]) -> pd.Series[float]:
    return pd.Series(
        values,
        index=pd.date_range("2024-01-02", periods=len(values), freq="B"),
        dtype=float,
    )


def _assert_values(actual: pd.Series[float], expected: list[float]) -> None:
    for observed, expected_value in zip(actual.tolist(), expected, strict=True):
        if math.isnan(expected_value):
            assert math.isnan(observed)
        else:
            assert observed == pytest.approx(expected_value)


def test_constant_prices_have_zero_returns() -> None:
    prices = _prices([100.0, 100.0, 100.0])

    _assert_values(simple_returns(prices), [math.nan, 0.0, 0.0])
    _assert_values(log_returns(prices), [math.nan, 0.0, 0.0])
    _assert_values(cumulative_returns(simple_returns(prices)), [math.nan, 0.0, 0.0])


def test_integer_prices_are_supported() -> None:
    prices = pd.Series(
        [100, 110],
        index=pd.date_range("2024-01-02", periods=2, freq="B"),
    )

    _assert_values(simple_returns(prices), [math.nan, 0.1])


def test_empty_datetime_series_remains_empty() -> None:
    empty = cast(
        "pd.Series[float]", pd.Series([], index=pd.DatetimeIndex([]), dtype=float)
    )

    assert simple_returns(empty).empty
    assert log_returns(empty).empty
    assert cumulative_returns(empty).empty


def test_known_prices_match_independent_manual_reference() -> None:
    prices = _prices([100.0, 110.0, 99.0, 108.9])

    simple = simple_returns(prices)
    logarithmic = log_returns(prices)
    cumulative = cumulative_returns(simple)

    # Manual reference: 100 -> 110 -> 99 -> 108.9 gives +10%, -10%, +10%.
    _assert_values(simple, [math.nan, 0.1, -0.1, 0.1])
    _assert_values(logarithmic, [math.nan, math.log(1.1), math.log(0.9), math.log(1.1)])
    _assert_values(cumulative, [math.nan, 0.1, -0.01, 0.089])


def test_price_decline_compounds_correctly() -> None:
    prices = _prices([100.0, 80.0, 60.0])

    cumulative = cumulative_returns(simple_returns(prices))

    _assert_values(cumulative, [math.nan, -0.2, -0.4])


def test_missing_price_propagates_without_forward_fill() -> None:
    prices = _prices([100.0, math.nan, 121.0])

    simple = simple_returns(prices)
    logarithmic = log_returns(prices)

    assert simple.isna().all()
    assert logarithmic.isna().all()


def test_interior_missing_return_invalidates_later_cumulative_returns() -> None:
    returns = _prices([0.0, 0.1, math.nan, 0.1])

    cumulative = cumulative_returns(returns)

    _assert_values(cumulative, [0.0, 0.1, math.nan, math.nan])


def test_missing_dates_are_not_filled_or_inferred() -> None:
    prices = pd.Series(
        [100.0, 110.0],
        index=pd.to_datetime(["2024-01-02", "2024-01-05"]),
    )

    result = simple_returns(prices)

    assert result.index.equals(prices.index)
    _assert_values(result, [math.nan, 0.1])


def test_single_observation_has_no_return() -> None:
    prices = _prices([100.0])

    assert simple_returns(prices).isna().all()
    assert log_returns(prices).isna().all()
    assert cumulative_returns(simple_returns(prices)).isna().all()


@pytest.mark.parametrize("invalid_price", [0.0, -1.0, math.inf, -math.inf])
def test_invalid_prices_are_rejected(invalid_price: float) -> None:
    prices = _prices([100.0, invalid_price])

    with pytest.raises(ValueError):
        simple_returns(prices)


def test_boolean_prices_are_rejected() -> None:
    prices = pd.Series(
        [True, False],
        index=pd.date_range("2024-01-02", periods=2, freq="B"),
    )

    with pytest.raises(TypeError, match="numeric dtype"):
        simple_returns(cast("pd.Series[float]", prices))


def test_return_below_negative_one_hundred_percent_is_rejected() -> None:
    returns = _prices([0.0, -1.01])

    with pytest.raises(ValueError, match="less than -100%"):
        cumulative_returns(returns)


def test_non_datetime_index_is_rejected() -> None:
    prices = pd.Series([100.0, 110.0])

    with pytest.raises(TypeError, match="DatetimeIndex"):
        simple_returns(prices)


@pytest.mark.parametrize(
    "index",
    [
        pd.to_datetime(["2024-01-02", "2024-01-02"]),
        pd.to_datetime(["2024-01-03", "2024-01-02"]),
        pd.DatetimeIndex([pd.Timestamp("2024-01-02"), pd.NaT]),
    ],
)
def test_invalid_datetime_indexes_are_rejected(index: pd.DatetimeIndex) -> None:
    prices = pd.Series([100.0, 110.0], index=index)

    with pytest.raises(ValueError):
        simple_returns(prices)


def test_log_returns_reject_invalid_prices() -> None:
    prices = _prices([100.0, 0.0])

    with pytest.raises(ValueError, match="strictly positive"):
        log_returns(prices)


def test_cumulative_returns_reject_infinite_input() -> None:
    returns = _prices([0.0, math.inf])

    with pytest.raises(ValueError, match="infinite"):
        cumulative_returns(returns)


def test_cagr_one_year_matches_manual_reference() -> None:
    wealth = pd.Series(
        [100.0, 110.0], index=pd.to_datetime(["2023-01-01", "2024-01-01"])
    )

    assert cagr(wealth) == pytest.approx(0.1)


def test_cagr_two_years_matches_manual_reference() -> None:
    wealth = pd.Series(
        [100.0, 121.0], index=pd.to_datetime(["2022-01-01", "2024-01-01"])
    )

    assert cagr(wealth) == pytest.approx(math.sqrt(1.21) - 1.0)


def test_cagr_handles_negative_performance() -> None:
    wealth = pd.Series(
        [100.0, 81.0], index=pd.to_datetime(["2022-01-01", "2024-01-01"])
    )

    assert cagr(wealth) == pytest.approx(-0.1)


def test_cagr_uses_elapsed_time_for_irregular_dates() -> None:
    wealth = pd.Series(
        [100.0, 125.0, 110.0],
        index=pd.to_datetime(["2023-01-01", "2023-06-15", "2024-01-01"]),
    )

    assert cagr(wealth) == pytest.approx(0.1)


def test_cagr_annualizes_a_period_shorter_than_one_year() -> None:
    wealth = pd.Series(
        [100.0, 105.0], index=pd.to_datetime(["2023-01-01", "2023-07-02"])
    )

    expected = 1.05 ** (365.0 / 182.0) - 1.0
    assert cagr(wealth) == pytest.approx(expected)


def test_cagr_constant_wealth_is_zero() -> None:
    wealth = pd.Series(
        [100.0, 100.0], index=pd.to_datetime(["2023-01-01", "2024-01-01"])
    )

    assert cagr(wealth) == pytest.approx(0.0)


def test_cagr_rejects_missing_or_insufficient_wealth() -> None:
    missing = pd.Series(
        [100.0, math.nan], index=pd.to_datetime(["2023-01-01", "2024-01-01"])
    )
    single = pd.Series([100.0], index=pd.to_datetime(["2023-01-01"]))
    invalid = pd.Series(
        [100.0, 0.0], index=pd.to_datetime(["2023-01-01", "2024-01-01"])
    )

    with pytest.raises(ValueError, match="missing"):
        cagr(missing)
    with pytest.raises(ValueError, match="at least two"):
        cagr(single)
    with pytest.raises(ValueError, match="strictly positive"):
        cagr(invalid)


def test_cagr_uses_configured_day_count_convention() -> None:
    wealth = pd.Series(
        [100.0, 110.0], index=pd.to_datetime(["2023-01-01", "2024-01-01"])
    )

    assert cagr(wealth, days_per_year=360.0) == pytest.approx(
        1.1 ** (360.0 / 365.0) - 1
    )


def test_arithmetic_annualized_return_uses_configured_periods() -> None:
    returns = _prices([0.01, 0.02, -0.01])

    assert annualized_arithmetic_return(
        returns, periods_per_year=12.0
    ) == pytest.approx(0.08)


def test_arithmetic_annualized_return_is_not_cagr() -> None:
    returns = _prices([0.1, -0.1])

    assert annualized_arithmetic_return(returns, periods_per_year=1.0) == pytest.approx(
        0.0
    )


@pytest.mark.parametrize("invalid_periods", [0.0, -1.0, math.inf, math.nan])
def test_annualization_conventions_must_be_positive_and_finite(
    invalid_periods: float,
) -> None:
    wealth = pd.Series(
        [100.0, 110.0], index=pd.to_datetime(["2023-01-01", "2024-01-01"])
    )
    returns = _prices([0.01])

    with pytest.raises(ValueError, match="positive and finite"):
        cagr(wealth, days_per_year=invalid_periods)
    with pytest.raises(ValueError, match="positive and finite"):
        annualized_arithmetic_return(returns, periods_per_year=invalid_periods)


def test_arithmetic_annualized_return_rejects_missing_or_empty_returns() -> None:
    missing = _prices([0.01, math.nan])
    empty = cast(
        "pd.Series[float]", pd.Series([], index=pd.DatetimeIndex([]), dtype=float)
    )

    with pytest.raises(ValueError, match="missing"):
        annualized_arithmetic_return(missing)
    with pytest.raises(ValueError, match="empty"):
        annualized_arithmetic_return(empty)


def test_arithmetic_annualized_return_rejects_invalid_loss() -> None:
    returns = _prices([-1.01])

    with pytest.raises(ValueError, match="less than -100%"):
        annualized_arithmetic_return(returns)
