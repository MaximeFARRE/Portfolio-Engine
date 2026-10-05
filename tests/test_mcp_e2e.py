"""End-to-end integration test verifying complete AI workflow through MCP."""

from typing import Any

import pandas as pd
import pytest
from mcp.types import CallToolResult

from portfolio_engine.data.resolver import InstrumentResolver
from portfolio_engine.data.store import DataStore
from portfolio_engine.data.types import InstrumentRecord, MarketBar
from portfolio_engine.mcp.permissions import McpRole
from portfolio_engine.mcp.server import create_mcp_server
from portfolio_engine.strategies.registry import StrategyRegistry


@pytest.fixture
def e2e_store() -> DataStore:
    """Prepare an in-memory data store with 5 years of daily market bars."""
    store = DataStore(":memory:")
    symbols = ["SPY", "TLT", "GLD"]
    for s in symbols:
        store.insert_instruments(
            [
                InstrumentRecord(
                    symbol=s,
                    name=s,
                    asset_class="etf",
                    currency="USD",
                    isin=f"US00000{s}01",
                )
            ]
        )

    dates = pd.date_range("2018-01-01", "2023-12-31", freq="B", tz="UTC")
    bars: list[MarketBar] = []
    for i, dt in enumerate(dates):
        p_spy = 260.0 + i * 0.12
        p_tlt = 115.0 + (i % 40) * 0.25
        p_gld = 110.0 + i * 0.07
        for sym, pr in [("SPY", p_spy), ("TLT", p_tlt), ("GLD", p_gld)]:
            bars.append(
                MarketBar(
                    symbol=sym,
                    timestamp=dt.to_pydatetime(),
                    open=pr,
                    high=pr + 1.0,
                    low=pr - 1.0,
                    close=pr,
                    volume=50000.0,
                    provider="test",
                )
            )
    store.insert_market_bars(bars)
    return store


