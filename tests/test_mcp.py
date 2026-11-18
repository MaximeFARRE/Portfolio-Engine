"""Tests for Portfolio Engine Model Context Protocol (MCP) server."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pandas as pd
import pytest
from mcp.types import CallToolResult

from portfolio_engine.data.store import DataStore
from portfolio_engine.data.types import (
    CorporateAction,
    InstrumentRecord,
    MacroPoint,
    MarketBar,
)
from portfolio_engine.mcp.audit import AuditTrail
from portfolio_engine.mcp.errors import McpError, McpErrorCode
from portfolio_engine.mcp.permissions import McpRole, check_permission
from portfolio_engine.mcp.server import create_mcp_server


@pytest.fixture
def mem_store() -> DataStore:
    """Provide isolated in-memory DataStore."""
    store = DataStore(":memory:")
    store.insert_instruments(
        [
            InstrumentRecord(
                symbol="SPY",
                name="SPDR S&P 500 ETF Trust",
                asset_class="etf",
                currency="USD",
                exchange="NYSE Arca",
            )
        ]
    )
    dt1 = datetime(2023, 1, 3, 21, 0, tzinfo=UTC)
    dt2 = datetime(2023, 1, 4, 21, 0, tzinfo=UTC)
    store.insert_market_bars(
        [
            MarketBar(
                symbol="SPY",
                timestamp=dt1,
                open=380.0,
                high=382.0,
                low=378.0,
                close=381.0,
                volume=100000.0,
                provider="test",
            ),
            MarketBar(
                symbol="SPY",
                timestamp=dt2,
                open=381.0,
                high=385.0,
                low=380.0,
                close=384.0,
                volume=120000.0,
                provider="test",
            ),
        ]
    )
    store.insert_corporate_actions(
        [
            CorporateAction(
                symbol="SPY",
                timestamp=dt2,
                action_type="dividend",
                value=1.5,
                provider="test",
            )
        ]
    )
    return store


@pytest.mark.anyio
async def test_mcp_tool_listing_and_discovery(mem_store: DataStore) -> None:
    audit = AuditTrail()
    server = create_mcp_server(role=McpRole.ADMIN, store=mem_store, audit_trail=audit)
    tools = await server.list_tools()
    tool_names = {t.name for t in tools}

    assert "get_engine_status" in tool_names
    assert "get_strategy_capabilities" in tool_names
    assert "list_cached_instruments" in tool_names
    assert "get_data_quality" in tool_names
    assert "get_audit_trail" in tool_names
    assert "compare_instruments" in tool_names
    assert "get_portfolio_correlation" in tool_names
    assert "get_correlation_matrix" in tool_names


@pytest.mark.anyio
async def test_mcp_engine_status(mem_store: DataStore) -> None:
    audit = AuditTrail()
    server = create_mcp_server(role=McpRole.WRITE, store=mem_store, audit_trail=audit)

    res = await server.call_tool("get_engine_status", {})
    assert isinstance(res, CallToolResult)
    assert not res.is_error
    data = res.structured_content
    assert data is not None
    assert data["status"] == "READY"
    assert data["version"] == "0.1.1"
    assert data["active_role"] == "WRITE"
    assert data["instruments_count"] == 1
    assert data["market_bars_count"] == 2


@pytest.mark.anyio
async def test_mcp_strategy_capabilities(mem_store: DataStore) -> None:
    server = create_mcp_server(role=McpRole.READ, store=mem_store)
    res = await server.call_tool("get_strategy_capabilities", {})
    assert isinstance(res, CallToolResult)
    assert not res.is_error
    data = res.structured_content
    assert data is not None

    allocator_methods = [a["method"] for a in data["allocators"]]
    assert "equal_weight" in allocator_methods
    assert "equal_risk_contribution" in allocator_methods
    assert "hierarchical_risk_parity" in allocator_methods
    assert "minimum_variance" in allocator_methods
    assert "mean_variance" in allocator_methods
    assert "maximum_sharpe" in allocator_methods
    assert "minimum_cvar" in allocator_methods

    assert "ledoit_wolf" in [c["method"] for c in data["covariance_estimators"]]
    assert "monthly" in data["rebalancing_frequencies"]
    assert "none" in data["rebalancing_frequencies"]
    assert "buy_cost_bps" in data["execution_parameters"]
    assert "fixed_buy_cost" in data["execution_parameters"]


@pytest.mark.anyio
async def test_mcp_list_instruments_and_data_quality(
    mem_store: DataStore,
) -> None:
    server = create_mcp_server(role=McpRole.READ, store=mem_store)

    # 1. List instruments
    res = await server.call_tool("list_cached_instruments", {})
    assert isinstance(res, CallToolResult)
    assert not res.is_error
    data = res.structured_content
    assert data is not None
    assert data["count"] == 1
    inst = data["instruments"][0]
    assert inst["symbol"] == "SPY"
    assert inst["observations"] == 2

    # 2. Quality for existing symbol
    q_res = await server.call_tool("get_data_quality", {"symbol": "SPY"})
    assert isinstance(q_res, CallToolResult)
    assert not q_res.is_error
    q_data = q_res.structured_content
    assert q_data is not None
    assert q_data["symbol"] == "SPY"
    assert q_data["total_observations"] == 2
    assert q_data["latest_close"] == 384.0
    assert q_data["dividends_recorded"] == 1

    # 3. Quality for missing symbol
    err_res = await server.call_tool("get_data_quality", {"symbol": "UNKNOWN"})
    assert isinstance(err_res, CallToolResult)
    err_data = err_res.structured_content
    assert err_data is not None
    assert err_data["status"] == "error"
    assert err_data["error_code"] == McpErrorCode.INSTRUMENT_NOT_FOUND.value
    assert "UNKNOWN" in err_data["message"]


@pytest.mark.anyio
async def test_mcp_audit_trail_and_permissions(mem_store: DataStore) -> None:
    audit = AuditTrail()
    server = create_mcp_server(role=McpRole.READ, store=mem_store, audit_trail=audit)

    await server.call_tool("get_engine_status", {})
    await server.call_tool("get_strategy_capabilities", {})

    records = audit.get_records()
    assert len(records) == 2
    assert records[0]["tool_name"] == "get_strategy_capabilities"
    assert records[0]["status"] == "SUCCESS"
    assert records[1]["tool_name"] == "get_engine_status"

    check_permission(McpRole.READ, McpRole.READ)
    check_permission(McpRole.RUN, McpRole.ADMIN)

    with pytest.raises(McpError) as exc_info:
        check_permission(McpRole.ADMIN, McpRole.READ)
    assert exc_info.value.code == McpErrorCode.PERMISSION_DENIED.value
    err_dict = exc_info.value.to_dict()
    assert err_dict["error_code"] == "PERMISSION_DENIED"
    assert "suggestion" in err_dict


def test_mcp_role_parsing() -> None:
    assert McpRole.from_string("read") == McpRole.READ
    assert McpRole.from_string("RUN") == McpRole.RUN
    assert McpRole.from_string("write") == McpRole.WRITE
    assert McpRole.from_string("Admin") == McpRole.ADMIN
    assert McpRole.from_string(McpRole.RUN) == McpRole.RUN

    with pytest.raises(McpError) as exc_info:
        McpRole.from_string("SUPERUSER")
    assert exc_info.value.code == McpErrorCode.INVALID_ARGUMENTS.value


@pytest.mark.anyio
async def test_mcp_compare_instruments(mem_store: DataStore) -> None:
    server = create_mcp_server(role=McpRole.READ, store=mem_store)

    # Calling with only 1 symbol should return INVALID_ARGUMENTS error
    res_err = await server.call_tool("compare_instruments", {"symbols": ["SPY"]})
    assert isinstance(res_err, CallToolResult)
    assert res_err.structured_content["status"] == "error"
    assert res_err.structured_content["error_code"] == "INVALID_ARGUMENTS"

    # Calling with empty symbols
    res_empty = await server.call_tool("compare_instruments", {"symbols": []})
    assert isinstance(res_empty, CallToolResult)
    assert res_empty.structured_content["status"] == "error"


@pytest.mark.anyio
async def test_mcp_macro_tools(
    mem_store: DataStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(DataStore, "ensure_macro_series", lambda *args, **kwargs: None)
    # Insert mock macro observation in store
    mem_store.insert_macro_series(
        [
            MacroPoint(
                series_id="T10Y2Y",
                observation_date=date(2026, 10, 8),
                publication_date=datetime(2026, 10, 8, 14, 30, tzinfo=UTC),
                value=0.42,
                provider="fred",
            ),
            MacroPoint(
                series_id="BAMLH0A0HYM2",
                observation_date=date(2026, 10, 8),
                publication_date=datetime(2026, 10, 8, 14, 30, tzinfo=UTC),
                value=3.15,
                provider="fred",
            ),
        ]
    )

    server = create_mcp_server(role=McpRole.READ, store=mem_store)

    # 1. Test get_macro_snapshot and get_macro_regimes
    res_snap = await server.call_tool("get_macro_snapshot", {})
    assert isinstance(res_snap, CallToolResult)
    assert not res_snap.is_error
    snap = res_snap.structured_content
    assert snap["status"] == "COMPLETED"
    assert "active_quadrant" in snap
    assert "credit_spread_hy" in snap
    assert "yield_curve_spread_10y_2y" in snap

    res_regimes = await server.call_tool("get_macro_regimes", {})
    assert isinstance(res_regimes, CallToolResult)
    assert not res_regimes.is_error
    regimes_data = res_regimes.structured_content
    assert regimes_data["status"] == "COMPLETED"
    assert "indicators" in regimes_data
    assert "active_quadrant" in regimes_data

    # 2. Test get_macro_series
    res_series = await server.call_tool(
        "get_macro_series",
        {"series_ids": ["T10Y2Y", "BAMLH0A0HYM2"], "start_date": "2026-10-01"},
    )
    assert isinstance(res_series, CallToolResult)
    assert not res_series.is_error
    series_data = res_series.structured_content
    assert series_data["status"] == "COMPLETED"
    assert series_data["count"] >= 2
    sids = [obs["series_id"] for obs in series_data["observations"]]
    assert "T10Y2Y" in sids
    assert "BAMLH0A0HYM2" in sids

    # 3. Test empty series validation error
    res_err = await server.call_tool("get_macro_series", {"series_ids": []})
    assert isinstance(res_err, CallToolResult)
    assert res_err.structured_content["status"] == "error"
    assert res_err.structured_content["error_code"] == "INVALID_ARGUMENTS"

    # 4. Test get_vix_history
    res_vix = await server.call_tool("get_vix_history", {"period": "1Y"})
    assert isinstance(res_vix, CallToolResult)
    assert not res_vix.is_error
    vix_data = res_vix.structured_content
    assert "current_value" in vix_data
    assert "regime_label" in vix_data
    assert "timeseries" in vix_data

    # 5. Test get_fear_and_greed_index
    res_fg = await server.call_tool("get_fear_and_greed_index", {"period": "1Y"})
    assert isinstance(res_fg, CallToolResult)
    assert not res_fg.is_error
    fg_data = res_fg.structured_content
    assert "current_score" in fg_data
    assert "current_rating" in fg_data
    assert "avg_7d" in fg_data
    assert "avg_30d" in fg_data
    assert "history" in fg_data

    # 6. Test get_yield_curve_history
    res_yc = await server.call_tool("get_yield_curve_history", {"period": "1Y"})
    assert isinstance(res_yc, CallToolResult)
    assert not res_yc.is_error
    yc_data = res_yc.structured_content
    assert "current_t10y2y" in yc_data
    assert "is_inverted" in yc_data
    assert "status_label" in yc_data
    assert "timeseries" in yc_data

    # 7. Test get_monetary_policy_history
    res_mp = await server.call_tool("get_monetary_policy_history", {"period": "1Y"})
    assert isinstance(res_mp, CallToolResult)
    assert not res_mp.is_error
    mp_data = res_mp.structured_content
    assert "current_fedfunds" in mp_data
    assert "policy_stance_label" in mp_data
    assert "timeseries" in mp_data

    # 8. Test refresh_macro_historical_data permission check (READ role -> error)
    res_perm_err = await server.call_tool(
        "refresh_macro_historical_data", {"start_year": 1960}
    )
    assert isinstance(res_perm_err, CallToolResult)
    assert res_perm_err.structured_content["status"] == "error"

    # 5. Test refresh_macro_historical_data with WRITE role
    write_server = create_mcp_server(role=McpRole.WRITE, store=mem_store)
    from unittest.mock import patch

    with patch(
        "portfolio_engine.data.providers.AlfredProvider.fetch_macro_series",
        return_value=[],
    ):
        res_refresh = await write_server.call_tool(
            "refresh_macro_historical_data", {"start_year": 1960}
        )
        assert isinstance(res_refresh, CallToolResult)
        assert not res_refresh.is_error
        assert res_refresh.structured_content["status"] == "REQUIRES_EXPLICIT_VINTAGES"
        assert res_refresh.structured_content["earliest_requested_year"] == 1960


@pytest.mark.anyio
async def test_mcp_portfolio_macro_attribution(mem_store: DataStore) -> None:
    import json
    from portfolio_engine.mcp.backtest_runner import init_backtest_schema

    server = create_mcp_server(role=McpRole.READ, store=mem_store)

    # 1. Invalid args (neither universe nor experiment_id)
    res_err = await server.call_tool("get_portfolio_macro_attribution", {})
    assert isinstance(res_err, CallToolResult)
    assert res_err.structured_content["status"] == "error"

    # 2. Unknown experiment ID
    res_not_found = await server.call_tool(
        "get_portfolio_macro_attribution", {"experiment_id": "UNKNOWN_EXP"}
    )
    assert isinstance(res_not_found, CallToolResult)
    assert res_not_found.structured_content["status"] == "error"

    # 3. Insert mock backtest run into DB
    init_backtest_schema(mem_store._conn)
    dates = pd.date_range("2023-01-01", "2023-03-31", freq="B")
    nav_points = [{"date": d.strftime("%Y-%m-%d"), "nav": 100.0 * (1.0005 ** i)} for i, d in enumerate(dates)]
    mem_store._conn.execute(
        """
        INSERT INTO backtest_runs (
            experiment_id, strategy_id, strategy_name, created_at,
            universe, benchmark, start_date, end_date, initial_cash,
            transaction_cost_bps, slippage_bps, metrics_json, nav_json,
            allocations_json, drawdowns_json, risk_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            "EXP_TEST",
            "equal_weight",
            "Equal Weight",
            datetime.now(UTC),
            json.dumps(["SPY"]),
            "SPY",
            "2023-01-01",
            "2023-03-31",
            10000.0,
            5.0,
            2.0,
            json.dumps({}),
            json.dumps(nav_points),
            json.dumps([]),
            json.dumps([]),
            json.dumps({}),
        ],
    )

    # Insert macro series
    mem_store.insert_macro_series(
        [
            MacroPoint(
                series_id="INDPRO",
                observation_date=date(2022, 12, 1),
                publication_date=datetime(2022, 12, 15, tzinfo=UTC),
                value=102.0,
                provider="FRED",
            ),
            MacroPoint(
                series_id="CPIAUCSL",
                observation_date=date(2022, 12, 1),
                publication_date=datetime(2022, 12, 15, tzinfo=UTC),
                value=298.0,
                provider="FRED",
            ),
        ]
    )

    # Call with valid experiment
    res_ok = await server.call_tool(
        "get_portfolio_macro_attribution", {"experiment_id": "EXP_TEST"}
    )
    assert isinstance(res_ok, CallToolResult)
    assert not res_ok.is_error
    data = res_ok.structured_content
    assert data["status"] == "COMPLETED"
    assert "regimes" in data
    assert isinstance(data["regimes"], list)


