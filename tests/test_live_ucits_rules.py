"""Independent unit and integration tests for 100% UCITS EUR aggressive live signal rules."""

from datetime import date

from fastapi.testclient import TestClient
import pytest

from portfolio_engine.api import create_app
from portfolio_engine.live import (
    CreatePortfolioRequest,
    LiveStore,
    evaluate_and_propose,
    list_signal_rules,
    refresh_portfolios,
)
from portfolio_engine.live.contracts import HoldingTarget
from portfolio_engine.live.ucits_rules import (
    UCITS_ALL_ASSETS,
    UCITS_BOND_LONG,
    UCITS_CASH,
    UCITS_CL2,
    UCITS_COMMO,
    UCITS_GOLD,
    UCITS_INFL,
    UCITS_LQQ,
    UCITS_NDX1X,
    AssetStats,
    UcitsSignalSnapshot,
    compute_contrarian_fear_2x,
    compute_lftlr_sma200_2x,
    compute_meta_core4,
    compute_meta_hightorque,
    compute_multipillar_trend_rb,
    compute_regime_barbell_2x,
    compute_voltarget_vrp_2x,
)


def _sample_assets(
    *,
    bull_eq: bool = True,
    gold_up: bool = True,
    bond_up: bool = True,
    commo_up: bool = False,
    vol_2x: float = 0.24,
) -> dict[str, AssetStats]:
    eq_px = 110.0 if bull_eq else 90.0
    g_px = 110.0 if gold_up else 90.0
    b_px = 105.0 if bond_up else 92.0
    c_px = 110.0 if commo_up else 90.0
    return {
        UCITS_LQQ: AssetStats(price=eq_px, sma150=100.0, sma200=100.0, ret63=0.10 if bull_eq else -0.10, ret126=0.18 if bull_eq else -0.15, vol21=vol_2x, vol63=vol_2x),
        UCITS_CL2: AssetStats(price=eq_px, sma150=100.0, sma200=100.0, ret63=0.08 if bull_eq else -0.08, ret126=0.14 if bull_eq else -0.12, vol21=vol_2x * 0.85, vol63=vol_2x * 0.85),
        UCITS_NDX1X: AssetStats(price=eq_px, sma150=100.0, sma200=100.0, ret63=0.05 if bull_eq else -0.05, ret126=0.10 if bull_eq else -0.08, vol21=0.15, vol63=0.15),
        UCITS_GOLD: AssetStats(price=g_px, sma150=100.0, sma200=100.0, ret63=0.06 if gold_up else -0.04, ret126=0.12 if gold_up else -0.06, vol21=0.14, vol63=0.14),
        UCITS_BOND_LONG: AssetStats(price=b_px, sma100=100.0, sma150=100.0, sma200=100.0, ret63=0.04 if bond_up else -0.08, ret126=0.06 if bond_up else -0.12, vol21=0.16, vol63=0.16),
        UCITS_INFL: AssetStats(price=102.0, sma100=100.0, sma150=100.0, sma200=100.0, ret63=0.02, ret126=0.03, vol21=0.08, vol63=0.08),
        UCITS_COMMO: AssetStats(price=c_px, sma150=100.0, sma200=100.0, ret63=0.08 if commo_up else -0.06, ret126=0.10 if commo_up else -0.10, vol21=0.18, vol63=0.18),
        UCITS_CASH: AssetStats(price=101.0, sma150=100.0, sma200=100.0, ret63=0.008, ret126=0.015, vol21=0.005, vol63=0.005),
    }


def test_ucits_universe_strictly_excludes_crypto():
    for sid in UCITS_ALL_ASSETS:
        assert "BTC" not in sid.upper()
        assert "ETH" not in sid.upper()
        assert "CRYPTO" not in sid.upper()


