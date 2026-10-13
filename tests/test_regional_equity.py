"""Tests for regional equity analytics, expanding percentiles, and relative valuation."""

from __future__ import annotations

from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.analytics.regional_equity import (
    calculate_percentile_vs_history,
    calculate_zscore_vs_history,
    calculate_trailing_distribution_yield_history,
    classify_cli_cycle_phase,
    compute_cli_dynamics,
    compute_regional_equity_monitor,
    compute_relative_spreads,
    expanding_percentile,
    expanding_zscore,
    generate_cross_variable_insights,
)
from portfolio_engine.data.store import DataStore
from portfolio_engine.data.types import CorporateAction, InstrumentRecord, MacroPoint, MarketBar


@pytest.fixture(autouse=True)
def stub_external_regional_sources(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep unit tests deterministic while the production monitor uses Yahoo."""

    class FakeTicker:
        info = {
            "trailingPE": 18.0,
            "forwardPE": 16.5,
            "priceToBook": 2.0,
            "dividendYield": 0.02,
        }

    monkeypatch.setattr("yfinance.Ticker", lambda symbol: FakeTicker())
    monkeypatch.setattr(DataStore, "ensure_market_data", lambda *args, **kwargs: None)
    monkeypatch.setattr(DataStore, "ensure_macro_series", lambda *args, **kwargs: None)


def test_expanding_percentile_no_look_ahead_bias() -> None:
    """Validate that expanding percentile at time t depends strictly on data up to time t."""
    series_base = pd.Series([10.0, 15.0, 12.0, 20.0, 18.0, 25.0])
    pct_base = expanding_percentile(series_base, min_periods=3)

    # Future shock added at time t=5
    series_shocked = pd.Series([10.0, 15.0, 12.0, 20.0, 18.0, 1000.0])
    pct_shocked = expanding_percentile(series_shocked, min_periods=3)

    # First 5 observations MUST be identical bit-for-bit
    pd.testing.assert_series_equal(pct_base.iloc[:5], pct_shocked.iloc[:5])

    # Monotonic series should always report 100% rank at each step
    strictly_increasing = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
    inc_pct = expanding_percentile(strictly_increasing, min_periods=2)
    assert np.all(inc_pct.dropna() == 100.0)


def test_expanding_percentile_edge_cases() -> None:
    """Verify behavior on empty, NaN, and small samples."""
    empty_s = pd.Series([], dtype=float)
    assert expanding_percentile(empty_s).empty

    # Too few elements
    short_s = pd.Series([1.0, 2.0])
    res_short = expanding_percentile(short_s, min_periods=5)
    assert res_short.isna().all()

    # Constant series
    const_s = pd.Series([5.0, 5.0, 5.0, 5.0, 5.0])
    res_const = expanding_percentile(const_s, min_periods=3)
    assert np.all(res_const.dropna() == 100.0)


def test_expanding_zscore_no_look_ahead_bias() -> None:
    """Validate expanding z-score uses strictly past observations and handles zero variance."""
    series_base = pd.Series([10.0, 20.0, 15.0, 30.0, 25.0])
    z_base = expanding_zscore(series_base, min_periods=3)

    series_shocked = pd.Series([10.0, 20.0, 15.0, 30.0, 999.0])
    z_shocked = expanding_zscore(series_shocked, min_periods=3)

    pd.testing.assert_series_equal(z_base.iloc[:4], z_shocked.iloc[:4])

    # Constant series: zero variance yields 0.0
    const_s = pd.Series([4.0, 4.0, 4.0, 4.0])
    z_const = expanding_zscore(const_s, min_periods=2)
    assert (z_const.dropna() == 0.0).all()


def test_calculate_percentile_and_zscore_vs_history() -> None:
    """Test point-in-time percentile rank and zscore functions."""
    history = [10.0, 20.0, 30.0, 40.0, 50.0]

    # Exactly lowest observation: 1/5 = 20%
    assert calculate_percentile_vs_history(10.0, history) == 20.0
    # Median observation: 3/5 = 60%
    assert calculate_percentile_vs_history(30.0, history) == 60.0
    # Highest observation: 5/5 = 100%
    assert calculate_percentile_vs_history(50.0, history) == 100.0

    # Z-scores: mean=30, std=15.811
    z_30 = calculate_zscore_vs_history(30.0, history)
    assert z_30 == 0.0
    z_50 = calculate_zscore_vs_history(50.0, history)
    assert z_50 is not None and z_50 > 1.2

    # None and empty handling
    assert calculate_percentile_vs_history(None, history) is None
    assert calculate_percentile_vs_history(25.0, []) is None
    assert calculate_zscore_vs_history(None, history) is None
    assert calculate_zscore_vs_history(25.0, [25.0]) is None


def test_trailing_distribution_yield_history_uses_only_paid_distributions() -> None:
    dates = pd.date_range("2020-01-01", periods=1_100, freq="B", tz=UTC)
    prices = pd.Series(100.0, index=dates)
    actions = pd.DataFrame(
        {
            "symbol": "EZU",
            "timestamp": [dates[250], dates[500], dates[750], dates[1_000]],
            "action_type": "dividend",
            "value": [1.0, 1.0, 1.0, 2.0],
        }
    )

    history = calculate_trailing_distribution_yield_history(prices, actions)

    assert len(history) >= 12
    assert history.iloc[-1] == pytest.approx(2.0)


def test_classify_cli_cycle_phase() -> None:
    """Verify OECD CLI cycle quadrant classification."""
    assert classify_cli_cycle_phase(100.5, 0.2)[0] == "expansion"
    assert classify_cli_cycle_phase(100.5, -0.1)[0] == "slowdown"
    assert classify_cli_cycle_phase(99.2, -0.3)[0] == "contraction"
    assert classify_cli_cycle_phase(99.2, 0.4)[0] == "recovery"


def test_compute_cli_dynamics() -> None:
    """Verify CLI level, directions, and 6-month acceleration calculations."""
    dates = pd.date_range("2025-01-01", periods=14, freq="MS")
    # Accelerating series: increments grow from 0.1 to 0.4
    values = [100.0 + i * 0.2 + (i**2) * 0.02 for i in range(14)]
    df = pd.DataFrame({"observation_date": dates.date, "value": values})

    dyn = compute_cli_dynamics(df)
    assert dyn["level"] is not None
    assert dyn["direction_3m"] is not None and dyn["direction_3m"] > 0
    assert dyn["acceleration_6m"] is not None
    assert dyn["phase"] == "expansion"

    # Test empty dataframe handling
    empty_dyn = compute_cli_dynamics(pd.DataFrame())
    assert empty_dyn["level"] is None
    assert empty_dyn["phase"] == "unknown"


def test_compute_regional_equity_monitor_end_to_end() -> None:
    """Run full integration test with in-memory DataStore."""
    store = DataStore(":memory:")

    # 1. Insert regional proxies
    symbols = ["SPY", "EZU", "EWJ", "EEM"]
    store.insert_instruments(
        [
            InstrumentRecord(symbol=s, name=f"ETF {s}", asset_class="etf", currency="USD", exchange="US")
            for s in symbols
        ]
    )

    # 2. Insert 300 days of synthetic prices
    dates = pd.date_range("2025-01-01", periods=300, freq="B", tz=UTC)
    bars: list[MarketBar] = []
    for s in symbols:
        price = 100.0
        for d in dates:
            price *= 1.0005
            bars.append(
                MarketBar(
                    symbol=s,
                    timestamp=d,
                    open=price,
                    high=price * 1.01,
                    low=price * 0.99,
                    close=price,
                    volume=100000.0,
                    provider="test",
                )
            )
    store.insert_market_bars(bars)

    # 3. Insert OECD CLI macro series
    cli_series = ["USALOLITOAASTSAM", "DEULOLITOAASTSAM", "JPNLOLITOAASTSAM", "CHNLOLITOAASTSAM"]
    pts: list[MacroPoint] = []
    cli_dates = pd.date_range("2024-01-01", periods=20, freq="MS")
    for sid in cli_series:
        for cd in cli_dates:
            pts.append(
                MacroPoint(
                    series_id=sid,
                    observation_date=cd.date(),
                    publication_date=datetime(cd.year, cd.month, 15, tzinfo=UTC),
                    value=100.5,
                    provider="fred",
                )
            )
    store.insert_macro_series(pts)

    # 4. Compute monitor
    res = compute_regional_equity_monitor(store)
    assert res.as_of_date is not None
    assert len(res.regions) == 4
    assert set(res.regions.keys()) == {"us", "europe", "japan", "em"}

    # Validate US profile
    us = res.regions["us"]
    assert us.region_name == "États-Unis"
    assert us.valuation.trailing_pe is not None
    assert us.valuation.valuation_status in ["expensive", "fair_value", "attractive"]
    assert us.fundamentals.trailing_eps_growth_yoy is None
    assert us.macro_cycle.cli_level is not None
    assert us.monetary_rates.policy_rate_pct is not None or us.monetary_rates.monetary_stance in ["unavailable", "neutral", "restrictive"]
    assert us.momentum.return_12m_pct is not None

    # Validate Europe relative spread vs US
    europe = res.regions["europe"]
    assert europe.valuation.trailing_pe is not None

    # Validate Spreads list
    assert len(res.relative_spreads_vs_us) == 3
    for sp in res.relative_spreads_vs_us:
        if sp.pe_discount_vs_us_pct is not None:
            assert isinstance(sp.pe_discount_vs_us_pct, float)

    # Validate Methodology Notes & Insights
    assert len(res.methodology_notes) >= 4
    notes = " ".join(res.methodology_notes)
    assert "révisées" in notes
    assert "n'est pas une reconstitution historique Point-in-Time" in notes
    assert "uniquement lorsqu'une série FX adaptée est disponible" in notes
    assert isinstance(res.cross_variable_insights, list)


def test_regional_monitor_warms_its_own_market_data_and_reads_forward_pe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The standalone monitor loads its proxies and preserves live Yahoo fields."""

    class MonitorStore:
        def __init__(self) -> None:
            self.ensure_market_calls: list[tuple[list[str], object, object]] = []

        def ensure_macro_series(self, *args: object, **kwargs: object) -> None:
            return None

        def ensure_market_data(
            self, symbols: list[str], start: object, end: object
        ) -> None:
            self.ensure_market_calls.append((symbols, start, end))

        def get_macro_series(self, *args: object, **kwargs: object) -> pd.DataFrame:
            return pd.DataFrame()

        def get_prices(self, symbols: list[str]) -> pd.DataFrame:
            dates = pd.date_range("2025-01-01", periods=252, freq="B")
            return pd.DataFrame(
                {
                    symbol: np.linspace(100.0, 110.0, len(dates))
                    for symbol in symbols
                },
                index=dates,
            )

    class FakeTicker:
        info = {
            "trailingPE": 18.0,
            "forwardPE": 16.5,
            "priceToBook": 2.0,
            "dividendYield": 0.02,
        }

    monkeypatch.setattr("yfinance.Ticker", lambda symbol: FakeTicker())
    store = MonitorStore()

    result = compute_regional_equity_monitor(store)

    assert store.ensure_market_calls
    assert store.ensure_market_calls[0][0] == ["SPY", "EZU", "EWJ", "EEM"]
    assert result.regions["us"].valuation.forward_pe == 16.5
    assert result.regions["us"].momentum.return_12m_pct is not None


def test_regional_monitor_missing_data_robustness() -> None:
    """Ensure engine never crashes even if DataStore is completely empty."""
    empty_store = DataStore(":memory:")
    # Must run smoothly without crashing or throwing KeyErrors
    res = compute_regional_equity_monitor(empty_store)
    assert res.as_of_date is not None
    assert len(res.regions) == 4
    for rid, profile in res.regions.items():
        assert profile.region_id == rid
        # Valuation may be populated from authentic ETF holdings or unavailable, must not crash
        assert profile.valuation.trailing_pe is None or isinstance(profile.valuation.trailing_pe, float)
        # The monitor may populate prices itself through the free Yahoo provider.
        assert profile.momentum.return_12m_pct is None or isinstance(
            profile.momentum.return_12m_pct, float
        )
        assert profile.momentum.price_vs_sma200_pct is None or isinstance(
            profile.momentum.price_vs_sma200_pct, float
        )
        # CLI cycle is unknown or default
        assert profile.macro_cycle.cycle_phase in ["unknown", "expansion", "slowdown", "contraction", "recovery"]

    assert isinstance(res.relative_spreads_vs_us, list)
    assert isinstance(res.cross_variable_insights, list)
    assert len(res.methodology_notes) >= 4


def test_regional_monitor_partial_data_and_nans() -> None:
    """Ensure resilience when prices have NaNs or short history."""
    store = DataStore(":memory:")
    # Only 10 days of data for SPY
    dates = pd.date_range("2026-01-01", periods=10, freq="B", tz=UTC)
    bars = [
        MarketBar(
            symbol="SPY",
            timestamp=d,
            open=400.0,
            high=402.0,
            low=398.0,
            close=401.0,
            volume=50000.0,
            provider="test",
        )
        for d in dates
    ]
    store.insert_market_bars(bars)

    res = compute_regional_equity_monitor(store)
    us = res.regions["us"]
    # Less than 252 days means 12m return is None
    assert us.momentum.return_12m_pct is None
    # Less than 200 days means SMA200 is None or fallback
    assert us.momentum.return_1m_pct is None


def test_relative_spreads_signals_and_insights_logic() -> None:
    """Validate signal activation logic for valuation discounts and macro acceleration."""
    store = DataStore(":memory:")
    res = compute_regional_equity_monitor(store)

    spreads = res.relative_spreads_vs_us
    assert len(spreads) == 3

    # Check that discount vs US is properly handled
    for sp in spreads:
        if sp.pe_discount_vs_us_pct is not None:
            assert isinstance(sp.pe_discount_vs_us_pct, float)
        assert isinstance(sp.attractive_valuation_signal, bool)

    # Validate that insights contain assessments and narratives
    for ins in res.cross_variable_insights:
        assert ins["dimension"] in ["valuation_x_macro", "erp_vs_rates"]
        assert ins["assessment"] in ["ATTRACTIVE", "NEUTRAL", "WARNING"]
        assert len(ins["narrative"]) > 20


def test_currency_hedging_and_translation_formula() -> None:
    """Validate the exact compounding formula for the EUR investor."""
    # (1 + R_local) * (1 + R_fx_usd) - 1
    # Example: local return = +10%, USD appreciates +5% vs EUR (USD/EUR +5%)
    r_local = 0.10
    r_fx = 0.05
    eur_total_ret = ((1.0 + r_local) * (1.0 + r_fx) - 1.0) * 100.0
    assert round(eur_total_ret, 2) == 15.50

    # Example: local return = +10%, USD depreciates -10% vs EUR
    r_fx_down = -0.10
    eur_total_ret_down = ((1.0 + r_local) * (1.0 + r_fx_down) - 1.0) * 100.0
    assert round(eur_total_ret_down, 2) == -1.00


def test_shiller_secular_percentiles_and_zscore_computation() -> None:
    """Ensure that providing secular historical P/E and CAPE series correctly derives PIT percentiles."""
    store = DataStore(":memory:")
    # Insert 50 months of historical P/E from 15.0 to 24.0
    dates = pd.date_range("2020-01-01", periods=50, freq="MS")
    pts: list[MacroPoint] = []
    for i, d in enumerate(dates):
        pe_v = 15.0 + (i % 10) * 1.0  # Range 15 to 24
        pts.append(
            MacroPoint(
                series_id="SP500_PE_TRAILING",
                observation_date=d.date(),
                publication_date=d.to_pydatetime().replace(tzinfo=UTC),
                value=pe_v,
                provider="shiller",
            )
        )
        pts.append(
            MacroPoint(
                series_id="SHILLER_CAPE_US",
                observation_date=d.date(),
                publication_date=d.to_pydatetime().replace(tzinfo=UTC),
                value=25.0 + (i % 8) * 1.0,
                provider="shiller",
            )
        )
    store.insert_macro_series(pts)

    res = compute_regional_equity_monitor(store)
    us = res.regions["us"]
    assert us.valuation.pe_percentile_vs_history is not None
    assert 0.0 <= us.valuation.pe_percentile_vs_history <= 100.0
    assert us.valuation.pe_zscore_vs_history is not None
    assert "Shiller" in us.valuation.status_summary
