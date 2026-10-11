"""Unit and regression tests for Point-in-Time Macro Regime Attribution."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.attribution.macro_regimes import (
    MacroRegimeAttributionSummary,
    classify_historical_macro_regimes,
    compute_macro_regime_attribution,
)
from portfolio_engine.data.store import DataStore
from portfolio_engine.data.types import MacroPoint


def test_classify_macro_regimes_strict_point_in_time():
    """Ensure no look-ahead bias: publications after date t are never observed on day t."""
    store = DataStore(":memory:")

    # Create 2 releases for INDPRO (growth):
    # Release 1: observed 2020-01-01, published 2020-02-15, value 100.0
    # Release 2: observed 2020-02-01, published 2020-03-15 (after Feb), value 80.0 (crash)
    # Also baseline from 2019: observed 2019-01-01, published 2019-02-15, value 95.0
    points = [
        MacroPoint(
            series_id="INDPRO",
            observation_date="2019-01-01",
            publication_date="2019-02-15T00:00:00Z",
            value=95.0,
            provider="FRED",
        ),
        MacroPoint(
            series_id="INDPRO",
            observation_date="2020-01-01",
            publication_date="2020-02-15T00:00:00Z",
            value=100.0,
            provider="FRED",
        ),
        MacroPoint(
            series_id="INDPRO",
            observation_date="2020-02-01",
            publication_date="2020-03-15T00:00:00Z",
            value=80.0,
            provider="FRED",
        ),
        # CPI (inflation):
        MacroPoint(
            series_id="CPIAUCSL",
            observation_date="2019-01-01",
            publication_date="2019-02-15T00:00:00Z",
            value=250.0,
            provider="FRED",
        ),
        MacroPoint(
            series_id="CPIAUCSL",
            observation_date="2020-01-01",
            publication_date="2020-02-15T00:00:00Z",
            value=255.0,
            provider="FRED",
        ),
        MacroPoint(
            series_id="CPIAUCSL",
            observation_date="2020-02-01",
            publication_date="2020-03-15T00:00:00Z",
            value=254.0,
            provider="FRED",
        ),
    ]
    store.insert_macro_series(points)

    dates = pd.date_range("2020-02-20", "2020-03-20", freq="B")
    regimes = classify_historical_macro_regimes(dates, store=store, fetch_if_missing=False)

    # A partial dataset must not be classified through default macro values.
    assert regimes.empty


def test_classify_macro_regimes_rejects_current_fred_history() -> None:
    """Current revised FRED observations cannot support strict PIT attribution."""

    class CurrentFredStore:
        def get_macro_series(self, series_ids: object) -> pd.DataFrame:
            del series_ids
            return pd.DataFrame(
                {
                    "series_id": ["INDPRO"],
                    "observation_date": [pd.Timestamp("2020-01-01")],
                    "publication_date": [pd.Timestamp("2020-02-15", tz="UTC")],
                    "value": [100.0],
                    "provider": ["fred"],
                }
            )

    regimes = classify_historical_macro_regimes(
        pd.date_range("2020-02-20", periods=5, freq="B"),
        store=CurrentFredStore(),
        fetch_if_missing=False,
    )

    assert regimes.empty


def test_alfred_provider_vintage_parsing():
    """Verify AlfredProvider returns observations with correct vintage publication timestamps."""
    from datetime import date
    from portfolio_engine.data.providers import AlfredProvider

    provider = AlfredProvider()
    assert provider.name == "alfred"

    # Test fetching a real vintage from ALFRED
    pts = provider.fetch_macro_series(
        "CPIAUCSL",
        start=date(2020, 1, 1),
        end=date(2020, 4, 1),
        vintage_date="2020-03-01",
    )
    assert len(pts) > 0
    assert all(p.provider == "alfred" for p in pts)
    # As of vintage 2020-03-01, the latest observation was 2020-01-01 (Feb not released yet)
    max_obs = max(p.observation_date for p in pts)
    assert max_obs <= date(2020, 2, 1)


def test_compute_macro_regime_attribution():
    """Verify empirical regime attribution metrics (CAGR, Vol, Sharpe, active return)."""
    dates = pd.date_range("2020-01-01", periods=100, freq="B")
    
    # 50 days goldilocks (+0.1% daily), 50 days stagflation (-0.1% daily)
    port_ret = pd.Series(
        [0.001] * 50 + [-0.001] * 50,
        index=dates,
    )
    bench_ret = pd.Series(
        [0.0005] * 50 + [-0.002] * 50,
        index=dates,
    )
    asset_ret = pd.DataFrame(
        {
            "SPY": [0.0015] * 50 + [-0.0025] * 50,
            "GLD": [0.0005] * 50 + [0.0005] * 50,
        },
        index=dates,
    )
    weights = {"SPY": 0.5, "GLD": 0.5}

    regime_labels = ["goldilocks"] * 50 + ["stagflation"] * 50
    regimes_df = pd.DataFrame(
        {
            "regime": regime_labels,
            "regime_label": ["Régime 1 : Goldilocks"] * 50 + ["Régime 3 : Stagflation"] * 50,
            "growth_score": [0.5] * 50 + [-0.5] * 50,
            "inflation_score": [-0.2] * 50 + [0.4] * 50,
            "stress_alert": [False] * 50 + [True] * 50,
        },
        index=dates,
    )

    result = compute_macro_regime_attribution(
        portfolio_returns=port_ret,
        benchmark_returns=bench_ret,
        asset_returns=asset_ret,
        weights=weights,
        regimes=regimes_df,
        periods_per_year=252,
    )

    assert isinstance(result, MacroRegimeAttributionSummary)
    assert len(result.regimes) >= 2

    # Check Goldilocks item
    goldilocks = next(r for r in result.regimes if r.regime_id == "goldilocks")
    assert goldilocks.days_count == 50
    assert goldilocks.pct_of_time == 0.5
    assert goldilocks.portfolio_cagr > 0.0
    assert goldilocks.top_asset == "SPY"

    # Check Stagflation item
    stagflation = next(r for r in result.regimes if r.regime_id == "stagflation")
    assert stagflation.days_count == 50
    assert stagflation.portfolio_cagr < 0.0
    # In stagflation, GLD (+0.05% daily) beat SPY (-0.25% daily)
    assert stagflation.top_asset == "GLD"
    assert stagflation.worst_asset == "SPY"


def test_compute_macro_regime_attribution_edge_cases():
    """Verify graceful handling of edge cases (empty inputs, zero returns, missing benchmark)."""
    # 1. Empty portfolio returns
    empty_res = compute_macro_regime_attribution(
        portfolio_returns=pd.Series(dtype=float),
        regimes=pd.DataFrame(),
    )
    assert empty_res.regimes == []

    # 2. Non-overlapping dates
    dates1 = pd.date_range("2020-01-01", periods=10, freq="B")
    dates2 = pd.date_range("2021-01-01", periods=10, freq="B")
    ret = pd.Series([0.01] * 10, index=dates1)
    regimes = pd.DataFrame(
        {"regime": ["goldilocks"] * 10, "growth_score": [0.5] * 10, "inflation_score": [-0.5] * 10},
        index=dates2,
    )
    non_overlap_res = compute_macro_regime_attribution(portfolio_returns=ret, regimes=regimes)
    assert non_overlap_res.regimes == []

    # 3. Constant zero returns without benchmark
    dates_match = pd.date_range("2020-01-01", periods=20, freq="B")
    ret_zero = pd.Series([0.0] * 20, index=dates_match)
    regimes_match = pd.DataFrame(
        {"regime": ["deflation"] * 20, "growth_score": [-0.5] * 20, "inflation_score": [-0.5] * 20},
        index=dates_match,
    )
    zero_res = compute_macro_regime_attribution(portfolio_returns=ret_zero, regimes=regimes_match)
    defl = next(r for r in zero_res.regimes if r.regime_id == "deflation")
    assert defl.days_count == 20
    assert defl.portfolio_cagr == 0.0
    assert defl.benchmark_cagr is None


def test_attribution_does_not_join_disjoint_regime_drawdowns() -> None:
    dates = pd.date_range("2024-01-01", periods=4, freq="B")
    returns = pd.Series([0.10, 0.0, -0.10, 0.0], index=dates)
    regimes = pd.DataFrame(
        {
            "regime": ["goldilocks", "deflation", "goldilocks", "deflation"],
        },
        index=dates,
    )

    result = compute_macro_regime_attribution(portfolio_returns=returns, regimes=regimes)
    goldilocks = next(item for item in result.regimes if item.regime_id == "goldilocks")

    assert goldilocks.portfolio_max_drawdown == 0.0


def test_attribution_uses_return_sharpe_not_cagr_over_volatility() -> None:
    dates = pd.date_range("2024-01-01", periods=4, freq="B")
    returns = pd.Series([0.01, -0.01, 0.01, -0.01], index=dates)
    regimes = pd.DataFrame({"regime": ["goldilocks"] * 4}, index=dates)

    result = compute_macro_regime_attribution(portfolio_returns=returns, regimes=regimes)
    goldilocks = next(item for item in result.regimes if item.regime_id == "goldilocks")

    assert goldilocks.portfolio_sharpe == 0.0
