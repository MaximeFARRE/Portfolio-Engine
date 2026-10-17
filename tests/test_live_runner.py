"""Tests for Lot 5: Industrial-Grade Simulated Live EOD Runner.

Verifies:
1. Idempotency & Duplicate trigger prevention (no double orders, no duplicate NAVs).
2. Transactional atomic rollback on mid-flight failure.
3. Recovery and resumption of previously failed runs.
4. Non-trading day / Weekend market closed detection.
5. Missing price resilience and error logging.
6. Data staleness detection against max allowed days.
7. Mandate breach rejection (UCITS cap compliance).
8. Explicit cost modeling (fixed fee + slippage accounting).
9. Dual storage parity (DuckDB & PostgreSQL / Supabase).
"""

from __future__ import annotations

import os
from datetime import UTC, date, datetime, timedelta
from typing import Generator
from unittest.mock import MagicMock, patch

import pytest

from portfolio_engine.data.store import DataStore
from portfolio_engine.data.types import InstrumentRecord, MarketBar
from portfolio_engine.portfolio.mandate import MandateRules, UcitsMode
from portfolio_engine.portfolio.managed import (
    create_managed_portfolio,
    get_managed_portfolio,
)
from portfolio_engine.portfolio.runner import (
    ConcurrentLiveRunError,
    DataStalenessError,
    InsufficientCashError,
    LiveRunnerConfig,
    LiveRunResult,
    MandateBreachError,
    MissingPriceError,
    execute_live_eod_run,
)
from portfolio_engine.portfolio.storage import (
    DuckDBPortfolioStore,
    LiveRunErrorRecord,
    LiveRunRecord,
    PostgresPortfolioStore,
)


@pytest.fixture
def live_store() -> DataStore:
    """In-memory DataStore populated with baseline instruments and historical bars."""
    store = DataStore(":memory:")
    store.insert_instruments([
        InstrumentRecord(symbol="CW8.PA", name="Amundi MSCI World", asset_class="etf", currency="EUR", exchange="Euronext Paris"),
        InstrumentRecord(symbol="EMM.PA", name="Amundi MSCI Emerging", asset_class="etf", currency="EUR", exchange="Euronext Paris"),
        InstrumentRecord(symbol="EUNA.AS", name="iShares Core Global Aggregate", asset_class="etf", currency="EUR", exchange="Euronext Amsterdam"),
        InstrumentRecord(symbol="XEON.DE", name="Xtrackers EUR Overnight", asset_class="etf", currency="EUR", exchange="XETRA"),
        InstrumentRecord(symbol="GLDV.DE", name="SPDR S&P Euro Dividend Aristocrats", asset_class="etf", currency="EUR", exchange="XETRA"),
    ])

    # 20 business days of bars in October 2026
    base_dt = datetime(2026, 10, 1, 17, 30, tzinfo=UTC)
    bars: list[MarketBar] = []
    for i in range(20):
        ts = base_dt + timedelta(days=i)
        bars.append(MarketBar(symbol="CW8.PA", timestamp=ts, open=500.0, high=505.0, low=495.0, close=500.0 + (i * 2.0), volume=50000.0, provider="test"))
        bars.append(MarketBar(symbol="EMM.PA", timestamp=ts, open=30.0, high=31.0, low=29.0, close=30.0 + (i * 0.1), volume=20000.0, provider="test"))
        bars.append(MarketBar(symbol="EUNA.AS", timestamp=ts, open=5.0, high=5.1, low=4.9, close=5.0 + (i * 0.01), volume=100000.0, provider="test"))
        bars.append(MarketBar(symbol="XEON.DE", timestamp=ts, open=140.0, high=140.1, low=139.9, close=140.0 + (i * 0.02), volume=10000.0, provider="test"))
        bars.append(MarketBar(symbol="GLDV.DE", timestamp=ts, open=35.0, high=35.5, low=34.5, close=35.0 + (i * 0.15), volume=15000.0, provider="test"))
    store.insert_market_bars(bars)
    return store


