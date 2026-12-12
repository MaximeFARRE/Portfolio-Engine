"""Independent tests for Live Portfolio Management (Palier 1)."""

from datetime import date, timedelta

from fastapi.testclient import TestClient
import pandas as pd
import pytest

from portfolio_engine.api import create_app
from portfolio_engine.live import (
    CreatePortfolioRequest,
    FundMetadataRequest,
    LiveStore,
    RebalanceRequest,
    build_portfolio_composition,
    build_portfolio_detail,
    compare_portfolios,
    evaluate_and_propose,
    refresh_portfolios,
)
from portfolio_engine.live.contracts import HoldingTarget


def _series(pairs: list[tuple[str, float]]) -> pd.Series:
    return pd.Series(
        [v for _, v in pairs],
        index=[date.fromisoformat(d) for d, _ in pairs],
        dtype=float,
    )


def _loader_from_map(mapping: dict[str, pd.Series]):
    def _load(series_id: str, _currency: str) -> tuple[pd.Series, str]:
        if series_id not in mapping:
            raise KeyError(series_id)
        return mapping[series_id], f"Label {series_id}"

    return _load


def test_retroactive_catchup_and_gross_net_nav(tmp_path):
    """Unvalued gap of >1 week catches up deterministically with exact gross/net fee math."""
    store = LiveStore(tmp_path / "live.db")
    p = store.create_portfolio(
        CreatePortfolioRequest(
            name="Classique Test",
            management_type="classic",
            inception_date="2026-01-05",
            initial_nav=100.0,
            management_fee_bps=100.0,  # 1.00% / year
            transaction_fee_bps=10.0,  # 0.10% on entry
            initial_holdings=[HoldingTarget(id="ETF_A", kind="fund", weight=0.8)],
        )
    )

    prices = {
        "ETF_A": _series(
            [
                ("2026-01-05", 100.0),
                ("2026-01-06", 102.0),
                ("2026-01-09", 105.0),
                ("2026-01-16", 110.0),
            ]
        )
    }

    res = refresh_portfolios(store, price_loader=_loader_from_map(prices))
    assert len(res.results) == 1
    assert res.results[0].error is None
    assert res.results[0].days_computed == 10  # 2026-01-05 .. 2026-01-16 business days

    vals = store.get_valuations(p["id"])
    assert vals[0]["val_date"] == "2026-01-05"
    assert vals[-1]["val_date"] == "2026-01-16"

    # Independent check of gross NAV:
    # Entry fee = 100 * 0.8 * 0.001 = 0.08 -> post_trade = 99.92
    # Invested = 99.92 * 0.8 = 79.936 (0.79936 shares @ 100), cash = 19.984
    # At 2026-01-16 (price = 110): gross = 19.984 + 0.79936 * 110 = 107.9136
    expected_gross = 99.92 * (0.2 + 0.8 * 1.10)
    assert vals[-1]["nav_gross"] == pytest.approx(expected_gross, rel=1e-9)

    # Net NAV must be strictly lower than gross NAV due to 100 bps annual fee over 11 calendar days.
    assert vals[-1]["nav_net"] < vals[-1]["nav_gross"]
    approx_fee_drag = 1.0 - (0.01 * 11 / 365.25)
    assert vals[-1]["nav_net"] == pytest.approx(expected_gross * approx_fee_drag, rel=1e-4)


