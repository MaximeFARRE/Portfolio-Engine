"""Independent unit and integration tests for Terminal institutional analytics & curves."""

from fastapi.testclient import TestClient
import numpy as np
import pandas as pd
import pytest
from scipy.special import ndtr

from portfolio_engine.api import create_app
from portfolio_engine.terminal import analytics_math as am


def test_bond_duration_convexity_matches_finite_differences():
    y = 4.5
    for mat in (2.0, 10.0, 30.0):
        assert am.par_bond_price(y, y, mat, freq=2) == pytest.approx(100.0, abs=1e-9)
        metrics = am.par_bond_metrics(y, mat, freq=2)

        # Independent numerical derivatives of price P(y)
        eps = 1e-4  # 0.01% = 1 bp in percent units
        p0 = am.par_bond_price(y, y, mat, freq=2)
        p_up = am.par_bond_price(y, y + eps * 100.0, mat, freq=2)
        p_dn = am.par_bond_price(y, y - eps * 100.0, mat, freq=2)

        num_mod_dur = -(p_up - p_dn) / (2.0 * eps * p0)
        num_conv = (p_up - 2.0 * p0 + p_dn) / ((eps**2) * p0)

        assert metrics["modified_duration"] == pytest.approx(num_mod_dur, rel=1e-4)
        assert metrics["convexity"] == pytest.approx(num_conv, rel=1e-3)
        assert metrics["dv01"] == pytest.approx(metrics["modified_duration"] * 0.01, rel=1e-6)
        assert metrics["breakeven_bps"] == pytest.approx((y * 100.0) / metrics["modified_duration"], rel=1e-6)
        # Positive convexity: price gain on -100 bps strictly exceeds loss on +100 bps
        assert metrics["convexity_asymmetry_100"] > 0.0

    m2 = am.par_bond_metrics(y, 2.0)
    m10 = am.par_bond_metrics(y, 10.0)
    m30 = am.par_bond_metrics(y, 30.0)
    assert m30["convexity"] > m10["convexity"] > m2["convexity"]
    assert m30["convexity_asymmetry_100"] > m10["convexity_asymmetry_100"] > m2["convexity_asymmetry_100"]

    exact, lin = am.bond_convexity_profile(y, 30.0)
    assert len(exact) == len(lin) == 9
    # At every non-zero shock, exact convex price change strictly dominates linear approximation
    for (lbl_e, ve), (lbl_l, vl) in zip(exact, lin):
        assert lbl_e == lbl_l
        if lbl_e == "0 pb":
            assert ve == pytest.approx(0.0, abs=1e-6)
        else:
            assert ve > vl


def test_bootstrap_spot_implied_forward_and_carry_rolldown():
    tenors = [0.5, 1.0, 2.0, 5.0, 10.0]

    # 1. Flat 4% curve -> spot = 4%, forward = 4%, roll-down = 0%, total carry+roll = 4%
    flat_par = [4.0] * len(tenors)
    flat_spot = am.bootstrap_spot_from_par(tenors, flat_par, freq=2)
    assert flat_spot == pytest.approx(flat_par, abs=1e-6)

    flat_fwd = am.implied_forward_1y_curve(tenors, flat_spot)
    for _, f_val in flat_fwd:
        assert f_val == pytest.approx(4.0, abs=1e-5)

    flat_cr = am.carry_and_rolldown_12m(tenors, flat_par, freq=2)
    for row in flat_cr:
        assert row["rolldown_pct"] == pytest.approx(0.0, abs=1e-6)
        assert row["total_pct"] == pytest.approx(4.0, abs=1e-6)

    # 2. Upward-sloping curve -> forward > spot and roll-down > 0 for T >= 2Y
    steep_par = [2.0, 2.5, 3.0, 4.0, 5.0]
    steep_spot = am.bootstrap_spot_from_par(tenors, steep_par, freq=2)
    steep_fwd = dict(am.implied_forward_1y_curve(tenors, steep_spot))
    assert steep_fwd[5.0] > steep_spot[3]
    assert steep_fwd[10.0] > steep_spot[4]

    steep_cr = {r["tenor_years"]: r for r in am.carry_and_rolldown_12m(tenors, steep_par, freq=2)}
    assert steep_cr[5.0]["rolldown_pct"] > 0.0
    assert steep_cr[5.0]["total_pct"] > steep_cr[5.0]["carry_pct"]