@pytest.mark.anyio
async def test_mcp_economic_calendar(mem_store: DataStore) -> None:
    server = create_mcp_server(
        role=McpRole.READ,
        store=mem_store,
    )
    # 1. Fetch full calendar
    res = await server.call_tool("get_economic_calendar", {})
    assert isinstance(res, CallToolResult)
    assert not res.is_error
    data = res.structured_content
    assert data["status"] == "COMPLETED"
    assert "total_events" in data
    assert data["total_events"] > 0
    assert "days" in data
    assert len(data["days"]) >= 14
    assert "all_events" in data

    # 2. Fetch category-filtered calendar
    res_cat = await server.call_tool(
        "get_economic_calendar", {"category": "central_bank"}
    )
    assert isinstance(res_cat, CallToolResult)
    assert not res_cat.is_error
    cat_data = res_cat.structured_content
    assert cat_data["status"] == "COMPLETED"
    assert cat_data.get("filtered_category") == "central_bank"
    assert "filtered_events" in cat_data
    for ev in cat_data["filtered_events"]:
        assert ev["category"] == "central_bank"


@pytest.mark.anyio
async def test_mcp_regional_equity_monitor(mem_store: DataStore) -> None:
    server = create_mcp_server(
        role=McpRole.READ,
        store=mem_store,
    )
    res = await server.call_tool("get_regional_equity_monitor", {})
    assert isinstance(res, CallToolResult)
    assert not res.is_error
    data = res.structured_content
    assert data["status"] == "COMPLETED"
    assert "as_of_date" in data
    assert "regions" in data
    assert set(data["regions"].keys()) == {"us", "europe", "japan", "em"}

    us = data["regions"]["us"]
    assert us["region_name"] == "États-Unis"
    assert "valuation" in us
    assert "fundamentals" in us
    assert "macro_cycle" in us
    assert "monetary_rates" in us
    assert "credit" in us
    assert "momentum" in us
    assert "currency" in us

    europe = data["regions"]["europe"]
    assert europe["valuation"]["relative_pe_vs_us"] is not None

    assert "relative_spreads_vs_us" in data
    assert len(data["relative_spreads_vs_us"]) == 3
    assert "cross_variable_insights" in data
    assert len(data["methodology_notes"]) >= 4

    # 2. Query with specific region
    res_eu = await server.call_tool(
        "get_regional_equity_monitor", {"region": "europe"}
    )
    assert isinstance(res_eu, CallToolResult)
    assert not res_eu.is_error
    data_eu = res_eu.structured_content
    assert data_eu["filtered_region"] == "europe"
    assert data_eu["selected_region_profile"]["region_id"] == "europe"

    # 3. Query with invalid region
    res_err = await server.call_tool(
        "get_regional_equity_monitor", {"region": "mars"}
    )
    assert isinstance(res_err, CallToolResult)
    assert res_err.structured_content["status"] == "error"
    assert res_err.structured_content["error_code"] == "INVALID_ARGUMENTS"


