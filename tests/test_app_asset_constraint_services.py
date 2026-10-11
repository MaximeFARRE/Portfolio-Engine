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
            ],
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


def test_minimum_variance_sets_cash_to_zero_when_unconstrained(
    market_prices: None,
) -> None:
    response = TestClient(app).post(
        "/api/optimize",
        json={
            "strategy": "minimum_variance",
            "risk_free_rate": 0.03,
            "assets": [
                {"ticker": "SPY"},
                {"ticker": "TLT"},
                {"ticker": "CASH"},
            ],
        },
    )

    assert response.status_code == 200
    weights = response.json()["weights"]
    assert weights["CASH"] == pytest.approx(0.0)
    assert weights["SPY"] + weights["TLT"] == pytest.approx(1.0)
    assert weights["SPY"] > 0.0
    assert weights["TLT"] > 0.0


def test_minimum_variance_respects_cash_interval_limit(
    market_prices: None,
) -> None:
    response = TestClient(app).post(
        "/api/optimize",
        json={
            "strategy": "minimum_variance",
            "risk_free_rate": 0.03,
            "assets": [
                {"ticker": "SPY"},
                {"ticker": "TLT"},
                {"ticker": "CASH", "min_weight": 0.05, "max_weight": 0.10},
            ],
        },
    )

    assert response.status_code == 200
    weights = response.json()["weights"]
    assert 0.05 - 1e-6 <= weights["CASH"] <= 0.10 + 1e-6
    assert weights["CASH"] == pytest.approx(0.10)
    assert weights["SPY"] + weights["TLT"] == pytest.approx(0.90)


def test_minimum_variance_caps_cash_when_only_lower_bound_set(
    market_prices: None,
) -> None:
    response = TestClient(app).post(
        "/api/optimize",
        json={
            "strategy": "minimum_variance",
            "risk_free_rate": 0.03,
            "assets": [
                {"ticker": "SPY"},
                {"ticker": "TLT"},
                {"ticker": "CASH", "min_weight": 0.05},
            ],
        },
    )

    assert response.status_code == 200
    weights = response.json()["weights"]
    assert weights["CASH"] == pytest.approx(0.05)
    assert weights["SPY"] + weights["TLT"] == pytest.approx(0.95)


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
            ],
        },
    )

    assert response.status_code == 200
    assert response.json()["weights"] == {"SPY": 0.3, "TLT": 0.3, "CASH": 0.4}
    cash = next(
        row for row in response.json()["assets_breakdown"] if row["ticker"] == "CASH"
    )
    assert cash["risk_contribution"] == 0.0


def test_analysis_monitors_drift_against_its_target_weights(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    index = pd.date_range("2024-01-01", periods=8, freq="B")
    prices = pd.DataFrame(
        {
            "SPY": [100, 110, 125, 145, 170, 190, 220, 250],
            "TLT": [100, 100, 100, 100, 100, 100, 100, 100],
        },
        index=index,
    )
    monkeypatch.setattr(
        services,
        "load_aligned_market_and_total_return_prices",
        lambda *_: (prices, prices),
    )
    response = TestClient(app).post(
        "/api/analyze",
        json={
            "transaction_cost_bps": 0.0,
            "slippage_bps": 0.0,
            "assets": [
                {"ticker": "SPY", "target_weight": 0.5},
                {"ticker": "TLT", "target_weight": 0.5},
            ],
        },
    )

    assert response.status_code == 200
    alerts = response.json()["monitoring_alerts"]
    assert any(alert["rule"] == "ALLOCATION_DRIFT" for alert in alerts)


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


def test_kpis_apply_risk_free_rate_and_handle_undefined_ratios() -> None:
    index = pd.date_range("2024-01-01", periods=5, freq="B")
    variable_nav = pd.Series([100.0, 102.0, 101.0, 103.0, 102.5], index=index)

    zero_rate = services.compute_kpis(variable_nav, risk_free_rate=0.0)
    positive_rate = services.compute_kpis(variable_nav, risk_free_rate=0.05)
    flat = services.compute_kpis(pd.Series(100.0, index=index), risk_free_rate=0.0)

    assert positive_rate.sharpe_ratio < zero_rate.sharpe_ratio
    assert positive_rate.sortino_ratio < zero_rate.sortino_ratio
    assert flat.sharpe_ratio == 0.0
    assert flat.sortino_ratio == 0.0
    assert flat.calmar_ratio == 0.0


def test_black_litterman_view_updates_risky_estimates_but_not_cash() -> None:
    request = services.OptimizationRequest(
        strategy="maximum_sharpe",
        return_estimation="black_litterman",
        risk_free_rate=0.02,
        black_litterman_views=[
            {
                "ticker": "SPY",
                "expected_excess_return": 0.20,
                "confidence": 0.8,
            }
        ],
        assets=[
            {"ticker": "SPY"},
            {"ticker": "TLT"},
            {"ticker": "CASH"},
        ],
    )
    expected_returns = pd.Series({"SPY": 0.10, "TLT": 0.06, "CASH": 0.02})
    covariance = pd.DataFrame(
        [[0.04, 0.01, 0.0], [0.01, 0.03, 0.0], [0.0, 0.0, 0.0]],
        index=expected_returns.index,
        columns=expected_returns.index,
    )

    estimates, posterior_covariance = services._apply_return_estimation(
        request, expected_returns, covariance, request.risk_free_rate
    )

    assert estimates["SPY"] > estimates["TLT"]
    assert estimates["CASH"] == pytest.approx(request.risk_free_rate)
    assert posterior_covariance.loc["CASH"].eq(0.0).all()


def test_analysis_discloses_black_litterman_assumptions(market_prices: None) -> None:
    response = TestClient(app).post(
        "/api/analyze",
        json={
            "strategy": "maximum_sharpe",
            "return_estimation": "black_litterman",
            "risk_free_rate": 0.02,
            "assets": [{"ticker": "SPY"}, {"ticker": "TLT"}, {"ticker": "CASH"}],
        },
    )

    assert response.status_code == 200
    assumptions = response.json()["assumptions"]
    assert assumptions["return_estimation"] == "black_litterman"
    assert assumptions["black_litterman_risk_aversion"] == 2.5
    assert assumptions["black_litterman_tau"] == 0.05