def test_butterfly_and_curve_shift_quadrants():
    idx = pd.date_range("2025-01-01", periods=5, freq="B")
    y2 = pd.Series([4.0] * 5, index=idx)
    y5 = pd.Series([4.3] * 5, index=idx)
    y10 = pd.Series([4.2] * 5, index=idx)
    # 2 * 4.3 - 4.0 - 4.2 = +0.40% = +40 bps
    fly = am.butterfly_spread(y2, y5, y10)
    assert float(fly.iloc[-1]) == pytest.approx(40.0, abs=1e-9)

    assert am.classify_curve_shift(-20.0, 15.0)[0] == "bull_steepener"
    assert am.classify_curve_shift(20.0, 15.0)[0] == "bear_steepener"
    assert am.classify_curve_shift(20.0, -15.0)[0] == "bear_flattener"
    assert am.classify_curve_shift(-20.0, -15.0)[0] == "bull_flattener"


def test_market_quant_helpers_rrg_rate_beta_vrp_cot_breadth():
    dates = pd.date_range("2022-01-03", periods=320, freq="B")
    rng = np.random.default_rng(7)

    # Rate sensitivity beta: excess daily return (%) == +2.0 * dy (pp) -> beta == +2.0
    dy = rng.normal(0.0, 0.05, len(dates))
    y_ser = pd.Series(4.0 + np.cumsum(dy), index=dates)
    r_b = rng.normal(0.0003, 0.008, len(dates))
    r_a = r_b + (2.0 * dy) / 100.0
    bench = pd.Series(100.0 * np.cumprod(1.0 + r_b), index=dates)
    asset = pd.Series(100.0 * np.cumprod(1.0 + r_a), index=dates)
    assert am.rate_sensitivity_beta(asset, bench, y_ser, window=252) == pytest.approx(2.0, rel=1e-2)

    # RRG runs cleanly on weekly resampled data
    rrg = am.compute_rrg({"Out": asset, "Bench": bench}, bench, trail=6)
    assert len(rrg) >= 1
    assert len(rrg[0]["points"]) == 6

    # VRP: constant ~0% realized vol with VIX = 18 -> VRP == 18
    flat_eq = pd.Series([100.0 * (1.0002**i) for i in range(60)], index=dates[:60])
    vix = pd.Series([18.0] * 60, index=dates[:60])
    vrp = am.variance_risk_premium(vix, flat_eq, window=21)
    assert float(vrp.iloc[-1]) == pytest.approx(18.0, abs=1e-6)

    # COT Index 0-100 boundaries
    w_dates = pd.date_range("2022-01-07", periods=60, freq="W-FRI")
    cot = pd.Series(np.linspace(-20.0, 40.0, 60), index=w_dates)
    cidx = am.cot_index(cot, window=52)
    assert float(cidx.iloc[-1]) == pytest.approx(100.0, abs=1e-9)

    # Geographic breadth % above SMA
    up = pd.Series(np.linspace(100.0, 200.0, 250), index=dates[:250])
    down = pd.Series(np.linspace(200.0, 100.0, 250), index=dates[:250])
    br = am.breadth_above_sma({"A": up, "B": up * 1.1, "C": down, "D": down * 0.9}, window=200)
    assert float(br.iloc[-1]) == pytest.approx(50.0, abs=1e-9)


def test_macro_liquidity_units_probit_and_causal_hp_gap():
    dates = pd.date_range("2024-01-03", periods=40, freq="W-WED")
    # WALCL = 7,000,000 M$ (7T), TGA = 800,000 M$ (0.8T), RRP = 200 B$ (0.2T) -> Net = 6.0 T$
    walcl = pd.Series([7_000_000.0] * 40, index=dates)
    tga = pd.Series([800_000.0] * 40, index=dates)
    rrp = pd.Series([200.0] * 40, index=dates)
    nl = am.net_fed_liquidity_tn(walcl, tga, rrp)
    assert float(nl["net"].iloc[-1]) == pytest.approx(6.0, abs=1e-9)

    # G3 Liquidity: Fed 6T + ECB 5M EUR * 1.1 = 5.5T + BoJ 6,000,000 (100M JPY = 600T JPY) / 150 = 4.0T -> 15.5T
    m_dates = pd.date_range("2024-01-31", periods=12, freq="ME")
    g3 = am.g3_liquidity_tn_usd(
        pd.Series([6_000_000.0] * 12, index=m_dates),
        pd.Series([5_000_000.0] * 12, index=m_dates),
        pd.Series([6_000_000.0] * 12, index=m_dates),
        pd.Series([1.10] * 12, index=m_dates),
        pd.Series([150.0] * 12, index=m_dates),
    )
    assert float(g3["total_usd"].iloc[-1]) == pytest.approx(15.5, abs=1e-9)

    # One-sided HP filter must be strictly causal (zero lookahead) AND produce non-trivial cyclical gaps
    q_dates = pd.date_range("2010-03-31", periods=50, freq="QE")
    base = pd.Series(100.0 + np.linspace(0.0, 30.0, 50) + np.sin(np.arange(50) / 4.0) * 10.0, index=q_dates)
    mutated = base.copy()
    mutated.iloc[35:] += 80.0
    g1 = am.hp_filter_one_sided_gap(base, lamb=400_000.0, min_periods=20)
    g2 = am.hp_filter_one_sided_gap(mutated, lamb=400_000.0, min_periods=20)
    pd.testing.assert_series_equal(g1.loc[: q_dates[34]], g2.loc[: q_dates[34]])
    assert float(g1.abs().max()) > 2.0, f"HP gap should not be degenerate zero: max={g1.abs().max()}"

    # NY Fed Probit formula check
    sp = pd.Series([-1.0, 0.0, 2.0], index=m_dates[:3])
    prob = am.ny_fed_probit_recession_prob(sp)
    assert float(prob.iloc[0]) == pytest.approx(float(ndtr(-0.6045 + 0.7597) * 100.0), rel=1e-6)
    assert float(prob.iloc[0]) > float(prob.iloc[1]) > float(prob.iloc[2])

    # Recession spans extraction
    usrec = pd.Series([0, 1, 1, 0, 0, 1, 0], index=m_dates[:7])
    spans = am.extract_recession_spans(usrec)
    assert len(spans) == 2


