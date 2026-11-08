"""Tests for P1 ADX and ATR derived from adjusted OHLC bars."""

from __future__ import annotations

import pandas as pd
import pandas.testing as pdt
import pytest

from portfolio_engine.analytics import calculate_adjusted_ohlc_indicators


def _ohlc(length: int = 40) -> pd.DataFrame:
    index = pd.date_range("2024-01-02", periods=length, freq="B", tz="UTC")
    close = pd.Series([10.0 + 2.0 * position for position in range(length)], index=index)
    return pd.DataFrame(
        {"open": close - 0.5, "high": close + 1.0, "low": close - 1.0, "close": close},
        index=index,
    )


def test_adjusted_ohlc_indicators_use_wilder_atr_and_adx() -> None:
    result = calculate_adjusted_ohlc_indicators(_ohlc(), period=3)

    assert result["atr_pct_3d"].iloc[2] == pytest.approx((8.0 / 3.0) / 14.0)
    assert result["adx_3d"].iloc[4] == pytest.approx(100.0)


def test_adjusted_ohlc_indicators_have_no_future_dependency() -> None:
    ohlc = _ohlc(60)
    cut = 40

    full = calculate_adjusted_ohlc_indicators(ohlc, period=14)
    as_of = calculate_adjusted_ohlc_indicators(ohlc.iloc[: cut + 1], period=14)

    pdt.assert_series_equal(full.iloc[cut], as_of.iloc[-1])


def test_adjusted_ohlc_indicators_reject_incoherent_bars() -> None:
    invalid = _ohlc(20)
    invalid.loc[invalid.index[2], "high"] = invalid.loc[invalid.index[2], "low"] - 1.0

    with pytest.raises(ValueError, match="high greater"):
        calculate_adjusted_ohlc_indicators(invalid)
