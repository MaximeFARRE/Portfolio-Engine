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

    unimpl = client.get("/api/v1/terminal/view", params={"tab": "economics", "subtab": "growth"})
    assert unimpl.status_code == 200
    assert unimpl.json()["implemented"] is False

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
