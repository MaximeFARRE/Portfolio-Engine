"""Tests for Institutional Monthly Factsheet Generator and REST Endpoints."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from portfolio_engine.app.api import app
from portfolio_engine.data.store import DataStore
from portfolio_engine.data.types import InstrumentRecord, MarketBar
from portfolio_engine.portfolio.mandate import MandateRules, UcitsMode
from portfolio_engine.portfolio.managed import create_managed_portfolio
from portfolio_engine.reporting.factsheet import generate_fund_factsheet


@pytest.fixture
def factsheet_store() -> DataStore:
    """Provide populated DataStore with sample portfolio and market bars."""
    store = DataStore(":memory:")
    store.insert_instruments([
        InstrumentRecord(symbol="SPY", name="SPDR S&P 500 ETF Trust", asset_class="etf", currency="USD", exchange="NYSE Arca"),
        InstrumentRecord(symbol="VGK", name="Vanguard FTSE Europe ETF", asset_class="etf", currency="EUR", exchange="NYSE Arca"),
        InstrumentRecord(symbol="BND", name="Vanguard Total Bond Market ETF", asset_class="etf", currency="USD", exchange="NASDAQ"),
    ])

    now = datetime.now(UTC)
    bars: list[MarketBar] = []
    for i in range(60):
        ts = now - timedelta(days=60 - i)
        bars.append(MarketBar(symbol="SPY", timestamp=ts, open=400.0, high=402.0, low=398.0, close=400.0 + (i * 0.5), volume=1000.0, provider="test"))
        bars.append(MarketBar(symbol="VGK", timestamp=ts, open=60.0, high=61.0, low=59.0, close=60.0 + (i * 0.1), volume=1000.0, provider="test"))
        bars.append(MarketBar(symbol="BND", timestamp=ts, open=75.0, high=76.0, low=74.0, close=75.0 - (i * 0.05), volume=1000.0, provider="test"))
    store.insert_market_bars(bars)

    # Create fund
    rules = MandateRules(ucits_mode=UcitsMode.ETF_CIS, max_cash_pct=0.50, min_cash_pct=0.02)
    create_managed_portfolio(
        store=store,
        name="Fonds Équilibré 60/40 UCITS",
        strategy_type="semi_active",
        initial_cash=100_000.0,
        target_weights={"SPY": 0.20, "VGK": 0.20, "BND": 0.20, "CASH": 0.40},
        benchmark={"name": "Composite 60/40", "components": {"SPY": 0.60, "BND": 0.40}},
        mandate_rules=rules,
        portfolio_id="test_fs_fund_01",
        execute_initial_allocation=True,
    )
    return store


def test_generate_fund_factsheet(factsheet_store: DataStore) -> None:
    # 1. Non-existent fund
    with pytest.raises(ValueError, match="not found"):
        generate_fund_factsheet(factsheet_store, portfolio_id="unknown_fund")

    # 2. Valid fund factsheet
    fs = generate_fund_factsheet(factsheet_store, portfolio_id="test_fs_fund_01")
    assert fs.master.fund_name == "Fonds Équilibré 60/40 UCITS"
    assert fs.master.nav == pytest.approx(100_000.0, rel=0.02)
    assert "UCITS" in fs.master.ucits_classification

    # Trailing performance
    assert len(fs.trailing_performance) >= 5
    labels = {t.period_label for t in fs.trailing_performance}
    assert "MTD" in labels
    assert "YTD" in labels
    assert "1M" in labels

    # Risk statistics
    assert fs.risk_statistics.annualized_volatility >= 0.0
    assert fs.risk_statistics.maximum_drawdown <= 0.0

    # Top holdings
    assert len(fs.top_holdings) >= 3
    symbols = {h.symbol for h in fs.top_holdings}
    assert "SPY" in symbols
    assert "VGK" in symbols

    # Allocations
    assert len(fs.asset_allocation) >= 1
    assert len(fs.regional_allocation) >= 1

    # Commentary
    assert len(fs.commentary.headline) > 0
    assert len(fs.commentary.key_decisions) >= 1

    # HTML rendering
    html = fs.to_html()
    assert "<!DOCTYPE html>" in html
    assert "Fonds Équilibré 60/40 UCITS" in html
    assert "fs-header" in html
    assert "window.print()" in html


def test_factsheet_api_endpoints(
    factsheet_store: DataStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "portfolio_engine.data.store.get_default_datastore",
        lambda *a, **kw: factsheet_store,
    )
    client = TestClient(app)

    # 1. List funds
    res_list = client.get("/api/funds")
    assert res_list.status_code == 200
    data_list = res_list.json()
    assert data_list["count"] >= 1

    # 2. Status
    res_status = client.get("/api/funds/test_fs_fund_01/status")
    assert res_status.status_code == 200
    data_status = res_status.json()
    assert data_status["name"] == "Fonds Équilibré 60/40 UCITS"
    assert len(data_status["positions"]) >= 3

    # 3. Factsheet JSON
    res_fs = client.get("/api/funds/test_fs_fund_01/factsheet")
    assert res_fs.status_code == 200
    data_fs = res_fs.json()
    assert data_fs["status"] == "SUCCESS"
    assert "master" in data_fs
    assert "trailing_performance" in data_fs
    assert "risk_statistics" in data_fs

    # 4. Factsheet HTML printable
    res_html = client.get("/api/funds/test_fs_fund_01/factsheet/html")
    assert res_html.status_code == 200
    assert "text/html" in res_html.headers["content-type"]
    assert "Fonds Équilibré 60/40 UCITS" in res_html.text
    assert "Performances Cumulées" in res_html.text

    # 5. Not found check
    res_404 = client.get("/api/funds/unknown_id/factsheet")
    assert res_404.status_code == 404

    # 6. Rebalance via API
    res_rebal = client.post(
        "/api/funds/test_fs_fund_01/rebalance",
        json={
            "target_weights": {"SPY": 0.15, "VGK": 0.20, "BND": 0.20, "CASH": 0.45},
            "rationale": "Allègement tactique des actions US par le gérant.",
        },
    )
    assert res_rebal.status_code == 200
    assert res_rebal.json()["status"] == "SUCCESS"

    # 7. Decision logs via API
    res_dec = client.get("/api/funds/test_fs_fund_01/decisions")
    assert res_dec.status_code == 200
    data_dec = res_dec.json()
    assert data_dec["count"] >= 2
    assert any("Allègement tactique" in d["rationale"] for d in data_dec["decision_logs"])

    # 8. Create fund via API
    res_create = client.post(
        "/api/funds",
        json={
            "name": "Nouveau Fonds API",
            "strategy_type": "active",
            "initial_cash": 50_000.0,
            "target_weights": {"SPY": 0.20, "VGK": 0.20, "BND": 0.20, "CASH": 0.40},
            "benchmark": "SPY",
            "ucits_mode": "etf_cis",
            "portfolio_id": "api_fund_new",
            "execute_initial_allocation": True,
        },
    )
    assert res_create.status_code == 200
    assert res_create.json()["portfolio"]["portfolio_id"] == "api_fund_new"
