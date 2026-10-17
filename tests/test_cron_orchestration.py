"""Tests for Lot 6: Cron Orchestration, Security and Recovery Procedures.

Verifies:
1. Rejection of unauthenticated cron requests (missing or invalid secret -> 401).
2. Acceptance of valid Bearer token and x-cron-secret headers (200).
3. Duplicate trigger prevention and idempotent execution (ALREADY_COMPLETED).
4. Refusal of force_retry on immutable COMPLETED runs (409 Conflict).
5. Authorized resumption and recovery of FAILED runs.
6. Detection of missing and unhealthy runs via /api/cron/check-missing-runs.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from portfolio_engine.app.light_api import app, get_portfolio_store
from portfolio_engine.data.store import DataStore
from portfolio_engine.data.types import InstrumentRecord, MarketBar
from portfolio_engine.portfolio.mandate import MandateRules, UcitsMode
from portfolio_engine.portfolio.managed import create_managed_portfolio
from portfolio_engine.portfolio.storage import DuckDBPortfolioStore, LiveRunRecord


@pytest.fixture
def cron_store() -> DataStore:
    """In-memory DataStore populated with baseline instruments and historical bars."""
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
    for i in range(20):
        ts = base_dt + timedelta(days=i)
        bars.append(MarketBar(symbol="CW8.PA", timestamp=ts, open=500.0, high=505.0, low=495.0, close=500.0 + (i * 2.0), volume=50000.0, provider="test"))
        bars.append(MarketBar(symbol="EMM.PA", timestamp=ts, open=30.0, high=31.0, low=29.0, close=30.0 + (i * 0.1), volume=20000.0, provider="test"))
        bars.append(MarketBar(symbol="EUNA.AS", timestamp=ts, open=5.0, high=5.1, low=4.9, close=5.0 + (i * 0.01), volume=100000.0, provider="test"))
        bars.append(MarketBar(symbol="XEON.DE", timestamp=ts, open=140.0, high=140.1, low=139.9, close=140.0 + (i * 0.02), volume=10000.0, provider="test"))
        bars.append(MarketBar(symbol="GLDV.DE", timestamp=ts, open=35.0, high=35.5, low=34.5, close=35.0 + (i * 0.15), volume=15000.0, provider="test"))
    store.insert_market_bars(bars)

    # Seed the pilot model portfolio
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
    return store


@pytest.fixture
def client(cron_store: DataStore, monkeypatch) -> TestClient:
    """TestClient wired with in-memory DuckDB store and configured CRON_SECRET."""
    monkeypatch.setenv("CRON_SECRET", "test_super_secret_cron_token_12345")
    monkeypatch.setenv("ENVIRONMENT", "production")  # Enforce production security checks

    duck_store = DuckDBPortfolioStore(cron_store)
    app.dependency_overrides[get_portfolio_store] = lambda: duck_store

    yield TestClient(app)

    app.dependency_overrides.clear()


def test_cron_rejection_without_secret(client: TestClient):
    """Requests to /api/cron/daily-runner without authentication must be rejected with 401."""
    # 1. No auth headers at all
    resp1 = client.post("/api/cron/daily-runner", json={"market_date": "2026-10-09"})
    assert resp1.status_code == 401
    assert "Unauthorized" in resp1.json()["detail"]

    # 2. Invalid Bearer token
    resp2 = client.post(
        "/api/cron/daily-runner",
        json={"market_date": "2026-10-09"},
        headers={"Authorization": "Bearer wrong_token_xyz"},
    )
    assert resp2.status_code == 401


def test_cron_acceptance_with_valid_bearer_and_x_secret(client: TestClient):
    """Requests with valid Bearer token or x-cron-secret header must succeed."""
    valid_secret = "test_super_secret_cron_token_12345"

    # 1. Valid Bearer Token
    resp_bearer = client.post(
        "/api/cron/daily-runner",
        json={"portfolio_id": "profil_equilibre_ucits", "market_date": "2026-10-09"},
        headers={"Authorization": f"Bearer {valid_secret}"},
    )
    assert resp_bearer.status_code == 200
    data = resp_bearer.json()
    assert data["status"] == "SUCCESS"
    assert data["caller"] == "vercel_cron"
    assert data["results"][0]["status"] == "COMPLETED"

    # 2. Second invocation with x-cron-secret header -> returns idempotent ALREADY_COMPLETED
    resp_custom = client.post(
        "/api/cron/daily-runner",
        json={"portfolio_id": "profil_equilibre_ucits", "market_date": "2026-10-09"},
        headers={"x-cron-secret": valid_secret},
    )
    assert resp_custom.status_code == 200
    data2 = resp_custom.json()
    assert data2["status"] == "SUCCESS"
    assert data2["caller"] == "custom_cron"
    assert data2["results"][0]["status"] == "ALREADY_COMPLETED"


def test_cron_get_method_vercel_native_invocation(client: TestClient):
    """Vercel Cron triggers endpoints strictly via HTTP GET with Authorization Bearer header."""
    valid_secret = "test_super_secret_cron_token_12345"
    mdate = "2026-10-09"

    # GET invocation with query parameters
    resp_get = client.get(
        f"/api/cron/daily-runner?portfolio_id=profil_equilibre_ucits&market_date={mdate}",
        headers={"Authorization": f"Bearer {valid_secret}"},
    )
    assert resp_get.status_code == 200
    data = resp_get.json()
    assert data["status"] == "SUCCESS"
    assert data["caller"] == "vercel_cron"
    assert data["portfolios_processed"] == 1
    assert data["results"][0]["status"] in ("COMPLETED", "ALREADY_COMPLETED")


def test_cron_refuse_force_retry_on_completed_run(client: TestClient):
    """Attempting to force retry a run that is already COMPLETED must be rejected with 409 Conflict."""
    valid_secret = "test_super_secret_cron_token_12345"
    mdate = "2026-10-09"

    # 1. Execute initial run to completion
    resp1 = client.post(
        "/api/cron/daily-runner",
        json={"portfolio_id": "profil_equilibre_ucits", "market_date": mdate},
        headers={"Authorization": f"Bearer {valid_secret}"},
    )
    assert resp1.status_code == 200

    # 2. Attempt force_retry: true on the same completed date
    resp_retry = client.post(
        "/api/cron/daily-runner",
        json={
            "portfolio_id": "profil_equilibre_ucits",
            "market_date": mdate,
            "force_retry": True,
        },
        headers={"Authorization": f"Bearer {valid_secret}"},
    )
    assert resp_retry.status_code == 409
    assert "already COMPLETED" in resp_retry.json()["detail"]


def test_cron_allow_retry_on_failed_run(client: TestClient, cron_store: DataStore):
    """A previously failed run can be retried and will transition to COMPLETED."""
    valid_secret = "test_super_secret_cron_token_12345"
    mdate = "2026-10-09"

    # Seed a FAILED run in storage
    duck_store = DuckDBPortfolioStore(cron_store)
    duck_store.create_live_run(
        LiveRunRecord(
            run_id="run_failed_to_resume_999",
            portfolio_id="profil_equilibre_ucits",
            market_date=mdate,
            status="FAILED",
        )
    )

    # Invoke daily-runner with force_retry: true
    resp = client.post(
        "/api/cron/daily-runner",
        json={
            "portfolio_id": "profil_equilibre_ucits",
            "market_date": mdate,
            "force_retry": True,
        },
        headers={"Authorization": f"Bearer {valid_secret}"},
    )
    assert resp.status_code == 200
    res_data = resp.json()["results"][0]
    assert res_data["status"] == "COMPLETED"
    assert res_data["run_id"] == "run_failed_to_resume_999"


def test_cron_check_missing_runs_diagnostic(client: TestClient, cron_store: DataStore):
    """Diagnostic endpoint detects completed, missing, and failed runs accurately."""
    valid_secret = "test_super_secret_cron_token_12345"
    mdate = "2026-10-09"

    # 1. Before any run on this date -> missing_portfolios contains profil_equilibre_ucits
    resp_missing = client.get(
        f"/api/cron/check-missing-runs?market_date={mdate}",
        headers={"Authorization": f"Bearer {valid_secret}"},
    )
    assert resp_missing.status_code == 200
    diag1 = resp_missing.json()
    assert diag1["healthy"] is False
    assert "profil_equilibre_ucits" in diag1["missing"]
    assert diag1["missing_count"] == 1
    assert diag1["completed_count"] == 0

    # 2. Run the pipeline
    client.post(
        "/api/cron/daily-runner",
        json={"portfolio_id": "profil_equilibre_ucits", "market_date": mdate},
        headers={"Authorization": f"Bearer {valid_secret}"},
    )

    # 3. After run completion -> healthy is True, missing is empty
    resp_healthy = client.get(
        f"/api/cron/check-missing-runs?market_date={mdate}",
        headers={"Authorization": f"Bearer {valid_secret}"},
    )
    assert resp_healthy.status_code == 200
    diag2 = resp_healthy.json()
    assert diag2["healthy"] is True
    assert diag2["completed_count"] == 1
    assert "profil_equilibre_ucits" in diag2["completed"]
    assert len(diag2["missing"]) == 0
    assert len(diag2["failed"]) == 0
