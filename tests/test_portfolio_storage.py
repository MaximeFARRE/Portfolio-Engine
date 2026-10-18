"""Tests for PortfolioStorage abstraction, DuckDB & Postgres implementations, and transaction parity."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest

from portfolio_engine.data.store import DataStore
from portfolio_engine.portfolio.benchmark import CompositeBenchmarkSpec
from portfolio_engine.portfolio.managed import (
    DecisionLogRecord,
    DecisionTrigger,
    ManagedPortfolio,
    ManagedPosition,
    MandateRules,
    OrderRecord,
)
from portfolio_engine.portfolio.storage import (
    DuckDBPortfolioStore,
    PortfolioStorage,
    PostgresPortfolioStore,
    as_portfolio_storage,
)


@pytest.fixture
def memory_duckdb_store() -> DuckDBPortfolioStore:
    ds = DataStore(":memory:")
    store = DuckDBPortfolioStore(ds)
    store.save_market_bar("EURUSD=X", market_date="2026-10-15", close=1.085)
    for sym, px in [("SPY", 500.0), ("TLT", 95.0), ("GLD", 220.0), ("VGK", 65.0), ("EWJ", 70.0)]:
        store.save_market_bar(sym, market_date="2026-10-15", close=px)
    return store


@pytest.fixture
def sample_portfolio() -> ManagedPortfolio:
    now = datetime.now(UTC)
    bench = CompositeBenchmarkSpec(
        name="Test 60/40",
        components={"SPY": 0.6, "TLT": 0.4},
        rebalance_frequency="none",
    )
    return ManagedPortfolio(
        portfolio_id="test_port_1",
        name="Test Portfolio 60/40",
        strategy_type="semi_active",
        base_currency="EUR",
        initial_cash=100_000.0,
        current_cash=100_000.0,
        benchmark_spec=bench,
        mandate_rules=MandateRules(),
        target_weights={"SPY": 0.6, "TLT": 0.4},
        created_at=now,
        status="ACTIVE",
    )


def test_duckdb_portfolio_lifecycle(
    memory_duckdb_store: DuckDBPortfolioStore, sample_portfolio: ManagedPortfolio
) -> None:
    store = memory_duckdb_store

    # 1. Create and retrieve
    store.create_portfolio(sample_portfolio)
    retrieved = store.get_portfolio(sample_portfolio.portfolio_id)
    assert retrieved is not None
    assert retrieved.portfolio_id == sample_portfolio.portfolio_id
    assert retrieved.name == sample_portfolio.name
    assert retrieved.initial_cash == 100_000.0
    assert retrieved.current_cash == 100_000.0
    assert retrieved.target_weights == {"SPY": 0.6, "TLT": 0.4}

    # 2. List
    ports = store.list_portfolios()
    assert len(ports) == 1
    assert ports[0].portfolio_id == sample_portfolio.portfolio_id

    # 3. Update cash and weights
    store.update_portfolio("test_port_1", current_cash=95_000.0, target_weights={"SPY": 0.5, "TLT": 0.5})
    updated = store.get_portfolio("test_port_1")
    assert updated is not None
    assert updated.current_cash == 95_000.0
    assert updated.target_weights == {"SPY": 0.5, "TLT": 0.5}


def test_duckdb_positions_and_nav_lifecycle(memory_duckdb_store: DuckDBPortfolioStore) -> None:
    store = memory_duckdb_store
    pid = "test_port_pos"

    # 1. Add positions
    now = datetime.now(UTC)
    store.set_position(pid, "SPY", quantity=100.0, average_cost=400.0, updated_at=now)
    store.set_position(pid, "TLT", quantity=200.0, average_cost=100.0, updated_at=now)

    positions = store.get_positions(pid)
    assert len(positions) == 2
    pos_map = {p.symbol: p for p in positions}
    assert pos_map["SPY"].quantity == 100.0
    assert pos_map["SPY"].average_cost == 400.0
    assert pos_map["TLT"].quantity == 200.0

    # 2. Update position (upsert)
    store.set_position(pid, "SPY", quantity=150.0, average_cost=410.0, updated_at=now)
    positions = store.get_positions(pid)
    assert len(positions) == 2
    assert {p.symbol: p for p in positions}["SPY"].quantity == 150.0

    # 3. Delete position
    store.delete_position(pid, "TLT")
    positions = store.get_positions(pid)
    assert len(positions) == 1
    assert positions[0].symbol == "SPY"

    # 4. Record NAV fixings
    store.record_nav(pid, now, nav=105_000.0, cash=5_000.0, invested_value=100_000.0, daily_return=0.05)
    history = store.get_nav_history(pid)
    assert len(history) == 1
    assert history[0]["nav"] == 105_000.0
    assert history[0]["daily_return"] == 0.05

    latest = store.get_latest_nav(pid)
    assert latest is not None
    assert latest["nav"] == 105_000.0


def test_duckdb_orders_and_decision_logs(memory_duckdb_store: DuckDBPortfolioStore) -> None:
    store = memory_duckdb_store
    pid = "test_port_audit"
    now = datetime.now(UTC)

    # Decision Log
    log = DecisionLogRecord(
        log_id="log_123",
        portfolio_id=pid,
        timestamp=now,
        author="quant_agent",
        event_type="rebalance",
        trigger_type=DecisionTrigger.STRATEGY_DRIFT_BREACH,
        summary="Drift threshold exceeded on SPY",
        rationale="Rebalancing SPY from 65% back to 60% strategic target.",
        macro_context={"vix": 15.2},
        trigger_details={"drift": 0.05},
    )
    store.record_decision_log(log)

    logs = store.get_decision_logs(pid)
    assert len(logs) == 1
    assert logs[0].log_id == "log_123"
    assert logs[0].trigger_type == DecisionTrigger.STRATEGY_DRIFT_BREACH
    assert logs[0].macro_context == {"vix": 15.2}

    # Order
    order = OrderRecord(
        order_id="ord_123",
        portfolio_id=pid,
        timestamp=now,
        symbol="SPY",
        side="SELL",
        quantity=10.0,
        price=450.0,
        fees=2.25,
        rationale="Drift rebalance",
        trigger_type=DecisionTrigger.STRATEGY_DRIFT_BREACH,
        log_id="log_123",
    )
    store.record_order(order)

    orders = store.get_orders(pid)
    assert len(orders) == 1
    assert orders[0].order_id == "ord_123"
    assert orders[0].side == "SELL"
    assert orders[0].fees == 2.25


def test_duckdb_transaction_atomic_rollback(memory_duckdb_store: DuckDBPortfolioStore) -> None:
    store = memory_duckdb_store
    pid = "test_port_tx"
    now = datetime.now(UTC)

    store.set_position(pid, "SPY", quantity=100.0, average_cost=400.0, updated_at=now)
    assert len(store.get_positions(pid)) == 1

    # Atomic transaction that fails should rollback changes
    with pytest.raises(RuntimeError, match="Simulated trade processing failure"):
        with store.transaction():
            store.set_position(pid, "QQQ", quantity=50.0, average_cost=300.0, updated_at=now)
            store.delete_position(pid, "SPY")
            raise RuntimeError("Simulated trade processing failure")

    # Verify state rolled back: SPY must still exist, QQQ must not exist
    positions = store.get_positions(pid)
    assert len(positions) == 1
    assert positions[0].symbol == "SPY"
    assert positions[0].quantity == 100.0


def test_postgres_store_query_generation_and_mock_execution() -> None:
    """Validate PostgresPortfolioStore executes parameterized queries and handles rollback."""
    mock_conn = MagicMock()
    mock_cursor = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    pg_store = PostgresPortfolioStore(connection_or_url=mock_conn)

    # 1. Test set_position query structure
    now = datetime.now(UTC)
    pg_store.set_position("p1", "SPY", quantity=100.0, average_cost=450.0, updated_at=now)

    assert mock_cursor.execute.called
    call_args = mock_cursor.execute.call_args
    sql = call_args[0][0]
    params = call_args[0][1]

    # Must use parameterized %s and ON CONFLICT DO UPDATE
    assert "%s" in sql
    assert "ON CONFLICT (portfolio_id, symbol)" in sql
    assert "DO UPDATE SET" in sql
    assert "quantity = EXCLUDED.quantity" in sql
    assert params == ("p1", "SPY", 100.0, 450.0, now)

    # 2. Test record_nav query structure
    pg_store.record_nav("p1", now, nav=100_000.0, cash=10_000.0, invested_value=90_000.0, daily_return=0.01)
    call_args = mock_cursor.execute.call_args
    sql = call_args[0][0]
    params = call_args[0][1]
    assert "ON CONFLICT (portfolio_id, timestamp)" in sql
    assert "DO UPDATE SET" in sql
    assert params == ("p1", now, 100_000.0, 10_000.0, 90_000.0, 0.01)

    # 3. Test transaction context
    with pg_store.transaction():
        pass
    mock_conn.transaction.assert_called()


def test_as_portfolio_storage_normalization(memory_duckdb_store: DuckDBPortfolioStore) -> None:
    ds = DataStore(":memory:")
    # From DataStore -> DuckDBPortfolioStore
    s1 = as_portfolio_storage(ds)
    assert isinstance(s1, PortfolioStorage)
    assert isinstance(s1, DuckDBPortfolioStore)

    # From PortfolioStorage -> returns self unchanged
    s2 = as_portfolio_storage(memory_duckdb_store)
    assert s2 is memory_duckdb_store


def test_managed_portfolio_helpers_with_portfolio_storage(
    memory_duckdb_store: DuckDBPortfolioStore,
) -> None:
    """Validate that all high-level managed.py functions operate directly on PortfolioStorage instances."""
    from portfolio_engine.portfolio.managed import (
        create_managed_portfolio,
        execute_portfolio_rebalance,
        get_managed_portfolio,
        get_portfolio_live_status,
        list_managed_portfolios,
        record_daily_nav_fixing,
    )

    store = memory_duckdb_store
    pid = "storage_test_fund"

    # 1. create_managed_portfolio on PortfolioStorage
    targets = {"SPY": 0.2, "TLT": 0.2, "GLD": 0.2, "VGK": 0.2, "EWJ": 0.2}
    port = create_managed_portfolio(
        store=store,
        name="Storage Mandate Fund",
        strategy_type="semi_active",
        initial_cash=50_000.0,
        target_weights=targets,
        benchmark="SPY",
        portfolio_id=pid,
        execute_initial_allocation=False,
    )
    assert port.portfolio_id == pid

    # 2. get_managed_portfolio & list_managed_portfolios
    fetched = get_managed_portfolio(store, pid)
    assert fetched is not None
    assert fetched.name == "Storage Mandate Fund"

    all_ports = list_managed_portfolios(store)
    assert any(p.portfolio_id == pid for p in all_ports)

    # 3. get_portfolio_live_status
    status = get_portfolio_live_status(store, pid)
    assert status.nav == 50_000.0
    assert status.cash == 50_000.0

    # 4. execute_portfolio_rebalance
    status_rebal, orders = execute_portfolio_rebalance(
        store=store,
        portfolio_id=pid,
        new_target_weights={"SPY": 0.2, "TLT": 0.2, "GLD": 0.2, "VGK": 0.2, "EWJ": 0.2},
        rationale="Strategic tilt executed via PortfolioStorage protocol",
    )
    assert status_rebal.portfolio_id == pid


    # 5. record_daily_nav_fixing
    fixing = record_daily_nav_fixing(store, pid, as_of_date="2026-10-15")
    assert fixing.portfolio_id == pid
    assert fixing.nav > 0.0


def test_postgres_market_bars_persistence() -> None:
    """Verify live market bar SQL queries and cash convention in PostgresPortfolioStore."""
    mock_conn = MagicMock()
    mock_cursor = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    pg_store = PostgresPortfolioStore(connection_or_url=mock_conn)

    # 1. Cash returns 1.0 without querying database
    assert pg_store.get_latest_price("CASH") == 1.0
    assert pg_store.get_latest_price("EUR") == 1.0
    assert not mock_cursor.execute.called

    # 2. save_market_bar executes INSERT with ON CONFLICT
    pg_store.save_market_bar(
        symbol="SPY",
        market_date="2026-10-16",
        close=763.25,
        open_=773.24,
        high=773.25,
        low=760.64,
        provider="finnhub",
    )
    assert mock_cursor.execute.called
    sql = mock_cursor.execute.call_args[0][0]
    params = mock_cursor.execute.call_args[0][1]
    assert "INSERT INTO public.live_market_bars" in sql
    assert "ON CONFLICT (symbol, market_date)" in sql
    assert params[0] == "SPY"
    assert params[1] == "2026-10-16"
    assert params[2] == 763.25

    # 3. get_latest_price queries live_market_bars table
    mock_cursor.fetchone.return_value = (763.25,)
    px = pg_store.get_latest_price("SPY", as_of="2026-10-16")
    assert px == 763.25
    query_sql = mock_cursor.execute.call_args[0][0]
    assert "SELECT close FROM public.live_market_bars" in query_sql