def test_j1_j2_provisional_then_finalized(tmp_path):
    """Mixed J-1 ETF and J-2 OPCVM marks day provisional, then finalizes once J-2 price arrives."""
    store = LiveStore(tmp_path / "live.db")
    p = store.create_portfolio(
        CreatePortfolioRequest(
            name="Mixte ETF OPCVM",
            management_type="classic",
            inception_date="2026-02-02",
            initial_holdings=[
                HoldingTarget(id="ETF_J1", kind="fund", weight=0.5),
                HoldingTarget(id="OPCVM_J2", kind="fund", weight=0.5),
            ],
        )
    )

    # Day 1: OPCVM only has 2026-02-02 while ETF has 2026-02-03.
    prices_day1 = {
        "ETF_J1": _series([("2026-02-02", 100.0), ("2026-02-03", 104.0)]),
        "OPCVM_J2": _series([("2026-02-02", 50.0)]),
    }
    refresh_portfolios(store, price_loader=_loader_from_map(prices_day1))
    vals = store.get_valuations(p["id"])
    assert len(vals) == 2
    assert vals[0]["is_provisional"] is False
    assert vals[1]["val_date"] == "2026-02-03"
    assert vals[1]["is_provisional"] is True
    assert vals[1]["max_staleness_days"] == 1
    assert vals[1]["nav_gross"] == pytest.approx(102.0, rel=1e-9)  # 50% * +4% + 50% * 0%

    # Day 2: OPCVM 2026-02-03 NAV arrives at 55.0 (+10%) -> 2026-02-03 is recomputed & finalized!
    prices_day2 = {
        "ETF_J1": _series([("2026-02-02", 100.0), ("2026-02-03", 104.0)]),
        "OPCVM_J2": _series([("2026-02-02", 50.0), ("2026-02-03", 55.0)]),
    }
    refresh_portfolios(store, price_loader=_loader_from_map(prices_day2))
    vals_final = store.get_valuations(p["id"])
    assert vals_final[1]["is_provisional"] is False
    assert vals_final[1]["max_staleness_days"] == 0
    assert vals_final[1]["nav_gross"] == pytest.approx(107.0, rel=1e-9)  # 50% * +4% + 50% * +10%


def test_dag_sleeve_no_double_fees_and_propagation(tmp_path):
    """Profiled portfolio holding a benchmarked sleeve values sleeve at gross NAV and propagates J-2 updates."""
    store = LiveStore(tmp_path / "live.db")

    sleeve = store.create_portfolio(
        CreatePortfolioRequest(
            name="Poche Actions Benchmarkée",
            management_type="benchmarked",
            benchmark_id="BENCH_EQ",
            inception_date="2026-03-02",
            management_fee_bps=150.0,  # 1.5% on sleeve
            initial_holdings=[HoldingTarget(id="EQ_FUND", kind="fund", weight=1.0)],
        )
    )
    profile = store.create_portfolio(
        CreatePortfolioRequest(
            name="Profil Équilibré V4",
            management_type="profiled",
            lineup="Profils V4",
            profile_label="Équilibré",
            inception_date="2026-03-02",
            management_fee_bps=80.0,  # 0.8% on profile
            initial_holdings=[
                HoldingTarget(id=sleeve["id"], kind="sleeve", weight=0.6),
                HoldingTarget(id="BOND_FUND", kind="fund", weight=0.4),
            ],
        )
    )

    prices = {
        "EQ_FUND": _series([("2026-03-02", 100.0), ("2026-03-03", 110.0)]),
        "BOND_FUND": _series([("2026-03-02", 100.0), ("2026-03-03", 100.0)]),
        "BENCH_EQ": _series([("2026-03-02", 200.0), ("2026-03-03", 210.0)]),
    }
    res = refresh_portfolios(store, price_loader=_loader_from_map(prices))
    assert all(r.error is None for r in res.results)

    # Profile gross NAV must use sleeve's GROSS NAV (+10% -> +6% on profile), not sleeve's net NAV!
    prof_vals = store.get_valuations(profile["id"])
    assert prof_vals[-1]["nav_gross"] == pytest.approx(106.0, rel=1e-9)

    # Deleting a sleeve referenced by a parent must be rejected.
    with pytest.raises(ValueError, match="referenced as sleeve"):
        store.delete_portfolio(sleeve["id"])

    # Benchmarked sleeve detail includes excess return vs benchmark (+10% gross vs +5% bench).
    detail = build_portfolio_detail(store, sleeve["id"], price_loader=_loader_from_map(prices))
    assert detail.metrics.benchmark_return == pytest.approx(0.05, rel=1e-6)
    assert detail.metrics.excess_return is not None and detail.metrics.excess_return > 0.04


