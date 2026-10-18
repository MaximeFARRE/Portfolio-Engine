"""Tests for the lightweight Vercel cloud API (security, decoupling, and SPA delivery)."""

from __future__ import annotations

import os
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from portfolio_engine.app.light_api import app, get_portfolio_store
from portfolio_engine.data.store import DataStore
from portfolio_engine.portfolio.storage import DuckDBPortfolioStore


@pytest.fixture
def client() -> TestClient:
    storage = DuckDBPortfolioStore(DataStore(":memory:"))
    app.dependency_overrides[get_portfolio_store] = lambda: storage
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_static_spa_files_ready_for_vercel_cdn() -> None:
    """Verify that index.html, app.css, and app.js exist in public/ for static CDN serving."""
    public_dir = Path(__file__).resolve().parent.parent / "public"
    assert (public_dir / "index.html").exists()
    assert (public_dir / "css" / "app.css").exists()
    assert (public_dir / "js" / "app.js").exists()

    html_content = (public_dir / "index.html").read_text(encoding="utf-8")
    assert "Portfolio Engine" in html_content
    assert "css/app.css" in html_content
    assert "js/app.js" in html_content


def test_health_check_cloud_mode(client: TestClient) -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["cloud_mode"] is True
    assert data["engine"] == "Portfolio-Engine-Cloud"


def test_production_storage_requires_database_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Production must not silently fall back to ephemeral DuckDB storage."""
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_DB_URL", raising=False)

    with pytest.raises(HTTPException) as exc_info:
        get_portfolio_store()

    assert exc_info.value.status_code == 503


def test_production_storage_connection_failure_is_not_ephemeral(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A cloud database outage must fail closed instead of losing writes locally."""
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql://invalid")

    with (
        patch(
            "portfolio_engine.app.light_api.PostgresPortfolioStore",
            side_effect=RuntimeError("connection failed"),
        ),
        pytest.raises(HTTPException) as exc_info,
    ):
        get_portfolio_store()

    assert exc_info.value.status_code == 503


def test_notification_private_data_requires_authentication(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Recipient emails and delivery logs must not be publicly enumerable."""
    monkeypatch.setenv("ENVIRONMENT", "production")

    assert client.get("/api/notifications/recipients").status_code == 401
    assert client.get("/api/notifications/deliveries").status_code == 401


def test_catalogue_endpoints(client: TestClient) -> None:
    r_assets = client.get("/api/assets")
    assert r_assets.status_code == 200
    assert len(r_assets.json()) > 0

    r_presets = client.get("/api/presets")
    assert r_presets.status_code == 200
    assert len(r_presets.json()) > 0


def test_cloud_macro_endpoints_use_lightweight_fred_reader(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Macro dashboards must remain available without local research packages."""
    points = [
        (date(2025, 1, 1) + timedelta(days=31 * index), 2.0 + index / 10)
        for index in range(14)
    ]

    def fake_fred(series_id: str) -> list[tuple[date, float]]:
        if series_id == "VIXCLS":
            return [(observed, 18.0 + index / 10) for index, (observed, _) in enumerate(points)]
        if series_id == "T10Y2Y":
            return [(observed, 0.5) for observed, _ in points]
        return points

    monkeypatch.setattr("portfolio_engine.app.light_api.fetch_fred_series", fake_fred)

    macro = client.get("/api/macro-regimes")
    assert macro.status_code == 200
    assert macro.json()["data_status"] == "available"
    assert macro.json()["active_quadrant"] != "unavailable"

    vix = client.get("/api/vix-history?period=1Y")
    assert vix.status_code == 200
    assert vix.json()["current_value"] is not None

    curve = client.get("/api/yield-curve-history?period=1Y")
    assert curve.status_code == 200
    assert curve.json()["current_t10y2y"] == 0.5

    monetary = client.get("/api/monetary-policy-history?period=1Y")
    assert monetary.status_code == 200
    assert monetary.json()["current_fedfunds"] is not None


def test_cloud_macro_refresh_preserves_pit_safety(client: TestClient) -> None:
    response = client.post("/api/macro-regimes/refresh?start_year=1960")
    assert response.status_code == 200
    assert response.json()["status"] == "REQUIRES_EXPLICIT_VINTAGES"


def test_mcp_invoke_strictly_blocked_on_cloud(client: TestClient) -> None:
    """Verify that MCP administration tools cannot be triggered on Vercel."""
    resp = client.post("/api/mcp/invoke", json={"tool_name": "list_instruments"})
    assert resp.status_code == 403
    assert "restreinte au serveur local" in resp.json()["detail"]


def test_heavy_research_endpoints_blocked_on_cloud(client: TestClient) -> None:
    """Verify that heavy compute routes return 501 directing users to local Mac."""
    routes = [
        "/api/optimize",
        "/api/optimization-lab",
        "/api/validation-simulation",
        "/api/analyze",
        "/api/backtest",
        "/api/tearsheet",
        "/api/research/tournament",
        "/api/hub/compare",
        "/api/correlation",
    ]
    for r in routes:
        resp = client.post(r, json={})
        assert resp.status_code == 501
        assert "moteur local Mac" in resp.json()["detail"]


def test_unauthenticated_live_write_access_forbidden(client: TestClient) -> None:
    """Mutating live portfolio operations must be refused without valid authorization."""
    unauthorized_calls = [
        client.post("/api/funds", json={"name": "Illegal Fund"}),
        client.post("/api/funds/bootstrap-demo"),
        client.post("/api/funds/port_1/rebalance", json={"target_weights": {"SPY": 1.0}, "rationale": "Valid rationale 123"}),
        client.post("/api/funds/port_1/orders", json={"symbol": "SPY", "side": "BUY", "amount": 1000.0, "rationale": "Valid rationale 123"}),
        client.post("/api/funds/port_1/cash", json={"amount": 5000.0, "rationale": "Valid rationale 123"}),
        client.post("/api/funds/port_1/fixing", json={}),
        client.post("/api/funds/eod-pipeline", json={}),
    ]
    for resp in unauthorized_calls:
        assert resp.status_code == 401
        assert "Accès refusé" in resp.json()["detail"]


def test_arbitrary_long_bearer_token_is_rejected(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Token length alone must never grant access to mutating operations."""
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_ANON_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)

    response = client.post(
        "/api/funds/bootstrap-demo",
        headers={"Authorization": f"Bearer {'x' * 128}"},
    )

    assert response.status_code == 401


def test_verified_supabase_user_token_is_authorized(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A token confirmed by the Supabase Auth user endpoint grants access."""
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "public-anon-key")
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)

    with patch("portfolio_engine.app.light_api.httpx.get") as get_user:
        get_user.return_value.status_code = 200
        get_user.return_value.json.return_value = {"id": "user-123"}
        response = client.post(
            "/api/funds/bootstrap-demo",
            headers={"Authorization": "Bearer signed-user-access-token"},
        )

    assert response.status_code == 200
    get_user.assert_called_once_with(
        "https://example.supabase.co/auth/v1/user",
        headers={
            "Authorization": "Bearer signed-user-access-token",
            "apikey": "public-anon-key",
        },
        timeout=5.0,
    )