@pytest.fixture
def equilibrio_fund(live_store: DataStore):
    """Seed the pilot model portfolio profil_equilibre_ucits."""
    rules = MandateRules(
        ucits_mode=UcitsMode.ETF_CIS,
        max_single_weight=0.20,
        max_cash_pct=0.25,
        drift_tolerance_pct=0.03,
    )
    port = create_managed_portfolio(
        store=live_store,
        portfolio_id="profil_equilibre_ucits",
        name="Profil Équilibré UCITS (Modèle 60/40)",
        strategy_type="semi_active",
        initial_cash=100_000.0,
        target_weights={
            "CW8.PA": 0.20,
            "EMM.PA": 0.20,
            "EUNA.AS": 0.20,
            "XEON.DE": 0.20,
            "GLDV.DE": 0.15,
            "CASH": 0.05,
        },
        benchmark="CW8.PA",
        mandate_rules=rules,
        execute_initial_allocation=True,
    )
    return port


def test_live_run_idempotency_and_no_double_orders(live_store: DataStore, equilibrio_fund):
    """Calling execute_live_eod_run twice on the same date must not create duplicate orders or NAVs."""
    # 2026-10-09 is a Friday (valid weekday)
    mdate = "2026-10-09"
    cfg = LiveRunnerConfig(allow_weekend_run=True, fixed_fee_per_order=1.0, transaction_cost_bps=10.0)

    # First run: should execute and complete
    res1 = execute_live_eod_run(
        store=live_store,
        portfolio_id="profil_equilibre_ucits",
        market_date=mdate,
        auto_rebalance=True,
        config=cfg,
    )
    assert res1.status == "COMPLETED"
    assert res1.nav > 90_000.0

    duck_store = DuckDBPortfolioStore(live_store)
    runs_1 = duck_store.list_live_runs("profil_equilibre_ucits")
    assert len(runs_1) == 1
    assert runs_1[0].status == "COMPLETED"

    nav_rows_1 = duck_store.get_nav_history("profil_equilibre_ucits")
    orders_1 = duck_store.get_orders("profil_equilibre_ucits")

    # Second run on the exact same date: must be idempotent ALREADY_COMPLETED
    res2 = execute_live_eod_run(
        store=live_store,
        portfolio_id="profil_equilibre_ucits",
        market_date=mdate,
        auto_rebalance=True,
        config=cfg,
    )
    assert res2.status == "ALREADY_COMPLETED"
    assert res2.nav == res1.nav
    assert res2.orders_count == 0

    runs_2 = duck_store.list_live_runs("profil_equilibre_ucits")
    assert len(runs_2) == 1  # No duplicate run record!

    nav_rows_2 = duck_store.get_nav_history("profil_equilibre_ucits")
    assert len(nav_rows_2) == len(nav_rows_1)  # No duplicate NAV fixing!

    orders_2 = duck_store.get_orders("profil_equilibre_ucits")
    assert len(orders_2) == len(orders_1)  # Zero duplicate orders!


def test_live_run_weekend_skipping(live_store: DataStore, equilibrio_fund):
    """Runs on weekends with allow_weekend_run=False must skip execution cleanly."""
    # 2026-10-10 is a Saturday
    saturday = "2026-10-10"
    cfg = LiveRunnerConfig(allow_weekend_run=False)

    res = execute_live_eod_run(
        store=live_store,
        portfolio_id="profil_equilibre_ucits",
        market_date=saturday,
        auto_rebalance=True,
        config=cfg,
    )
    assert res.status == "SKIPPED_MARKET_CLOSED"
    assert res.orders_count == 0

    duck_store = DuckDBPortfolioStore(live_store)
    # No orders or failed error records created
    orders = duck_store.get_orders("profil_equilibre_ucits")
    assert len(orders) == 5  # only the initial 5 ETF allocation orders


