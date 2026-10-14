"""Tests for Persistent Managed Portfolios, Live Drift, Rebalancing, and Decision Logs."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from portfolio_engine.data.store import DataStore
from portfolio_engine.data.types import InstrumentRecord, MarketBar
from portfolio_engine.portfolio.mandate import MandateRules, UcitsMode
from portfolio_engine.portfolio.managed import (
    create_managed_portfolio,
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