def test_cron_secret_authorized_live_runner(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Valid CRON_SECRET permits execution of the automated pipeline."""
    monkeypatch.setenv("CRON_SECRET", "super_secret_cron_token_123")
    monkeypatch.setenv("ENVIRONMENT", "production")

    # Call with valid X-Cron-Secret
    resp = client.post(
        "/api/funds/eod-pipeline",
        headers={"X-Cron-Secret": "super_secret_cron_token_123"},
        json={"auto_rebalance": False, "archive_factsheets": False},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "SUCCESS"
    assert "report" in data


def test_bearer_token_authorized_rebalance(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Valid Bearer token authorizes authenticated manager operations."""
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "valid_service_role_secret_key_456")

    # 1. First create demo fund using test store
    ds = DataStore(":memory:")
    storage = DuckDBPortfolioStore(ds)
    monkeypatch.setattr("portfolio_engine.app.light_api.get_portfolio_store", lambda: storage)

    create_resp = client.post(
        "/api/funds",
        headers={"Authorization": "Bearer valid_service_role_secret_key_456"},
        json={
            "portfolio_id": "port_auth_test",
            "name": "Auth Test Fund",
            "strategy_type": "semi_active",
            "initial_cash": 100_000.0,
            "target_weights": {"SPY": 0.20, "QQQ": 0.20, "EZU": 0.20, "EWJ": 0.20, "GLD": 0.20},
            "execute_initial_allocation": False,
        },
    )
    assert create_resp.status_code == 200

    # 2. Rebalance with rationale (still compliant)
    rebal_resp = client.post(
        "/api/funds/port_auth_test/rebalance",
        headers={"Authorization": "Bearer valid_service_role_secret_key_456"},
        json={
            "target_weights": {"SPY": 0.20, "QQQ": 0.20, "EZU": 0.20, "EWJ": 0.20, "GLD": 0.20},
            "rationale": "Tactical tilt toward US Large Caps due to growth momentum.",
        },
    )
    assert rebal_resp.status_code == 200
    assert rebal_resp.json()["status"] == "SUCCESS"

    # 3. Reading fund status requires no token (public display)
    status_resp = client.get("/api/funds/port_auth_test/status")
    assert status_resp.status_code == 200
    assert status_resp.json()["portfolio_id"] == "port_auth_test"


