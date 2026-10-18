"""Tests for Daily NAV Fixing, Automated EOD Paper Live Runner, API Endpoints and MCP Tools."""

from __future__ import annotations

import os
from datetime import UTC, date, datetime, timedelta
from typing import Generator

import pytest
from fastapi.testclient import TestClient

from portfolio_engine.app.api import app
from portfolio_engine.data.store import DataStore
from portfolio_engine.data.types import InstrumentRecord, MarketBar
from portfolio_engine.mcp.permissions import McpRole
from portfolio_engine.mcp.server import create_mcp_server
from portfolio_engine.portfolio.mandate import MandateRules, UcitsMode
from portfolio_engine.portfolio.managed import (
    create_managed_portfolio,
    record_all_funds_daily_nav_fixing,
    record_daily_nav_fixing,
)
from portfolio_engine.portfolio.runner import _is_month_end, run_daily_eod_pipeline


@pytest.fixture
def runner_store(tmp_path) -> DataStore:
    """Provide an in-memory DataStore populated with baseline instruments and historical prices."""
    store = DataStore(":memory:")
    store.insert_instruments([
        InstrumentRecord(symbol="SPY", name="SPDR S&P 500", asset_class="etf", currency="USD", exchange="NYSE Arca"),
        InstrumentRecord(symbol="EZU", name="iShares MSCI Eurozone", asset_class="etf", currency="USD", exchange="BATS"),
        InstrumentRecord(symbol="GLD", name="SPDR Gold Trust", asset_class="etf", currency="USD", exchange="NYSE Arca"),
    ])

    base_dt = datetime(2025, 1, 1, 12, 0, tzinfo=UTC)
    bars: list[MarketBar] = []
    # 35 days of history across January 2025
    for i in range(35):
        ts = base_dt + timedelta(days=i)
        bars.append(MarketBar(symbol="SPY", timestamp=ts, open=400.0, high=405.0, low=395.0, close=400.0 + i, volume=1000.0, provider="test"))
        bars.append(MarketBar(symbol="EZU", timestamp=ts, open=50.0, high=52.0, low=48.0, close=50.0 + (i * 0.2), volume=1000.0, provider="test"))
        bars.append(MarketBar(symbol="GLD", timestamp=ts, open=180.0, high=182.0, low=178.0, close=180.0 + (i * 0.5), volume=1000.0, provider="test"))
        bars.append(MarketBar(symbol="EURUSD=X", timestamp=ts, open=1.085, high=1.085, low=1.085, close=1.085, volume=0.0, provider="test"))
    store.insert_market_bars(bars)
    return store


def test_is_month_end_helper() -> None:
    assert _is_month_end(date(2025, 1, 31)) is True
    assert _is_month_end(date(2025, 1, 30)) is False
    assert _is_month_end(date(2025, 2, 28)) is True
    assert _is_month_end(date(2024, 2, 28)) is False  # Leap year
    assert _is_month_end(date(2024, 2, 29)) is True


def test_record_daily_nav_fixing_multi_day(runner_store: DataStore) -> None:
    rules = MandateRules(ucits_mode=UcitsMode.ETF_CIS)
    port = create_managed_portfolio(
        store=runner_store,
        name="Test Growth Fund",
        strategy_type="semi_active",
        initial_cash=100_000.0,
        target_weights={"SPY": 0.20, "EZU": 0.20, "GLD": 0.20, "CASH": 0.40},
        benchmark="SPY",
        mandate_rules=rules,
        portfolio_id="test_growth_fund",
        execute_initial_allocation=True,
    )

    # Fixing on Jan 10
    d1 = datetime(2025, 1, 10, 21, 0, tzinfo=UTC)
    rec1 = record_daily_nav_fixing(runner_store, port.portfolio_id, as_of_date=d1)
    assert rec1.portfolio_id == "test_growth_fund"
    assert rec1.date == "2025-01-10"
    assert rec1.nav > 90_000.0
    assert rec1.daily_return == 0.0  # Initial fixing

    # Fixing on Jan 11 (SPY, EZU, GLD have higher closing prices)
    d2 = datetime(2025, 1, 11, 21, 0, tzinfo=UTC)
    rec2 = record_daily_nav_fixing(runner_store, port.portfolio_id, as_of_date=d2)
    assert rec2.date == "2025-01-11"
    assert rec2.nav > rec1.nav
    assert rec2.daily_return > 0.0

    rows_before = runner_store._conn.execute(
        "SELECT count(*) FROM managed_portfolio_nav_history WHERE portfolio_id = ?",
        [port.portfolio_id],
    ).fetchone()[0]

    # Idempotent re-run on Jan 11 produces identical fixing without duplicate history rows
    rec2_dup = record_daily_nav_fixing(runner_store, port.portfolio_id, as_of_date=d2)
    assert rec2_dup.nav == rec2.nav
    rows_after = runner_store._conn.execute(
        "SELECT count(*) FROM managed_portfolio_nav_history WHERE portfolio_id = ?",
        [port.portfolio_id],
    ).fetchone()[0]
    assert rows_after == rows_before


