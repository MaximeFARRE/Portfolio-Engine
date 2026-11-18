from __future__ import annotations

import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from portfolio_engine.app.api import app
from portfolio_engine.data.store import DataStore
from portfolio_engine.mcp.backtest_runner import run_strategy_backtest
from portfolio_engine.strategies.definition import AllocationSpec, StrategyDefinition
from portfolio_engine.strategies.registry import StrategyRegistry


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> DataStore:
    db = DataStore(":memory:")
    db._conn.execute(
        "CREATE TABLE factset_snapshots(snapshot_id VARCHAR, manifest_json VARCHAR)"
    )
    db._conn.execute("""CREATE TABLE factset_history(
        snapshot_id VARCHAR, symbol VARCHAR,
        observation_date DATE, weekend BOOLEAN, price DOUBLE, volume DOUBLE,
        total_return_gross DOUBLE)""")
    specs = [("LQQ-FR", "EUR"), ("DBPG-DE", "EUR"), ("MS139003", "USD")]
    db._conn.execute(
        "INSERT INTO factset_snapshots VALUES (?, ?)",
        [
            "frozen",
            json.dumps(
                {"series": [{"factset_symbol": s, "currency": c} for s, c in specs]}
            ),
        ],
    )
    days = pd.date_range("2020-01-01", periods=150, freq="B")
    rows = []
    for symbol, _ in specs:
        for i, d in enumerate(days):
            level = 100 + i * (1.0 if symbol == "LQQ-FR" else 0.7) + (i % 7) * 0.3
            rows.append(
                (
                    "frozen",
                    symbol,
                    d.date(),
                    False,
                    None if symbol == "MS139003" else level,
                    None if symbol == "MS139003" else 10,
                    level * 2,
                )
            )
    db._conn.executemany(
        "INSERT INTO factset_history VALUES (?, ?, ?, ?, ?, ?, ?)", rows
    )
    monkeypatch.setattr("portfolio_engine.data.store.get_default_datastore", lambda: db)
    monkeypatch.setattr(DataStore, "ensure_macro_series", lambda *args, **kwargs: None)

    def fail_yahoo(*args: object, **kwargs: object) -> None:
        raise AssertionError("unexpected Yahoo network call")

    monkeypatch.setattr("portfolio_engine.app.services.load_yahoo_close", fail_yahoo)
    monkeypatch.setattr(
        "portfolio_engine.app.services.load_yahoo_adjusted_close", fail_yahoo
    )
    return db


def test_studio_factset_portfolio(store: DataStore) -> None:
    client = TestClient(app)
    payload = {
        "tickers": ["LQQ-FR", "DBPG-DE"],
        "custom_weights": {"LQQ-FR": 0.5, "DBPG-DE": 0.5},
        "benchmark": "LQQ-FR",
        "start_date": "2020-01-01",
        "end_date": "2021-01-01",
    }
    res = client.post("/api/analyze", json=payload)
    assert res.status_code == 200, res.text
    body = res.json()
    assert "FactSet" in body["data_source"]
    assert body["trading_summary"]["fill_count"] > 0
    assert body["total_return_convention"].startswith("FactSet")


def test_mcp_factset_portfolio(store: DataStore) -> None:
    registry = StrategyRegistry(store)
    definition = StrategyDefinition(
        name="FactSet",
        universe=["LQQ-FR", "DBPG-DE"],
        allocation=AllocationSpec(type="equal_weight"),
        rebalance="monthly",
    )
    strategy_id = registry.save_strategy(definition)
    result = run_strategy_backtest(
        strategy_id,
        "2020-01-01",
        "2021-01-01",
        benchmark="LQQ-FR",
        data_store=store,
        strategy_registry=registry,
    )
    assert result["status"] == "COMPLETED"
    assert result["currency"] == "EUR"
    assert result["snapshot_id"] == "frozen"


def test_studio_world_index_proxy(store: DataStore) -> None:
    payload = {
        "tickers": ["MS139003"],
        "custom_weights": {"MS139003": 1.0},
        "benchmark": "MS139003",
        "start_date": "2020-01-01",
        "end_date": "2021-01-01",
    }
    res = TestClient(app).post("/api/analyze", json=payload)
    assert res.status_code == 200, res.text
    assert "non négociable" in res.json()["data_source"]


def test_studio_world_optimized(store: DataStore) -> None:
    payload = {
        "tickers": ["MS139003"],
        "benchmark": "MS139003",
        "strategy": "equal_weight",
        "start_date": "2020-01-01",
        "end_date": "2021-01-01",
    }
    res = TestClient(app).post("/api/analyze", json=payload)
    assert res.status_code == 200, res.text


def test_mixed_currency_or_provider_fails_closed(store: DataStore) -> None:
    from portfolio_engine.data.factset_store import load_factset_universe

    with pytest.raises(ValueError, match="mixed currencies"):
        load_factset_universe(
            store._conn, ["LQQ-FR", "MS139003"], "2020-01-01", "2021-01-01"
        )
    with pytest.raises(ValueError, match="cannot be mixed"):
        load_factset_universe(
            store._conn, ["LQQ-FR", "SPY"], "2020-01-01", "2021-01-01"
        )


@pytest.mark.anyio
async def test_mcp_lists_factset_symbols(store: DataStore) -> None:
    from portfolio_engine.mcp.permissions import McpRole
    from portfolio_engine.mcp.server import create_mcp_server

    server = create_mcp_server(role=McpRole.RUN, store=store)
    result = await server.call_tool("list_cached_instruments", {})
    assert not result.is_error
    data = result.structured_content
    assert data is not None
    instruments = {item["symbol"]: item for item in data["instruments"]}
    assert instruments["LQQ-FR"]["currency"] == "EUR"
    assert instruments["MS139003"]["asset_class"] == "index proxy"


def test_studio_single_etf(store: DataStore) -> None:
    payload = {
        "tickers": ["LQQ-FR"],
        "custom_weights": {"LQQ-FR": 1.0},
        "benchmark": "LQQ-FR",
        "start_date": "2020-01-01",
        "end_date": "2021-01-01",
    }
    res = TestClient(app).post("/api/analyze", json=payload)
    assert res.status_code == 200, res.text
    assert res.json()["base_currency"] == "EUR"


@pytest.mark.anyio
async def test_mcp_runs_world_proxy(store: DataStore) -> None:
    from portfolio_engine.mcp.permissions import McpRole
    from portfolio_engine.mcp.server import create_mcp_server

    registry = StrategyRegistry(store)
    strategy_id = registry.save_strategy(
        StrategyDefinition(
            name="World proxy",
            universe=["MS139003"],
            allocation=AllocationSpec(
                type="fixed_allocation", parameters={"weights": {"MS139003": 1.0}}
            ),
            rebalance="monthly",
        )
    )
    server = create_mcp_server(role=McpRole.RUN, store=store, strategy_reg=registry)
    response = await server.call_tool(
        "run_backtest",
        {
            "strategy_id": strategy_id,
            "start": "2020-01-01",
            "end": "2021-01-01",
        },
    )
    assert not response.is_error, response
    result = response.structured_content
    assert result is not None
    assert result["status"] == "COMPLETED"
    assert result["currency"] == "USD"
    assert "non-tradable" in result["data_convention"]
