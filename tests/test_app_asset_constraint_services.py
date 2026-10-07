"""Service tests for constrained optimization and staged Cash accounting."""

from __future__ import annotations

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from portfolio_engine.app import services
from portfolio_engine.app.api import app


@pytest.fixture
def market_prices(monkeypatch: pytest.MonkeyPatch) -> None:
    index = pd.date_range("2024-01-01", periods=8, freq="B")
    prices = pd.DataFrame(
        {
            "SPY": [100, 102, 101, 104, 103, 106, 105, 108],
            "TLT": [100, 100.5, 101, 101.5, 102, 102.5, 103, 103.5],
        },
        index=index,
    )
    monkeypatch.setattr(
        services,
        "load_aligned_prices",
        lambda tickers, _start, _end: prices[tickers],
    )
    monkeypatch.setattr(
        services,
        "load_aligned_market_and_total_return_prices",
        lambda tickers, _start, _end: (prices[tickers], prices[tickers]),
    )


def test_optimize_applies_asset_bounds(market_prices: None) -> None:
    response = TestClient(app).post(
        "/api/optimize",
        json={
            "strategy": "minimum_variance",
            "assets": [
                {"ticker": "SPY", "min_weight": 0.7},
                {"ticker": "TLT", "max_weight": 0.3},
            ]
        },
    )

    assert response.status_code == 200
    assert response.json()["weights"] == pytest.approx({"SPY": 0.7, "TLT": 0.3})


def test_minimum_variance_treats_cash_as_zero_volatility(market_prices: None) -> None:
    response = TestClient(app).post(
        "/api/optimize",
        json={
            "strategy": "minimum_variance",
            "risk_free_rate": 0.03,
            "assets": [
                {"ticker": "SPY"},
                {"ticker": "TLT"},
                {"ticker": "CASH", "max_weight": 0.4},
            ],
        },
    )

    assert response.status_code == 200
    assert response.json()["weights"]["CASH"] == pytest.approx(0.4)


def test_risk_parity_requires_cash_to_be_fixed(market_prices: None) -> None:
    response = TestClient(app).post(
        "/api/optimize",
        json={
            "strategy": "equal_risk_contribution",
            "assets": [
                {"ticker": "SPY"},
                {"ticker": "TLT"},
                {"ticker": "CASH"},
            ],
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "equal_risk_contribution requires Cash to have a fixed weight"
    )


def test_analysis_accounts_for_explicit_cash_target(market_prices: None) -> None:
    response = TestClient(app).post(
        "/api/analyze",
        json={
            "risk_free_rate": 0.03,
            "transaction_cost_bps": 0.0,
            "slippage_bps": 0.0,
            "assets": [
                {"ticker": "SPY", "target_weight": 0.3},
                {"ticker": "TLT", "target_weight": 0.3},
                {"ticker": "CASH", "target_weight": 0.4},
            ]
        },
    )

    assert response.status_code == 200
    assert response.json()["weights"] == {"SPY": 0.3, "TLT": 0.3, "CASH": 0.4}
    cash = next(
        row for row in response.json()["assets_breakdown"] if row["ticker"] == "CASH"
    )
    assert cash["risk_contribution"] == 0.0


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
