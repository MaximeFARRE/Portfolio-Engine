"""Tests for MCP Managed Fund & Portfolio Co-Management Tools."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from mcp.types import CallToolResult

from portfolio_engine.data.store import DataStore
from portfolio_engine.data.types import InstrumentRecord, MarketBar
from portfolio_engine.mcp.audit import AuditTrail
from portfolio_engine.mcp.permissions import McpRole
from portfolio_engine.mcp.server import create_mcp_server


@pytest.fixture
def store_with_market_data() -> DataStore:
    """In-memory DataStore populated with instruments and closing bars."""
    store = DataStore(":memory:")
    store.insert_instruments([
        InstrumentRecord(symbol="SPY", name="SPDR S&P 500", asset_class="etf", currency="USD", exchange="NYSE Arca"),
        InstrumentRecord(symbol="VGK", name="Vanguard FTSE Europe", asset_class="etf", currency="USD", exchange="NYSE Arca"),
        InstrumentRecord(symbol="BND", name="Vanguard Total Bond", asset_class="etf", currency="USD", exchange="NASDAQ"),
    ])
    now = datetime.now(UTC)
    bars: list[MarketBar] = []
    for i in range(25):
        ts = now - timedelta(days=25 - i)
        bars.append(MarketBar(symbol="SPY", timestamp=ts, open=400.0, high=402.0, low=398.0, close=400.0 + i, volume=1000.0, provider="test"))
        bars.append(MarketBar(symbol="VGK", timestamp=ts, open=60.0, high=61.0, low=59.0, close=60.0 + (i * 0.2), volume=1000.0, provider="test"))
        bars.append(MarketBar(symbol="BND", timestamp=ts, open=75.0, high=76.0, low=74.0, close=75.0 - (i * 0.1), volume=1000.0, provider="test"))
    store.insert_market_bars(bars)
    return store


@pytest.mark.anyio
async def test_mcp_managed_portfolio_lifecycle(store_with_market_data: DataStore) -> None:
    audit = AuditTrail()
    server = create_mcp_server(role=McpRole.ADMIN, store=store_with_market_data, audit_trail=audit)

    # 1. Check tools are discoverable
    tools = await server.list_tools()
    tool_names = {t.name for t in tools}
    assert "create_managed_fund" in tool_names
    assert "list_managed_funds" in tool_names
    assert "get_fund_live_status" in tool_names
    assert "rebalance_managed_fund" in tool_names
    assert "get_fund_decision_logs" in tool_names

    # 2. Reject non-compliant creation (SPY at 30% > 20% UCITS ETF cap)
    res_bad = await server.call_tool(
        "create_managed_fund",
        {
            "name": "Bad Fund",
            "strategy_type": "active",
            "initial_cash": 100_000.0,
            "target_weights": {"SPY": 0.30, "VGK": 0.20, "BND": 0.40, "CASH": 0.10},
            "benchmark": "SPY",
            "ucits_mode": "etf_cis",
        },
    )
    assert isinstance(res_bad, CallToolResult)
    assert res_bad.structured_content["status"] == "error"
    assert res_bad.structured_content["error_code"] == "INVALID_ARGUMENTS"

    # 3. Create compliant fund (max 20% per ETF)
    res_ok = await server.call_tool(
        "create_managed_fund",
        {
            "name": "Fonds Multi-Actifs 60/40",
            "strategy_type": "semi_active",
            "initial_cash": 100_000.0,
            "target_weights": {"SPY": 0.20, "VGK": 0.20, "BND": 0.20, "CASH": 0.40},
            "benchmark": {
                "name": "Composite 60/40",
                "components": {"SPY": 0.60, "BND": 0.40},
                "rebalance_frequency": "monthly",
            },
            "ucits_mode": "etf_cis",
            "max_cash_pct": 0.50,
            "min_cash_pct": 0.02,
            "portfolio_id": "test_fund_01",
        },
    )
    assert isinstance(res_ok, CallToolResult)
    assert not res_ok.is_error
    data_created = res_ok.structured_content
    assert data_created["status"] == "SUCCESS"
    assert data_created["portfolio"]["portfolio_id"] == "test_fund_01"

    # 4. List funds
    res_list = await server.call_tool("list_managed_funds", {})
    assert not res_list.is_error
    data_list = res_list.structured_content
    assert data_list["count"] >= 1
    assert any(p["portfolio_id"] == "test_fund_01" for p in data_list["portfolios"])

    # 5. Live status
    res_status = await server.call_tool("get_fund_live_status", {"portfolio_id": "test_fund_01"})
    assert not res_status.is_error
    status_data = res_status.structured_content
    assert status_data["portfolio_id"] == "test_fund_01"
    assert status_data["nav"] == pytest.approx(100_000.0, rel=0.01)
    assert len(status_data["positions"]) == 3
    assert status_data["compliance"]["is_compliant"] is True

    # 6. Rebalance rejection on empty rationale
    res_no_rationale = await server.call_tool(
        "rebalance_managed_fund",
        {
            "portfolio_id": "test_fund_01",
            "target_weights": {"SPY": 0.10, "VGK": 0.20, "BND": 0.20, "CASH": 0.50},
            "rationale": "  ",
        },
    )
    assert res_no_rationale.structured_content["status"] == "error"
    assert res_no_rationale.structured_content["error_code"] == "INVALID_ARGUMENTS"

    # 7. Execute valid rebalance by AI agent with thesis
    res_rebal = await server.call_tool(
        "rebalance_managed_fund",
        {
            "portfolio_id": "test_fund_01",
            "target_weights": {"SPY": 0.10, "VGK": 0.20, "BND": 0.20, "CASH": 0.50},
            "rationale": "Prise de profit sur les actions US suite à surévaluation et bascule vers le cash.",
            "macro_context": {"regime": "Stagflation", "hy_spread_bps": 390.0},
        },
    )
    assert not res_rebal.is_error
    rebal_data = res_rebal.structured_content
    assert rebal_data["status"] == "SUCCESS"
    assert len(rebal_data["orders_executed"]) >= 1

    # 8. Query decision logs
    res_logs = await server.call_tool("get_fund_decision_logs", {"portfolio_id": "test_fund_01"})
    assert not res_logs.is_error
    logs_data = res_logs.structured_content
    assert logs_data["count"] >= 2
    rebal_log = next(l for l in logs_data["decision_logs"] if l["event_type"] == "rebalance")
    assert "Prise de profit" in rebal_log["rationale"]
    assert rebal_log["macro_context"]["regime"] == "Stagflation"

    # 9. Generate institutional factsheet via MCP
    res_fs = await server.call_tool(
        "generate_fund_factsheet",
        {"portfolio_id": "test_fund_01", "include_html": True},
    )
    assert not res_fs.is_error
    fs_data = res_fs.structured_content
    assert fs_data["status"] == "SUCCESS"
    assert "master" in fs_data
    assert "trailing_performance" in fs_data
    assert "html_markup" in fs_data
    assert "<!DOCTYPE html>" in fs_data["html_markup"]

    # 10. Check alias and 404 error handling
    res_fs_alias = await server.call_tool(
        "generate_portfolio_factsheet",
        {"portfolio_id": "test_fund_01"},
    )
    assert not res_fs_alias.is_error
    assert res_fs_alias.structured_content["status"] == "SUCCESS"

    res_fs_404 = await server.call_tool(
        "generate_fund_factsheet",
        {"portfolio_id": "non_existent_fund"},
    )
    assert res_fs_404.structured_content["status"] == "error"
    assert res_fs_404.structured_content["error_code"] == "PORTFOLIO_NOT_FOUND"

    # 11. Execute single trade via MCP
    res_trade = await server.call_tool(
        "execute_fund_trade",
        {
            "portfolio_id": "test_fund_01",
            "symbol": "VGK",
            "side": "SELL",
            "quantity": 5.0,
            "rationale": "Allègement tactique de l'exposition européenne suite aux tensions géopolitiques.",
            "trigger_type": "strategy_signal",
            "trigger_details": {"signal": "MACRO_SIGNAL_EUROPE", "score": -0.85},
        },
    )
    assert not res_trade.is_error
    trade_data = res_trade.structured_content
    assert trade_data["status"] == "SUCCESS"
    assert trade_data["side"] == "SELL"
    assert trade_data["symbol"] == "VGK"
    assert trade_data["trigger_type"] == "strategy_signal"
    assert "log_id" in trade_data

    # 12. Adjust cash via MCP
    res_cash = await server.call_tool(
        "adjust_fund_cash",
        {
            "portfolio_id": "test_fund_01",
            "amount": 10_000.0,
            "rationale": "Apport de capital supplémentaire pour renforcement des liquidités du fonds.",
        },
    )
    assert not res_cash.is_error
    assert res_cash.structured_content["status"] == "SUCCESS"
    assert "new_cash" in res_cash.structured_content

    # 13. Evaluate rebalance triggers via MCP
    res_eval = await server.call_tool(
        "evaluate_rebalance_triggers",
        {"portfolio_id": "test_fund_01"},
    )
    assert not res_eval.is_error
    eval_data = res_eval.structured_content
    assert eval_data["status"] == "SUCCESS"
    assert "should_rebalance" in eval_data
    assert "trigger_details" in eval_data

