"""Tests for the Portfolio Engine Studio application API and service layer."""

from __future__ import annotations

from datetime import UTC, date, datetime

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from portfolio_engine.app.api import app
from portfolio_engine.app.services import (
    _derive_euro_aaa_yield_curve_slope,
    compute_macro_regimes,
    get_market_indicators_service,
    get_monetary_policy_history_service,
)
from portfolio_engine.data import DataStore, MacroPoint, MarketBar


@pytest.fixture(autouse=True)
def disable_macro_downloads(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep endpoint tests independent of external macro providers."""
    monkeypatch.setattr(DataStore, "ensure_macro_series", lambda *args, **kwargs: None)


@pytest.fixture
def mock_aligned_prices(monkeypatch: pytest.MonkeyPatch) -> pd.DataFrame:
    """Provide deterministic mock prices across SPY, TLT, GLD, IEF, DBC."""
    dates = pd.date_range("2020-01-01", periods=120, freq="B")
    np.random.seed(42)
    spy_ret = 0.0005 + 0.01 * np.random.randn(len(dates))
    tlt_ret = 0.0002 + 0.008 * np.random.randn(len(dates))
    gld_ret = 0.0003 + 0.009 * np.random.randn(len(dates))
    ief_ret = 0.0001 + 0.004 * np.random.randn(len(dates))
    dbc_ret = 0.0002 + 0.012 * np.random.randn(len(dates))

    spy_p = 300.0 * np.cumprod(1.0 + spy_ret)
    tlt_p = 140.0 * np.cumprod(1.0 + tlt_ret)
    gld_p = 150.0 * np.cumprod(1.0 + gld_ret)
    ief_p = 110.0 * np.cumprod(1.0 + ief_ret)
    dbc_p = 20.0 * np.cumprod(1.0 + dbc_ret)

    df = pd.DataFrame(
        {
            "SPY": spy_p,
            "TLT": tlt_p,
            "GLD": gld_p,
            "IEF": ief_p,
            "DBC": dbc_p,
        },
        index=dates,
    )

    def fake_load_price(
        ticker: str, start_date: str, end_date: str
    ) -> pd.Series[float]:
        return df[ticker]

    monkeypatch.setattr(
        "portfolio_engine.app.services.load_yahoo_adjusted_close",
        fake_load_price,
    )
    monkeypatch.setattr(
        "portfolio_engine.app.services.load_yahoo_close",
        fake_load_price,
    )
    return df


def test_health_check_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "version" in data


def test_market_indicators_service_imports_canonical_indexes_and_vix(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = DataStore(":memory:")
    dates = pd.date_range(end=date.today(), periods=800, freq="B", tz="UTC")
    bars: list[MarketBar] = []
    vix_points: list[MacroPoint] = []
    bce_points: list[MacroPoint] = []
    for position, timestamp in enumerate(dates):
        spy = 400.0 + position
        world = 100.0 + position * 0.25
        bars.extend([
            MarketBar("^GSPC", timestamp.to_pydatetime(), spy, spy, spy, spy, 1_000.0, "test"),
            MarketBar("MSCI:990100:NETR", timestamp.to_pydatetime(), world, world, world, world, 1_000.0, "test"),
        ])
        vix_points.append(MacroPoint("VIX", timestamp.date(), timestamp.to_pydatetime(), 15.0 + position % 20, "cboe"))
        vix_points.extend([
            MacroPoint("VIX3M", timestamp.date(), timestamp.to_pydatetime(), 18.0 + position % 20, "cboe"),
            MacroPoint("VIX9D", timestamp.date(), timestamp.to_pydatetime(), 16.0 + position % 20, "cboe"),
            MacroPoint("VVIX", timestamp.date(), timestamp.to_pydatetime(), 90.0 + position % 20, "cboe"),
        ])
        bce_points.extend([
            MacroPoint("EURUSD", timestamp.date(), timestamp.to_pydatetime(), 1.05 + position * 0.0001, "ecb"),
            MacroPoint("ESTR", timestamp.date(), timestamp.to_pydatetime(), 2.0 + position * 0.001, "ecb"),
            MacroPoint("ECB_EUR_YC_2Y", timestamp.date(), timestamp.to_pydatetime(), 2.0 + position * 0.0005, "ecb"),
            MacroPoint("ECB_EUR_YC_10Y", timestamp.date(), timestamp.to_pydatetime(), 3.0 + position * 0.0007, "ecb"),
        ])
    store.insert_market_bars(bars)
    store.insert_macro_series(vix_points)
    store.insert_macro_series(bce_points)
    monkeypatch.setattr(store, "ensure_market_data", lambda *args, **kwargs: None)
    monkeypatch.setattr(store, "ensure_macro_series", lambda *args, **kwargs: None)

    response = get_market_indicators_service(data_store=store)

    assert response["status"] == "available"
    summary = {section["id"]: section for section in response["summary"]}
    assert set(summary) == {"world_equity", "leverage_context", "fixed_income_context"}
    assert [item["key"] for item in summary["world_equity"]["metrics"]] == [
        "distance_sma_200d",
        "sma_200_slope_60d",
        "momentum_12_1m",
        "drawdown_252d",
        "realized_volatility_20d",
    ]
    assert summary["leverage_context"]["status"] == "research_only"
    assert "ETF x2" in summary["leverage_context"]["description"]
    assert response["details"]["groups"] == response["groups"]
    assert response["groups"][0]["status"] == "research_only"
    groups = {group["id"]: group for group in response["groups"]}
    price_metrics = groups["price"]["metrics"]
    assert len(price_metrics) == 25
    assert {item["key"] for item in price_metrics} >= {
        "return_1d",
        "sma_200d",
        "rsi_14d",
        "zscore_120d",
        "drawdown_252d",
    }
    assert "relative_momentum_world_252d" not in {
        item["key"] for item in price_metrics
    }
    return_252d = next(item for item in price_metrics if item["key"] == "return_252d")
    assert return_252d["value"] == pytest.approx((299.75 / 236.75) - 1.0)
    assert "MSCI World USD Net Total Return" in return_252d["note"]
    assert return_252d["zone"] is None
    assert next(item for item in price_metrics if item["key"] == "rsi_14d")["zone"] == {
        "id": "overbought",
        "label": "Surachat (>70)",
        "description": "RSI Wilder en zone haute.",
        "tone": "caution",
    }
    assert {item["key"] for item in groups["volatility"]["metrics"]} == {
        "vix",
        "vix_percentile_252d",
        "vix_percentile_756d",
        "vix_to_sp500_rv20",
    }
    assert next(item for item in groups["volatility"]["metrics"] if item["key"] == "vix")["zone"]["id"] == "extreme_stress"
    assert len(groups["price_p1_trend"]["metrics"]) == 12
    assert len(groups["price_p1_risk"]["metrics"]) == 7
    assert groups["price_p1_ohlc"]["metrics"] == []
    assert "pas des OHLC" in groups["price_p1_ohlc"]["empty_reason"]
    assert {item["key"] for item in groups["cboe_curve"]["metrics"]} == {
        "vix3m",
        "vix9d",
        "vvix",
        "vix9d_to_vix",
        "vix_to_vix3m",
    }
    assert len(groups["fx"]["metrics"]) == 9
    assert len(groups["estr"]["metrics"]) == 4
    assert len(groups["euro_curve"]["metrics"]) == 12


def test_studio_identifies_results_as_in_sample_analysis() -> None:
    client = TestClient(app)
    response = client.get("/")

    assert response.status_code == 200
    assert "IN-SAMPLE · pas un backtest OOS" in response.text
    assert "Analyser le portefeuille" in response.text
    assert "Optimiser & Backtester" not in response.text
    assert "Évaluation Hors Échantillon (OOS)" in response.text
    assert 'value="2020-01-01"' in response.text
    assert 'data-years="5"' in response.text
    assert 'id="slippage-input"' in response.text
    assert 'id="risk-free-input"' in response.text
    assert 'id="preset-select"' in response.text
    assert 'id="construction-mode-control"' in response.text
    assert 'id="asset-table-body"' in response.text
    assert 'data-analysis-state="empty"' in response.text
    assert "Actifs et règles de poids" in response.text
    assert 'class="studio-subnav"' not in response.text
    assert "2020-01-01 ➔ 2025-01-01" in response.text
    assert "ALFRED requis pour le PIT" in response.text
    assert "millésimes ALFRED explicites" in response.text

    script_response = client.get("/js/app.js")
    assert "REQUIRES_EXPLICIT_VINTAGES" in script_response.text
    assert "Attribution historique indisponible" in script_response.text


def test_studio_has_shared_visibility_and_accessible_status_styles() -> None:
    client = TestClient(app)
    response = client.get("/css/app.css")

    assert response.status_code == 200
    assert ".hidden" in response.text
    assert "display: none !important" in response.text
    assert ".analysis-error" in response.text
    assert ":focus-visible" in response.text

    index_response = client.get("/")
    assert 'id="view-assets" class="view-panel hidden"' not in index_response.text

    script_response = client.get("/js/app.js")
    assert script_response.status_code == 200
    assert "assets: this.assetPayload" in script_response.text
    assert "Black-Litterman : prior d’équilibre équipondéré" in script_response.text
    assert "downloadTearsheet('markdown')" in script_response.text
    assert "downloadTearsheet('json')" in script_response.text
    assert "renderAnnualReturnsTable(data.annual_returns)" in script_response.text

    assert 'id="annual-returns-table"' in index_response.text
    assert 'id="allocation-table"' in index_response.text
    assert 'id="expert-deepdive"' in index_response.text
    assert 'id="expert-optimization"' in index_response.text
    assert 'id="expert-robustness"' in index_response.text
    assert "analysis-expert-section:not([open])" in response.text


def test_market_indicator_view_exposes_all_metrics_with_readable_styles() -> None:
    client = TestClient(app)

    index = client.get("/").text
    script = client.get("/js/app.js").text
    stylesheet = client.get("/css/app.css").text

    assert 'id="market-summary"' in index
    assert 'id="market-details-title"' in index
    assert "data.summary || []" in script
    assert "market-research-section" in script
    assert "market-metric-grid" in script
    assert "payload?.detail" in script
    assert "market-error-state" in script
    assert "controller.abort(), 45_000" in script
    assert "['%', '% annualisé']" in script
    assert "market-zone-${item.zone.tone}" in script
    assert 'class="market-metric-value ${valueTone(item)}"' in script
    assert "market-loading-state" in script
    assert ".market-metric-value" in stylesheet
    assert "color: var(--text-primary);" in stylesheet
    assert ".market-meter" in stylesheet
    assert ".market-zone" in stylesheet
    assert ".market-research-summary" in stylesheet
    assert ".market-error-state" in stylesheet
    assert ".market-loading-state" in stylesheet


def test_presets_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/api/presets")
    assert response.status_code == 200
    presets = response.json()
    assert len(presets) >= 4
    preset_ids = [p["id"] for p in presets]
    assert "all_weather" in preset_ids
    assert "classic_60_40" in preset_ids
    classic_60_40 = next(p for p in presets if p["id"] == "classic_60_40")
    assert classic_60_40["custom_weights"] == {"SPY": 0.6, "TLT": 0.4}


def test_assets_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/api/assets")
    assert response.status_code == 200
    assets = response.json()
    assert len(assets) >= 15
    spy = next(a for a in assets if a["ticker"] == "SPY")
    assert spy["name"] == "SPDR S&P 500 ETF Trust"
    assert "Actions" in spy["asset_class"]
    cash = next(a for a in assets if a["ticker"] == "CASH")
    assert cash == {
        "ticker": "CASH",
        "name": "Liquidités (devise du portefeuille)",
        "asset_class": "Liquidités",
    }


def test_optimize_service_and_endpoint(mock_aligned_prices: pd.DataFrame) -> None:
    client = TestClient(app)

    strategies = [
        "equal_weight",
        "minimum_variance",
        "equal_risk_contribution",
        "maximum_diversification",
        "maximum_sharpe",
        "hierarchical_risk_parity",
        "minimum_cvar",
        "mean_variance",
    ]

    for strat in strategies:
        req_payload = {
            "tickers": ["SPY", "TLT", "GLD"],
            "strategy": strat,
            "start_date": "2020-01-01",
            "end_date": "2020-06-01",
        }
        response = client.post("/api/optimize", json=req_payload)
        assert response.status_code == 200, (
            f"Strategy {strat} failed with {response.text}"
        )
        data = response.json()
        assert data["strategy"] == strat
        assert len(data["weights"]) == 3
        total_w = sum(data["weights"].values())
        assert pytest.approx(total_w, abs=1e-4) == 1.0
        assert len(data["assets_breakdown"]) == 3


def test_analysis_service_and_endpoint(mock_aligned_prices: pd.DataFrame) -> None:
    client = TestClient(app)
    payload = {
        "tickers": ["SPY", "TLT", "GLD"],
        "strategy": "equal_risk_contribution",
        "benchmark": "SPY",
        "start_date": "2020-01-01",
        "end_date": "2020-06-01",
        "initial_capital": 10000.0,
        "rebalance_frequency": "monthly",
        "transaction_cost_bps": 5.0,
        "slippage_bps": 2.0,
        "risk_free_rate": 0.015,
    }

    response = client.post("/api/analyze", json=payload)
    assert response.status_code == 200
    res = response.json()

    assert "kpis" in res
    assert "cagr" in res["kpis"]
    assert "sharpe_ratio" in res["kpis"]
    assert "max_drawdown" in res["kpis"]
    assert len(res["timeseries"]) > 0
    assert "assets_breakdown" in res
    assert "stress_scenarios" in res
    assert "monitoring_alerts" in res
    assert "monthly_returns" in res
    assert res["assumptions"] == {
        "transaction_cost_bps": 5.0,
        "buy_cost_bps": None,
        "sell_cost_bps": None,
        "fixed_buy_cost": 0.0,
        "fixed_sell_cost": 0.0,
        "slippage_bps": 2.0,
        "risk_free_rate": 0.015,
        "rebalance_frequency": "monthly",
        "periods_per_year": 252.0,
        "return_estimation": "historical",
        "black_litterman_risk_aversion": None,
        "black_litterman_tau": None,
        "black_litterman_view_count": 0,
    }
    assert res["trading_summary"]["fill_count"] > 0
    assert res["trading_summary"]["total_transaction_cost"] > 0.0
    assert res["trading_summary"]["annualized_turnover"] > 0.0
    assert res["rebalance_stats"] is not None
    assert res["rebalance_stats"]["total_rebalances"] >= 0
    assert "correlation_analytics" in res
    assert res["correlation_analytics"] is not None
    assert "matrix" in res["correlation_analytics"]
    assert len(res["correlation_analytics"]["symbols"]) >= 3
    assert res["correlation_analytics"]["diversification_ratio"] >= 1.0
    assert -1.0 <= res["correlation_analytics"]["average_correlation"] <= 1.0
    assert len(res["rebalance_stats"]["events"]) > 0
    assert res["data_source"] == "Yahoo Finance (unversioned)"
    assert (
        res["execution_price_convention"]
        == "Yahoo raw Close; next-observation execution"
    )
    factor = res["factor_decomposition"]
    assert factor is not None
    assert factor["observations"] > 30
    assert factor["adjusted_r_squared"] <= factor["r_squared"]
    assert factor["alpha_p_value"] >= 0.0
    assert "Brinson indisponible" in factor["attribution_status"]
    assert res["annual_returns"]
    annual = res["annual_returns"][0]
    assert annual["benchmark_return"] is not None
    assert annual["active_return"] == pytest.approx(
        annual["portfolio_return"] - annual["benchmark_return"]
    )
    allocation = res["assets_breakdown"]
    assert all(row["final_weight"] is not None for row in allocation)
    assert all(row["weight_drift"] is not None for row in allocation)


def test_analysis_with_buy_and_hold_and_asymmetric_fees(
    mock_aligned_prices: pd.DataFrame,
) -> None:
    client = TestClient(app)
    payload = {
        "tickers": ["SPY", "TLT"],
        "strategy": "fixed_allocation",
        "custom_weights": {"SPY": 0.6, "TLT": 0.4},
        "benchmark": "SPY",
        "start_date": "2020-01-01",
        "end_date": "2020-06-01",
        "initial_capital": 10000.0,
        "rebalance_frequency": "none",
        "transaction_cost_bps": 5.0,
        "buy_cost_bps": 10.0,
        "sell_cost_bps": 15.0,
        "fixed_buy_cost": 2.50,
        "fixed_sell_cost": 1.00,
        "slippage_bps": 2.0,
        "risk_free_rate": 0.0,
    }

    response = client.post("/api/analyze", json=payload)
    assert response.status_code == 200
    res = response.json()

    reb = res["rebalance_stats"]
    assert reb["is_buy_and_hold"] is True
    assert reb["total_rebalances"] == 0
    assert reb["rebalances_per_year"] == 0.0
    # Inception event should have 2 buy trades and 0 sell trades
    assert len(reb["events"]) == 1
    assert reb["events"][0]["event_type"] == "initial_allocation"
    assert reb["events"][0]["buy_trades"] == 2
    assert reb["events"][0]["sell_trades"] == 0
    assert reb["buy_trades"] == 2
    assert reb["sell_trades"] == 0


def test_analysis_rejects_incomplete_custom_weights() -> None:
    client = TestClient(app)
    response = client.post(
        "/api/analyze",
        json={
            "tickers": ["SPY", "TLT"],
            "custom_weights": {"SPY": 1.0},
        },
    )
    assert response.status_code == 422


def test_classic_60_40_weights_are_preserved_in_analysis(
    mock_aligned_prices: pd.DataFrame,
) -> None:
    client = TestClient(app)
    response = client.post(
        "/api/analyze",
        json={
            "tickers": ["SPY", "TLT"],
            "custom_weights": {"SPY": 0.6, "TLT": 0.4},
            "start_date": "2020-01-01",
            "end_date": "2020-06-01",
        },
    )

    assert response.status_code == 200
    assert response.json()["weights"] == {"SPY": 0.6, "TLT": 0.4}
    assert response.json()["assumptions"]["risk_free_rate"] == 0.0


def test_tearsheet_generation_endpoint_uses_existing_analysis_run(
    mock_aligned_prices: pd.DataFrame, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = TestClient(app)
    analysis = client.post(
        "/api/analyze",
        json={
            "tickers": ["SPY", "TLT"],
            "custom_weights": {"SPY": 0.6, "TLT": 0.4},
            "start_date": "2020-01-01",
            "end_date": "2020-06-01",
        },
    )
    assert analysis.status_code == 200

    def unexpected_data_load(*args: object, **kwargs: object) -> pd.Series[float]:
        raise AssertionError("tearsheet export must not reload market data")

    monkeypatch.setattr(
        "portfolio_engine.app.services.load_yahoo_adjusted_close", unexpected_data_load
    )
    monkeypatch.setattr(
        "portfolio_engine.app.services.load_yahoo_close", unexpected_data_load
    )

    response = client.post(
        "/api/tearsheet",
        json={"run_id": analysis.json()["run_id"], "format": "html"},
    )
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "<html" in response.text.lower()


def test_analysis_uses_next_observation_execution_engine(
    mock_aligned_prices: pd.DataFrame,
) -> None:
    client = TestClient(app)
    response = client.post(
        "/api/analyze",
        json={
            "tickers": ["SPY", "TLT"],
            "custom_weights": {"SPY": 0.5, "TLT": 0.5},
            "start_date": "2020-01-01",
            "end_date": "2020-06-01",
            "transaction_cost_bps": 10.0,
            "slippage_bps": 0.0,
        },
    )

    assert response.status_code == 200
    timeseries = response.json()["timeseries"]
    assert timeseries[0]["portfolio_nav"] == pytest.approx(10_000.0)
    assert timeseries[1]["portfolio_nav"] == pytest.approx(10_000.0 / 1.001)


def test_out_of_sample_analysis_starts_after_the_training_observation(
    mock_aligned_prices: pd.DataFrame,
) -> None:
    client = TestClient(app)
    train_end = mock_aligned_prices.index[59]
    response = client.post(
        "/api/analyze",
        json={
            "tickers": ["SPY", "TLT"],
            "custom_weights": {"SPY": 0.6, "TLT": 0.4},
            "evaluation_mode": "out_of_sample",
            "train_end_date": train_end.strftime("%Y-%m-%d"),
            "start_date": "2020-01-01",
            "end_date": "2020-06-01",
        },
    )

    assert response.status_code == 200
    result = response.json()
    assert result["evaluation_mode"] == "out_of_sample"
    assert result["train_end_date"] == train_end.strftime("%Y-%m-%d")
    assert result["evaluation_start_date"] == train_end.strftime("%Y-%m-%d")
    assert result["timeseries"][1]["date"] == mock_aligned_prices.index[60].strftime(
        "%Y-%m-%d"
    )


def test_out_of_sample_optimization_requests_only_training_history(
    mock_aligned_prices: pd.DataFrame, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = TestClient(app)
    requested_end_dates: list[str] = []

    def record_adjusted_load(ticker: str, start: str, end: str) -> pd.Series[float]:
        requested_end_dates.append(end)
        return mock_aligned_prices[ticker]

    monkeypatch.setattr(
        "portfolio_engine.app.services.load_yahoo_adjusted_close",
        record_adjusted_load,
    )
    train_end = mock_aligned_prices.index[59]
    first_oos_date = mock_aligned_prices.index[60].strftime("%Y-%m-%d")
    response = client.post(
        "/api/analyze",
        json={
            "tickers": ["SPY", "TLT"],
            "strategy": "minimum_variance",
            "evaluation_mode": "out_of_sample",
            "train_end_date": train_end.strftime("%Y-%m-%d"),
            "start_date": "2020-01-01",
            "end_date": "2020-06-01",
        },
    )

    assert response.status_code == 200
    assert first_oos_date in requested_end_dates


def test_tearsheet_rejects_unknown_run() -> None:
    client = TestClient(app)
    response = client.post("/api/tearsheet", json={"run_id": "unknown"})
    assert response.status_code == 400


def test_optimization_lab_endpoint(mock_aligned_prices: pd.DataFrame) -> None:
    client = TestClient(app)
    response = client.post(
        "/api/optimization-lab",
        json={
            "tickers": ["SPY", "TLT", "GLD"],
            "start_date": "2020-01-01",
            "end_date": "2020-06-01",
            "risk_free_rate": 0.0,
            "num_frontier_points": 15,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert "frontier_curve" in data
    assert "individual_assets" in data
    assert "portfolios" in data
    assert len(data["individual_assets"]) == 3
    assert len(data["portfolios"]) >= 3
    strat_names = [p["strategy"] for p in data["portfolios"]]
    assert "minimum_variance" in strat_names
    assert "equal_weight" in strat_names
    # Check that individual assets have valid names and volatilities
    spy_asset = next(a for a in data["individual_assets"] if a["ticker"] == "SPY")
    assert spy_asset["name"] == "SPDR S&P 500 ETF Trust"
    assert spy_asset["annual_volatility"] > 0


def test_optimization_lab_frontier_respects_bounds_and_cash(
    mock_aligned_prices: pd.DataFrame,
) -> None:
    response = TestClient(app).post(
        "/api/optimization-lab",
        json={
            "assets": [
                {"ticker": "SPY", "min_weight": 0.2, "max_weight": 0.5},
                {"ticker": "TLT", "max_weight": 0.6},
                {"ticker": "GLD", "max_weight": 0.6},
                {"ticker": "CASH", "max_weight": 0.3},
            ],
            "risk_free_rate": 0.02,
            "num_frontier_points": 12,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert len(data["frontier_curve"]) == 12
    for point in data["frontier_curve"]:
        assert 0.2 - 1e-8 <= point["weights"]["SPY"] <= 0.5 + 1e-8
        assert point["weights"]["CASH"] <= 0.3 + 1e-8
        assert sum(point["weights"].values()) == pytest.approx(1.0)
    cash_asset = next(
        asset for asset in data["individual_assets"] if asset["ticker"] == "CASH"
    )
    assert cash_asset["annual_volatility"] == 0.0


def test_validation_simulation_endpoint(
    mock_aligned_prices: pd.DataFrame,
) -> None:
    client = TestClient(app)
    response = client.post(
        "/api/validation-simulation",
        json={
            "tickers": ["SPY", "TLT"],
            "weights": {"SPY": 0.6, "TLT": 0.4},
            "start_date": "2020-01-01",
            "end_date": "2020-06-01",
            "initial_capital": 10000.0,
            "horizon_years": 1,
            "num_simulations": 100,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert "trajectories" in data
    assert "bootstrap_metrics" in data
    assert "cost_sensitivities" in data
    assert len(data["trajectories"]) > 0
    assert len(data["bootstrap_metrics"]) >= 3
    assert len(data["cost_sensitivities"]) >= 5
    # Verify trajectory values start near capital and are ordered p5 <= p50 <= p95
    t0 = data["trajectories"][0]
    assert t0["p5"] <= t0["p50"] <= t0["p95"]


def test_validation_simulation_supports_fixed_cash_weight(
    mock_aligned_prices: pd.DataFrame,
) -> None:
    response = TestClient(app).post(
        "/api/validation-simulation",
        json={
            "assets": [
                {"ticker": "SPY"},
                {"ticker": "TLT"},
                {"ticker": "CASH"},
            ],
            "weights": {"SPY": 0.4, "TLT": 0.3, "CASH": 0.3},
            "horizon_years": 1,
            "num_simulations": 100,
        },
    )

    assert response.status_code == 200
    assert response.json()["trajectories"]


def test_macro_regimes_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/api/macro-regimes")
    assert response.status_code == 200
    data = response.json()
    assert "active_quadrant" in data
    assert "quadrant_label" in data
    assert "favorable_assets" in data
    assert "indicators" in data
    assert len(data["indicators"]) >= 4
    sids = [i["series_id"] for i in data["indicators"]]
    assert "T10Y2Y" in sids
    assert "FEDFUNDS" in sids
    assert "VIXCLS" in sids


def test_macro_history_refresh_requires_explicit_vintages() -> None:
    client = TestClient(app)
    response = client.post("/api/macro-regimes/refresh?start_year=1960")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "REQUIRES_EXPLICIT_VINTAGES"
    assert "millésimes" in data["message"]


def test_macro_regime_rejects_insufficient_history() -> None:
    one_observation = pd.DataFrame(
        {"observation_date": [date(2025, 1, 1)], "value": [1.0]}
    )

    class SparseMacroStore:
        def ensure_macro_series(self, *args: object, **kwargs: object) -> None:
            return None

        def get_macro_series(self, series_id: str) -> pd.DataFrame:
            return one_observation.copy()

    result = compute_macro_regimes(data_store=SparseMacroStore())

    assert result.data_status == "unavailable"
    assert result.active_quadrant == "unavailable"
    assert result.growth_score is None


def test_macro_regimes_exposes_ecb_series_with_availability_notes() -> None:
    ecb_points = {
        "ESTR": 2.442,
        "EURUSD": 1.1165,
        "ECB_EUR_YC_2Y": 2.15,
        "ECB_EUR_YC_10Y": 3.12,
    }

    class EcbMacroStore:
        requested: list[str] = []

        def ensure_macro_series(self, *args: object, **kwargs: object) -> None:
            self.requested = list(args[0])
            return None

        def get_macro_series(self, series_id: str) -> pd.DataFrame:
            value = ecb_points.get(series_id)
            if value is None:
                return pd.DataFrame()
            return pd.DataFrame(
                {
                    "observation_date": [date(2026, 11, 6)],
                    "publication_date": [datetime(2026, 11, 6, 11, tzinfo=UTC)],
                    "value": [value],
                }
            )

    store = EcbMacroStore()
    result = compute_macro_regimes(data_store=store)
    indicators = {indicator.series_id: indicator for indicator in result.indicators}

    assert indicators["ESTR"].source == "BCE (Data Portal)"
    assert indicators["ESTR"].availability_note is not None
    assert "J+1 TARGET après 09:00 CET" in indicators["ESTR"].availability_note
    assert indicators["EURUSD"].unit == "USD par EUR"
    assert indicators["EURUSD"].availability_note is not None
    assert "J+1 TARGET" in indicators["EURUSD"].availability_note
    assert indicators["ECB_EUR_YC_10Y"].source == "BCE (Data Portal)"
    assert "12:00 CET" in indicators["ECB_EUR_YC_10Y"].availability_note
    assert indicators["ECB_EUR_YC_10Y2Y"].latest_value == pytest.approx(0.97)
    assert "plus tardive" in indicators["ECB_EUR_YC_10Y2Y"].availability_note
    assert "ECB_EUR_YC_10Y2Y" not in store.requested


def test_euro_yield_curve_slope_uses_common_dates_and_latest_publication() -> None:
    ten_year = pd.DataFrame(
        {
            "observation_date": [date(2026, 10, 1), date(2026, 10, 2)],
            "publication_date": [
                datetime(2026, 10, 1, 11, tzinfo=UTC),
                datetime(2026, 10, 2, 11, tzinfo=UTC),
            ],
            "value": [3.15, 3.20],
        }
    )
    two_year = pd.DataFrame(
        {
            "observation_date": [date(2026, 10, 2), date(2026, 10, 5)],
            "publication_date": [
                datetime(2026, 10, 2, 11, 5, tzinfo=UTC),
                datetime(2026, 10, 5, 11, tzinfo=UTC),
            ],
            "value": [2.10, 2.15],
        }
    )

    slope = _derive_euro_aaa_yield_curve_slope(ten_year, two_year)

    assert slope["observation_date"].tolist() == [date(2026, 10, 2)]
    assert slope.iloc[0]["value"] == pytest.approx(1.10)
    assert slope.iloc[0]["publication_date"] == pd.Timestamp(
        "2026-10-02T11:05:00+00:00"
    )


def test_vix_history_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/api/vix-history?period=1Y")
    assert response.status_code == 200
    data = response.json()
    assert "period" in data
    assert data["period"] == "1Y"
    assert data["data_status"] in {"available", "unavailable"}
    assert "regime_label" in data
    assert "timeseries" in data
    if data["data_status"] == "available":
        assert data["current_value"] is not None
        assert data["timeseries"]
    else:
        assert data["current_value"] is None
        assert data["unavailability_reason"]


def test_fear_and_greed_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/api/fear-and-greed?period=1M")
    assert response.status_code == 200
    data = response.json()
    assert data["data_status"] in {"available", "unavailable"}
    assert "current_rating" in data
    assert "history" in data
    assert "components" in data
    if data["data_status"] == "available":
        assert data["current_score"] is not None
        assert 0 <= data["current_score"] <= 100
        assert data["history"]
    else:
        assert data["current_score"] is None
        assert data["unavailability_reason"]


def test_yield_curve_history_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/api/yield-curve-history?period=1Y")
    assert response.status_code == 200
    data = response.json()
    assert "period" in data
    assert data["period"] == "1Y"
    assert data["data_status"] in {"available", "unavailable"}
    assert "is_inverted" in data
    assert "status_label" in data
    assert "banking_impact_label" in data
    assert "timeseries" in data
    if data["data_status"] == "available":
        assert data["current_t10y2y"] is not None
        assert data["timeseries"]
    else:
        assert data["current_t10y2y"] is None
        assert data["unavailability_reason"]


def test_monetary_policy_history_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/api/monetary-policy-history?period=1Y")
    assert response.status_code == 200
    data = response.json()
    assert "period" in data
    assert data["period"] == "1Y"
    assert data["data_status"] in {"available", "unavailable"}
    assert "policy_stance_label" in data
    assert "timeseries" in data
    if data["data_status"] == "available":
        assert data["current_fedfunds"] is not None
        assert data["timeseries"]
    else:
        assert data["current_fedfunds"] is None
        assert data["unavailability_reason"]


def test_monetary_policy_changes_use_calendar_offsets() -> None:
    dates = pd.date_range("2024-01-01", periods=13, freq="MS")
    fedfunds = pd.DataFrame(
        {
            "observation_date": dates.date,
            "value": [3.0, 3.25, 3.5, 3.75, 4.0, 4.25, 4.5, 4.5, 4.5, 4.5, 4.5, 4.75, 5.0],
        }
    )

    class MonthlyMacroStore:
        def get_macro_series(self, series_id: str) -> pd.DataFrame:
            return fedfunds.copy() if series_id == "FEDFUNDS" else pd.DataFrame()

    result = get_monetary_policy_history_service(data_store=MonthlyMacroStore())

    assert result.current_fedfunds == 5.0
    assert result.change_1m == 0.25
    assert result.change_1y == 2.0


def test_research_tournament_api_lifecycle(
    mock_aligned_prices: pd.DataFrame,
) -> None:
    client = TestClient(app)
    response = client.post(
        "/api/research/tournament",
        json={
            "universe": ["SPY", "TLT", "GLD"],
            "benchmark": "SPY",
            "train_start": "2020-01-01",
            "train_end": "2020-03-31",
            "val_start": "2020-04-01",
            "val_end": "2020-04-30",
            "oos_start": "2020-05-01",
            "oos_end": "2020-05-31",
            "holdout_start": "2020-06-01",
            "holdout_end": "2020-06-15",
            "initial_cash": 100_000.0,
            "rebalance_frequency": "monthly",
            "transaction_cost_bps": 5.0,
            "slippage_bps": 5.0,
        },
    )
    assert response.status_code == 200
    data = response.json()
    exp_id = data["experiment_id"]
    assert exp_id.startswith("exp_")
    assert not data["holdout_revealed"]
    assert len(data["candidates"]) >= 8

    # Verify Pareto front and quarantined holdout
    pareto_candidates = [c for c in data["candidates"] if c["is_pareto"]]
    assert len(pareto_candidates) >= 1
    for c in data["candidates"]:
        assert "sharpe_ratio" in c["train_metrics"]
        assert c["holdout_metrics"] is None

    # Test list experiments
    list_res = client.get("/api/research/experiments")
    assert list_res.status_code == 200
    exp_ids = [e["experiment_id"] for e in list_res.json()]
    assert exp_id in exp_ids

    # Test get single experiment
    get_res = client.get(f"/api/research/experiments/{exp_id}")
    assert get_res.status_code == 200
    assert get_res.json()["experiment_id"] == exp_id

    # Test reveal holdout
    reveal_res = client.post(
        "/api/research/reveal-holdout",
        json={"experiment_id": exp_id},
    )
    assert reveal_res.status_code == 200
    rev_data = reveal_res.json()
    assert rev_data["holdout_revealed"] is True
    for c in rev_data["candidates"]:
        assert c["holdout_metrics"] is not None
        assert "sharpe_ratio" in c["holdout_metrics"]

    # Test candidate promotion to production strategy registry
    top_cand_id = pareto_candidates[0]["candidate_id"]
    promote_res = client.post(
        "/api/research/promote",
        json={
            "experiment_id": exp_id,
            "candidate_id": top_cand_id,
            "strategy_name": "Production Tested Strategy",
        },
    )
    assert promote_res.status_code == 200
    prom_data = promote_res.json()
    assert prom_data["status"] == "CREATED"
    assert prom_data["strategy_id"].startswith("STRAT-")

    # Test list registered strategies
    strat_res = client.get("/api/strategies")
    assert strat_res.status_code == 200
    registered = strat_res.json()
    assert any(s["strategy_id"] == prom_data["strategy_id"] for s in registered)


def test_economic_calendar_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/api/economic-calendar")
    assert response.status_code == 200
    data = response.json()
    assert "start_date" in data
    assert "end_date" in data
    assert "total_events" in data
    assert data["data_status"] in {"available", "unavailable"}
    assert "published_count" in data
    assert "upcoming_count" in data
    assert "positive_count" in data
    assert "negative_count" in data
    assert "days" in data
    assert len(data["days"]) >= 14
    assert "all_events" in data
    if data["data_status"] == "available":
        assert data["all_events"]
        first_ev = data["all_events"][0]
        assert "id" in first_ev
        assert "event_name" in first_ev
        assert "category" in first_ev
        assert "explanation" in first_ev
        assert len(first_ev["explanation"]) > 10
        assert first_ev["market_impact"] in {
            "positive",
            "negative",
            "neutral",
            "pending",
        }
        events_with_forecast = [
            e for e in data["all_events"] if e.get("forecast") is not None
        ]
        assert len(events_with_forecast) > 0
    else:
        assert data["total_events"] == 0
        assert data["unavailability_reason"]


def test_regional_equity_monitor_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/api/equity-monitor")
    assert response.status_code == 200
    data = response.json()
    assert "as_of_date" in data
    assert "regions" in data
    assert set(data["regions"].keys()) == {"us", "europe", "japan", "em"}

    us = data["regions"]["us"]
    assert us["region_id"] == "us"
    assert us["region_name"] == "États-Unis"
    assert "valuation" in us
    assert "fundamentals" in us
    assert "macro_cycle" in us
    assert "monetary_rates" in us
    assert "credit" in us
    assert "momentum" in us
    assert "currency" in us
    assert us["valuation"]["trailing_pe"] is not None
    assert us["valuation"]["valuation_status"] in ["expensive", "fair_value", "attractive"]

    europe = data["regions"]["europe"]
    assert europe["valuation"]["trailing_pe"] is not None

    assert "relative_spreads_vs_us" in data
    assert len(data["relative_spreads_vs_us"]) == 3
    for sp in data["relative_spreads_vs_us"]:
        assert "relative_pe_ratio" in sp
        assert "pe_discount_vs_us_pct" in sp
        assert "earnings_yield_spread_pct" in sp

    assert "cross_variable_insights" in data
    assert "methodology_notes" in data
    assert len(data["methodology_notes"]) >= 4


def test_commodity_market_monitor_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/api/commodity-monitor")
    assert response.status_code == 200
    data = response.json()
    assert "as_of_date" in data
    assert "commodities" in data
    assert set(data["commodities"].keys()) == {"brent_oil", "crude_oil", "gold", "copper"}

    brent = data["commodities"]["brent_oil"]
    assert brent["commodity_id"] == "brent_oil"
    assert "valuation" in brent
    assert "real_price_base100" in brent["valuation"]
    assert "real_ma_10y_usd" in brent["valuation"]

    gold = data["commodities"]["gold"]
    assert gold["commodity_id"] == "gold"
    assert "valuation" in gold
    assert "macro_drivers" in gold
    assert "physical_fundamentals" in gold
    assert "positioning" in gold
    assert "composite_score" in gold
    assert "regime_label" in gold
    assert gold["valuation"]["nominal_price"] >= 0.0

    oil = data["commodities"]["crude_oil"]
    assert oil["commodity_id"] == "crude_oil"
    assert oil["physical_fundamentals"]["curve_regime"] in ["backwardation", "contango", "flat"]

    assert "relative_ratios" in data
    assert len(data["relative_ratios"]) > 0
    for r in data["relative_ratios"]:
        assert "ratio_id" in r
        assert "current_value" in r
        assert "percentile_history" in r

    assert "insights" in data
    assert "methodology_notes" in data
    assert len(data["methodology_notes"]) >= 4


def test_fixed_income_monitor_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/api/fixed-income-monitor")
    assert response.status_code == 200
    data = response.json()
    assert "as_of_date" in data
    assert "rates" in data
    assert "curve" in data
    assert "credit" in data
    assert "inflation" in data
    assert "credit_conditions" in data
    assert "relative_value" in data
    assert "insights" in data
    assert "methodology_notes" in data

    # Check Rates pillar
    rates = data["rates"]
    assert rates["us_10y_nominal_yield"] > 0
    assert rates["us_10y_real_yield"] > 0
    assert "10Y" in rates["us_yields"]

    # Check Curve pillar
    curve = data["curve"]
    assert "curve_regime" in curve
    assert "regime_label" in curve

    # Check Credit pillar
    credit = data["credit"]
    assert credit["hy_spread_bps"] > 0
    assert "us_ig" in credit["ratings"]
    assert "us_hy" in credit["ratings"]

    # Check Inflation pillar
    inf = data["inflation"]
    assert inf["breakeven_10y_pct"] > 0
    assert inf["forward_5y5y_pct"] > 0

    assert len(data["relative_value"]) >= 3
    assert len(data["insights"]) >= 2
    assert len(data["methodology_notes"]) >= 4


def test_portfolio_correlation_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test POST /api/correlation endpoint for validation and institutional metrics."""
    from datetime import UTC, datetime, timedelta
    from portfolio_engine.data import CorporateAction, DataStore, InstrumentRecord, MarketBar

    store = DataStore(":memory:")
    monkeypatch.setattr(store, "ensure_market_data", lambda *a, **k: None)
    store.insert_instruments([
        InstrumentRecord(symbol="SPY", name="SPY", asset_class="etf", currency="USD", exchange="NYSE Arca"),
        InstrumentRecord(symbol="TLT", name="TLT", asset_class="etf", currency="USD", exchange="NASDAQ"),
    ])
    now = datetime.now(UTC)
    bars = []
    for i in range(60):
        ts = now - timedelta(days=60 - i)
        bars.append(MarketBar(symbol="SPY", timestamp=ts, open=400.0 + i, high=402.0 + i, low=398.0 + i, close=400.0 + i, volume=1000.0, provider="test"))
        bars.append(MarketBar(symbol="TLT", timestamp=ts, open=100.0 - i * 0.2, high=101.0 - i * 0.2, low=99.0 - i * 0.2, close=100.0 - i * 0.2, volume=1000.0, provider="test"))
    store.insert_market_bars(bars)
    store.insert_corporate_actions([
        CorporateAction(symbol="SPY", timestamp=now - timedelta(days=30), action_type="dividend", value=1.0, provider="test"),
        CorporateAction(symbol="TLT", timestamp=now - timedelta(days=30), action_type="dividend", value=0.5, provider="test"),
    ])

    monkeypatch.setattr("portfolio_engine.data.store.get_default_datastore", lambda *a, **kw: store)

    client = TestClient(app)

    # 1. Error on fewer than 2 symbols
    resp_err = client.post("/api/correlation", json={"symbols": ["SPY"]})
    assert resp_err.status_code == 422

    # 2. Valid request
    resp_ok = client.post(
        "/api/correlation",
        json={
            "symbols": ["SPY", "TLT"],
            "weights": {"SPY": 0.6, "TLT": 0.4},
            "period": "1Y",
        },
    )
    assert resp_ok.status_code == 200
    data = resp_ok.json()
    assert data["status"] == "SUCCESS"
    assert data["symbols"] == ["SPY", "TLT"]
    assert len(data["matrix"]) == 2
    assert data["portfolio_weights"]["SPY"] == pytest.approx(0.6)
    assert data["portfolio_weights"]["TLT"] == pytest.approx(0.4)
    assert data["diversification_ratio"] > 0.0
    assert "volatility_reduction_pct" in data
    assert data["effective_number_of_bets"] > 0.0