def test_upgraded_terminal_views_and_new_indicators_api():
    client = TestClient(create_app(), base_url="http://127.0.0.1")

    checks = (
        ({"tab": "overview"}, {"overview_regime_badges", "overview_market_monitor"}),
        ({"tab": "markets", "subtab": "fixed_income", "geo_mode": "focus", "regions": "US"},
         {"fi_convexity_curve", "fi_carry_rolldown_bar", "fi_sensitivity_table", "fi_curve_shift_phase", "fi_butterfly_chart", "fi_cleveland_decomp"}),
        ({"tab": "markets", "subtab": "fixed_income", "geo_mode": "focus", "regions": "EA"},
         {"fi_convexity_curve", "fi_carry_rolldown_bar", "fi_sensitivity_table", "fi_curve_shift_phase", "fi_euro_sovereign_spreads"}),
        ({"tab": "markets", "subtab": "sectors", "geo_mode": "focus", "regions": "WORLD"},
         {"sec_rrg_phase", "sec_cyc_def_chart", "sec_dispersion_corr"}),
        ({"tab": "markets", "subtab": "factors", "geo_mode": "focus", "regions": "WORLD"},
         {"fac_rrg_phase", "fac_rate_beta_bar", "fac_kf_drawdowns"}),
        ({"tab": "markets", "subtab": "equities", "geo_mode": "focus", "regions": "WORLD"},
         {"eq_breadth_chart", "eq_geo_breadth_chart", "eq_buffett_bar"}),
        ({"tab": "markets", "subtab": "risk"},
         {"risk_vix_term_curve", "risk_vol_thermometer", "risk_eq_bond_corr", "risk_vrp_chart", "risk_nfci_chart"}),
        ({"tab": "markets", "subtab": "commodities"},
         {"cmd_gold_vs_real", "cmd_copper_gold_vs_10y", "cmd_cot_bullet"}),
        ({"tab": "markets", "subtab": "currencies"},
         {"fx_carry_vol_phase", "fx_eurusd_rates"}),
        ({"tab": "economics", "subtab": "growth", "geo_mode": "focus", "regions": "US"},
         {"gr_cfnai_chart", "gr_leading_us_chart"}),
        ({"tab": "economics", "subtab": "inflation", "geo_mode": "focus", "regions": "US"},
         {"inf_exp_curve", "inf_pipeline_chart"}),
        ({"tab": "economics", "subtab": "employment", "geo_mode": "focus", "regions": "US"},
         {"emp_beveridge_phase", "emp_claims_chart", "emp_real_wages_chart"}),
        ({"tab": "economics", "subtab": "monetary"},
         {"mon_net_fed_liq", "mon_g3_liq", "mon_sloos_chart", "mon_repo_stress"}),
        ({"tab": "economics", "subtab": "debt"},
         {"debt_r_minus_g", "debt_bis_credit_gap"}),
        ({"tab": "economics", "subtab": "cycles"},
         {"cyc_recession_chart", "cyc_sequence_table"}),
    )

    for params, expected_ids in checks:
        resp = client.get("/api/v1/terminal/view", params=params)
        assert resp.status_code == 200, f"Failed for {params}: {resp.text}"
        ids = {p["id"] for p in resp.json()["panels"]}
        missing = expected_ids - ids
        assert not missing, f"Missing panels {missing} for {params}; got {ids}"

    for ind_id in (
        "move_index",
        "us_butterfly_2s5s10s",
        "us_5y5y_forward_inf",
        "spread_oat_bund_10y",
        "equity_breadth_ew_world",
        "equity_bond_corr_63d",
        "variance_risk_premium",
        "us_net_fed_liquidity",
        "g3_central_bank_liquidity",
        "us_r_minus_g",
        "bis_credit_gap_us",
        "nyfed_recession_prob",
    ):
        resp = client.get(f"/api/v1/terminal/indicators/{ind_id}")
        assert resp.status_code == 200, f"Indicator failed: {ind_id}"
        assert len(resp.json()["points"]) > 10


