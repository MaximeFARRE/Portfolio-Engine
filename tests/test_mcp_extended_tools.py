"""Tests for extended MCP quantitative and research tools."""

from __future__ import annotations

from typing import Any, cast

import pandas as pd
import pytest
from mcp.types import CallToolResult

from portfolio_engine.data.store import DataStore
from portfolio_engine.data.types import InstrumentRecord, MarketBar
from portfolio_engine.mcp.permissions import McpRole
from portfolio_engine.mcp.server import create_mcp_server
from portfolio_engine.strategies.definition import AllocationSpec, StrategyDefinition
from portfolio_engine.strategies.registry import StrategyRegistry


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> DataStore:
    """Provide isolated in-memory DataStore populated with 5 years of daily data."""
    st = DataStore(":memory:")
    symbols = ["SPY", "TLT", "GLD"]
    for s in symbols:
        st.insert_instruments(
            [
                InstrumentRecord(
                    symbol=s,
                    name=s,
                    asset_class="etf",
                    currency="USD",
                )
            ]
        )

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
    st.insert_market_bars(bars)
    monkeypatch.setattr(st, "ensure_market_data", lambda *args, **kwargs: None)
    return st


@pytest.mark.anyio
async def test_mcp_get_macro_regimes(store: DataStore) -> None:
    server = create_mcp_server(role=McpRole.READ, store=store)
    res = await server.call_tool("get_macro_regimes", {})
    assert isinstance(res, CallToolResult)
    assert not res.is_error
    data = cast(dict[str, Any], res.structured_content)
    assert data["status"] == "COMPLETED"
    assert "growth_status" in data
    assert "inflation_status" in data
    assert "active_quadrant" in data
    assert "yield_curve_spread_10y_2y" in data
    assert isinstance(data["favorable_assets"], list)


@pytest.mark.anyio
async def test_mcp_compute_efficient_frontier(store: DataStore) -> None:
    server = create_mcp_server(role=McpRole.READ, store=store)

    # 1. Validation error if < 2 assets
    res_err = await server.call_tool(
        "compute_efficient_frontier", {"universe": ["SPY"]}
    )
    assert isinstance(res_err, CallToolResult)
    data_err = cast(dict[str, Any], res_err.structured_content)
    assert data_err.get("status") == "error" or "error_code" in data_err

    # 2. Valid call
    res = await server.call_tool(
        "compute_efficient_frontier",
        {
            "universe": ["SPY", "TLT", "GLD"],
            "start_date": "2019-01-01",
            "end_date": "2022-12-31",
            "num_points": 15,
        },
    )
    assert isinstance(res, CallToolResult)
    assert not res.is_error
    data = cast(dict[str, Any], res.structured_content)
    assert data["status"] == "COMPLETED"
    assert "frontier_curve" in data
    assert len(data["frontier_curve"]) > 0
    assert "portfolios" in data


@pytest.mark.anyio
async def test_mcp_run_validation_simulation(store: DataStore) -> None:
    server = create_mcp_server(role=McpRole.RUN, store=store)
    res = await server.call_tool(
        "run_validation_simulation",
        {
            "universe": ["SPY", "TLT"],
            "weights": {"SPY": 0.6, "TLT": 0.4},
            "start_date": "2019-01-01",
            "end_date": "2022-12-31",
            "horizon_years": 2,
            "num_simulations": 100,
        },
    )
    assert isinstance(res, CallToolResult)
    assert not res.is_error
    data = cast(dict[str, Any], res.structured_content)
    assert data["status"] == "COMPLETED"
    assert "trajectories" in data
    assert "bootstrap_metrics" in data
    assert "cost_sensitivities" in data


@pytest.mark.anyio
async def test_mcp_stress_test_and_tearsheet_export(store: DataStore) -> None:
    strat_reg = StrategyRegistry(store)
    server = create_mcp_server(role=McpRole.ADMIN, store=store, strategy_reg=strat_reg)

    # 1. Register strategy
    strat_def = StrategyDefinition(
        name="Balanced Momentum",
        universe=["SPY", "TLT"],
        allocation=AllocationSpec(type="equal_weight"),
        rebalance="monthly",
    )
    strat_id = strat_reg.save_strategy(strat_def)

    # 2. Run backtest
    backtest_res = await server.call_tool(
        "run_backtest",
        {
            "strategy_id": strat_id,
            "start": "2019-01-01",
            "end": "2022-12-31",
            "benchmark": "SPY",
        },
    )
    backtest_data = cast(dict[str, Any], backtest_res.structured_content)
    exp_id = backtest_data["experiment_id"]
    assert exp_id.startswith("EXP-")

    # 3. Call get_experiment_stress_test
    stress_res = await server.call_tool(
        "get_experiment_stress_test",
        {"experiment_id": exp_id},
    )
    assert isinstance(stress_res, CallToolResult)
    assert not stress_res.is_error
    stress_data = cast(dict[str, Any], stress_res.structured_content)
    assert stress_data["status"] == "COMPLETED"
    assert "stress_scenarios" in stress_data
    assert isinstance(stress_data["stress_scenarios"], list)

    # 4. Call export_tearsheet in markdown, html, and json
    ts_md_res = await server.call_tool(
        "export_tearsheet",
        {"identifier": exp_id, "format": "markdown"},
    )
    assert isinstance(ts_md_res, CallToolResult)
    assert not ts_md_res.is_error
    ts_md_data = cast(dict[str, Any], ts_md_res.structured_content)
    assert ts_md_data.get("status") == "COMPLETED", f"Tearsheet error: {ts_md_data}"
    assert ts_md_data["format"] == "markdown"
    assert len(ts_md_data["content"]) > 100

    ts_html_res = await server.call_tool(
        "export_tearsheet",
        {"identifier": exp_id, "format": "html"},
    )
    assert isinstance(ts_html_res, CallToolResult)
    assert not ts_html_res.is_error
    ts_html_data = cast(dict[str, Any], ts_html_res.structured_content)
    assert ts_html_data["format"] == "html"
    assert (
        "<html>" in ts_html_data["content"].lower()
        or "<div" in ts_html_data["content"].lower()
    )

    ts_json_res = await server.call_tool(
        "export_tearsheet",
        {"identifier": exp_id, "format": "json"},
    )
    assert isinstance(ts_json_res, CallToolResult)
    assert not ts_json_res.is_error
    ts_json_data = cast(dict[str, Any], ts_json_res.structured_content)
    assert ts_json_data["format"] == "json"


@pytest.mark.anyio
async def test_mcp_reveal_tournament_holdout(store: DataStore) -> None:
    strat_reg = StrategyRegistry(store)
    server = create_mcp_server(role=McpRole.ADMIN, store=store, strategy_reg=strat_reg)

    # 1. Run tournament with quarantined holdout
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
        "experiment_name": "Test Holdout Tournament",
    }
    t_res = await server.call_tool("run_strategy_tournament", tourn_payload)
    t_data = cast(dict[str, Any], t_res.structured_content)
    exp_id = t_data["experiment_id"]
    assert t_data["splits"]["holdout_quarantined"] is True

    # 2. Call reveal_tournament_holdout
    reveal_res = await server.call_tool(
        "reveal_tournament_holdout", {"experiment_id": exp_id}
    )
    assert isinstance(reveal_res, CallToolResult)
    assert not reveal_res.is_error
    reveal_data = cast(dict[str, Any], reveal_res.structured_content)
    assert reveal_data.get("status") == "COMPLETED", (
        f"Reveal holdout error: {reveal_data}"
    )
    assert reveal_data["holdout_revealed"] is True
