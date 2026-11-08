"""Tests for local P1 indicators derived from qualified BCE series."""

from __future__ import annotations

import math

import pandas as pd
import pandas.testing as pdt
import pytest

from portfolio_engine.analytics import calculate_bce_market_indicators


def _series(values: list[float], *, start: str = "2024-01-02") -> pd.Series[float]:
    index = pd.date_range(start, periods=len(values), freq="B", tz="UTC")
    return pd.Series(values, index=index, dtype=float)


def _indicators(length: int = 260) -> pd.DataFrame:
    return calculate_bce_market_indicators(
        _series([1.05 + 0.001 * position for position in range(length)]),
        _series([3.0 + 0.002 * position for position in range(length)]),
        _series([2.0 + 0.001 * position for position in range(length)]),
        _series([3.0 + 0.0015 * position for position in range(length)]),
    )


def test_calculate_bce_market_indicators_uses_expected_conventions() -> None:
    result = _indicators()

    assert result.columns.tolist() == [
        "eurusd_return_1d",
        "eurusd_return_5d",
        "eurusd_return_20d",
        "eurusd_return_60d",
        "eurusd_return_126d",
        "eurusd_return_252d",
        "eurusd_realized_volatility_20d",
        "eurusd_realized_volatility_60d",
        "eurusd_realized_volatility_126d",
        "estr_level",
        "estr_change_5d_bps",
        "estr_change_20d_bps",
        "estr_change_60d_bps",
        "euro_curve_2y_level",
        "euro_curve_10y_level",
        "euro_curve_10y2y_level",
        "euro_curve_2y_change_5d_bps",
        "euro_curve_10y_change_5d_bps",
        "euro_curve_10y2y_change_5d_bps",
        "euro_curve_2y_change_20d_bps",
        "euro_curve_10y_change_20d_bps",
        "euro_curve_10y2y_change_20d_bps",
        "euro_curve_2y_change_60d_bps",
        "euro_curve_10y_change_60d_bps",
        "euro_curve_10y2y_change_60d_bps",
    ]
    last = result.iloc[-1]
    assert last["eurusd_return_5d"] == pytest.approx(1.309 / 1.304 - 1.0)
    assert last["estr_change_20d_bps"] == pytest.approx(4.0)
    assert last["euro_curve_10y2y_level"] == pytest.approx(1.1295)
    assert last["euro_curve_10y2y_change_60d_bps"] == pytest.approx(3.0)
    expected_volatility = _series(
        [1.05 + 0.001 * position for position in range(260)]
    ).pct_change().iloc[-20:].std(ddof=1) * math.sqrt(252)
    assert last["eurusd_realized_volatility_20d"] == pytest.approx(expected_volatility)


def test_calculate_bce_market_indicators_uses_common_curve_dates_without_fill() -> None:
    eur_usd = _series([1.0 + 0.01 * position for position in range(10)])
    estr = _series([3.0] * 10)
    curve_2y = _series([2.0 + 0.01 * position for position in range(10)])
    curve_10y = _series(
        [3.0 + 0.01 * position for position in range(9)], start="2024-01-03"
    )

    result = calculate_bce_market_indicators(eur_usd, estr, curve_2y, curve_10y)

    assert pd.isna(result.loc[curve_2y.index[0], "euro_curve_10y2y_level"])
    assert result.loc[curve_10y.index[0], "euro_curve_10y2y_level"] == pytest.approx(
        0.99
    )
    assert pd.isna(result.loc[curve_10y.index[4], "euro_curve_10y2y_change_5d_bps"])


def test_calculate_bce_market_indicators_has_no_future_dependency() -> None:
    eur_usd = _series([1.0 + 0.001 * position for position in range(260)])
    estr = _series([3.0 + 0.001 * position for position in range(260)])
    curve_2y = _series([2.0 + 0.001 * position for position in range(260)])
    curve_10y = _series([3.0 + 0.0015 * position for position in range(260)])
    cut = 200

    full = calculate_bce_market_indicators(eur_usd, estr, curve_2y, curve_10y)
    as_of = calculate_bce_market_indicators(
        eur_usd.iloc[: cut + 1],
        estr.iloc[: cut + 1],
        curve_2y.iloc[: cut + 1],
        curve_10y.iloc[: cut + 1],
    )

    pdt.assert_series_equal(full.iloc[cut], as_of.iloc[-1])


def test_calculate_bce_market_indicators_rejects_empty_input() -> None:
    populated = _series([1.0, 1.1])
    with pytest.raises(ValueError, match="estr must not be empty"):
        calculate_bce_market_indicators(
            populated, pd.Series(dtype=float), populated, populated
        )