@pytest.mark.anyio
async def test_mcp_commodity_market_monitor(
    mem_store: DataStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    from portfolio_engine.data.providers import CFTCProvider

    monkeypatch.setattr("portfolio_engine.app.services._COMMODITY_MONITOR_CACHE", {})
    monkeypatch.setattr(mem_store, "ensure_macro_series", lambda *args, **kwargs: None)
    monkeypatch.setattr(mem_store, "ensure_market_data", lambda *args, **kwargs: None)
    monkeypatch.setattr(CFTCProvider, "fetch_cot_reports", lambda *args, **kwargs: [])
    dates = pd.date_range("2023-01-01", periods=400, freq="B")
    prices = pd.DataFrame({
        "BZ=F": 100.0, "CL=F": 80.0, "GC=F": 2000.0,
        "HG=F": 4.0, "SI=F": 20.0, "SPY": 400.0,
    }, index=dates)
    monkeypatch.setattr(mem_store, "get_prices", lambda *args, **kwargs: prices.copy())
    server = create_mcp_server(
        role=McpRole.READ,
        store=mem_store,
    )

    # 1. Full monitor call
    res = await server.call_tool("get_commodity_market_monitor", {})
    assert isinstance(res, CallToolResult)
    assert not res.is_error
    data = res.structured_content
    assert data["status"] == "COMPLETED"
    assert "as_of_date" in data
    assert "commodities" in data
    assert set(data["commodities"].keys()) == {"brent_oil", "crude_oil", "gold", "copper"}

    # Verify Brent Crude has live nominal price and deflated Base 100 price
    brent = data["commodities"]["brent_oil"]
    assert brent["commodity_name"] == "Pétrole Brut Brent"
    assert brent["futures_symbol"] == "BZ=F"
    assert brent["valuation"]["nominal_price"] > 0
    assert brent["valuation"]["real_price_base100"] > 0
    assert "real_ma_10y_usd" in brent["valuation"]

    # Verify cross-asset relative ratios and insights
    assert "relative_ratios" in data
    assert len(data["relative_ratios"]) >= 3
    assert "insights" in data
    assert len(data["insights"]) >= 3
    assert len(data["methodology_notes"]) >= 4

    # 2. Query with specific commodity filter
    res_brent = await server.call_tool(
        "get_commodity_market_monitor", {"commodity": "brent_oil"}
    )
    assert isinstance(res_brent, CallToolResult)
    assert not res_brent.is_error
    data_brent = res_brent.structured_content
    assert data_brent["filtered_commodity"] == "brent_oil"
    assert data_brent["selected_commodity_profile"]["commodity_id"] == "brent_oil"

    # 3. Query with invalid commodity
    res_inv = await server.call_tool(
        "get_commodity_market_monitor", {"commodity": "uranium_unsupported"}
    )
    assert isinstance(res_inv, CallToolResult)
    assert res_inv.structured_content["status"] == "error"
    assert res_inv.structured_content["error_code"] == "INVALID_ARGUMENTS"


@pytest.mark.anyio
async def test_mcp_fixed_income_monitor(mem_store: DataStore) -> None:
    server = create_mcp_server(
        role=McpRole.READ,
        store=mem_store,
    )

    # 1. Full monitor call
    res = await server.call_tool("get_fixed_income_monitor", {})
    assert isinstance(res, CallToolResult)
    assert not res.is_error
    data = res.structured_content
    assert data["status"] == "COMPLETED"
    assert "as_of_date" in data
    assert "rates" in data
    assert "curve" in data
    assert "credit" in data
    assert "inflation" in data
    assert "credit_conditions" in data
    assert "relative_value" in data
    assert "insights" in data

    # 2. Filter by specific pillar
    res_rates = await server.call_tool(
        "get_fixed_income_monitor", {"pillar": "rates"}
    )
    assert isinstance(res_rates, CallToolResult)
    assert not res_rates.is_error
    data_rates = res_rates.structured_content
    assert data_rates["filtered_pillar"] == "rates"
    assert "us_yields" in data_rates["selected_pillar_data"]

    # 3. Invalid pillar
    res_err = await server.call_tool(
        "get_fixed_income_monitor", {"pillar": "crypto_unsupported"}
    )
    assert isinstance(res_err, CallToolResult)
    assert res_err.structured_content["status"] == "error"
    assert res_err.structured_content["error_code"] == "INVALID_ARGUMENTS"


@pytest.mark.anyio
async def test_mcp_portfolio_correlation(
    mem_store: DataStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mem_store, "ensure_market_data", lambda *a, **k: None)
    # 1. Validation errors on empty or single symbol
    server = create_mcp_server(role=McpRole.READ, store=mem_store)
    res_err1 = await server.call_tool("get_portfolio_correlation", {"symbols": ["SPY"]})
    assert isinstance(res_err1, CallToolResult)
    assert res_err1.structured_content["status"] == "error"
    assert res_err1.structured_content["error_code"] == "INVALID_ARGUMENTS"

    res_err2 = await server.call_tool("get_portfolio_correlation", {"symbols": []})
    assert isinstance(res_err2, CallToolResult)
    assert res_err2.structured_content["status"] == "error"
    assert res_err2.structured_content["error_code"] == "INVALID_ARGUMENTS"

    # 2. Populate store with SPY and TLT data (60 bars each + corporate action)
    mem_store.insert_instruments([
        InstrumentRecord(
            symbol="TLT",
            name="iShares 20+ Year Treasury Bond ETF",
            asset_class="etf",
            currency="USD",
            exchange="NASDAQ",
        )
    ])
    now = datetime.now(UTC)
    bars: list[MarketBar] = []
    for i in range(60):
        ts = now - timedelta(days=60 - i)
        spy_px = 400.0 + (i * 0.5)
        tlt_px = 100.0 - (i * 0.2)
        bars.append(MarketBar(symbol="SPY", timestamp=ts, open=spy_px, high=spy_px + 1.0, low=spy_px - 1.0, close=spy_px, volume=1000.0, provider="test"))
        bars.append(MarketBar(symbol="TLT", timestamp=ts, open=tlt_px, high=tlt_px + 1.0, low=tlt_px - 1.0, close=tlt_px, volume=1000.0, provider="test"))
    mem_store.insert_market_bars(bars)
    mem_store.insert_corporate_actions([
        CorporateAction(symbol="SPY", timestamp=now - timedelta(days=30), action_type="dividend", value=1.0, provider="test"),
        CorporateAction(symbol="TLT", timestamp=now - timedelta(days=30), action_type="dividend", value=0.5, provider="test"),
    ])

    # 3. Valid correlation call
    res = await server.call_tool("get_portfolio_correlation", {"symbols": ["SPY", "TLT"], "period": "1Y"})
    assert isinstance(res, CallToolResult)
    assert not res.is_error
    data = res.structured_content
    assert data["status"] == "SUCCESS"
    assert data["symbols"] == ["SPY", "TLT"]
    assert len(data["matrix"]) == 2
    assert data["matrix"][0][0] == pytest.approx(1.0)
    assert data["matrix"][1][1] == pytest.approx(1.0)
    assert data["portfolio_weights"] == {"SPY": 0.5, "TLT": 0.5}
    assert data["diversification_ratio"] > 0.0
    assert "volatility_reduction_pct" in data
    assert data["effective_number_of_bets"] > 0.0
    assert data["observations"] >= 20

    # 4. Custom weights
    res_weighted = await server.call_tool(
        "get_portfolio_correlation",
        {"symbols": ["SPY", "TLT"], "weights": {"SPY": 0.8, "TLT": 0.2}},
    )
    assert isinstance(res_weighted, CallToolResult)
    assert not res_weighted.is_error
    data_w = res_weighted.structured_content
    assert data_w["portfolio_weights"]["SPY"] == pytest.approx(0.8)
    assert data_w["portfolio_weights"]["TLT"] == pytest.approx(0.2)

    # 5. Call via alias get_correlation_matrix
    res_alias = await server.call_tool(
        "get_correlation_matrix",
        {"symbols": ["SPY", "TLT"]},
    )
    assert isinstance(res_alias, CallToolResult)
    assert not res_alias.is_error
    assert res_alias.structured_content["status"] == "SUCCESS"
    assert res_alias.structured_content["symbols"] == ["SPY", "TLT"]








@pytest.mark.anyio
async def test_mcp_macro_as_of_excludes_revised_current_data(
    mem_store: DataStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail_fetch(*args, **kwargs):
        raise AssertionError("as-of queries must not download current data")

    monkeypatch.setattr(mem_store, "ensure_macro_series", fail_fetch)
    mem_store.insert_macro_series([
        MacroPoint("CPI", date(2020, 1, 1), datetime(2020, 2, 2, tzinfo=UTC), 100.0, "alfred_next_day"),
        MacroPoint("CPI", date(2020, 1, 1), datetime(2020, 2, 3, tzinfo=UTC), 110.0, "fred"),
    ])
    server = create_mcp_server(role=McpRole.READ, store=mem_store)
    response = await server.call_tool("get_macro_series", {
        "series_ids": ["CPI"], "start_date": "2020-01-01",
        "end_date": "2020-12-31", "as_of": "2020-03-01",
    })
    data = response.structured_content
    assert data["status"] == "COMPLETED"
    assert data["count"] == 1
    assert data["observations"][0]["value"] == 100.0
