"""Boundary tests while constrained optimization and Cash accounting are staged."""

from __future__ import annotations

from fastapi.testclient import TestClient

from portfolio_engine.app.api import app


def test_optimize_rejects_bounds_until_constraint_engine_is_connected() -> None:
    response = TestClient(app).post(
        "/api/optimize",
        json={
            "assets": [
                {"ticker": "SPY", "max_weight": 0.7},
                {"ticker": "TLT", "max_weight": 0.8},
            ]
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "asset weight bounds require constrained optimization"
    )


def test_analysis_rejects_cash_until_accounting_is_connected() -> None:
    response = TestClient(app).post(
        "/api/analyze",
        json={
            "assets": [
                {"ticker": "SPY"},
                {"ticker": "TLT"},
                {"ticker": "CASH"},
            ]
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "CASH requires cash-aware portfolio accounting"
    )


def test_simulation_rejects_fixed_weights_outside_asset_bounds() -> None:
    response = TestClient(app).post(
        "/api/validation-simulation",
        json={
            "assets": [
                {"ticker": "SPY", "min_weight": 0.5},
                {"ticker": "TLT"},
            ],
            "weights": {"SPY": 0.4, "TLT": 0.6},
        },
    )

    assert response.status_code == 422
    assert "weights must respect asset weight bounds" in response.text
