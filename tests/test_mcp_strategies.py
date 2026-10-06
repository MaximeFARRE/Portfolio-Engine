"""Unit tests for StrategyDefinition, StrategyRegistry, and Milestone 3 MCP tools."""

from __future__ import annotations

import pandas as pd
import pytest
from mcp.types import CallToolResult

from portfolio_engine.data.store import DataStore
from portfolio_engine.data.types import InstrumentRecord
from portfolio_engine.mcp.errors import McpErrorCode
from portfolio_engine.mcp.permissions import McpRole
from portfolio_engine.mcp.server import create_mcp_server
from portfolio_engine.strategies.definition import (
    AllocationSpec,
    ConstraintsSpec,
    StrategyDefinition,
    compile_strategy,
    validate_strategy_definition,
)
from portfolio_engine.strategies.registry import StrategyRegistry
from portfolio_engine.strategies.strategy import OptimizationStrategy


def test_strategy_definition_validation_and_feasibility() -> None:
    # 1. Valid ERC Strategy
    valid_erc = StrategyDefinition(
        name="All Weather ERC",
        universe=["SPY", "TLT", "GLD", "EFA"],
        allocation=AllocationSpec(
            type="erc",
            covariance_estimator="ledoit_wolf",
            lookback_periods=252,
        ),
        rebalance="monthly",
        constraints=ConstraintsSpec(lower_bounds=0.05, upper_bounds=0.40),
    )
    ok, errors = validate_strategy_definition(valid_erc)
    assert ok and len(errors) == 0

    # 2. Infeasible lower bounds (0.4 * 3 = 1.2 > 1.0)
    infeasible_lb = StrategyDefinition(
        name="Infeasible LB",
        universe=["SPY", "TLT", "GLD"],
        allocation=AllocationSpec(type="equal_weight"),
        constraints=ConstraintsSpec(lower_bounds=0.40, upper_bounds=1.0),
    )
    ok_lb, err_lb = validate_strategy_definition(infeasible_lb)
    assert not ok_lb
    assert any("Infeasible lower bounds" in e for e in err_lb)

    # 3. Infeasible upper bounds (0.2 * 4 = 0.8 < 1.0)
    infeasible_ub = StrategyDefinition(
        name="Infeasible UB",
        universe=["SPY", "TLT", "GLD", "EFA"],
        allocation=AllocationSpec(type="equal_weight"),
        constraints=ConstraintsSpec(lower_bounds=0.0, upper_bounds=0.20),
    )
    ok_ub, err_ub = validate_strategy_definition(infeasible_ub)
    assert not ok_ub
    assert any("Infeasible upper bounds" in e for e in err_ub)

    # 4. Fixed weights summing to 0.70 instead of 1.0
    invalid_fw = StrategyDefinition(
        name="Bad Fixed",
        universe=["SPY", "TLT"],
        allocation=AllocationSpec(
            type="fixed",
            parameters={"fixed_weights": {"SPY": 0.5, "TLT": 0.2}},
        ),
    )
    ok_fw, err_fw = validate_strategy_definition(invalid_fw)
    assert not ok_fw
    assert any("must sum to 1.0" in e for e in err_fw)


def test_strategy_compilation_and_execution() -> None:
    strat_def = StrategyDefinition(
        name="Compiled HRP",
        universe=["SPY", "TLT", "GLD"],
        allocation=AllocationSpec(type="hrp", lookback_periods=20),
        rebalance="monthly",
    )
    opt_strat = compile_strategy(strat_def)
    assert isinstance(opt_strat, OptimizationStrategy)
    assert opt_strat.method == "hierarchical_risk_parity"
    assert opt_strat.name == "Compiled HRP"
    assert opt_strat.lookback_periods == 20

    # Test signal generation with mock prices
    dates = pd.date_range("2023-01-01", periods=30, freq="B", tz="UTC")
    prices = pd.DataFrame(
        {
            "SPY": [100.0 + i for i in range(30)],
            "TLT": [90.0 - i * 0.5 for i in range(30)],
            "GLD": [150.0 + (i % 3) for i in range(30)],
        },
        index=dates,
    )
    rebalance_dates = [dates[25]]
    signals = opt_strat.generate_signals(prices, rebalance_dates)
    assert len(signals) == 1
    alloc = signals[dates[25]]
    assert len(alloc.weights) == 3
    assert abs(sum(alloc.weights.values()) - 1.0) < 1e-4


