"""Independent unit and API tests for the Terminal module."""

from fastapi.testclient import TestClient
import numpy as np
import pandas as pd
import pytest

from portfolio_engine.api import create_app
from portfolio_engine.terminal import calc


def test_period_return_and_ytd_conventions():
    dates = pd.to_datetime(["2024-12-31", "2025-01-15", "2025-06-30", "2025-12-31"])
    ser = pd.Series([100.0, 105.0, 110.0, 120.0], index=dates)

    assert calc.period_return(ser, "YTD") == pytest.approx(20.0, abs=1e-9)
    assert calc.period_return(ser, "6M") == pytest.approx((120.0 / 110.0 - 1.0) * 100.0, abs=1e-9)
    assert calc.period_return(ser, "1Y") == pytest.approx(20.0, abs=1e-9)
    assert calc.period_return(ser, "MAX") == pytest.approx(20.0, abs=1e-9)


def test_drawdown_yoy_and_annualized_inflation():
    dates = pd.date_range("2020-01-31", periods=24, freq="ME")
    # Constant +1% monthly compounding -> YoY = (1.01^12 - 1)*100, 6M annualized = same!
    levels = pd.Series([100.0 * (1.01**i) for i in range(24)], index=dates)
    expected = ((1.01**12) - 1.0) * 100.0

    yoy = calc.yoy_change(levels, 12).dropna()
    ann6 = calc.annualized_change(levels, 6).dropna()
    assert float(yoy.iloc[-1]) == pytest.approx(expected, rel=1e-6)
    assert float(ann6.iloc[-1]) == pytest.approx(expected, rel=1e-6)

    dd_ser = pd.Series([100.0, 125.0, 100.0], index=pd.to_datetime(["2025-01-01", "2025-01-02", "2025-01-03"]))
    assert calc.current_drawdown(dd_ser) == pytest.approx(-20.0, abs=1e-9)


def test_expanding_percentile_and_composite_are_strictly_causal():
    dates = pd.date_range("2022-01-03", periods=200, freq="B")
    base = pd.Series(np.linspace(1.0, 100.0, 200), index=dates)
    mutated = base.copy()
    mutated.iloc[150:] = 10_000.0  # Huge future shock after index 150

    p1 = calc.expanding_percentile(base, min_periods=50)
    p2 = calc.expanding_percentile(mutated, min_periods=50)
    # Past percentiles before index 150 must be identical (zero lookahead)
    pd.testing.assert_series_equal(p1.iloc[:150], p2.iloc[:150])

    s1, _ = calc.compute_composite_score([("a", base, 1.0), ("b", base * 2, 1.0)], min_periods=50)
    s2, _ = calc.compute_composite_score([("a", mutated, 1.0), ("b", base * 2, 1.0)], min_periods=50)
    pd.testing.assert_series_equal(s1.loc[: dates[149]], s2.loc[: dates[149]])
    assert 0.0 <= float(s1.iloc[-1]) <= 100.0


def test_real_policy_rate_and_macro_quadrants():
    dates = pd.date_range("2023-01-31", periods=24, freq="ME")
    pol = pd.Series([5.0] * 24, index=dates)
    inf = pd.Series([2.5] * 24, index=dates)
    real = calc.compute_real_policy_rate(pol, inf)
    assert float(real.iloc[-1]) == pytest.approx(2.5, abs=1e-9)

    assert calc.classify_macro_quadrant(0.5, -0.2)[0] == "expansion"
    assert calc.classify_macro_quadrant(0.5, 0.3)[0] == "reflation"
    assert calc.classify_macro_quadrant(-0.5, 0.3)[0] == "stagflation"
    assert calc.classify_macro_quadrant(-0.5, -0.3)[0] == "slowdown"


def test_terminal_api_endpoints_and_pilot_views():
    client = TestClient(create_app(), base_url="http://127.0.0.1")

    cat = client.get("/api/v1/terminal/catalog")
    assert cat.status_code == 200
    body = cat.json()
    assert [t["id"] for t in body["tabs"]] == ["overview", "markets", "economics"]
    assert len(body["indicators"]) >= 30

    ov = client.get("/api/v1/terminal/view", params={"tab": "overview", "panel_periods": "overview_cross_asset:3Y"})
    assert ov.status_code == 200
    ov_data = ov.json()
    assert ov_data["implemented"] is True
    panels = {p["id"]: p for p in ov_data["panels"]}
    assert "overview_market_monitor" in panels
    assert "overview_macro_regime" in panels
    assert "overview_sector_leaders" in panels
    assert panels["overview_cross_asset"]["effective_period"] == "3Y"

    for params in (
        {"tab": "markets", "subtab": "fixed_income", "geo_mode": "focus", "regions": "US"},
        {"tab": "markets", "subtab": "fixed_income", "geo_mode": "focus", "regions": "EA"},
        {"tab": "markets", "subtab": "fixed_income", "geo_mode": "compare", "regions": "US,EA"},
    ):
        resp = client.get("/api/v1/terminal/view", params=params)
        assert resp.status_code == 200
        data = resp.json()
        assert data["implemented"] is True
        ids = {p["id"] for p in data["panels"]}
        assert "fi_yield_curve" in ids
        assert "fi_curve_spreads" in ids

    # All 13 subtabs across Markets (7) and Economics (6) are now implemented
    all_subtabs = [sub for tab in body["tabs"] for sub in tab["subtabs"]]
    assert len(all_subtabs) == 13
    assert all(sub["implemented"] is True for sub in all_subtabs)

    bad_period = client.get("/api/v1/terminal/view", params={"tab": "overview", "panel_periods": "overview_cross_asset:NOPE"})
    assert bad_period.status_code == 422

    detail = client.get("/api/v1/terminal/indicators/custom_bond_stress", params={"period": "5Y"})
    assert detail.status_code == 200
    d = detail.json()
    assert d["custom"] is True
    assert len(d["components"]) == 3
    assert len(d["points"]) > 50

    missing = client.get("/api/v1/terminal/indicators/does_not_exist")
    assert missing.status_code == 404


