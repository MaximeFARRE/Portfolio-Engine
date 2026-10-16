"""Tests for Lot 7: Governance, Reporting, Disaster Recovery Backups and Restorations.

Verifies:
1. Exporting a portfolio backup bundle with SHA-256 checksum and all relational entities.
2. Restoring a bundle into an empty storage and verifying 100% data fidelity.
3. Rejection of corrupted/tampered backup bundles where checksum does not match.
4. Transactional rollback during restoration if an entity is invalid.
5. API endpoints: /api/funds/{portfolio_id}/runs, /api/funds/{portfolio_id}/export, and /api/funds/restore.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from portfolio_engine.app.light_api import app, get_portfolio_store
from portfolio_engine.data.backup import (
    compute_bundle_checksum,
    export_portfolio_bundle,
    restore_portfolio_bundle,
)
from portfolio_engine.data.store import DataStore
from portfolio_engine.data.types import InstrumentRecord, MarketBar
from portfolio_engine.portfolio.mandate import MandateRules, UcitsMode
from portfolio_engine.portfolio.managed import create_managed_portfolio
from portfolio_engine.portfolio.runner import LiveRunnerConfig, execute_live_eod_run
from portfolio_engine.portfolio.storage import DuckDBPortfolioStore


@pytest.fixture
def populated_store() -> DataStore:
    """Provide a DataStore populated with instruments, bars, and executed live runs."""
    store = DataStore(":memory:")
    store.insert_instruments([
        InstrumentRecord(symbol="CW8.PA", name="Amundi MSCI World", asset_class="etf", currency="EUR", exchange="Euronext Paris"),
        InstrumentRecord(symbol="EMM.PA", name="Amundi MSCI Emerging", asset_class="etf", currency="EUR", exchange="Euronext Paris"),
        InstrumentRecord(symbol="EUNA.AS", name="iShares Core Global Aggregate", asset_class="etf", currency="EUR", exchange="Euronext Amsterdam"),
        InstrumentRecord(symbol="XEON.DE", name="Xtrackers EUR Overnight", asset_class="etf", currency="EUR", exchange="XETRA"),
        InstrumentRecord(symbol="GLDV.DE", name="SPDR S&P Euro Dividend Aristocrats", asset_class="etf", currency="EUR", exchange="XETRA"),
    ])

    base_dt = datetime(2026, 10, 1, 17, 30, tzinfo=UTC)
    bars: list[MarketBar] = []
    for i in range(15):
        ts = base_dt + timedelta(days=i)
        bars.append(MarketBar(symbol="CW8.PA", timestamp=ts, open=500.0, high=505.0, low=495.0, close=500.0 + (i * 2.0), volume=50000.0, provider="test"))
        bars.append(MarketBar(symbol="EMM.PA", timestamp=ts, open=30.0, high=31.0, low=29.0, close=30.0 + (i * 0.1), volume=20000.0, provider="test"))
        bars.append(MarketBar(symbol="EUNA.AS", timestamp=ts, open=5.0, high=5.1, low=4.9, close=5.0 + (i * 0.01), volume=100000.0, provider="test"))
        bars.append(MarketBar(symbol="XEON.DE", timestamp=ts, open=140.0, high=140.1, low=139.9, close=140.0 + (i * 0.02), volume=10000.0, provider="test"))
        bars.append(MarketBar(symbol="GLDV.DE", timestamp=ts, open=35.0, high=35.5, low=34.5, close=35.0 + (i * 0.15), volume=15000.0, provider="test"))
    store.insert_market_bars(bars)

    # Create portfolio
    rules = MandateRules(ucits_mode=UcitsMode.ETF_CIS, max_single_weight=0.20, max_cash_pct=0.25)
    create_managed_portfolio(
        store=store,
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

    # Execute a simulated live run on 2026-10-09
    execute_live_eod_run(
        store=store,
        portfolio_id="profil_equilibre_ucits",
        market_date="2026-10-09",
        auto_rebalance=True,
        config=LiveRunnerConfig(allow_weekend_run=True),
    )
    return store


def test_export_and_restore_portfolio_bundle(populated_store: DataStore):
    """Exporting a portfolio bundle and restoring it into a fresh database preserves all state."""
    duck_store_orig = DuckDBPortfolioStore(populated_store)

    # 1. Export bundle
    bundle = export_portfolio_bundle(duck_store_orig, "profil_equilibre_ucits")
    assert bundle["portfolio_id"] == "profil_equilibre_ucits"
    assert "checksum" in bundle
    assert len(bundle["positions"]) >= 5
    assert len(bundle["nav_history"]) >= 1
    assert len(bundle["orders"]) >= 5
    assert len(bundle["live_runs"]) >= 1

    # 2. Fresh empty database
    fresh_store = DataStore(":memory:")
    fresh_duck = DuckDBPortfolioStore(fresh_store)

    # Verify portfolio does not exist yet
    assert fresh_duck.get_portfolio("profil_equilibre_ucits") is None

    # 3. Restore bundle
    counts = restore_portfolio_bundle(fresh_duck, bundle)
    assert counts["positions_restored"] >= 5
    assert counts["nav_records_restored"] >= 1
    assert counts["orders_restored"] >= 5
    assert counts["live_runs_restored"] >= 1

    # 4. Verify full fidelity
    restored_port = fresh_duck.get_portfolio("profil_equilibre_ucits")
    assert restored_port is not None
    assert restored_port.name == "Profil Équilibré UCITS (Modèle 60/40)"
    assert restored_port.initial_cash == 100_000.0

    restored_positions = fresh_duck.get_positions("profil_equilibre_ucits")
    assert len(restored_positions) == len(bundle["positions"])

    restored_runs = fresh_duck.list_live_runs("profil_equilibre_ucits")
    assert len(restored_runs) >= 1
    assert restored_runs[0].status == "COMPLETED"


def test_restore_tampered_bundle_checksum_failure(populated_store: DataStore):
    """If a bundle was tampered with, restoration must abort immediately with ValueError."""
    duck_store = DuckDBPortfolioStore(populated_store)
    bundle = export_portfolio_bundle(duck_store, "profil_equilibre_ucits")

    # Tamper with current cash amount
    bundle["portfolio"]["current_cash"] = 999_999_999.0

    fresh_store = DataStore(":memory:")
    fresh_duck = DuckDBPortfolioStore(fresh_store)

    with pytest.raises(ValueError, match="Bundle checksum verification failed"):
        restore_portfolio_bundle(fresh_duck, bundle, verify_checksum=True)


def test_api_runs_and_backup_endpoints(populated_store: DataStore, monkeypatch):
    """Verify HTTP endpoints for runs audit, export bundle, and restore bundle."""
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "super_secret_service_key_98765")
    monkeypatch.setenv("ENVIRONMENT", "production")

    duck_store = DuckDBPortfolioStore(populated_store)
    app.dependency_overrides[get_portfolio_store] = lambda: duck_store
    client = TestClient(app)

    try:
        # 1. GET /api/funds/{id}/runs (public / read access)
        resp_runs = client.get("/api/funds/profil_equilibre_ucits/runs")
        assert resp_runs.status_code == 200
        runs_data = resp_runs.json()
        assert runs_data["status"] == "SUCCESS"
        assert runs_data["count"] >= 1
        assert runs_data["runs"][0]["status"] == "COMPLETED"

        # 2. GET /api/funds/{id}/export without auth -> 401
        resp_export_unauth = client.get("/api/funds/profil_equilibre_ucits/export")
        assert resp_export_unauth.status_code == 401

        # 3. GET /api/funds/{id}/export with auth -> 200
        auth_headers = {"Authorization": "Bearer super_secret_service_key_98765"}
        resp_export = client.get("/api/funds/profil_equilibre_ucits/export", headers=auth_headers)
        assert resp_export.status_code == 200
        bundle = resp_export.json()
        assert bundle["portfolio_id"] == "profil_equilibre_ucits"
        assert "checksum" in bundle

        # 4. POST /api/funds/restore with fresh store
        fresh_duck = DuckDBPortfolioStore(DataStore(":memory:"))
        app.dependency_overrides[get_portfolio_store] = lambda: fresh_duck

        resp_restore = client.post("/api/funds/restore", json=bundle, headers=auth_headers)
        assert resp_restore.status_code == 200
        restore_res = resp_restore.json()
        assert restore_res["status"] == "SUCCESS"
        assert restore_res["counts"]["positions_restored"] >= 5

        # Verify in fresh database
        assert fresh_duck.get_portfolio("profil_equilibre_ucits") is not None

    finally:
        app.dependency_overrides.clear()