def test_strategy_registry_crud() -> None:
    store = DataStore(":memory:")
    registry = StrategyRegistry(store)

    strat = StrategyDefinition(
        name="Growth Defensive",
        universe=["SPY", "TLT"],
        allocation=AllocationSpec(type="min_var"),
        rebalance="quarterly",
    )

    # 1. Save
    strat_id = registry.save_strategy(strat)
    assert strat_id.startswith("STRAT-")

    # 2. Get
    loaded = registry.get_strategy(strat_id)
    assert loaded is not None
    assert loaded.name == "Growth Defensive"
    assert loaded.allocation.type == "min_var"
    assert loaded.universe == ["SPY", "TLT"]

    # 3. List
    strats = registry.list_strategies()
    assert len(strats) == 1
    assert strats[0]["strategy_id"] == strat_id
    assert strats[0]["method"] == "min_var"

    # 4. Clone
    cloned_id, cloned_def = registry.clone_strategy(
        strat_id,
        new_name="Growth Aggressive",
        overrides={"rebalance": "monthly"},
    )
    assert cloned_id != strat_id
    assert cloned_def.name == "Growth Aggressive"
    assert cloned_def.rebalance == "monthly"
    assert len(registry.list_strategies()) == 2

    # 5. Delete
    assert registry.delete_strategy(strat_id)
    assert registry.get_strategy(strat_id) is None
    assert len(registry.list_strategies()) == 1


@pytest.mark.anyio
async def test_mcp_strategy_builder_tools_lifecycle() -> None:
    store = DataStore(":memory:")
    # Seed SPY into cache
    store.insert_instruments(
        [
            InstrumentRecord(
                symbol="SPY",
                name="SPDR S&P 500",
                asset_class="etf",
                currency="USD",
            )
        ]
    )
    registry = StrategyRegistry(store)
    server = create_mcp_server(role=McpRole.WRITE, store=store, strategy_reg=registry)

    definition_payload = {
        "name": "Global 60/40 ERC",
        "universe": ["SPY", "TLT"],
        "allocation": {"type": "erc", "covariance_estimator": "ledoit_wolf"},
        "rebalance": "monthly",
        "constraints": {"lower_bounds": 0.10, "upper_bounds": 0.90},
    }

    # 1. Validate strategy
    val_res = await server.call_tool(
        "validate_strategy", {"definition": definition_payload}
    )
    assert isinstance(val_res, CallToolResult)
    val_data = val_res.structured_content
    assert val_data is not None
    assert val_data["valid"] is True
    assert len(val_data["errors"]) == 0

    # 2. Create strategy (with warning for uncached TLT)
    create_res = await server.call_tool(
        "create_strategy", {"definition": definition_payload}
    )
    assert isinstance(create_res, CallToolResult)
    create_data = create_res.structured_content
    assert create_data is not None
    assert create_data["status"] == "CREATED"
    strat_id = create_data["strategy_id"]
    assert strat_id.startswith("STRAT-")
    assert any("TLT" in w for w in create_data["warnings"])

    # 3. Get strategy
    get_res = await server.call_tool("get_strategy", {"strategy_id": strat_id})
    assert isinstance(get_res, CallToolResult)
    get_data = get_res.structured_content
    assert get_data is not None
    assert get_data["strategy_id"] == strat_id
    assert get_data["definition"]["name"] == "Global 60/40 ERC"

    # 4. List strategies
    list_res = await server.call_tool("list_strategies", {})
    assert isinstance(list_res, CallToolResult)
    list_data = list_res.structured_content
    assert list_data is not None
    assert list_data["count"] == 1
    assert list_data["strategies"][0]["strategy_id"] == strat_id

    # 5. Clone strategy
    clone_res = await server.call_tool(
        "clone_strategy",
        {
            "strategy_id": strat_id,
            "new_name": "Global 60/40 Quarterly",
            "overrides": {"rebalance": "quarterly"},
        },
    )
    assert isinstance(clone_res, CallToolResult)
    clone_data = clone_res.structured_content
    assert clone_data is not None
    assert clone_data["status"] == "CLONED"
    new_id = clone_data["new_strategy_id"]
    assert new_id != strat_id
    assert clone_data["definition"]["rebalance"] == "quarterly"

    # 6. Delete strategy
    del_res = await server.call_tool("delete_strategy", {"strategy_id": strat_id})
    assert isinstance(del_res, CallToolResult)
    del_data = del_res.structured_content
    assert del_data is not None
    assert del_data["status"] == "DELETED"

    # 7. Check read-only permission denial on creation
    read_server = create_mcp_server(
        role=McpRole.READ, store=store, strategy_reg=registry
    )
    perm_res = await read_server.call_tool(
        "create_strategy", {"definition": definition_payload}
    )
    assert isinstance(perm_res, CallToolResult)
    perm_data = perm_res.structured_content
    assert perm_data is not None
    assert perm_data["status"] == "error"
    assert perm_data["error_code"] == McpErrorCode.PERMISSION_DENIED.value