def test_anti_retroactive_rebalance_and_cycle_rejection(tmp_path):
    """Live rebalances strictly forbid retroactive dates and cyclic sleeve references."""
    store = LiveStore(tmp_path / "live.db")
    p1 = store.create_portfolio(
        CreatePortfolioRequest(
            name="P1",
            management_type="classic",
            inception_date="2026-01-05",
            initial_holdings=[HoldingTarget(id="ETF_A", kind="fund", weight=1.0)],
        )
    )
    p2 = store.create_portfolio(
        CreatePortfolioRequest(
            name="P2",
            management_type="classic",
            inception_date="2026-01-05",
            initial_holdings=[HoldingTarget(id=p1["id"], kind="sleeve", weight=1.0)],
        )
    )

    # Retroactive rebalance must fail.
    yesterday = (date(2026, 6, 10) - timedelta(days=1)).isoformat()
    with pytest.raises(ValueError, match="Retroactive rebalance forbidden"):
        store.record_rebalance(
            p1["id"],
            RebalanceRequest(
                trade_date=yesterday,
                holdings=[HoldingTarget(id="ETF_A", kind="fund", weight=0.5)],
            ),
            today=date(2026, 6, 10),
        )

    # Cycle p1 -> p2 -> p1 must fail.
    with pytest.raises(ValueError, match="Cyclic sleeve dependency"):
        store.record_rebalance(
            p1["id"],
            RebalanceRequest(
                trade_date="2026-06-10",
                holdings=[HoldingTarget(id=p2["id"], kind="sleeve", weight=1.0)],
            ),
            today=date(2026, 6, 10),
        )

    # Valid today rebalance succeeds.
    ev = store.record_rebalance(
        p1["id"],
        RebalanceRequest(
            trade_date="2026-06-10",
            holdings=[HoldingTarget(id="ETF_A", kind="fund", weight=0.7)],
            rationale="Prise de profits",
        ),
        today=date(2026, 6, 10),
    )
    assert ev["status"] == "executed"
    assert ev["cash_weight"] == pytest.approx(0.3, rel=1e-9)


def test_live_api_endpoints_crud_and_validation(tmp_path):
    """FastAPI /api/v1/live routes enforce validation and return typed contracts."""
    live_store = LiveStore(tmp_path / "live_api.db")
    app = create_app(live_store=live_store)
    client = TestClient(app, base_url="http://127.0.0.1")

    # Benchmarked without benchmark_id -> 422
    bad = client.post(
        "/api/v1/live/portfolios",
        json={
            "name": "Sans Bench",
            "management_type": "benchmarked",
            "inception_date": "2026-01-05",
            "initial_holdings": [{"id": "ETF_A", "kind": "fund", "weight": 1.0}],
        },
    )
    assert bad.status_code == 422

    # Fund metadata PUT/GET works cleanly
    put_res = client.put(
        "/api/v1/live/funds/TEST_FUND_1",
        json={"isin": "FR0010000001", "asset_class": "Actions", "ter_bps": 45.0, "srri": 5},
    )
    assert put_res.status_code == 200
    body = put_res.json()
    assert body["isin"] == "FR0010000001"
    assert body["asset_class"] == "Actions"
    assert body["ter_bps"] == 45.0

    # List initially empty
    listed = client.get("/api/v1/live/portfolios")
    assert listed.status_code == 200
    assert listed.json() == []