def test_regime_barbell_switches_hedge_between_deflation_and_rate_shock():
    # Bull + negative equity-bond correlation -> 68% 2x equities + 32% (65% IBGL / 35% Gold)
    snap_defl = UcitsSignalSnapshot(
        as_of="2026-12-09",
        equity_trend_usa=72.0,
        equity_bond_corr_63d=-0.30,
        bond_stress=40.0,
        cpi_6m_ann=2.1,
        assets=_sample_assets(bull_eq=True),
    )
    dec_defl = compute_regime_barbell_2x(snap_defl)
    assert sum(dec_defl.weights.values()) == pytest.approx(1.0, abs=1e-6)
    assert dec_defl.weights[UCITS_LQQ] == pytest.approx(0.68 * 0.65, abs=1e-4)
    assert dec_defl.weights[UCITS_CL2] == pytest.approx(0.68 * 0.35, abs=1e-4)
    assert dec_defl.weights[UCITS_BOND_LONG] == pytest.approx(0.32 * 0.65, abs=1e-4)
    assert dec_defl.weights[UCITS_GOLD] == pytest.approx(0.32 * 0.35, abs=1e-4)
    assert UCITS_CASH not in dec_defl.weights

    # Bear + positive correlation (2022 rate shock) -> 25% 2x equities + 75% (50% Gold / 35% XEON / 15% IBCI), ZERO IBGL!
    snap_2022 = UcitsSignalSnapshot(
        as_of="2022-06-30",
        equity_trend_usa=22.0,
        equity_bond_corr_63d=0.45,
        bond_stress=85.0,
        cpi_6m_ann=7.8,
        assets=_sample_assets(bull_eq=False, bond_up=False),
    )
    dec_2022 = compute_regime_barbell_2x(snap_2022)
    assert sum(dec_2022.weights.values()) == pytest.approx(1.0, abs=1e-6)
    assert dec_2022.weights[UCITS_LQQ] + dec_2022.weights[UCITS_CL2] == pytest.approx(0.25, abs=1e-4)
    assert UCITS_BOND_LONG not in dec_2022.weights
    assert dec_2022.weights[UCITS_GOLD] == pytest.approx(0.75 * 0.50, abs=1e-4)
    assert dec_2022.weights[UCITS_CASH] == pytest.approx(0.75 * 0.35, abs=1e-4)
    assert dec_2022.weights[UCITS_INFL] == pytest.approx(0.75 * 0.15, abs=1e-4)


def test_voltarget_vrp_applies_crash_brakes():
    calm = UcitsSignalSnapshot(
        as_of="2026-12-09",
        equity_trend_usa=70.0,
        equity_bond_corr_63d=-0.20,
        bond_stress=35.0,
        cpi_6m_ann=2.2,
        vix_term_ratio=0.88,
        vrp=3.5,
        market_risk=30.0,
        assets=_sample_assets(vol_2x=0.20),
    )
    dec_calm = compute_voltarget_vrp_2x(calm)
    assert dec_calm.weights[UCITS_LQQ] + dec_calm.weights[UCITS_CL2] == pytest.approx(1.0, abs=1e-4)

    crash = UcitsSignalSnapshot(
        as_of="2026-12-09",
        equity_trend_usa=25.0,
        equity_bond_corr_63d=0.35,
        bond_stress=80.0,
        cpi_6m_ann=5.0,
        vix_term_ratio=1.15,
        vrp=-8.0,
        market_risk=90.0,
        assets=_sample_assets(bull_eq=False, bond_up=False, vol_2x=0.50),
    )
    dec_crash = compute_voltarget_vrp_2x(crash)
    eq_crash = dec_crash.weights.get(UCITS_LQQ, 0.0) + dec_crash.weights.get(UCITS_CL2, 0.0)
    assert eq_crash < 0.06
    assert sum(dec_crash.weights.values()) == pytest.approx(1.0, abs=1e-6)


def test_multipillar_blocks_hostile_bonds_and_falls_back_when_all_bearish():
    # All pillars bearish -> 75% XEON / 25% Gold
    all_off = UcitsSignalSnapshot(
        as_of="2026-12-09",
        equity_bond_corr_63d=0.40,
        bond_stress=82.0,
        assets=_sample_assets(bull_eq=False, gold_up=False, bond_up=False, commo_up=False),
    )
    dec_off = compute_multipillar_trend_rb(all_off)
    assert dec_off.weights[UCITS_CASH] == pytest.approx(0.75, abs=1e-4)
    assert dec_off.weights[UCITS_GOLD] == pytest.approx(0.25, abs=1e-4)

    # Equities + Commodities + Gold bullish, bonds blocked by correlation -> commodities enter, IBGL excluded
    reflation = UcitsSignalSnapshot(
        as_of="2026-12-09",
        equity_bond_corr_63d=0.40,
        bond_stress=80.0,
        assets=_sample_assets(bull_eq=True, gold_up=True, bond_up=True, commo_up=True),
    )
    dec_ref = compute_multipillar_trend_rb(reflation)
    assert UCITS_COMMO in dec_ref.weights and dec_ref.weights[UCITS_COMMO] > 0.05
    assert UCITS_BOND_LONG not in dec_ref.weights
    assert dec_ref.weights[UCITS_LQQ] + dec_ref.weights[UCITS_CL2] <= 0.80 + 1e-4


