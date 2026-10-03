"""Tests for historical and hypothetical stress testing."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.validation.stress import (
    HistoricalScenario,
    factor_stress_test,
    historical_stress_test,
    hypothetical_stress_test,
)


@pytest.fixture
def sample_crisis_returns() -> pd.DataFrame:
    """Multi-year return series covering 2020 COVID crisis window."""
    dates = pd.date_range("2020-01-01", "2020-04-30", freq="B")
    np.random.seed(42)
    # Simulate a crash during Feb-Mar 2020
    df = pd.DataFrame(
        {
            "SPY": np.random.normal(0.0005, 0.01, size=len(dates)),
            "TLT": np.random.normal(0.0002, 0.008, size=len(dates)),
        },
        index=dates,
    )
    # Inject severe negative shock during COVID window (2020-02-19 to 2020-03-23)
    covid_mask = (df.index >= "2020-02-19") & (df.index <= "2020-03-23")
    df.loc[covid_mask, "SPY"] = -0.02
    df.loc[covid_mask, "TLT"] = 0.005
    return df


def test_historical_stress_test_canonical(
    sample_crisis_returns: pd.DataFrame,
) -> None:
    res = historical_stress_test(sample_crisis_returns, scenarios=["2020_COVID"])
    assert isinstance(res, pd.DataFrame)
    assert len(res) == 2  # SPY and TLT
    assert set(res["asset"]) == {"SPY", "TLT"}

    spy_row = res[res["asset"] == "SPY"].iloc[0]
    assert spy_row["scenario"] == "2020_COVID"
    assert spy_row["cumulative_return"] < -0.20
    assert spy_row["worst_day"] == -0.02
    assert spy_row["observations"] > 0

    tlt_row = res[res["asset"] == "TLT"].iloc[0]
    assert tlt_row["cumulative_return"] > 0.0


def test_historical_stress_test_series(
    sample_crisis_returns: pd.DataFrame,
) -> None:
    spy_series = sample_crisis_returns["SPY"]
    res = historical_stress_test(spy_series, scenarios=["2020_COVID"])
    assert isinstance(res, pd.DataFrame)
    assert len(res) == 1
    assert "asset" not in res.columns
    assert res.iloc[0]["scenario"] == "2020_COVID"


def test_historical_stress_test_custom_scenario(
    sample_crisis_returns: pd.DataFrame,
) -> None:
    custom = HistoricalScenario(
        name="CUSTOM_FEB",
        description="February crash",
        start_date="2020-02-20",
        end_date="2020-02-28",
    )
    res = historical_stress_test(sample_crisis_returns["SPY"], scenarios=[custom])
    assert len(res) == 1
    assert res.iloc[0]["scenario"] == "CUSTOM_FEB"


def test_historical_stress_test_invalid_inputs(
    sample_crisis_returns: pd.DataFrame,
) -> None:
    with pytest.raises(ValueError, match="unknown scenario"):
        historical_stress_test(sample_crisis_returns, scenarios=["UNKNOWN_CRISIS"])

    with pytest.raises(ValueError, match="must have a DatetimeIndex"):
        bad_df = sample_crisis_returns.reset_index(drop=True)
        historical_stress_test(bad_df)


def test_hypothetical_stress_test() -> None:
    weights = {"SPY": 0.60, "TLT": 0.40}
    shocks = {"SPY": -0.20, "TLT": +0.05}

    port_shock = hypothetical_stress_test(weights, shocks)
    # 0.60 * (-0.20) + 0.40 * (+0.05) = -0.12 + 0.02 = -0.10
    assert np.isclose(port_shock, -0.10)


def test_hypothetical_stress_test_missing_asset() -> None:
    weights = {"SPY": 0.60, "GLD": 0.40}
    shocks = {"SPY": -0.20}
    with pytest.raises(ValueError, match="shock missing for asset 'GLD'"):
        hypothetical_stress_test(weights, shocks)


def test_factor_stress_test() -> None:
    weights = pd.Series({"AAPL": 0.50, "GOOG": 0.50})
    loadings = pd.DataFrame(
        {
            "MKT": [1.2, 1.0],
            "TECH": [0.8, 0.6],
        },
        index=["AAPL", "GOOG"],
    )
    factor_shocks = {"MKT": -0.10, "TECH": -0.05}

    shock = factor_stress_test(weights, loadings, factor_shocks)
    assert np.isclose(shock, -0.145)


def test_factor_stress_test_missing_asset() -> None:
    weights = pd.Series({"AAPL": 0.50, "MSFT": 0.50})
    loadings = pd.DataFrame({"MKT": [1.2]}, index=["AAPL"])
    with pytest.raises(ValueError, match="missing factor loadings"):
        factor_stress_test(weights, loadings, {"MKT": -0.10})