def test_recursive_lookthrough_breakdowns_and_weighted_ter(tmp_path):
    """Look-through aggregates underlying FDE funds across sleeves, computes cash, breakdowns & TER."""
    store = LiveStore(tmp_path / "live_lt.db")

    # Sleeve holds 70% EQ_A, 20% BOND_B, 10% cash
    sleeve = store.create_portfolio(
        CreatePortfolioRequest(
            name="Poche Actions",
            management_type="benchmarked",
            benchmark_id="BENCH",
            inception_date="2026-04-01",
            initial_holdings=[
                HoldingTarget(id="EQ_A", kind="fund", weight=0.7),
                HoldingTarget(id="BOND_B", kind="fund", weight=0.2),
            ],
        )
    )
    # Parent profile holds 50% Sleeve, 40% BOND_B, 10% cash
    # Expected look-through:
    #   EQ_A   = 0.50 * 0.70 = 0.35
    #   BOND_B = 0.50 * 0.20 + 0.40 = 0.50
    #   Cash   = 0.10 + 0.50 * 0.10 = 0.15
    profile = store.create_portfolio(
        CreatePortfolioRequest(
            name="Profil Équilibré",
            management_type="profiled",
            lineup="Gamme V4",
            inception_date="2026-04-01",
            initial_holdings=[
                HoldingTarget(id=sleeve["id"], kind="sleeve", weight=0.5),
                HoldingTarget(id="BOND_B", kind="fund", weight=0.4),
            ],
        )
    )

    store.upsert_fund_metadata(
        "EQ_A", FundMetadataRequest(asset_class="Actions", region="Monde", ter_bps=20.0)
    )
    store.upsert_fund_metadata(
        "BOND_B", FundMetadataRequest(asset_class="Obligations", region="Europe", ter_bps=40.0)
    )

    prices = {
        "EQ_A": _series([("2026-04-01", 100.0), ("2026-04-02", 100.0)]),
        "BOND_B": _series([("2026-04-01", 100.0), ("2026-04-02", 100.0)]),
        "BENCH": _series([("2026-04-01", 100.0), ("2026-04-02", 100.0)]),
    }
    refresh_portfolios(store, price_loader=_loader_from_map(prices))

    comp = build_portfolio_composition(store, profile["id"])
    lt_map = {h.series_id: h for h in comp.lookthrough_holdings}
    assert lt_map["EQ_A"].weight == pytest.approx(0.35, rel=1e-6)
    assert lt_map["BOND_B"].weight == pytest.approx(0.50, rel=1e-6)
    assert set(lt_map["BOND_B"].sources) == {"Direct", "Poche Actions"}
    assert comp.lookthrough_cash_weight == pytest.approx(0.15, rel=1e-6)

    # Weighted TER on invested funds = (0.35*20 + 0.50*40) / 0.85 = 27 / 0.85 = 31.7647 bps
    assert comp.weighted_ter_bps == pytest.approx(27.0 / 0.85, rel=1e-4)

    ac_map = {s.label: s.weight for s in comp.by_asset_class}
    assert ac_map["Actions"] == pytest.approx(0.35, rel=1e-6)
    assert ac_map["Obligations"] == pytest.approx(0.50, rel=1e-6)
    assert ac_map["Trésorerie"] == pytest.approx(0.15, rel=1e-6)


def test_compare_portfolios_and_capture_ratios(tmp_path):
    """Compare normalizes independent profiles on common window and computes up/down capture."""
    store = LiveStore(tmp_path / "live_cmp.db")
    p_prudent = store.create_portfolio(
        CreatePortfolioRequest(
            name="Prudent V4",
            management_type="profiled",
            lineup="V4",
            inception_date="2026-05-01",
            benchmark_id="BENCH",
            initial_holdings=[HoldingTarget(id="SAFE", kind="fund", weight=1.0)],
        )
    )
    p_dyn = store.create_portfolio(
        CreatePortfolioRequest(
            name="Dynamique V4",
            management_type="profiled",
            lineup="V4",
            inception_date="2026-05-04",
            benchmark_id="BENCH",
            initial_holdings=[HoldingTarget(id="RISKY", kind="fund", weight=1.0)],
        )
    )

    prices = {
        "SAFE": _series(
            [("2026-05-01", 100.0), ("2026-05-04", 100.5), ("2026-05-05", 101.0), ("2026-05-06", 100.5)]
        ),
        "RISKY": _series(
            [("2026-05-04", 100.0), ("2026-05-05", 106.0), ("2026-05-06", 100.7)]
        ),
        "BENCH": _series(
            [("2026-05-01", 100.0), ("2026-05-04", 100.0), ("2026-05-05", 104.0), ("2026-05-06", 101.92)]
        ),
    }
    refresh_portfolios(store, price_loader=_loader_from_map(prices))

    cmp = compare_portfolios(store, [p_prudent["id"], p_dyn["id"]], price_loader=_loader_from_map(prices))
    assert cmp.common_start == "2026-05-04"
    assert cmp.common_end == "2026-05-06"
    assert len(cmp.entries) == 2
    for entry in cmp.entries:
        assert entry.base_100_series[0] == ("2026-05-04", 100.0)

    # Dynamique went +6% when bench went +4% (up_capture = 1.5), and -5% when bench went -2% (down_capture = 2.5)
    dyn_entry = cmp.entries[1]
    assert dyn_entry.metrics.up_capture == pytest.approx(1.5, rel=1e-4)
    assert dyn_entry.metrics.down_capture == pytest.approx(2.5, rel=1e-4)