def test_bootstrap_demo_funds(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Validate that /api/funds/bootstrap-demo initializes demonstrator funds."""
    ds = DataStore(":memory:")
    storage = DuckDBPortfolioStore(ds)
    monkeypatch.setattr("portfolio_engine.app.light_api.get_portfolio_store", lambda: storage)

    # First call: creates the funds
    monkeypatch.setenv("DEV_MODE", "1")
    resp1 = client.post("/api/funds/bootstrap-demo")
    assert resp1.status_code == 200
    data1 = resp1.json()
    assert data1["status"] == "SUCCESS"
    assert "profil_equilibre_ucits" in data1["created"]
    assert "profil_offensif_ucits" in data1["created"]

    # Second call: idempotent, no new funds created
    resp2 = client.post("/api/funds/bootstrap-demo")
    assert resp2.status_code == 200
    assert resp2.json()["created"] == []


def test_heavy_research_routes_return_501(client: TestClient) -> None:
    """Verify that heavy research and optimization laboratory routes return HTTP 501 on serverless."""
    for path in [
        "/api/optimize",
        "/api/optimization-lab",
        "/api/validation-simulation",
        "/api/analyze",
        "/api/backtest",
        "/api/tearsheet",
        "/api/research/tournament",
        "/api/research/experiments",
        "/api/research/experiments/exp_123",
        "/api/research/reveal-holdout",
        "/api/research/promote",
    ]:
        if path.startswith("/api/research/experiments"):
            resp = client.get(path)
        else:
            resp = client.post(path)
        assert resp.status_code == 501, f"Expected 501 for {path}, got {resp.status_code}"
        assert "calculs intensifs" in resp.json()["detail"].lower()


def test_notification_routes(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test notification, rules catalogue, recipient, schedule, and test email REST endpoints."""
    monkeypatch.setenv(
        "SUPABASE_SERVICE_ROLE_KEY", "valid_service_role_secret_key_456"
    )
    auth_headers = {"Authorization": "Bearer valid_service_role_secret_key_456"}

    # 1. Seed default rules
    res_seed = client.post("/api/notifications/rules/seed-defaults", headers=auth_headers)
    assert res_seed.status_code == 200
    assert res_seed.json()["status"] == "SUCCESS"
    assert len(res_seed.json()["rules"]) >= 8

    # 2. List rules
    res_rules = client.get("/api/notifications/rules")
    assert res_rules.status_code == 200
    assert res_rules.json()["count"] >= 8

    # 3. Create rule
    res_cr = client.post(
        "/api/notifications/rules",
        json={
            "rule_id": "rule_test_rest",
            "name": "Test Rest Rule",
            "indicator": "vix",
            "operator": "cross_above",
            "threshold": 35.0,
            "rearm_threshold": 30.0,
            "severity": "critical",
        },
        headers=auth_headers,
    )
    assert res_cr.status_code == 200
    assert res_cr.json()["rule"]["rule_id"] == "rule_test_rest"

    # 4. Delete rule
    res_del_r = client.delete("/api/notifications/rules/rule_test_rest", headers=auth_headers)
    assert res_del_r.status_code == 200
    assert res_del_r.json()["deleted"] is True

    # 5. Add recipient
    res_rec = client.post(
        "/api/notifications/recipients",
        json={
            "recipient_id": "rec_api_test",
            "email": "investor@familyoffice.fr",
            "name": "Family Office",
            "is_active": True,
        },
        headers=auth_headers,
    )
    assert res_rec.status_code == 200
    assert res_rec.json()["recipient"]["email"] == "investor@familyoffice.fr"

    # 6. List recipients
    res_list_rec = client.get(
        "/api/notifications/recipients", headers=auth_headers
    )
    assert res_list_rec.status_code == 200
    assert res_list_rec.json()["count"] >= 1

    # 7. Configure schedule
    res_sched = client.post(
        "/api/notifications/schedules",
        json={
            "schedule_id": "sched_morning_api",
            "report_type": "morning_briefing",
            "local_time": "06:00",
            "timezone": "Europe/Paris",
            "active_days": [0, 1, 2, 3, 4],
            "is_active": True,
        },
        headers=auth_headers,
    )
    assert res_sched.status_code == 200
    assert res_sched.json()["schedule"]["local_time"] == "06:00"

    # 8. List schedules
    res_list_s = client.get("/api/notifications/schedules")
    assert res_list_s.status_code == 200
    assert res_list_s.json()["count"] >= 1

    # 9. Test notification email
    res_test = client.post(
        "/api/notifications/test",
        json={
            "target_email": "investor@familyoffice.fr",
            "report_type": "morning_briefing",
        },
        headers=auth_headers,
    )
    assert res_test.status_code == 200
    assert res_test.json()["status"] == "SUCCESS"

    # 10. Preview report
    res_prev_m = client.get("/api/notifications/preview?report_type=morning_briefing")
    assert res_prev_m.status_code == 200
    assert "Briefing" in res_prev_m.json()["subject"]
    assert "<html" in res_prev_m.json()["html"].lower()

    res_prev_e = client.get("/api/notifications/preview?report_type=evening_eod")
    assert res_prev_e.status_code == 200
    assert "EOD" in res_prev_e.json()["subject"]
    assert "<html" in res_prev_e.json()["html"].lower()

    # 11. Delete recipient
    res_del_rec = client.delete("/api/notifications/recipients/rec_api_test", headers=auth_headers)
    assert res_del_rec.status_code == 200
    assert res_del_rec.json()["deleted"] is True