def test_lot4_math_and_api_panels():
    # Taylor rule exact check: r*=0.5, pi=3.0, u=4.0, nairu=4.5 -> 0.5 + 3.0 + 0.5*(1.0) - 2.0*(-0.5) = 5.0%
    m_dates = pd.date_range("2024-01-31", periods=12, freq="ME")
    tr = am.taylor_rule_rate(
        pd.Series([3.0] * 12, index=m_dates),
        pd.Series([4.0] * 12, index=m_dates),
        pd.Series([4.5] * 12, index=m_dates),
    )
    assert float(tr.iloc[-1]) == pytest.approx(5.0, abs=1e-9)

    # Output gap exact check: 105 vs 100 -> +5.0%
    q_dates = pd.date_range("2024-03-31", periods=4, freq="QE")
    og = am.output_gap_pct(pd.Series([105.0] * 4, index=q_dates), pd.Series([100.0] * 4, index=q_dates))
    assert float(og.iloc[-1]) == pytest.approx(5.0, abs=1e-9)

    # REER deviation check
    reer = pd.Series([100.0] * 29 + [110.0], index=pd.date_range("2022-01-31", periods=30, freq="ME"))
    dev = am.reer_deviation_pct(reer, months=30)
    expected_dev = (110.0 / ((29 * 100.0 + 110.0) / 30.0) - 1.0) * 100.0
    assert dev == pytest.approx(expected_dev, rel=1e-6)

    client = TestClient(create_app(), base_url="http://127.0.0.1")

    # Verify NBER recession spans are now populated on macro/cycle panels
    cyc = client.get("/api/v1/terminal/view", params={"tab": "economics", "subtab": "cycles"}).json()
    cyc_panels = {p["id"]: p for p in cyc["panels"]}
    assert len(cyc_panels["cyc_recession_chart"]["recession_spans"]) >= 10

    lot4_checks = (
        ({"tab": "markets", "subtab": "risk"}, {"risk_geo_tail_chart", "risk_vix_vstoxx_chart", "risk_vix_term_curve"}),
        ({"tab": "markets", "subtab": "currencies"}, {"fx_reer_bar", "fx_usdjpy_rates"}),
        ({"tab": "markets", "subtab": "commodities"}, {"cmd_crude_stocks", "cmd_gscpi_chart"}),
        ({"tab": "markets", "subtab": "fixed_income", "geo_mode": "compare", "regions": "US,EA"}, {"fi_yield_curve", "fi_curve_spreads"}),
        ({"tab": "economics", "subtab": "growth", "geo_mode": "focus", "regions": "US"}, {"gr_output_gap_chart", "gr_global_cli_chart"}),
        ({"tab": "economics", "subtab": "inflation", "geo_mode": "focus", "regions": "US"}, {"inf_sticky_us_chart", "inf_gscpi_chart"}),
        ({"tab": "economics", "subtab": "monetary"}, {"mon_taylor_rule"}),
        ({"tab": "economics", "subtab": "debt"}, {"debt_us_fiscal_burden", "debt_eurostat_pub", "debt_bis_dsr_bar", "debt_real_housing_chart"}),
    )
    for params, expected in lot4_checks:
        resp = client.get("/api/v1/terminal/view", params=params)
        assert resp.status_code == 200, f"Lot 4 view failed for {params}: {resp.text}"
        ids = {p["id"] for p in resp.json()["panels"]}
        assert not (expected - ids), f"Missing Lot 4 panels {expected - ids} for {params}"

    # Verify 5-point VIX curve
    risk_view = client.get("/api/v1/terminal/view", params={"tab": "markets", "subtab": "risk"}).json()
    vix_curve = next(p for p in risk_view["panels"] if p["id"] == "risk_vix_term_curve")
    assert len(vix_curve["curves"][0]["points"]) == 5

    for ind_id in (
        "nyfed_acm_tp_10y", "us_ccc_oas", "ea_hy_oas", "shiller_cape", "shiller_ecy",
        "cboe_skew", "vstoxx", "gpr_index", "nyfed_gscpi", "us_output_gap",
        "us_sticky_cpi", "us_taylor_rule", "us_interest_to_receipts", "fr_gov_debt_gdp",
        "rec_prob_chauvet", "aqr_bab_usa",
    ):
        resp = client.get(f"/api/v1/terminal/indicators/{ind_id}")
        assert resp.status_code == 200, f"Lot 4 indicator failed: {ind_id}"
        assert len(resp.json()["points"]) > 10

