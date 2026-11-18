"""Unit tests for Milestone 4 MCP Backtest tools and granular experiment queries."""

from __future__ import annotations

import pandas as pd
import pytest
from mcp.types import CallToolResult

from portfolio_engine.data.store import DataStore
from portfolio_engine.data.types import InstrumentRecord, MarketBar
from portfolio_engine.mcp.errors import McpErrorCode
from portfolio_engine.mcp.permissions import McpRole
from portfolio_engine.mcp.server import create_mcp_server
from portfolio_engine.strategies.definition import (
    AllocationSpec,
    StrategyDefinition,
)
from portfolio_engine.strategies.registry import StrategyRegistry


@pytest.fixture
def populated_store(monkeypatch: pytest.MonkeyPatch) -> DataStore:
    """Provide isolated in-memory DataStore populated with 40 trading days of data."""
    store = DataStore(":memory:")
    symbols = ["SPY", "TLT"]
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

    dates = pd.date_range("2023-01-03", periods=45, freq="B", tz="UTC")
    bars: list[MarketBar] = []
    for i, dt in enumerate(dates):
        p_spy = 380.0 + i * 0.8
        p_tlt = 100.0 - i * 0.2
        bars.append(
            MarketBar(
                symbol="SPY",
                timestamp=dt.to_pydatetime(),
                open=p_spy,
                high=p_spy + 1.0,
                low=p_spy - 1.0,
                close=p_spy,
                volume=100000.0,
                provider="test",
            )
        )
        bars.append(
            MarketBar(
                symbol="TLT",
                timestamp=dt.to_pydatetime(),
                open=p_tlt,
                high=p_tlt + 0.5,
                low=p_tlt - 0.5,
                close=p_tlt,
                volume=50000.0,
                provider="test",
            )
        )
    store.insert_market_bars(bars)
    monkeypatch.setattr(store, "ensure_market_data", lambda *args, **kwargs: None)
    return store


@pytest.mark.anyio
async def test_mcp_backtest_execution_and_granular_queries(
    populated_store: DataStore,
) -> None:
    strat_reg = StrategyRegistry(populated_store)

    # 1. Register a test strategy
    strat_def = StrategyDefinition(
        name="Balanced Momentum",
        universe=["SPY", "TLT"],
        allocation=AllocationSpec(type="equal_weight"),
        rebalance="monthly",
    )
    strat_id = strat_reg.save_strategy(strat_def)

    server = create_mcp_server(
        role=McpRole.RUN, store=populated_store, strategy_reg=strat_reg
    )

    # 2. Run backtest
    backtest_payload = {
        "strategy_id": strat_id,
        "start": "2023-01-03",
        "end": "2023-03-05",
        "benchmark": "SPY",
        "initial_cash": 100_000.0,
        "transaction_cost_bps": 5.0,
        "slippage_bps": 2.0,
    }
    res = await server.call_tool("run_backtest", backtest_payload)
    assert isinstance(res, CallToolResult)
    assert not res.is_error
    data = res.structured_content
    assert data is not None
    assert data["status"] == "COMPLETED"
    exp_id = data["experiment_id"]
    assert exp_id.startswith("EXP-")
    assert "sharpe_ratio" in data["summary"]
    assert "cagr" in data["summary"]
    assert "max_drawdown" in data["summary"]

    # 3. Get experiment summary (lightweight)
    sum_res = await server.call_tool(
        "get_experiment_summary", {"experiment_id": exp_id}
    )
    assert isinstance(sum_res, CallToolResult)
    sum_data = sum_res.structured_content
    assert sum_data is not None
    assert sum_data["experiment_id"] == exp_id
    assert sum_data["strategy_name"] == "Balanced Momentum"
    assert "cagr" in sum_data["summary"]

    # 4. Get experiment metrics (complete breakdown)
    met_res = await server.call_tool(
        "get_experiment_metrics", {"experiment_id": exp_id}
    )
    assert isinstance(met_res, CallToolResult)
    met_data = met_res.structured_content
    assert met_data is not None
    assert "win_rate" in met_data["metrics"]
    assert "best_day" in met_data["metrics"]

    # 5. Get experiment NAV with downsampling
    nav_res = await server.call_tool(
        "get_experiment_nav",
        {"experiment_id": exp_id, "downsample": "monthly"},
    )
    assert isinstance(nav_res, CallToolResult)
    nav_data = nav_res.structured_content
    assert nav_data is not None
    assert nav_data["downsample"] == "monthly"
    assert len(nav_data["nav"]) <= 4  # monthly downsampled

    # 6. Get experiment drawdowns
    dd_res = await server.call_tool(
        "get_experiment_drawdowns", {"experiment_id": exp_id}
    )
    assert isinstance(dd_res, CallToolResult)
    dd_data = dd_res.structured_content
    assert dd_data is not None
    assert isinstance(dd_data["drawdowns"], list)

    # 7. Get experiment allocations
    alloc_res = await server.call_tool(
        "get_experiment_allocations", {"experiment_id": exp_id}
    )
    assert isinstance(alloc_res, CallToolResult)
    alloc_data = alloc_res.structured_content
    assert alloc_data is not None
    assert len(alloc_data["allocations"]) >= 1

    # 8. Get experiment risk
    risk_res = await server.call_tool("get_experiment_risk", {"experiment_id": exp_id})
    assert isinstance(risk_res, CallToolResult)
    risk_data = risk_res.structured_content
    assert risk_data is not None
    assert "var_95" in risk_data["risk"]
    assert "cvar_95" in risk_data["risk"]

    # 9. List experiments
    list_res = await server.call_tool("list_experiments", {})
    assert isinstance(list_res, CallToolResult)
    list_data = list_res.structured_content
    assert list_data is not None
    assert list_data["count"] >= 1
    assert list_data["experiments"][0]["experiment_id"] == exp_id

    # 10. Compare experiments
    # Register and run second strategy
    strat_def2 = StrategyDefinition(
        name="Fixed 60/40",
        universe=["SPY", "TLT"],
        allocation=AllocationSpec(
            type="fixed",
            parameters={"fixed_weights": {"SPY": 0.6, "TLT": 0.4}},
        ),
        rebalance="monthly",
    )
    strat_id2 = strat_reg.save_strategy(strat_def2)
    res2 = await server.call_tool(
        "run_backtest",
        {
            "strategy_id": strat_id2,
            "start": "2023-01-03",
            "end": "2023-03-05",
        },
    )
    assert isinstance(res2, CallToolResult)
    assert res2.structured_content is not None
    exp_id2 = res2.structured_content["experiment_id"]

    comp_res = await server.call_tool(
        "compare_experiments", {"experiment_ids": [exp_id, exp_id2]}
    )
    assert isinstance(comp_res, CallToolResult)
    comp_data = comp_res.structured_content
    assert comp_data is not None
    assert comp_data["count"] == 2
    assert comp_data["comparison"][0]["experiment_id"] == exp_id
    assert comp_data["comparison"][1]["experiment_id"] == exp_id2


