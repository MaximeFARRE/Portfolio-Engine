"""Unit tests for the Commodity Market Monitor and quantitative analytics engine."""

from __future__ import annotations

from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.analytics.commodity_monitor import (
    CommodityMarketMonitorResult,
    CommodityProfile,
    compute_commodity_market_monitor,
    compute_commodity_profile,
    compute_cot_positioning_metrics,
    compute_real_price_series,
    compute_relative_ratios,
    generate_commodity_insights,
)
from portfolio_engine.data.store import DataStore
from portfolio_engine.data.types import COTReportPoint, MacroPoint, MarketBar


@pytest.fixture(autouse=True)
def stub_external_sources(monkeypatch: pytest.MonkeyPatch) -> None:
    """Mock external network calls so tests run 100% offline and deterministic."""
    monkeypatch.setattr(DataStore, "ensure_market_data", lambda *args, **kwargs: None)
    monkeypatch.setattr(DataStore, "ensure_macro_series", lambda *args, **kwargs: None)
    monkeypatch.setattr("portfolio_engine.analytics.commodity_monitor.CFTCProvider.fetch_cot_reports", lambda *args, **kwargs: [])


def test_compute_real_price_series_no_look_ahead() -> None:
    """Validate CPI-deflated real prices preserve point-in-time property without look-ahead."""
    dates = pd.date_range("2020-01-01", "2020-01-05", freq="D")
    nominal_prices = pd.Series([100.0, 105.0, 102.0, 110.0, 115.0], index=dates)

    # Monthly CPI: Jan 2020 = 200, Feb 2020 = 250
    cpi_dates = pd.date_range("2019-12-01", "2020-02-01", freq="MS")
    cpi_series = pd.Series([190.0, 200.0, 250.0], index=cpi_dates)

    real_p = compute_real_price_series(nominal_prices, cpi_series)

    assert len(real_p) == len(nominal_prices)
    # The latest CPI is 250.0. All Jan 2020 prices are deflated by 200.0 -> scaled by (250 / 200) = 1.25
    expected_first = 100.0 * (250.0 / 200.0)
    assert pytest.approx(real_p.iloc[0], rel=1e-4) == expected_first


def test_cot_positioning_metrics() -> None:
    """Test 3-year percentile, Z-score, and sentiment classification from COT reports."""
    # Build 100 weekly reports with varying net speculative % of OI
    pts = []
    base_date = date(2024, 1, 2)
    from datetime import timedelta
    for i in range(100):
        rep_date = base_date + timedelta(days=7 * i)
        pub_date = datetime.combine(rep_date + timedelta(days=3), datetime.min.time(), tzinfo=UTC)
        net_pct = 10.0 + (i * 0.5)  # increasing from 10% to 59.5%
        pts.append(
            COTReportPoint(
                market_name="GOLD - COMMODITY EXCHANGE INC.",
                commodity="GOLD",
                report_date=rep_date,
                publication_date=pub_date,
                noncomm_long=100000.0 + i * 1000,
                noncomm_short=50000.0,
                open_interest=200000.0,
                net_speculative=50000.0 + i * 1000,
                net_speculative_pct_oi=net_pct,
            )
        )

    metrics = compute_cot_positioning_metrics(pts)
    assert metrics["report_date"] is not None
    assert metrics["net_speculative_pct_oi"] == pytest.approx(59.5, abs=0.1)
    # Since it's monotonically increasing, latest is 100th percentile
    assert metrics["cot_3y_percentile"] == 100.0
    assert metrics["positioning_sentiment"] == "crowded_long"

    # Test empty reports fallback
    empty_metrics = compute_cot_positioning_metrics([])
    assert empty_metrics["positioning_sentiment"] == "neutral"
    assert empty_metrics["cot_3y_percentile"] == 50.0


def test_compute_relative_ratios() -> None:
    """Test cross-asset relative value ratio computations."""
    dates = pd.date_range("2024-01-01", periods=100, freq="B")
    price_map = {
        "gold": pd.Series(np.linspace(2000, 2500, 100), index=dates),
        "silver": pd.Series(np.linspace(25, 30, 100), index=dates),
        "copper": pd.Series(np.linspace(4.0, 4.5, 100), index=dates),
        "brent_oil": pd.Series(np.linspace(80, 90, 100), index=dates),
        "crude_oil": pd.Series(np.linspace(75, 85, 100), index=dates),
        "sp500": pd.Series(np.linspace(480, 520, 100), index=dates),
    }

    ratios = compute_relative_ratios(price_map)
    assert len(ratios) == 5

    ratio_ids = [r.ratio_id for r in ratios]
    assert "gold_sp500" in ratio_ids
    assert "gold_silver" in ratio_ids
    assert "copper_gold" in ratio_ids
    assert "oil_gold" in ratio_ids
    assert "brent_wti" in ratio_ids

    gold_silver = next(r for r in ratios if r.ratio_id == "gold_silver")
    # Latest gold = 2500, silver = 30 -> 2500 / 30 = 83.33
    assert pytest.approx(gold_silver.current_value, rel=1e-2) == 83.33

    brent_wti = next(r for r in ratios if r.ratio_id == "brent_wti")
    # Latest Brent = 90, WTI = 85 -> spread = 5.0
    assert pytest.approx(brent_wti.current_value, rel=1e-2) == 5.0