def test_lftlr_hysteresis_and_contrarian_fear_logic():
    # Inside ±1.5% band around SMA200: preserves currently_risk_on without whipsaw
    assets_band = _sample_assets(bull_eq=True)
    assets_band[UCITS_NDX1X] = AssetStats(price=99.2, sma200=100.0)  # -0.8% inside band
    on_snap = UcitsSignalSnapshot(as_of="2026-12-09", assets=assets_band, currently_risk_on=True)
    off_snap = UcitsSignalSnapshot(as_of="2026-12-09", assets=assets_band, currently_risk_on=False)
    assert compute_lftlr_sma200_2x(on_snap).weights.get(UCITS_LQQ, 0.0) > 0.50
    assert compute_lftlr_sma200_2x(off_snap).weights.get(UCITS_LQQ, 0.0) == 0.0

    # Contrarian panic exhaustion in bull market -> 95% 2x equities
    fear_cool = UcitsSignalSnapshot(
        as_of="2026-12-09",
        vix=24.0,
        vix_ma20=27.0,
        market_risk=72.0,
        baa10y=2.0,
        baa10y_ma63=2.0,
        assets=_sample_assets(bull_eq=True),
    )
    dec_cf = compute_contrarian_fear_2x(fear_cool)
    assert dec_cf.weights[UCITS_LQQ] == pytest.approx(0.70, abs=1e-4)
    assert dec_cf.weights[UCITS_CL2] == pytest.approx(0.25, abs=1e-4)


def test_meta_portfolios_blend_cleanly_and_register_in_live_api(tmp_path):
    registered_ids = {r.id for r in list_signal_rules()}
    expected = {
        "ucits_regime_barbell_2x",
        "ucits_multipillar_trend_rb",
        "ucits_meta_core4",
        "ucits_meta_hightorque",
    }
    assert expected.issubset(registered_ids)

    snap = UcitsSignalSnapshot(
        as_of="2026-12-09",
        equity_trend_usa=65.0,
        equity_bond_corr_63d=-0.15,
        bond_stress=45.0,
        cpi_6m_ann=2.5,
        market_risk=40.0,
        vix=17.0,
        vix_ma20=18.0,
        vix_term_ratio=0.92,
        vrp=2.0,
        baa10y=1.9,
        baa10y_ma63=1.9,
        assets=_sample_assets(bull_eq=True, gold_up=True, bond_up=True, commo_up=False),
    )
    m_core4 = compute_meta_core4(snap)
    m_ht = compute_meta_hightorque(snap)
    for dec in (m_core4, m_ht):
        assert sum(dec.weights.values()) == pytest.approx(1.0, abs=1e-6)
        assert all(k in UCITS_ALL_ASSETS for k in dec.weights)

    # End-to-end LiveStore + FastAPI signals & proposal evaluation using real local FDE UCITS data
    store = LiveStore(tmp_path / "live_ucits.db")
    p = store.create_portfolio(
        CreatePortfolioRequest(
            name="Test UCITS Meta Core 4",
            management_type="classic",
            currency="EUR",
            inception_date="2026-12-01",
            transaction_fee_bps=10.0,
            signal_rule_id="ucits_meta_core4",
            indicator_ids=["custom_equity_trend_usa", "equity_bond_corr_63d"],
            drift_threshold_bps=100.0,
            initial_holdings=[HoldingTarget(id=UCITS_CASH, kind="fund", weight=1.0)],
        )
    )
    ref = refresh_portfolios(store)
    assert len(ref.results) == 1 and ref.results[0].error is None

    app = create_app(live_store=store)
    client = TestClient(app, base_url="http://127.0.0.1")
    resp = client.get(f"/api/v1/live/portfolios/{p['id']}/signals")
    assert resp.status_code == 200
    body = resp.json()
    assert body["signal_rule_id"] == "ucits_meta_core4"
    assert body["evaluation"] is not None
    assert len(body["evaluation"]["proposed_holdings"]) >= 2
    assert sum(h["weight"] for h in body["evaluation"]["proposed_holdings"]) == pytest.approx(1.0, abs=1e-4)
    assert len(body["panels"]) >= 4  # 2 rule tables + 2 linked Terminal indicator charts

    # Evaluate & create pending proposal
    prop_res = evaluate_and_propose(store, p["id"], create_proposal=True, today=date(2026, 12, 13))
    assert len(prop_res.pending_proposals) == 1
    assert prop_res.pending_proposals[0].source == "rule_proposal"