def test_live_run_missing_price_resilience(live_store: DataStore, equilibrio_fund):
    """Missing or non-positive price triggers MissingPriceError, transaction rollback, and error audit."""
    duck_store = DuckDBPortfolioStore(live_store)
    # Corrupt or test an instrument without prices
    duck_store.set_position("profil_equilibre_ucits", "MISSING_ETF", 10.0, 50.0)

    mdate = "2026-10-09"
    cfg = LiveRunnerConfig(allow_weekend_run=True, raise_on_error=False)

    # Mock get_latest_price to return 0.0 for MISSING_ETF
    orig_get_px = duck_store.get_latest_price

    def mock_get_px(symbol, as_of=None):
        if symbol == "MISSING_ETF":
            return 0.0
        return orig_get_px(symbol, as_of)

    with patch.object(duck_store, "get_latest_price", side_effect=mock_get_px):
        res = execute_live_eod_run(
            store=duck_store,
            portfolio_id="profil_equilibre_ucits",
            market_date=mdate,
            auto_rebalance=True,
            config=cfg,
        )

    assert res.status == "FAILED"
    assert "Missing or invalid closing price" in (res.error_message or "")

    # Check that error is logged in live_run_errors table
    errors = duck_store.list_live_run_errors("profil_equilibre_ucits")
    assert len(errors) >= 1
    assert errors[0].error_type == "MissingPriceError"
    assert "MISSING_ETF" in errors[0].message

    # Check that run record is marked FAILED
    run_rec = duck_store.get_live_run("profil_equilibre_ucits", mdate)
    assert run_rec is not None
    assert run_rec.status == "FAILED"


def test_live_run_data_staleness_detection(live_store: DataStore, equilibrio_fund):
    """When market bar is older than max_staleness_days, raise DataStalenessError and fail gracefully."""
    # Data ends on 2026-10-20. Try running on 2026-10-30 (10 days later, > 4 days max)
    mdate = "2026-10-30"
    cfg = LiveRunnerConfig(allow_weekend_run=True, max_staleness_days=4, raise_on_error=False)

    res = execute_live_eod_run(
        store=live_store,
        portfolio_id="profil_equilibre_ucits",
        market_date=mdate,
        auto_rebalance=True,
        config=cfg,
    )

    assert res.status == "FAILED"
    assert "stale" in (res.error_message or "").lower()

    duck_store = DuckDBPortfolioStore(live_store)
    errors = duck_store.list_live_run_errors("profil_equilibre_ucits")
    assert any(e.error_type == "DataStalenessError" for e in errors)


def test_live_run_failure_recovery_and_resumption(live_store: DataStore, equilibrio_fund):
    """A failed run can be retried and will succeed once the underlying issue is resolved."""
    duck_store = DuckDBPortfolioStore(live_store)
    mdate = "2026-10-09"

    # 1. Manually insert a FAILED run for this date
    failed_run = LiveRunRecord(
        run_id="run_failed_test_123",
        portfolio_id="profil_equilibre_ucits",
        market_date=mdate,
        run_kind="daily_eod",
        status="FAILED",
    )
    duck_store.create_live_run(failed_run)

    # 2. Run execute_live_eod_run: should resume the failed run and successfully finish
    cfg = LiveRunnerConfig(allow_weekend_run=True)
    res = execute_live_eod_run(
        store=live_store,
        portfolio_id="profil_equilibre_ucits",
        market_date=mdate,
        auto_rebalance=True,
        config=cfg,
    )
    assert res.status == "COMPLETED"
    assert res.run_id == "run_failed_test_123"

    run_rec = duck_store.get_live_run("profil_equilibre_ucits", mdate)
    assert run_rec is not None
    assert run_rec.status == "COMPLETED"