def test_compute_commodity_profile_and_scores() -> None:
    """Test full 5-pillar profile construction and composite score."""
    dates = pd.date_range("2023-01-01", periods=300, freq="B")
    prices = pd.Series(np.linspace(1800, 2400, 300), index=dates)
    cpi = pd.Series([300.0, 305.0, 310.0], index=pd.date_range("2023-01-01", periods=3, freq="MS"))
    real_y = pd.Series([1.8, 1.9, 2.0], index=pd.date_range("2023-01-01", periods=3, freq="MS"))
    dollar = pd.Series([102.0, 104.0, 105.0], index=pd.date_range("2023-01-01", periods=3, freq="MS"))

    prof = compute_commodity_profile(
        cid="gold",
        prices=prices,
        cpi_series=cpi,
        real_yield_series=real_y,
        dollar_series=dollar,
        spot_series=None,
        brent_series=None,
        cot_points=[],
    )

    assert isinstance(prof, CommodityProfile)
    assert prof.commodity_id == "gold"
    assert prof.valuation.nominal_price == 2400.0
    # Nominal price (2400) vs Real price base 100 (2400 * 100 / 310 = 774.19)
    assert pytest.approx(prof.valuation.real_price_base100, rel=1e-2) == 774.19
    assert prof.valuation.secular_peak_real_usd == 3641.20
    assert prof.valuation.real_price_history_percentile == 100.0
    assert prof.valuation.valuation_regime == "extreme_high"
    assert prof.positioning.trend_regime == "bullish"
    assert 0.0 <= prof.composite_score <= 100.0


def test_compute_commodity_market_monitor_pipeline() -> None:
    """Test the full pipeline integration with an in-memory DataStore."""
    store = DataStore(":memory:")

    # Insert macro series points
    dates = [date(2024, 1, 1), date(2024, 2, 1), date(2024, 3, 1)]
    cpi_pts = [
        MacroPoint("CPIAUCSL", d, datetime.combine(d, datetime.min.time(), tzinfo=UTC), 310.0 + i)
        for i, d in enumerate(dates)
    ]
    store.insert_macro_series(cpi_pts)

    # Insert market bars
    b_dates = pd.date_range("2024-01-01", periods=30, freq="B")
    bars = []
    for d in b_dates:
        ts = datetime.combine(d.date(), datetime.min.time(), tzinfo=UTC)
        bars.append(MarketBar("BZ=F", ts, 85.0, 86.0, 84.0, 85.5, 1000.0, "yahoo"))
        bars.append(MarketBar("CL=F", ts, 75.0, 76.0, 74.0, 75.5, 1000.0, "yahoo"))
        bars.append(MarketBar("GC=F", ts, 2000.0, 2010.0, 1990.0, 2005.0, 1000.0, "yahoo"))
        bars.append(MarketBar("HG=F", ts, 4.0, 4.1, 3.9, 4.05, 1000.0, "yahoo"))
        bars.append(MarketBar("SI=F", ts, 24.0, 24.5, 23.5, 24.2, 1000.0, "yahoo"))
        bars.append(MarketBar("SPY", ts, 500.0, 502.0, 498.0, 501.0, 1000.0, "yahoo"))
    store.insert_market_bars(bars)

    result = compute_commodity_market_monitor(store, as_of="2024-03-01")

    assert isinstance(result, CommodityMarketMonitorResult)
    assert "brent_oil" in result.commodities
    assert "crude_oil" in result.commodities
    assert "gold" in result.commodities
    assert "copper" in result.commodities
    assert len(result.relative_ratios) > 0
    assert len(result.methodology_notes) > 0


def test_commodity_monitor_ignores_observations_after_cutoff() -> None:
    store = DataStore(":memory:")
    def insert(day: date, price: float, cpi: float) -> None:
        timestamp = datetime.combine(day, datetime.min.time(), tzinfo=UTC)
        store.insert_market_bars([MarketBar("GC=F", timestamp, price, price, price, price, 0, "test")])
        store.insert_macro_series([MacroPoint("CPIAUCSL", day, timestamp, cpi, "test")])

    insert(date(2024, 1, 1), 100.0, 200.0)
    before = compute_commodity_market_monitor(store, as_of="2024-01-02")
    insert(date(2024, 2, 1), 200.0, 400.0)
    store.insert_macro_series([MacroPoint(
        "CPIAUCSL", date(2024, 1, 1), datetime(2024, 2, 1, tzinfo=UTC), 500.0, "test"
    )])
    after = compute_commodity_market_monitor(store, as_of="2024-01-02")
    assert before.commodities["gold"].valuation.nominal_price == 100.0
    assert after.commodities["gold"].valuation == before.commodities["gold"].valuation