def test_run_daily_eod_pipeline_and_month_end_factsheet(runner_store: DataStore, tmp_path) -> None:
    reports_dir = str(tmp_path / "reports")
    rules = MandateRules(ucits_mode=UcitsMode.ETF_CIS)
    create_managed_portfolio(
        store=runner_store,
        name="Mandate Fund 1",
        strategy_type="semi_active",
        initial_cash=100_000.0,
        target_weights={"SPY": 0.20, "EZU": 0.20, "GLD": 0.20, "CASH": 0.40},
        benchmark={"name": "Composite 60/40", "components": {"SPY": 0.60, "EZU": 0.40}},
        mandate_rules=rules,
        portfolio_id="mandate_fund_1",
        execute_initial_allocation=True,
    )

    # 1. Run pipeline on a regular mid-month day (e.g. 2025-01-15) without auto-rebalance
    rep_mid = run_daily_eod_pipeline(
        store=runner_store,
        as_of_date="2025-01-15",
        auto_rebalance=False,
        update_market_data=False,
        archive_factsheets=True,
        reports_dir=reports_dir,
    )
    assert rep_mid.status == "SUCCESS"
    assert rep_mid.portfolios_processed == 1
    assert len(rep_mid.nav_fixings) == 1
    assert rep_mid.nav_fixings[0]["portfolio_id"] == "mandate_fund_1"
    assert len(rep_mid.factsheets_archived) == 0  # Mid month -> no archiving

    # 2. Run pipeline on month-end: 2025-01-31 -> should generate and archive factsheet
    rep_month_end = run_daily_eod_pipeline(
        store=runner_store,
        as_of_date="2025-01-31",
        auto_rebalance=False,
        update_market_data=False,
        archive_factsheets=True,
        reports_dir=reports_dir,
    )
    assert rep_month_end.status == "SUCCESS"
    assert len(rep_month_end.factsheets_archived) == 1
    archived_file = rep_month_end.factsheets_archived[0]
    assert os.path.exists(archived_file)
    with open(archived_file, encoding="utf-8") as f:
        content = f.read()
    assert "Mandate Fund 1" in content
    assert "Factsheet Mensuelle" in content


def test_eod_pipeline_accepts_configured_string_provider(
    runner_store: DataStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    create_managed_portfolio(
        store=runner_store,
        name="Provider Test Fund",
        strategy_type="passive",
        initial_cash=10_000.0,
        target_weights={"SPY": 0.5, "CASH": 0.5},
        benchmark="SPY",
        mandate_rules=MandateRules(ucits_mode=UcitsMode.DISABLED),
        portfolio_id="provider_test_fund",
        execute_initial_allocation=True,
    )
    monkeypatch.setattr(
        "portfolio_engine.data.providers.StooqProvider.fetch_bars",
        lambda self, symbol, start, end: [],
    )

    report = run_daily_eod_pipeline(
        store=runner_store,
        as_of_date="2025-01-20",
        update_market_data=True,
        provider="stooq",
        archive_factsheets=False,
    )

    assert report.status == "SUCCESS"


def test_eod_api_endpoints(runner_store: DataStore, monkeypatch) -> None:
    # Point default datastore to runner_store in memory
    from portfolio_engine.data import store as store_mod

    monkeypatch.setattr(store_mod, "get_default_datastore", lambda db_path=None: runner_store)

    rules = MandateRules(ucits_mode=UcitsMode.ETF_CIS)
    create_managed_portfolio(
        store=runner_store,
        name="API Test Fund",
        strategy_type="semi_active",
        initial_cash=50_000.0,
        target_weights={"SPY": 0.20, "EZU": 0.20, "CASH": 0.60},
        benchmark="SPY",
        mandate_rules=rules,
        portfolio_id="api_test_fund",
        execute_initial_allocation=True,
    )

    client = TestClient(app)

    # 1. POST /api/funds/{portfolio_id}/fixing
    fix_res = client.post("/api/funds/api_test_fund/fixing", json={"as_of_date": "2025-01-15"})
    assert fix_res.status_code == 200
    fix_data = fix_res.json()
    assert fix_data["status"] == "SUCCESS"
    assert fix_data["fixing"]["portfolio_id"] == "api_test_fund"
    assert fix_data["fixing"]["nav"] > 0.0

    # 2. POST /api/funds/eod-pipeline
    pipe_res = client.post(
        "/api/funds/eod-pipeline",
        json={"as_of_date": "2025-01-20", "auto_rebalance": False, "archive_factsheets": False},
    )
    assert pipe_res.status_code == 200
    pipe_data = pipe_res.json()
    assert pipe_data["status"] == "SUCCESS"
    assert pipe_data["report"]["portfolios_processed"] >= 1


def test_mcp_eod_tools(runner_store: DataStore) -> None:
    rules = MandateRules(ucits_mode=UcitsMode.ETF_CIS)
    create_managed_portfolio(
        store=runner_store,
        name="MCP Test Fund",
        strategy_type="semi_active",
        initial_cash=50_000.0,
        target_weights={"SPY": 0.20, "EZU": 0.20, "CASH": 0.60},
        benchmark="SPY",
        mandate_rules=rules,
        portfolio_id="mcp_test_fund",
        execute_initial_allocation=True,
    )

    mcp = create_mcp_server(role=McpRole.ADMIN, store=runner_store)

    # Call record_daily_fund_fixing
    fix_res = mcp._tool_manager._tools["record_daily_fund_fixing"].fn(
        portfolio_id="mcp_test_fund",
        as_of_date="2025-01-10",
    )
    assert fix_res["status"] == "SUCCESS"
    assert fix_res["fixing"]["portfolio_id"] == "mcp_test_fund"

    # Call run_eod_paper_pipeline
    pipe_res = mcp._tool_manager._tools["run_eod_paper_pipeline"].fn(
        as_of_date="2025-01-10",
        auto_rebalance=False,
        archive_factsheets=False,
    )
    assert pipe_res["status"] == "SUCCESS"
    assert pipe_res["report"]["portfolios_processed"] >= 1