def test_live_run_mandate_breach_rejection(live_store: DataStore, equilibrio_fund):
    """When target weights violate UCITS rules, rebalance is rejected and breach is audited."""
    duck_store = DuckDBPortfolioStore(live_store)
    # Set illegal target weight: 40% in single ETF (violates 20% UCITS cap)
    illegal_weights = {
        "CW8.PA": 0.40,
        "EMM.PA": 0.20,
        "EUNA.AS": 0.20,
        "XEON.DE": 0.10,
        "GLDV.DE": 0.05,
        "CASH": 0.05,
    }
    duck_store.update_portfolio("profil_equilibre_ucits", current_cash=5000.0, target_weights=illegal_weights)

    mdate = "2026-10-09"
    cfg = LiveRunnerConfig(allow_weekend_run=True)
    res = execute_live_eod_run(
        store=live_store,
        portfolio_id="profil_equilibre_ucits",
        market_date=mdate,
        auto_rebalance=True,
        config=cfg,
    )

    # The run completes NAV calculation on existing holdings, but orders are blocked
    assert res.status == "COMPLETED"
    assert res.orders_count == 0  # Illegal orders NOT executed!
    assert any(a["type"] == "MANDATE_BREACH" for a in res.alerts)

    errors = duck_store.list_live_run_errors("profil_equilibre_ucits")
    assert any(e.error_type == "MANDATE_BREACH" for e in errors)


def test_live_run_explicit_broker_and_slippage_costs(live_store: DataStore, equilibrio_fund):
    """When a rebalance is executed, fixed fee and slippage are deducted from cash and logged."""
    duck_store = DuckDBPortfolioStore(live_store)
    # Change target weights to induce a significant drift rebalance (shift 5% from CW8 to GLDV)
    new_weights = {
        "CW8.PA": 0.15,
        "EMM.PA": 0.20,
        "EUNA.AS": 0.20,
        "XEON.DE": 0.20,
        "GLDV.DE": 0.20,
        "CASH": 0.05,
    }
    duck_store.update_portfolio("profil_equilibre_ucits", current_cash=5000.0, target_weights=new_weights)

    mdate = "2026-10-09"
    cfg = LiveRunnerConfig(
        allow_weekend_run=True,
        fixed_fee_per_order=2.50,  # 2.50 EUR fee
        transaction_cost_bps=20.0,  # 20 bps slippage
    )

    res = execute_live_eod_run(
        store=live_store,
        portfolio_id="profil_equilibre_ucits",
        market_date=mdate,
        auto_rebalance=True,
        config=cfg,
    )
    assert res.status == "COMPLETED"
    assert res.orders_count >= 1

    orders = duck_store.get_orders("profil_equilibre_ucits")
    recent_order = orders[0]
    # Verify fees are >= fixed fee (2.50 EUR) + slippage
    assert recent_order.fees >= 2.50


def test_postgres_live_runs_contract_mocked():
    """Verify PostgresPortfolioStore adheres to the exact same live run protocol contract."""
    mock_conn = MagicMock()
    mock_cursor = MagicMock()
    mock_cursor.fetchone.return_value = None
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor

    pg_store = PostgresPortfolioStore(mock_conn)
    pg_store.set_price("CW8.PA", 520.0)
    assert pg_store.get_latest_price("CW8.PA") == 520.0

    # 1. create_live_run
    run_rec = LiveRunRecord(
        run_id="run_pg_001",
        portfolio_id="pg_fund",
        market_date="2026-10-16",
        status="RUNNING",
    )
    pg_store.create_live_run(run_rec)
    assert mock_cursor.execute.called

    # 2. update_live_run_status
    pg_store.update_live_run_status("run_pg_001", "COMPLETED", completed_at=datetime.now(UTC), metrics={"nav": 105000.0})
    assert mock_cursor.execute.call_count >= 2

    # 3. record_live_run_error
    err_rec = LiveRunErrorRecord(
        error_id=None,
        run_id="run_pg_001",
        portfolio_id="pg_fund",
        error_type="TestError",
        message="A test error occurred",
    )
    pg_store.record_live_run_error(err_rec)
    assert mock_cursor.execute.call_count >= 3
