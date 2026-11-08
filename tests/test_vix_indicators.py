"""Tests for point-in-time VIX-derived indicators."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pandas.testing as pdt
import pytest

from portfolio_engine.analytics import calculate_vix_curve_indicators, calculate_vix_indicators


def _series(values: np.ndarray) -> pd.Series[float]:
    index = pd.date_range("2022-01-03", periods=len(values), freq="B", tz="UTC")
    return pd.Series(values, index=index, dtype=float)


def test_calculate_vix_indicators_uses_closed_trailing_windows() -> None:
    vix = _series(10.0 + np.arange(760, dtype=float) % 30.0)
    daily_returns = 0.0005 + 0.0002 * np.sin(np.arange(760, dtype=float))
    sp500 = _series(4_000.0 * np.cumprod(1.0 + daily_returns))

    result = calculate_vix_indicators(vix, sp500)

    assert result.columns.tolist() == [
        "vix_percentile_252d",
        "vix_percentile_756d",
        "vix_to_sp500_rv20",
    ]
    final_vix = float(vix.iloc[-1])
    expected_252 = (vix.iloc[-252:] <= final_vix).mean() * 100.0
    expected_756 = (vix.iloc[-756:] <= final_vix).mean() * 100.0
    expected_rv20 = sp500.pct_change().iloc[-20:].std(ddof=1) * math.sqrt(252)
    assert result["vix_percentile_252d"].iloc[-1] == pytest.approx(expected_252)
    assert result["vix_percentile_756d"].iloc[-1] == pytest.approx(expected_756)
    assert result["vix_to_sp500_rv20"].iloc[-1] == pytest.approx(
        (final_vix / 100.0) / expected_rv20
    )


def test_calculate_vix_indicators_has_no_future_dependency() -> None:
    vix = _series(12.0 + np.arange(800, dtype=float) % 20.0)
    sp500 = _series(4_000.0 + np.arange(800, dtype=float))
    cut = 760

    full = calculate_vix_indicators(vix, sp500)
    as_of = calculate_vix_indicators(vix.iloc[: cut + 1], sp500.iloc[: cut + 1])

    pdt.assert_series_equal(full.iloc[cut], as_of.iloc[-1], check_names=False)


def test_calculate_vix_indicators_never_fills_missing_observations() -> None:
    vix = _series(12.0 + np.arange(800, dtype=float) % 20.0)
    sp500 = _series(4_000.0 + np.arange(800, dtype=float))
    vix.iloc[600] = np.nan
    sp500.iloc[780] = np.nan

    result = calculate_vix_indicators(vix, sp500)

    assert pd.isna(result["vix_percentile_252d"].iloc[600:852]).all()
    assert pd.isna(result["vix_to_sp500_rv20"].iloc[780:801]).all()


def test_calculate_vix_indicators_rejects_empty_and_undefined_rv20() -> None:
    vix = _series(np.full(760, 20.0))
    constant_sp500 = _series(np.full(760, 4_000.0))

    result = calculate_vix_indicators(vix, constant_sp500)

    assert result["vix_percentile_252d"].iloc[-1] == 100.0
    assert pd.isna(result["vix_to_sp500_rv20"].iloc[-1])
    with pytest.raises(ValueError, match="vix must not be empty"):
        calculate_vix_indicators(_series(np.array([], dtype=float)), constant_sp500)
    with pytest.raises(ValueError, match="sp500_prices must not be empty"):
        calculate_vix_indicators(vix, _series(np.array([], dtype=float)))


def test_calculate_vix_curve_indicators_uses_only_common_dates() -> None:
    vix = _series(np.array([20.0, 25.0, 30.0, 22.0]))
    vix9d = _series(np.array([24.0, 30.0, 27.0]))
    vix9d.index = vix.index[1:]
    vix3m = _series(np.array([22.0, 28.0, 31.0, 25.0]))

    result = calculate_vix_curve_indicators(vix, vix9d, vix3m)

    assert result.index.tolist() == vix.index[1:].tolist()
    assert result.iloc[0]["vix9d_to_vix"] == pytest.approx(24.0 / 25.0)
    assert result.iloc[-1]["vix_to_vix3m"] == pytest.approx(22.0 / 25.0)


def test_calculate_vix_curve_indicators_rejects_empty_input() -> None:
    populated = _series(np.array([20.0, 21.0]))
    with pytest.raises(ValueError, match="vix9d must not be empty"):
        calculate_vix_curve_indicators(
            populated, _series(np.array([], dtype=float)), populated
        )