def test_wave1_equity_sector_factor_calcs():
    dates = pd.date_range("2024-01-02", periods=260, freq="B")
    # Constant +0.1% daily return -> zero volatility, exact SMA distance > 0, beta = 1 vs itself
    bench = pd.Series([100.0 * (1.001**i) for i in range(260)], index=dates)
    assert calc.annualized_volatility(bench, 63) == pytest.approx(0.0, abs=1e-9)
    assert calc.sma_distance(bench, 200) > 0.0

    # Asset = 2x daily returns of noisy benchmark -> beta == 2.0
    rng = np.random.default_rng(42)
    r_b = rng.normal(0.0005, 0.01, 260)
    b_ser = pd.Series(100.0 * np.cumprod(1.0 + r_b), index=dates)
    a_ser = pd.Series(100.0 * np.cumprod(1.0 + 2.0 * r_b), index=dates)
    assert calc.rolling_beta(a_ser, b_ser, 252) == pytest.approx(2.0, rel=1e-6)

    # Ken French daily % return compounding
    kf = pd.Series([1.0, -1.0, 2.0], index=dates[:3])
    wealth = calc.cumulate_daily_pct_returns(kf)
    assert float(wealth.iloc[-1]) == pytest.approx(100.0 * 1.01 * 0.99 * 1.02, rel=1e-9)

    corr = calc.return_correlation_matrix({"A": a_ser, "B": b_ser}, window=252)
    assert corr["A"]["B"] == pytest.approx(1.0, abs=1e-6)


def test_wave1_api_equities_sectors_factors():
    client = TestClient(create_app(), base_url="http://127.0.0.1")

    for params, expected_panel in (
        ({"tab": "markets", "subtab": "equities", "geo_mode": "focus", "regions": "WORLD"}, "eq_regional_table"),
        ({"tab": "markets", "subtab": "equities", "geo_mode": "compare", "regions": "WORLD,US,EU,EM"}, "eq_price_trend"),
        ({"tab": "markets", "subtab": "sectors", "geo_mode": "focus", "regions": "WORLD"}, "sec_corr_matrix"),
        ({"tab": "markets", "subtab": "sectors", "geo_mode": "compare", "regions": "WORLD,US,EU"}, "sec_heatmap"),
        ({"tab": "markets", "subtab": "factors", "geo_mode": "focus", "regions": "WORLD"}, "fac_kf_chart"),
        ({"tab": "markets", "subtab": "factors", "geo_mode": "focus", "regions": "EU"}, "fac_heatmap"),
        ({"tab": "markets", "subtab": "factors", "geo_mode": "compare", "regions": "WORLD,US,EU"}, "fac_heatmap"),
    ):
        resp = client.get("/api/v1/terminal/view", params=params)
        assert resp.status_code == 200, f"Failed for {params}: {resp.text}"
        body = resp.json()
        assert body["implemented"] is True
        ids = {p["id"] for p in body["panels"]}
        assert expected_panel in ids

    for ind_id in ("sp500_implied_pe", "sp500_implied_erp", "custom_equity_trend_world", "kf_dev_hml"):
        resp = client.get(f"/api/v1/terminal/indicators/{ind_id}")
        assert resp.status_code == 200
        assert len(resp.json()["points"]) > 20


def test_wave2_api_commodities_currencies_risk():
    client = TestClient(create_app(), base_url="http://127.0.0.1")

    for subtab, expected_panel in (
        ("commodities", "cmd_families_table"),
        ("currencies", "fx_carry_table"),
        ("risk", "risk_corr_matrix"),
    ):
        resp = client.get("/api/v1/terminal/view", params={"tab": "markets", "subtab": subtab})
        assert resp.status_code == 200, f"Failed for {subtab}: {resp.text}"
        body = resp.json()
        assert body["implemented"] is True
        ids = {p["id"] for p in body["panels"]}
        assert expected_panel in ids

    for ind_id in ("ratio_copper_gold", "ratio_gold_silver", "dollar_index", "vix_term_ratio", "put_call_equity", "cot_gold_pct"):
        resp = client.get(f"/api/v1/terminal/indicators/{ind_id}")
        assert resp.status_code == 200
        assert len(resp.json()["points"]) > 20


