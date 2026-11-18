"""Tests for Milestone 5 Research Tournament and Strategy Promotion."""

from __future__ import annotations

import pandas as pd
import pytest
from mcp.types import CallToolResult

from portfolio_engine.data.store import DataStore
from portfolio_engine.data.types import InstrumentRecord, MarketBar
from portfolio_engine.mcp.errors import McpErrorCode
from portfolio_engine.mcp.permissions import McpRole
from portfolio_engine.mcp.server import create_mcp_server
from portfolio_engine.strategies.registry import StrategyRegistry


@pytest.fixture
def research_store(monkeypatch: pytest.MonkeyPatch) -> DataStore:
    """Provide isolated in-memory DataStore populated with 5 years of daily data."""
    store = DataStore(":memory:")
    monkeypatch.setattr(store, "ensure_market_data", lambda *a, **k: None)
    symbols = ["SPY", "TLT", "GLD"]
    for s in symbols:
        store.insert_instruments(
            [
                InstrumentRecord(
                    symbol=s,
                    name=s,
                    asset_class="etf",
                    currency="USD",
                )
            ]
        )

    # 5 years of business days (2018 to 2022) ~ 1300 bars
    dates = pd.date_range("2018-01-01", "2023-12-31", freq="B", tz="UTC")
    bars: list[MarketBar] = []
    for i, dt in enumerate(dates):
        p_spy = 250.0 + i * 0.15
        p_tlt = 120.0 + (i % 50) * 0.2
        p_gld = 110.0 + i * 0.08
        for sym, pr in [("SPY", p_spy), ("TLT", p_tlt), ("GLD", p_gld)]:
            bars.append(
                MarketBar(
                    symbol=sym,
                    timestamp=dt.to_pydatetime(),
                    open=pr,
                    high=pr + 1.0,
                    low=pr - 1.0,
                    close=pr,
                    volume=100000.0,
                    provider="test",
                )
            )
    store.insert_market_bars(bars)
    return store


@pytest.mark.anyio
async def test_mcp_strategy_tournament_and_pareto_lifecycle(
    research_store: DataStore,
) -> None:
    strat_reg = StrategyRegistry(research_store)
    server = create_mcp_server(
        role=McpRole.ADMIN, store=research_store, strategy_reg=strat_reg
    )

    # 1. Run Strategy Tournament
    tourn_payload = {
        "universe": ["SPY", "TLT", "GLD"],
        "benchmark": "SPY",
        "train_start": "2018-01-01",
        "train_end": "2019-12-31",
        "val_start": "2020-01-01",
        "val_end": "2020-12-31",
        "oos_start": "2021-01-01",
        "oos_end": "2022-12-31",
        "holdout_start": "2023-01-01",
        "holdout_end": "2023-12-31",
        "rebalance_frequency": "monthly",
        "transaction_cost_bps": 5.0,
        "slippage_bps": 3.0,
        "experiment_name": "Multi-Asset Factor Sweep",
    }
    res = await server.call_tool("run_strategy_tournament", tourn_payload)
    assert isinstance(res, CallToolResult)
    assert not res.is_error
    data = res.structured_content
    assert data is not None
    assert data["status"] == "COMPLETED"
    exp_id = data["experiment_id"]
    assert exp_id.startswith("exp_")
    assert data["candidates_count"] >= 5
    assert data["pareto_candidates_count"] >= 1
    assert data["splits"]["holdout_quarantined"] is True

    # 2. Get Pareto Front
    pareto_res = await server.call_tool("get_pareto_front", {"experiment_id": exp_id})
    assert isinstance(pareto_res, CallToolResult)
    p_data = pareto_res.structured_content
    assert p_data is not None
    assert p_data["experiment_id"] == exp_id
    assert p_data["pareto_count"] >= 1
    best_candidate = p_data["pareto_candidates"][0]
    cand_id = best_candidate["candidate_id"]
    assert best_candidate["pareto_rank"] == 1

    # 3. Promote Candidate to Production Strategy
    save_res = await server.call_tool(
        "save_strategy_from_candidate",
        {
            "experiment_id": exp_id,
            "candidate_id": cand_id,
            "strategy_name": "Champion Tournament Strategy",
        },
    )
    assert isinstance(save_res, CallToolResult)
    save_data = save_res.structured_content
    assert save_data is not None
    assert save_data["status"] == "CREATED"
    new_strat_id = save_data["strategy_id"]
    assert new_strat_id.startswith("STRAT-")
    assert save_data["name"] == "Champion Tournament Strategy"

    # 4. Verify Strategy is Registered and Backtestable
    get_res = await server.call_tool("get_strategy", {"strategy_id": new_strat_id})
    assert isinstance(get_res, CallToolResult)
    get_data = get_res.structured_content
    assert get_data is not None
    assert get_data["strategy_id"] == new_strat_id
    assert get_data["definition"]["universe"] == ["SPY", "TLT", "GLD"]


@pytest.mark.anyio
async def test_mcp_research_permissions_enforced(
    research_store: DataStore,
) -> None:
    # Read-only server cannot run tournaments or save strategies
    server_read = create_mcp_server(role=McpRole.READ, store=research_store)
    tourn_res = await server_read.call_tool(
        "run_strategy_tournament",
        {
            "universe": ["SPY", "TLT"],
            "train_start": "2018-01-01",
            "train_end": "2019-12-31",
        },
    )
    assert isinstance(tourn_res, CallToolResult)
    assert tourn_res.structured_content["status"] == "error"
    assert (
        tourn_res.structured_content["error_code"]
        == McpErrorCode.PERMISSION_DENIED.value
    )

    # Run role can execute tournament but cannot promote strategy
    server_run = create_mcp_server(role=McpRole.RUN, store=research_store)
    save_res = await server_run.call_tool(
        "save_strategy_from_candidate",
        {"experiment_id": "exp_dummy", "candidate_id": "cand_dummy"},
    )
    assert isinstance(save_res, CallToolResult)
    assert save_res.structured_content["status"] == "error"
    assert (
        save_res.structured_content["error_code"]
        == McpErrorCode.PERMISSION_DENIED.value
    )