def test_signal_drift_proposal_and_approval_workflow(tmp_path):
    """Drift rule proposes rebalance when drift exceeds threshold; approval enforces non-retroactivity."""
    store = LiveStore(tmp_path / "live_sig.db")
    p = store.create_portfolio(
        CreatePortfolioRequest(
            name="Stratégie Drift",
            management_type="classic",
            inception_date="2026-06-01",
            signal_rule_id="drift_rebalance",
            drift_threshold_bps=200.0,  # 2%
            initial_holdings=[
                HoldingTarget(id="ETF_A", kind="fund", weight=0.5),
                HoldingTarget(id="ETF_B", kind="fund", weight=0.5),
            ],
        )
    )

    # ETF_A rallies +30%, ETF_B flat -> actual weight of ETF_A = 65 / 115 = 56.52% (+652 bps drift)
    prices = {
        "ETF_A": _series([("2026-06-01", 100.0), ("2026-06-02", 130.0)]),
        "ETF_B": _series([("2026-06-01", 100.0), ("2026-06-02", 100.0)]),
    }
    refresh_portfolios(store, price_loader=_loader_from_map(prices))

    sig = evaluate_and_propose(
        store, p["id"], create_proposal=True, trade_date="2026-06-10", today=date(2026, 6, 10)
    )
    assert sig.evaluation is not None
    assert sig.evaluation.needs_rebalance is True
    assert len(sig.panels) >= 1
    assert len(sig.pending_proposals) == 1
    prop_id = sig.pending_proposals[0].id

    # Retroactive approval must be rejected.
    with pytest.raises(ValueError, match="Retroactive approval forbidden"):
        store.decide_proposal(
            p["id"], prop_id, action="approve", trade_date="2026-06-09", today=date(2026, 6, 10)
        )

    # Approving on today with adjusted weights executes cleanly.
    approved = store.decide_proposal(
        p["id"],
        prop_id,
        action="approve",
        trade_date="2026-06-10",
        holdings=[
            HoldingTarget(id="ETF_A", kind="fund", weight=0.55),
            HoldingTarget(id="ETF_B", kind="fund", weight=0.45),
        ],
        rationale="Validé avec légère surpondération A",
        today=date(2026, 6, 10),
    )
    assert approved["status"] == "executed"
    assert approved["holdings"][0]["weight"] == pytest.approx(0.55)

    # Double decision on already-executed proposal must fail.
    with pytest.raises(ValueError, match="already 'executed'"):
        store.decide_proposal(p["id"], prop_id, action="reject", today=date(2026, 6, 10))


