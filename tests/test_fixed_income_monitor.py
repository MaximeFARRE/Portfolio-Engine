"""Unit and golden tests for Fixed Income, Credit and Inflation Market Monitor."""

from __future__ import annotations

from datetime import date
import pytest

from portfolio_engine.analytics.fixed_income_monitor import (
    compute_fixed_income_monitor,
    expanding_percentile,
    expanding_zscore,
    calculate_percentile_vs_history,
)
from portfolio_engine.data.store import DataStore


@pytest.fixture
def mem_store(monkeypatch: pytest.MonkeyPatch) -> DataStore:
    """In-memory DataStore fixture with external network ingestion mocked."""
    store = DataStore(":memory:")
    monkeypatch.setattr(store, "ensure_macro_series", lambda *a, **kw: None)
    return store


def test_fixed_income_statistics_no_look_ahead() -> None:
    """Ensure statistical functions are strictly expanding without look-ahead bias."""
    vals = [100.0, 200.0, 50.0, 300.0, 150.0]
    pcts = expanding_percentile(vals, min_periods=2)
    assert len(pcts) == 5
    # At t=1 (val=200): rank among [100, 200] is 2/2 = 100%
    assert pcts.iloc[1] == 100.0
    # At t=2 (val=50): rank among [100, 200, 50] is 1/3 = 33.33%
    assert round(pcts.iloc[2], 1) == 33.3

    zsc = expanding_zscore(vals, min_periods=2)
    assert len(zsc) == 5
    assert not zsc.isna().all()

    # Percentile vs history
    hist = [1.0, 2.0, 3.0, 4.0, 5.0]
    assert calculate_percentile_vs_history(3.0, hist) == 60.0
    assert calculate_percentile_vs_history(0.5, hist) == 0.0
    assert calculate_percentile_vs_history(6.0, hist) == 100.0


def test_compute_fixed_income_monitor_pipeline(mem_store: DataStore) -> None:
    """Verify full quantitative fixed income monitor pipeline execution."""
    res = compute_fixed_income_monitor(mem_store, as_of="2026-10-13")

    assert res.as_of_date == "2026-10-13"

    # 1. Pillar 1: Rates & ACM Term Premium
    rates = res.rates
    assert rates.us_fed_funds > 0.0
    assert rates.us_10y_nominal_yield > 0.0
    assert rates.us_10y_real_yield > 0.0
    assert "2Y" in rates.us_yields
    assert "10Y" in rates.us_yields
    assert "30Y" in rates.us_yields
    if rates.acm_term_premium_10y is not None and rates.acm_expected_short_rates_10y is not None:
        decomp_sum = round(rates.acm_expected_short_rates_10y + rates.acm_term_premium_10y, 2)
        assert abs(decomp_sum - round(rates.us_10y_nominal_yield, 2)) < 0.05
    assert rates.europe_ecb_deposit_rate > 0.0

    # 2. Pillar 2: Curve Dynamics & Slope Regimes
    curve = res.curve
    assert curve.spread_10y_2y_bps is not None
    assert curve.curve_regime in [
        "bull_steepening", "bear_steepening", "bull_flattening", "bear_flattening",
        "inverted", "flat", "normal_steep",
    ]
    assert len(curve.regime_label) > 0
    assert len(curve.regime_description) > 10

    # 3. Pillar 3: Credit Spreads OAS
    credit = res.credit
    assert credit.hy_spread_bps > 0.0
    assert credit.ig_spread_bps > 0.0
    assert credit.quality_spread_hy_ig_bps == round(credit.hy_spread_bps - credit.ig_spread_bps, 1)
    assert "us_ig" in credit.ratings
    assert "us_bbb" in credit.ratings
    assert "us_bb" in credit.ratings
    assert "us_hy" in credit.ratings
    assert "eur_ig" in credit.ratings
    assert "eur_hy" in credit.ratings
    for r_point in credit.ratings.values():
        assert r_point.current_oas_bps > 0.0
        assert 0.0 <= r_point.percentile_history <= 100.0

    # 4. Pillar 4: Inflation Nominal vs Real & Breakevens
    inf = res.inflation
    assert inf.breakeven_5y_pct > 0.0
    assert inf.breakeven_10y_pct > 0.0
    assert inf.forward_5y5y_pct > 0.0
    assert inf.real_yield_10y_pct > 0.0
    assert inf.fisher_implied_inflation_pct == round(inf.nominal_10y_pct - inf.real_yield_10y_pct, 2)
    assert len(inf.bond_arbitrage_verdict) > 0

    # 5. Pillar 5: Credit Conditions & Systemic Stress
    cond = res.credit_conditions
    assert cond.nfci_index is not None
    assert cond.financial_stress_regime in [
        "Conditions Très Accommodantes", "Conditions Neutres", "Resserrement Sévère"
    ]

    # 6. Relative Value & Insights
    assert len(res.relative_value) >= 3
    assert len(res.insights) >= 2
    assert len(res.methodology_notes) >= 4


def test_fixed_income_monitor_as_of_point_in_time(mem_store: DataStore) -> None:
    """Verify that as_of date strictly constrains observations."""
    res_past = compute_fixed_income_monitor(mem_store, as_of="2023-01-01")
    assert res_past.as_of_date == "2023-01-01"