def test_wave3_sahm_and_economics_views():
    dates = pd.date_range("2022-01-31", periods=18, freq="ME")
    # Flat 4.0% for 15 months, then jumps to 4.5, 4.7, 4.9 -> 3M avg = 4.7, 12M min = 4.0 -> Sahm = +0.70 pp
    u = pd.Series([4.0] * 15 + [4.5, 4.7, 4.9], index=dates)
    sahm = calc.compute_sahm_indicator(u)
    assert float(sahm.iloc[-1]) == pytest.approx(0.7, abs=1e-9)

    client = TestClient(create_app(), base_url="http://127.0.0.1")
    for params, expected_panel in (
        ({"tab": "economics", "subtab": "growth", "geo_mode": "focus", "regions": "US"}, "gr_international_table"),
        ({"tab": "economics", "subtab": "growth", "geo_mode": "compare", "regions": "US,EA,FR,DE"}, "gr_gdp_chart"),
        ({"tab": "economics", "subtab": "inflation", "geo_mode": "focus", "regions": "US"}, "inf_trend_chart"),
        ({"tab": "economics", "subtab": "inflation", "geo_mode": "focus", "regions": "EA"}, "inf_decomp_chart"),
        ({"tab": "economics", "subtab": "inflation", "geo_mode": "compare", "regions": "US,EA,FR"}, "inf_intl_table"),
        ({"tab": "economics", "subtab": "employment", "geo_mode": "focus", "regions": "US"}, "emp_sahm_chart"),
        ({"tab": "economics", "subtab": "employment", "geo_mode": "compare", "regions": "US,EA,FR"}, "emp_unemp_chart"),
    ):
        resp = client.get("/api/v1/terminal/view", params=params)
        assert resp.status_code == 200, f"Failed for {params}: {resp.text}"
        body = resp.json()
        assert body["implemented"] is True
        assert expected_panel in {p["id"] for p in body["panels"]}

    for ind_id in ("us_real_gdp_yoy", "us_core_pce_yoy", "us_cpi_6m_ann", "custom_sahm_us"):
        resp = client.get(f"/api/v1/terminal/indicators/{ind_id}")
        assert resp.status_code == 200
        assert len(resp.json()["points"]) > 20


def test_wave4_api_monetary_debt_cycles():
    client = TestClient(create_app(), base_url="http://127.0.0.1")

    for subtab, expected_panel in (
        ("monetary", "mon_liquidity_chart"),
        ("debt", "debt_private_bis_chart"),
        ("cycles", "cyc_regime_assets"),
    ):
        resp = client.get("/api/v1/terminal/view", params={"tab": "economics", "subtab": subtab})
        assert resp.status_code == 200, f"Failed for {subtab}: {resp.text}"
        body = resp.json()
        assert body["implemented"] is True
        assert expected_panel in {p["id"] for p in body["panels"]}

    for ind_id in ("custom_global_liquidity", "custom_recession_score", "us_m2_yoy", "us_public_debt", "bis_private_debt_us"):
        resp = client.get(f"/api/v1/terminal/indicators/{ind_id}")
        assert resp.status_code == 200
        d = resp.json()
        assert len(d["points"]) > 15
        if ind_id.startswith("custom_"):
            assert len(d["components"]) == 4


def test_market_risk_falls_back_to_long_history_credit_when_hy_is_truncated():
    from portfolio_engine.terminal.indicators import resolve_indicator

    res = resolve_indicator("custom_market_risk")
    assert res is not None
    # VIX3M starts in 2009-09; with BAA10Y fallback (when HY OAS has < 1200 obs),
    # custom_market_risk must span well over 10 years (> 3000 daily sessions), not start in 2024.
    assert len(res.values) > 3000
    assert res.values.index[0].year <= 2011
    assert len(res.components) == 4


def test_europe_sector_strength_uses_native_eur_parent(monkeypatch):
    from types import SimpleNamespace
    from portfolio_engine.terminal.views import sectors

    dates = pd.bdate_range("2022-01-03", periods=320)

    def load(sid, *, currency_hint):
        assert currency_hint == "EUR"
        values = pd.Series(100 + np.arange(len(dates)) ** 1.1, index=dates)
        if sid == "MSCI_EUROPE_NET_EUR":
            values = values * 2
        return SimpleNamespace(values=values, last_date=str(dates[-1].date()))

    monkeypatch.setattr(sectors, "load_series", load)
    panels, _ = sectors.build_sectors_panels(regions=["EU"])
    chart = next(p for p in panels if p.id == "sec_rel_chart")
    assert chart.series[0].points[-1][1] == pytest.approx(100)