def test_sleeve_refresh_cascades_to_parent_portfolios(tmp_path):
    """Refreshing a single sleeve must also re-value active parent portfolios in topological order."""
    store = LiveStore(tmp_path / "live.db")
    sleeve = store.create_portfolio(
        CreatePortfolioRequest(
            name="Poche Actions",
            management_type="classic",
            inception_date="2026-06-01",
            initial_nav=100.0,
            initial_holdings=[HoldingTarget(id="ETF_A", kind="fund", weight=1.0)],
        )
    )
    parent = store.create_portfolio(
        CreatePortfolioRequest(
            name="Profil Équilibré",
            management_type="profiled",
            inception_date="2026-06-01",
            initial_nav=100.0,
            initial_holdings=[HoldingTarget(id=sleeve["id"], kind="sleeve", weight=1.0)],
        )
    )

    prices = {
        "ETF_A": _series([("2026-06-01", 100.0), ("2026-06-02", 100.0), ("2026-06-03", 100.0)]),
        "ETF_B": _series([("2026-06-01", 100.0), ("2026-06-02", 100.0), ("2026-06-03", 120.0)]),
    }
    refresh_portfolios(store, price_loader=_loader_from_map(prices))
    assert store.get_valuations(parent["id"])[-1]["nav_gross"] == pytest.approx(100.0)

    # Rebalance sleeve into ETF_B on 2026-06-02 (so on 2026-06-03 sleeve rises +20%)
    # and refresh ONLY [sleeve["id"]]: parent must cascade automatically.
    store.record_rebalance(
        sleeve["id"],
        RebalanceRequest(
            trade_date="2026-06-02",
            holdings=[HoldingTarget(id="ETF_B", kind="fund", weight=1.0)],
        ),
        today=date(2026, 6, 2),
    )
    res = refresh_portfolios(
        store, portfolio_ids=[sleeve["id"]], price_loader=_loader_from_map(prices)
    )
    ids_in_order = [r.portfolio_id for r in res.results]
    assert ids_in_order == [sleeve["id"], parent["id"]]
    assert store.get_valuations(sleeve["id"])[-1]["nav_gross"] == pytest.approx(120.0)
    assert store.get_valuations(parent["id"])[-1]["nav_gross"] == pytest.approx(120.0)


def test_cross_currency_sleeve_converts_via_ecb_fx(tmp_path, monkeypatch):
    """A EUR parent holding a USD sleeve converts sleeve NAV via documented daily ECB FX."""
    from portfolio_engine import data as pe_data

    monkeypatch.setattr(
        pe_data,
        "metadata",
        lambda series_id: {"series_id": series_id, "frequency": "D"},
    )
    store = LiveStore(tmp_path / "live.db")
    sleeve_usd = store.create_portfolio(
        CreatePortfolioRequest(
            name="Poche US",
            management_type="classic",
            currency="USD",
            inception_date="2026-06-01",
            initial_nav=100.0,
            initial_holdings=[HoldingTarget(id="ETF_US", kind="fund", weight=1.0)],
        )
    )
    parent_eur = store.create_portfolio(
        CreatePortfolioRequest(
            name="Portefeuille EUR",
            management_type="profiled",
            currency="EUR",
            inception_date="2026-06-01",
            initial_nav=100.0,
            initial_holdings=[HoldingTarget(id=sleeve_usd["id"], kind="sleeve", weight=1.0)],
        )
    )

    prices = {"ETF_US": _series([("2026-06-01", 100.0), ("2026-06-02", 110.0)])}
    # EURUSD rises 1.00 -> 1.10 (USD weakens 10% vs EUR), offsetting the +10% USD gain.
    fx_map = {"FRANKFURTER_ECB_EURUSD_D": _series([("2026-06-01", 1.0), ("2026-06-02", 1.1)])}

    res = refresh_portfolios(
        store,
        price_loader=_loader_from_map(prices),
        fx_loader=lambda fx_id: fx_map[fx_id],
    )
    assert all(r.error is None for r in res.results), res.results
    assert store.get_valuations(sleeve_usd["id"])[-1]["nav_gross"] == pytest.approx(110.0)
    assert store.get_valuations(parent_eur["id"])[-1]["nav_gross"] == pytest.approx(100.0)

    # Unsupported FX pair (CHF -> EUR) must fail cleanly instead of mixing currencies silently.
    sleeve_chf = store.create_portfolio(
        CreatePortfolioRequest(
            name="Poche CHF",
            management_type="classic",
            currency="CHF",
            inception_date="2026-06-01",
            initial_nav=100.0,
            initial_holdings=[HoldingTarget(id="ETF_US", kind="fund", weight=1.0)],
        )
    )
    parent_bad = store.create_portfolio(
        CreatePortfolioRequest(
            name="Parent Sans FX",
            management_type="profiled",
            currency="EUR",
            inception_date="2026-06-01",
            initial_nav=100.0,
            initial_holdings=[HoldingTarget(id=sleeve_chf["id"], kind="sleeve", weight=1.0)],
        )
    )
    res_bad = refresh_portfolios(
        store,
        portfolio_ids=[parent_bad["id"]],
        price_loader=_loader_from_map(prices),
        fx_loader=lambda fx_id: fx_map[fx_id],
    )
    parent_res = next(r for r in res_bad.results if r.portfolio_id == parent_bad["id"])
    assert parent_res.error is not None and "No documented daily ECB FX rate" in parent_res.error


