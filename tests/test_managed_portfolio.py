"""Tests for Persistent Managed Portfolios, Live Drift, Rebalancing, and Decision Logs."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from portfolio_engine.data.store import DataStore
from portfolio_engine.data.types import InstrumentRecord, MarketBar
from portfolio_engine.portfolio.mandate import MandateRules, UcitsMode
from portfolio_engine.portfolio.managed import (
    DecisionTrigger,
    adjust_fund_cash,
    create_managed_portfolio,
    evaluate_strategy_rebalance_trigger,
    execute_fund_trade,
    execute_portfolio_rebalance,
    get_decision_logs,
    get_managed_portfolio,
    get_portfolio_live_status,
    list_managed_portfolios,
    record_decision_log,
)


@pytest.fixture
def store_with_prices() -> DataStore:
    """Provide in-memory DataStore populated with instruments and closing market bars."""
    store = DataStore(":memory:")
    store.insert_instruments([
        InstrumentRecord(symbol="SPY", name="SPDR S&P 500", asset_class="etf", currency="USD", exchange="NYSE Arca"),
        InstrumentRecord(symbol="VGK", name="Vanguard FTSE Europe", asset_class="etf", currency="USD", exchange="NYSE Arca"),
        InstrumentRecord(symbol="BND", name="Vanguard Total Bond", asset_class="etf", currency="USD", exchange="NASDAQ"),
    ])

    now = datetime.now(UTC)
    bars: list[MarketBar] = []
    # 30 bars each
    for i in range(30):
        ts = now - timedelta(days=30 - i)
        bars.append(MarketBar(symbol="SPY", timestamp=ts, open=400.0, high=402.0, low=398.0, close=400.0 + i, volume=1000.0, provider="test"))
        bars.append(MarketBar(symbol="VGK", timestamp=ts, open=60.0, high=61.0, low=59.0, close=60.0 + (i * 0.2), volume=1000.0, provider="test"))
        bars.append(MarketBar(symbol="BND", timestamp=ts, open=75.0, high=76.0, low=74.0, close=75.0 - (i * 0.1), volume=1000.0, provider="test"))
        bars.append(MarketBar(symbol="EURUSD=X", timestamp=ts, open=1.085, high=1.086, low=1.084, close=1.085, volume=1000.0, provider="test"))
    store.insert_market_bars(bars)
    return store


def test_create_managed_portfolio_validation_breach(store_with_prices: DataStore) -> None:
    # SPY at 30% > 20% ETF cap -> must raise ValueError
    rules = MandateRules(ucits_mode=UcitsMode.ETF_CIS)
    with pytest.raises(ValueError, match="non conforme au mandat"):
        create_managed_portfolio(
            store=store_with_prices,
            name="Bad Portfolio",
            strategy_type="semi_active",
            initial_cash=100_000.0,
            target_weights={"SPY": 0.30, "VGK": 0.20, "BND": 0.45, "CASH": 0.05},
            benchmark="SPY",
            mandate_rules=rules,
        )


def test_create_and_query_managed_portfolio(store_with_prices: DataStore) -> None:
    rules = MandateRules(
        ucits_mode=UcitsMode.ETF_CIS,
        min_cash_pct=0.03,
        max_cash_pct=0.20,
    )
    targets = {
        "SPY": 0.20,
        "VGK": 0.20,
        "BND": 0.20,
        "CASH": 0.40,  # Cash is permitted above ETF limits
    }
    # Wait, max_cash_pct is 0.20 and targets CASH is 0.40 -> let's use valid 0.10 cash
    valid_targets = {
        "SPY": 0.20,
        "VGK": 0.20,
        "BND": 0.20,
        "CASH": 0.40,
    }
    # Let's relax max_cash_pct to 0.50 for initial cash testing
    rules = MandateRules(ucits_mode=UcitsMode.ETF_CIS, max_cash_pct=0.50, min_cash_pct=0.02)
    port = create_managed_portfolio(
        store=store_with_prices,
        name="Mandat Équilibré Pilote",
        strategy_type="semi_active",
        initial_cash=100_000.0,
        target_weights=valid_targets,
        benchmark={"name": "60/40 Benchmark", "components": {"SPY": 0.6, "BND": 0.4}},
        mandate_rules=rules,
        execute_initial_allocation=True,
    )

    assert port.portfolio_id.startswith("port_")
    assert port.name == "Mandat Équilibré Pilote"
    assert port.initial_cash == 100_000.0

    # Query back
    fetched = get_managed_portfolio(store_with_prices, port.portfolio_id)
    assert fetched is not None
    assert fetched.name == port.name
    assert fetched.benchmark_spec.name == "60/40 Benchmark"

    # List
    all_ports = list_managed_portfolios(store_with_prices)
    assert len(all_ports) >= 1
    assert any(p.portfolio_id == port.portfolio_id for p in all_ports)

    # Decision log has creation
    logs = get_decision_logs(store_with_prices, port.portfolio_id)
    assert len(logs) >= 1
    assert any(l.event_type == "creation" for l in logs)

    # Status
    status = get_portfolio_live_status(store_with_prices, port.portfolio_id)
    assert status.nav == pytest.approx(100_000.0, rel=0.01)
    assert len(status.positions) == 3
    symbols_held = {p.symbol for p in status.positions}
    assert symbols_held == {"SPY", "VGK", "BND"}
    assert status.compliance.is_compliant is True


def test_execute_portfolio_rebalance_and_decision_log(store_with_prices: DataStore) -> None:
    rules = MandateRules(
        ucits_mode=UcitsMode.ETF_CIS,
        max_cash_pct=0.60,
        min_cash_pct=0.02,
        drift_tolerance_pct=0.02,
    )
    port = create_managed_portfolio(
        store=store_with_prices,
        name="Mandat Tactique",
        strategy_type="active",
        initial_cash=100_000.0,
        target_weights={"SPY": 0.20, "VGK": 0.20, "BND": 0.20, "CASH": 0.40},
        benchmark="SPY",
        mandate_rules=rules,
        execute_initial_allocation=True,
    )

    # Now rebalance: trim SPY down to 10%, increase VGK to 20%, BND to 20%, cash to 50%
    new_weights = {
        "SPY": 0.10,
        "VGK": 0.20,
        "BND": 0.20,
        "CASH": 0.50,
    }
    status_after, orders = execute_portfolio_rebalance(
        store=store_with_prices,
        portfolio_id=port.portfolio_id,
        new_target_weights=new_weights,
        rationale="Allègement des actions US en raison de valorisations excessives (ERP négatif) et renforcement du cash.",
        author="ai_agent",
        macro_context={"macro_regime": 4, "yield_curve_slope": "inverted"},
    )

    assert len(orders) >= 1
    sell_spy = next(o for o in orders if o.symbol == "SPY" and o.side == "SELL")
    assert sell_spy.quantity > 0.0
    assert "Allègement" in sell_spy.rationale

    # Check updated weights in status
    spy_pos = next(p for p in status_after.positions if p.symbol == "SPY")
    assert spy_pos.current_weight == pytest.approx(0.10, abs=0.02)

    # Check decision logs
    logs = get_decision_logs(store_with_prices, port.portfolio_id)
    rebal_log = next(l for l in logs if l.event_type == "rebalance")
    assert "Allègement des actions US" in rebal_log.rationale
    assert rebal_log.macro_context["macro_regime"] == 4
    assert rebal_log.author == "ai_agent"
    assert rebal_log.trigger_type == DecisionTrigger.AI_DISCRETIONARY
    assert sell_spy.log_id == rebal_log.log_id


def test_mandatory_audit_rationale_validation(store_with_prices: DataStore) -> None:
    port = create_managed_portfolio(
        store=store_with_prices,
        name="Test Audit Mandate",
        strategy_type="passive",
        initial_cash=50_000.0,
        target_weights={"SPY": 0.20, "CASH": 0.80},
        benchmark="SPY",
        execute_initial_allocation=False,
    )

    # 1. Blank or short rationale in record_decision_log
    with pytest.raises(ValueError, match="au moins 10 caractères"):
        record_decision_log(store_with_prices, port.portfolio_id, "test", "summary", rationale="")
    with pytest.raises(ValueError, match="au moins 10 caractères"):
        record_decision_log(store_with_prices, port.portfolio_id, "test", "summary", rationale="court")

    # 2. Blank or short rationale in execute_portfolio_rebalance
    with pytest.raises(ValueError, match="au moins 10 caractères"):
        execute_portfolio_rebalance(
            store_with_prices,
            port.portfolio_id,
            {"SPY": 0.10, "CASH": 0.90},
            rationale="12345",
        )

    # 3. Blank or short rationale in execute_fund_trade
    with pytest.raises(ValueError, match="au moins 10 caractères"):
        execute_fund_trade(
            store_with_prices,
            port.portfolio_id,
            symbol="SPY",
            side="BUY",
            amount=1000.0,
            rationale="achat",
        )

    # 4. Blank or short rationale in adjust_fund_cash
    with pytest.raises(ValueError, match="au moins 10 caractères"):
        adjust_fund_cash(
            store_with_prices,
            port.portfolio_id,
            amount=5000.0,
            rationale="depot",
        )


def test_execute_fund_trade_buy_sell_and_mandate_limits(store_with_prices: DataStore) -> None:
    rules = MandateRules(ucits_mode=UcitsMode.ETF_CIS, max_single_weight=0.20, min_cash_pct=0.02)
    port = create_managed_portfolio(
        store=store_with_prices,
        name="Mandat Trade Direct",
        strategy_type="active",
        initial_cash=100_000.0,
        target_weights={"SPY": 0.10, "CASH": 0.90},
        benchmark="SPY",
        mandate_rules=rules,
        execute_initial_allocation=False,
    )

    # Attempt to BUY SPY for 25_000 EUR -> would make SPY ~25% > 20% UCITS cap -> must fail!
    with pytest.raises(ValueError, match="Ordre d'achat rejeté : violation des règles de mandat"):
        execute_fund_trade(
            store=store_with_prices,
            portfolio_id=port.portfolio_id,
            symbol="SPY",
            side="BUY",
            amount=25_000.0,
            rationale="Tentative d'achat agressif dépassant la limite légale UCITS de 20%.",
        )

    # Valid BUY: 15_000 EUR of SPY (~15% NAV)
    status_buy, order_buy, log_buy = execute_fund_trade(
        store=store_with_prices,
        portfolio_id=port.portfolio_id,
        symbol="SPY",
        side="BUY",
        amount=15_000.0,
        rationale="Renforcement tactique actions US suite au rebond de l'indicateur avancé OECD CLI.",
        trigger_type=DecisionTrigger.STRATEGY_SIGNAL,
        trigger_details={"signal": "OECD_CLI_ACCELERATION", "score": 1.45},
    )

    assert order_buy.side == "BUY"
    assert order_buy.symbol == "SPY"
    assert order_buy.quantity > 0.0
    assert order_buy.trigger_type == DecisionTrigger.STRATEGY_SIGNAL
    assert order_buy.log_id == log_buy.log_id
    assert log_buy.trigger_type == DecisionTrigger.STRATEGY_SIGNAL
    assert log_buy.trigger_details["signal"] == "OECD_CLI_ACCELERATION"
    assert status_buy.cash < 100_000.0 - 15_000.0
    assert any(p.symbol == "SPY" for p in status_buy.positions)

    # Valid SELL: Sell 10 shares of SPY
    status_sell, order_sell, log_sell = execute_fund_trade(
        store=store_with_prices,
        portfolio_id=port.portfolio_id,
        symbol="SPY",
        side="SELL",
        quantity=10.0,
        rationale="Prise de bénéfices partielle sur SPY pour sécuriser les gains du rallye.",
        trigger_type=DecisionTrigger.AI_DISCRETIONARY,
    )

    assert order_sell.side == "SELL"
    assert order_sell.quantity == 10.0
    assert order_sell.log_id == log_sell.log_id
    assert status_sell.cash > status_buy.cash


def test_adjust_fund_cash_deposit_and_withdrawal(store_with_prices: DataStore) -> None:
    port = create_managed_portfolio(
        store=store_with_prices,
        name="Mandat Flux Trésorerie",
        strategy_type="passive",
        initial_cash=50_000.0,
        target_weights={"SPY": 0.20, "CASH": 0.80},
        benchmark="SPY",
        execute_initial_allocation=False,
    )

    # 1. Deposit
    st_dep, log_dep = adjust_fund_cash(
        store=store_with_prices,
        portfolio_id=port.portfolio_id,
        amount=25_000.0,
        rationale="Souscription d'un nouvel investisseur institutionnel dans le profil.",
    )
    assert st_dep.cash == 75_000.0
    assert log_dep.trigger_type == DecisionTrigger.CASH_INFLOW_OUTFLOW
    assert log_dep.trigger_details["cash_delta"] == 25_000.0

    # 2. Withdrawal
    st_wth, log_wth = adjust_fund_cash(
        store=store_with_prices,
        portfolio_id=port.portfolio_id,
        amount=-15_000.0,
        rationale="Rachat partiel demandé par l'investisseur pour réallocation trimestrielle.",
    )
    assert st_wth.cash == 60_000.0
    assert log_wth.trigger_details["cash_delta"] == -15_000.0

    # 3. Excessive withdrawal
    with pytest.raises(ValueError, match="Trésorerie insuffisante pour ce retrait"):
        adjust_fund_cash(
            store=store_with_prices,
            portfolio_id=port.portfolio_id,
            amount=-100_000.0,
            rationale="Tentative de retrait excédant le solde disponible en trésorerie.",
        )


def test_evaluate_strategy_rebalance_trigger(store_with_prices: DataStore) -> None:
    rules = MandateRules(
        ucits_mode=UcitsMode.ETF_CIS,
        max_single_weight=0.20,
        drift_tolerance_pct=0.03,  # 3% tolerance
        min_cash_pct=0.02,
    )
    port = create_managed_portfolio(
        store=store_with_prices,
        name="Mandat Evaluation Déclencheur",
        strategy_type="semi_active",
        initial_cash=100_000.0,
        target_weights={"SPY": 0.20, "VGK": 0.20, "BND": 0.20, "CASH": 0.40},
        benchmark="SPY",
        mandate_rules=rules,
        execute_initial_allocation=True,
    )

    # Initial state should be aligned -> should_rebalance is False
    diag_initial = evaluate_strategy_rebalance_trigger(store_with_prices, port.portfolio_id)
    assert diag_initial.should_rebalance is False
    assert diag_initial.trigger_type is None

    # Simulate drift: execute a single buy of VGK by 10_000 EUR -> VGK weight rises to ~30%
    # But wait, max_single_weight is 20%, so if it rises above 20%, it will trigger STRATEGY_RISK_BREACH!
    # Let's see: we can sell VGK partially so that it drifts below its target
    execute_fund_trade(
        store=store_with_prices,
        portfolio_id=port.portfolio_id,
        symbol="VGK",
        side="SELL",
        amount=10_000.0,
        rationale="Arbitrage tactique pour tester la dérive de l'allocation stratégique.",
    )

    diag_after_sell = evaluate_strategy_rebalance_trigger(store_with_prices, port.portfolio_id)
    assert diag_after_sell.should_rebalance is True
    assert diag_after_sell.trigger_type in {DecisionTrigger.STRATEGY_DRIFT_BREACH, DecisionTrigger.STRATEGY_RISK_BREACH}
    assert len(diag_after_sell.reasons) >= 1


def test_funds_api_endpoints_trade_cash_and_triggers(
    store_with_prices: DataStore,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fastapi.testclient import TestClient
    from portfolio_engine.app.api import app

    monkeypatch.setattr("portfolio_engine.data.store.get_default_datastore", lambda: store_with_prices)
    client = TestClient(app)

    # 1. Create fund via API
    res_create = client.post(
        "/api/funds",
        json={
            "name": "Fonds API Test",
            "strategy_type": "semi_active",
            "base_currency": "EUR",
            "initial_cash": 100_000.0,
            "target_weights": {"SPY": 0.20, "VGK": 0.20, "BND": 0.20, "CASH": 0.40},
            "portfolio_id": "api_test_fund_01",
            "execute_initial_allocation": True,
        },
    )
    assert res_create.status_code == 200

    # 2. Rebalance with short rationale -> must fail 400
    res_bad_rebal = client.post(
        "/api/funds/api_test_fund_01/rebalance",
        json={
            "target_weights": {"SPY": 0.15, "VGK": 0.20, "BND": 0.20, "CASH": 0.45},
            "rationale": "court",
        },
    )
    assert res_bad_rebal.status_code == 400

    # 3. Valid rebalance with trigger_type
    res_rebal = client.post(
        "/api/funds/api_test_fund_01/rebalance",
        json={
            "target_weights": {"SPY": 0.15, "VGK": 0.20, "BND": 0.20, "CASH": 0.45},
            "rationale": "Allègement systématique du SPY suite à surévaluation relative.",
            "trigger_type": "strategy_scheduled",
        },
    )
    assert res_rebal.status_code == 200
    data_rebal = res_rebal.json()
    assert data_rebal["trigger_type"] == "strategy_scheduled"
    assert data_rebal["orders_count"] >= 1
    assert data_rebal["orders"][0]["trigger_type"] == "strategy_scheduled"
    assert data_rebal["orders"][0]["log_id"] is not None

    # 4. Single order execution via POST /api/funds/{id}/orders
    res_trade = client.post(
        "/api/funds/api_test_fund_01/orders",
        json={
            "symbol": "SPY",
            "side": "BUY",
            "amount": 2000.0,
            "rationale": "Renforcement tactique du SPY suite à repli intraday.",
            "trigger_type": "ai_discretionary",
        },
    )
    assert res_trade.status_code == 200
    data_trade = res_trade.json()
    assert data_trade["order"]["symbol"] == "SPY"
    assert data_trade["order"]["side"] == "BUY"
    assert data_trade["order"]["trigger_type"] == "ai_discretionary"

    # 5. Cash adjustment via POST /api/funds/{id}/cash
    res_cash = client.post(
        "/api/funds/api_test_fund_01/cash",
        json={
            "amount": 5000.0,
            "rationale": "Apport de trésorerie pour souscription additionnelle.",
        },
    )
    assert res_cash.status_code == 200
    assert res_cash.json()["amount"] == 5000.0

    # 6. Trigger evaluation via GET /api/funds/{id}/triggers
    res_trig = client.get("/api/funds/api_test_fund_01/triggers")
    assert res_trig.status_code == 200
    assert "should_rebalance" in res_trig.json()

    # 7. Decision logs via GET /api/funds/{id}/decisions
    res_logs = client.get("/api/funds/api_test_fund_01/decisions")
    assert res_logs.status_code == 200
    logs = res_logs.json()["decision_logs"]
    assert len(logs) >= 3
    assert any("trigger_type" in l for l in logs)
    assert any(l["trigger_type"] == "strategy_scheduled" for l in logs)
    assert any(l["trigger_type"] == "cash_inflow_outflow" for l in logs)