@pytest.mark.anyio
async def test_mcp_run_backtest_permission_denied(
    populated_store: DataStore,
) -> None:
    # A client with READ role cannot run backtests
    server = create_mcp_server(role=McpRole.READ, store=populated_store)
    res = await server.call_tool(
        "run_backtest",
        {
            "strategy_id": "STRAT-00001",
            "start": "2023-01-03",
            "end": "2023-03-05",
        },
    )
    assert isinstance(res, CallToolResult)
    data = res.structured_content
    assert data is not None
    assert data["status"] == "error"
    assert data["error_code"] == McpErrorCode.PERMISSION_DENIED.value


@pytest.mark.anyio
async def test_backtest_rejects_multiple_observations_on_same_day(
    populated_store: DataStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    dates = pd.date_range("2023-01-01", periods=25, freq="D", tz="UTC")
    dates = dates.append(pd.DatetimeIndex([dates[-1] + pd.Timedelta(hours=5)]))
    prices = pd.DataFrame({"SPY": range(100, 126), "TLT": range(200, 226)}, index=dates)
    monkeypatch.setattr(populated_store, "get_aligned_prices", lambda *a, **k: (prices, prices))
    registry = StrategyRegistry(populated_store)
    strategy_id = registry.save_strategy(StrategyDefinition(
        name="Daily", universe=["SPY", "TLT"],
        allocation=AllocationSpec(type="equal_weight"), rebalance="monthly",
    ))
    server = create_mcp_server(role=McpRole.RUN, store=populated_store, strategy_reg=registry)
    result = await server.call_tool("run_backtest", {
        "strategy_id": strategy_id, "start": "2023-01-01", "end": "2023-02-01",
    })
    assert result.structured_content["status"] == "error"
    assert "Multiple market observations" in result.structured_content["message"]


@pytest.mark.anyio
@pytest.mark.parametrize("frequency", ["annual", "monthly", "none"])
async def test_fixed_allocation_invests_next_day_before_first_period_end(
    populated_store: DataStore, monkeypatch: pytest.MonkeyPatch, frequency: str
) -> None:
    dates = pd.date_range("2023-06-01", periods=160, freq="B", tz="UTC")
    prices = pd.DataFrame(
        {"SPY": range(100, 260), "TLT": range(200, 40, -1)}, index=dates
    )
    prices.loc[dates[3], "SPY"] = 90
    monkeypatch.setattr(
        populated_store, "get_aligned_prices", lambda *a, **k: (prices, prices)
    )
    registry = StrategyRegistry(populated_store)
    strategy_id = registry.save_strategy(StrategyDefinition(
        name="Fixed reference", universe=["SPY", "TLT"],
        allocation=AllocationSpec(
            type="fixed", parameters={"fixed_weights": {"SPY": 0.6, "TLT": 0.4}}
        ),
        rebalance=frequency,
    ))
    server = create_mcp_server(
        role=McpRole.RUN, store=populated_store, strategy_reg=registry
    )
    result = await server.call_tool("run_backtest", {
        "strategy_id": strategy_id, "start": "2023-06-01", "end": "2024-02-01",
        "initial_cash": 10000, "transaction_cost_bps": 0, "slippage_bps": 0,
    })
    data = result.structured_content
    assert data["status"] == "COMPLETED", data
    events = data["rebalance_stats"]["events"]
    assert events[0]["date"] == "2023-06-02"
    expected_events = {"none": 1, "monthly": 8, "annual": 2}
    assert len(events) == expected_events[frequency]
    nav_result = await server.call_tool("get_experiment_nav", {
        "experiment_id": data["experiment_id"], "downsample": "daily",
    })
    nav = nav_result.structured_content["nav"]
    # No same-day gain at entry; next day's return is a manual two-asset reference.
    assert nav[0]["nav"] == nav[1]["nav"] == 10000
    assert nav[2]["nav"] == pytest.approx(
        10000 * (0.6 * 102 / 101 + 0.4 * 198 / 199), abs=0.01
    )