def test_terminal_risk_regime_momentum_tilt_and_pdf_factsheet(tmp_path, monkeypatch):
    """Test new Terminal-backed signal rules and Typst PDF factsheet generation."""
    from types import SimpleNamespace

    from portfolio_engine.live import render_factsheet_pdf
    from portfolio_engine.live import signals as live_signals

    store = LiveStore(tmp_path / "live.db")
    p = store.create_portfolio(
        CreatePortfolioRequest(
            name="Stratégie Macro & Momentum",
            management_type="classic",
            inception_date="2026-01-05",
            initial_nav=100.0,
            signal_rule_id="terminal_risk_regime",
            indicator_ids=["risk_vix"],
            drift_threshold_bps=100.0,
            initial_holdings=[
                HoldingTarget(id="ETF_A", kind="fund", weight=0.5),
                HoldingTarget(id="ETF_B", kind="fund", weight=0.5),
            ],
        )
    )

    dates = pd.bdate_range("2026-01-05", periods=25)
    # ETF_A rallies +30%, ETF_B flat
    prices = {
        "ETF_A": pd.Series(
            [100.0 * (1.0 + 0.30 * i / 24.0) for i in range(25)],
            index=[d.date() for d in dates],
        ),
        "ETF_B": pd.Series([100.0] * 25, index=[d.date() for d in dates]),
    }
    refresh_portfolios(store, price_loader=_loader_from_map(prices))

    # 1. Stress regime on risk_vix (z-score >> 1.5) -> proposes defensive 70% scaling
    vix_vals = pd.Series([15.0] * 30 + [40.0], index=pd.bdate_range("2026-01-05", periods=31))
    fake_resolved = SimpleNamespace(
        id="risk_vix",
        name="VIX",
        category="Risk",
        custom=False,
        currency=None,
        unit="pts",
        y_suffix="",
        values=vix_vals,
    )
    monkeypatch.setattr(live_signals, "resolve_indicator", lambda _id: fake_resolved)
    sig_stress = evaluate_and_propose(store, p["id"], create_proposal=False)
    assert sig_stress.evaluation is not None
    assert sig_stress.evaluation.needs_rebalance is True
    assert sum(h.weight for h in sig_stress.evaluation.proposed_holdings) == pytest.approx(0.70, abs=1e-4)

    # 2. Switch to momentum_tilt -> overweights ETF_A over ETF_B
    from portfolio_engine.live.contracts import UpdatePortfolioRequest

    store.update_portfolio(p["id"], UpdatePortfolioRequest(signal_rule_id="momentum_tilt"))
    sig_mom = evaluate_and_propose(store, p["id"], create_proposal=False)
    assert sig_mom.evaluation is not None
    assert sig_mom.evaluation.needs_rebalance is True
    proposed_map = {h.id: h.weight for h in sig_mom.evaluation.proposed_holdings}
    assert proposed_map["ETF_A"] > proposed_map["ETF_B"]

    # 3. Typst PDF factsheet compiles cleanly to a valid PDF document
    pdf_bytes = render_factsheet_pdf(store, p["id"], price_loader=_loader_from_map(prices))
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 1000

    # 4. HTTP endpoint serves application/pdf
    client = TestClient(create_app(live_store=store), base_url="http://127.0.0.1")
    resp = client.get(f"/api/v1/live/portfolios/{p['id']}/factsheet.pdf")
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.content.startswith(b"%PDF-")