@pytest.mark.anyio
async def test_full_ai_research_and_backtest_pipeline_e2e(
    e2e_store: DataStore,
) -> None:
    """Simulate a complete AI workflow from introspection to tournament promotion."""
    def mock_search(isin: str) -> list[dict[str, Any]]:
        return [
            {
                "symbol": "SPY",
                "longname": "SPDR S&P 500 ETF Trust",
                "exchDisp": "NYSE",
                "quoteType": "ETF",
            }
        ]

    resolver = InstrumentResolver(
        search_fn=mock_search, currency_fn=lambda _: "USD"
    )
    strat_reg = StrategyRegistry(e2e_store)
    e2e_store.ensure_market_data = lambda *args, **kwargs: None  # type: ignore[method-assign]
    server = create_mcp_server(
        role=McpRole.ADMIN,
        store=e2e_store,
        strategy_reg=strat_reg,
        resolver=resolver,
    )

    # Step 1: Introspect engine capabilities
    status_res = await server.call_tool("get_engine_status", {})
    assert isinstance(status_res, CallToolResult)
    status_data = status_res.structured_content
    assert status_data is not None
    assert status_data["status"] == "READY"

    cap_res = await server.call_tool("get_strategy_capabilities", {})
    assert isinstance(cap_res, CallToolResult)
    cap_data = cap_res.structured_content
    assert cap_data is not None
    alloc_methods = [a["method"] for a in cap_data["allocators"]]
    assert "equal_risk_contribution" in alloc_methods

    # Step 2: Ingest an instrument by ISIN
    isin_res = await server.call_tool(
        "add_instrument_by_isin",
        {"isin": "US78462F1030", "history_years": 5},
    )
    assert isinstance(isin_res, CallToolResult)
    isin_data = isin_res.structured_content
    assert isin_data is not None
    assert isin_data["status"] == "READY"

    # Step 3: Create & validate a candidate strategy
    strat_payload = {
        "name": "Defensive Risk Parity",
        "universe": ["SPY", "TLT", "GLD"],
        "allocation": {"type": "erc", "covariance_estimator": "ledoit_wolf"},
        "constraints": {"lower_bounds": 0.05, "upper_bounds": 0.60},
        "rebalance": "monthly",
    }
    val_res = await server.call_tool("validate_strategy", {"definition": strat_payload})
    assert isinstance(val_res, CallToolResult)
    assert val_res.structured_content["valid"] is True

    create_res = await server.call_tool(
        "create_strategy", {"definition": strat_payload}
    )
    assert isinstance(create_res, CallToolResult)
    strat_id = create_res.structured_content["strategy_id"]
    assert strat_id.startswith("STRAT-")

    # Step 4: Run backtest on the strategy
    bt_res = await server.call_tool(
        "run_backtest",
        {
            "strategy_id": strat_id,
            "start": "2018-01-03",
            "end": "2020-12-31",
            "benchmark": "SPY",
            "transaction_cost_bps": 5.0,
            "slippage_bps": 2.0,
        },
    )
    assert isinstance(bt_res, CallToolResult)
    bt_data = bt_res.structured_content
    assert bt_data is not None
    assert bt_data["status"] == "COMPLETED"
    exp_id = bt_data["experiment_id"]
    assert exp_id.startswith("EXP-")
    assert "sharpe_ratio" in bt_data["summary"]

    # Step 5: Query granular NAV & Drawdowns
    nav_res = await server.call_tool(
        "get_experiment_nav",
        {"experiment_id": exp_id, "downsample": "monthly"},
    )
    assert isinstance(nav_res, CallToolResult)
    nav_data = nav_res.structured_content
    assert nav_data is not None
    assert len(nav_data["nav"]) > 1

    dd_res = await server.call_tool(
        "get_experiment_drawdowns", {"experiment_id": exp_id}
    )
    assert isinstance(dd_res, CallToolResult)
    dd_data = dd_res.structured_content
    assert dd_data is not None
    assert "drawdowns" in dd_data

    # Step 6: Launch tournament research across candidate models
    tourn_res = await server.call_tool(
        "run_strategy_tournament",
        {
            "universe": ["SPY", "TLT", "GLD"],
            "train_start": "2018-01-01",
            "train_end": "2019-12-31",
            "val_start": "2020-01-01",
            "val_end": "2020-12-31",
            "oos_start": "2021-01-01",
            "oos_end": "2022-12-31",
            "holdout_start": "2023-01-01",
            "holdout_end": "2023-12-31",
            "experiment_name": "Multi-Asset Robustness Tournament",
        },
    )
    assert isinstance(tourn_res, CallToolResult)
    tourn_data = tourn_res.structured_content
    assert tourn_data is not None
    assert tourn_data["status"] == "COMPLETED"
    t_exp_id = tourn_data["experiment_id"]
    assert tourn_data["pareto_candidates_count"] >= 1

    # Step 7: Explore Pareto frontier
    pareto_res = await server.call_tool(
        "get_pareto_front", {"experiment_id": t_exp_id}
    )
    assert isinstance(pareto_res, CallToolResult)
    p_data = pareto_res.structured_content
    assert p_data is not None
    assert len(p_data["pareto_candidates"]) >= 1
    winner = p_data["pareto_candidates"][0]

    # Step 8: Promote tournament winner into production strategy
    prom_res = await server.call_tool(
        "save_strategy_from_candidate",
        {
            "experiment_id": t_exp_id,
            "candidate_id": winner["candidate_id"],
            "strategy_name": "Production Champion Strategy",
        },
    )
    assert isinstance(prom_res, CallToolResult)
    prom_data = prom_res.structured_content
    assert prom_data is not None
    assert prom_data["status"] == "CREATED"
    prom_strat_id = prom_data["strategy_id"]

    # Step 9: Verify strategy listing includes both original and promoted
    list_strats = await server.call_tool("list_strategies", {})
    assert isinstance(list_strats, CallToolResult)
    assert list_strats.structured_content["count"] >= 2
    strat_ids = [s["strategy_id"] for s in list_strats.structured_content["strategies"]]
    assert strat_id in strat_ids
    assert prom_strat_id in strat_ids

    # Step 10: Inspect Audit Trail for full observability
    audit_res = await server.call_tool("get_audit_trail", {"limit": 50})
    assert isinstance(audit_res, CallToolResult)
    audit_data = audit_res.structured_content
    assert audit_data is not None
    assert audit_data["count"] >= 8
    tools_called = [r["tool_name"] for r in audit_data["records"]]
    assert "get_engine_status" in tools_called
    assert "create_strategy" in tools_called
    assert "run_backtest" in tools_called
    assert "run_strategy_tournament" in tools_called
    assert "save_strategy_from_candidate" in tools_called
