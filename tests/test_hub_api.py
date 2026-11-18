"""Tests for the Hub d'Actifs API endpoints and service layer."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from portfolio_engine.app.api import app
from portfolio_engine.app.services import (
    delete_hub_asset_service,
    list_hub_assets_service,
    refresh_hub_asset_service,
)
from portfolio_engine.data import DataStore, InstrumentRecord, MarketBar


@pytest.fixture
def memory_store() -> DataStore:
    """Create in-memory DataStore populated with sample assets and bars."""
    store = DataStore(":memory:")
    # Add instruments
    store.insert_instruments(
        [
            InstrumentRecord(
                symbol="SPY",
                name="SPDR S&P 500 ETF Trust",
                asset_class="etf",
                currency="USD",
                exchange="NYSE Arca",
                isin="US78462F1030",
            ),
            InstrumentRecord(
                symbol="QQQ",
                name="Invesco QQQ Trust",
                asset_class="etf",
                currency="USD",
                exchange="NASDAQ",
                isin="US46090E1038",
            ),
        ]
    )
    # Add bars
    now = datetime.now(UTC)
    bars: list[MarketBar] = []
    # 260 days of bars for SPY
    for i in range(260):
        ts = now - timedelta(days=260 - i)
        price = 400.0 + (i * 0.5)
        bars.append(
            MarketBar(
                symbol="SPY",
                timestamp=ts,
                open=price - 1.0,
                high=price + 2.0,
                low=price - 2.0,
                close=price,
                volume=1000000.0,
                provider="test",
            )
        )
    # 260 days for QQQ
    for i in range(260):
        ts = now - timedelta(days=260 - i)
        price = 300.0 + (i * 0.4)
        bars.append(
            MarketBar(
                symbol="QQQ",
                timestamp=ts,
                open=price - 1.0,
                high=price + 2.0,
                low=price - 2.0,
                close=price,
                volume=500000.0,
                provider="test",
            )
        )
    store.insert_market_bars(bars)
    return store


def test_list_hub_assets_service(memory_store: DataStore) -> None:
    items = list_hub_assets_service(data_store=memory_store)
    assert len(items) >= 2
    spy_item = next((it for it in items if it.symbol == "SPY"), None)
    assert spy_item is not None
    assert spy_item.isin == "US78462F1030"
    assert spy_item.current_price is not None
    assert spy_item.return_1y is not None
    assert spy_item.return_1y > 0.0
    assert spy_item.currency == "USD"
    assert spy_item.geo_region == "États-Unis"
    assert spy_item.observations >= 260


def test_delete_hub_asset_service(memory_store: DataStore) -> None:
    res = delete_hub_asset_service("QQQ", data_store=memory_store)
    assert res.status == "success"
    assert res.symbol == "QQQ"

    items = list_hub_assets_service(data_store=memory_store)
    assert not any(it.symbol == "QQQ" for it in items)

    with pytest.raises(ValueError, match="not found"):
        delete_hub_asset_service("NONEXISTENT", data_store=memory_store)


def test_refresh_hub_asset_service(memory_store: DataStore) -> None:
    res = refresh_hub_asset_service(data_store=memory_store)
    assert res["status"] == "ok"


def test_hub_api_endpoints(
    monkeypatch: pytest.MonkeyPatch,
    memory_store: DataStore,
) -> None:
    monkeypatch.setattr(
        "portfolio_engine.data.store.get_default_datastore",
        lambda *a, **kw: memory_store,
    )
    client = TestClient(app)

    # 1. GET /api/hub/assets
    resp = client.get("/api/hub/assets")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert any(a["symbol"] == "SPY" for a in data)

    # 2. POST /api/hub/assets/refresh
    resp_ref = client.post("/api/hub/assets/refresh", json={"symbol": "SPY"})
    assert resp_ref.status_code == 200
    assert resp_ref.json()["status"] == "ok"

    # 3. DELETE /api/hub/assets/{symbol}
    resp_del = client.delete("/api/hub/assets/SPY")
    assert resp_del.status_code == 200
    assert resp_del.json()["status"] == "success"

    # 4. DELETE nonexistent
    resp_del_err = client.delete("/api/hub/assets/SPY")
    assert resp_del_err.status_code == 404


def test_lookup_hub_asset_service_ticker(memory_store: DataStore) -> None:
    from portfolio_engine.app.services import lookup_hub_asset_service

    # 1. Known ticker MSFT
    res_msft = lookup_hub_asset_service("MSFT", data_store=memory_store)
    assert res_msft.found is True
    assert res_msft.symbol == "MSFT"
    assert res_msft.name == "Microsoft Corporation"
    assert res_msft.isin == "US5949181045"
    assert "Yahoo" in res_msft.data_source

    # 2. Known ticker AAPL
    res_aapl = lookup_hub_asset_service("AAPL", data_store=memory_store)
    assert res_aapl.found is True
    assert res_aapl.symbol == "AAPL"
    assert "Apple" in res_aapl.name
    assert res_aapl.isin == "US0378331005"
    assert "Yahoo" in res_aapl.data_source

    # 3. SPY in memory store
    res_spy = lookup_hub_asset_service("SPY", data_store=memory_store)
    assert res_spy.found is True
    assert res_spy.symbol == "SPY"
    assert res_spy.isin == "US78462F1030"


def test_lookup_hub_asset_service_isin(memory_store: DataStore) -> None:
    from portfolio_engine.app.services import lookup_hub_asset_service

    # 1. MSFT ISIN
    res_msft = lookup_hub_asset_service("US5949181045", data_store=memory_store)
    assert res_msft.found is True
    assert res_msft.symbol == "MSFT"
    assert res_msft.isin == "US5949181045"
    assert res_msft.name == "Microsoft Corporation"

    # 2. AAPL ISIN
    res_aapl = lookup_hub_asset_service("US0378331005", data_store=memory_store)
    assert res_aapl.found is True
    assert res_aapl.symbol == "AAPL"
    assert res_aapl.isin == "US0378331005"
    assert "Apple" in res_aapl.name

    # 3. SPY ISIN from memory store
    res_spy = lookup_hub_asset_service("US78462F1030", data_store=memory_store)
    assert res_spy.found is True
    assert res_spy.symbol == "SPY"
    assert res_spy.isin == "US78462F1030"


def test_lookup_hub_asset_service_suggestions(memory_store: DataStore) -> None:
    from portfolio_engine.app.services import lookup_hub_asset_service

    # Typo MFST -> suggestion MSFT
    res = lookup_hub_asset_service("MFST", data_store=memory_store)
    assert res.found is False
    assert res.suggestion == "MSFT"
    assert "MSFT" in (res.message or "")

    # Empty query
    res_empty = lookup_hub_asset_service("   ", data_store=memory_store)
    assert res_empty.found is False


def test_lookup_api_endpoint(
    monkeypatch: pytest.MonkeyPatch,
    memory_store: DataStore,
) -> None:
    monkeypatch.setattr(
        "portfolio_engine.data.store.get_default_datastore",
        lambda *a, **kw: memory_store,
    )
    client = TestClient(app)

    # 1. Lookup AAPL
    resp = client.get("/api/hub/assets/lookup?query=AAPL")
    assert resp.status_code == 200
    data = resp.json()
    assert data["found"] is True
    assert data["symbol"] == "AAPL"
    assert "Apple" in data["name"]
    assert data["isin"] == "US0378331005"
    assert "Yahoo" in data["data_source"]

    # 2. Lookup ISIN US5949181045 (MSFT)
    resp_isin = client.get("/api/hub/assets/lookup?query=US5949181045")
    assert resp_isin.status_code == 200
    data_isin = resp_isin.json()
    assert data_isin["found"] is True
    assert data_isin["symbol"] == "MSFT"
    assert data_isin["isin"] == "US5949181045"
    assert "Microsoft" in data_isin["name"]

    # 3. Lookup typo MFST
    resp_typo = client.get("/api/hub/assets/lookup?query=MFST")
    assert resp_typo.status_code == 200
    data_typo = resp_typo.json()
    assert data_typo["found"] is False
    assert data_typo["suggestion"] == "MSFT"


def test_compare_hub_assets_service(
    memory_store: DataStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    from portfolio_engine.app.schemas import AssetComparisonRequest
    from portfolio_engine.app.services import compare_hub_assets_service

    monkeypatch.setattr(memory_store, "ensure_market_data", lambda *args, **kwargs: None)
    req = AssetComparisonRequest(
        symbols=["SPY", "QQQ"],
        period="1Y",
    )
    res = compare_hub_assets_service(req, data_store=memory_store)

    assert res.period == "1Y"
    assert len(res.symbols) == 2
    assert len(res.assets) == 2
    spy_asset = next(a for a in res.assets if a.symbol == "SPY")
    qqq_asset = next(a for a in res.assets if a.symbol == "QQQ")
    assert spy_asset.total_return > 0.0
    assert qqq_asset.total_return > 0.0
    assert spy_asset.annual_volatility >= 0.0
    assert spy_asset.max_drawdown <= 0.0
    assert len(res.timeseries) > 0
    # First point base 100
    assert res.timeseries[0].normalized_prices["SPY"] == pytest.approx(100.0)
    assert res.timeseries[0].normalized_prices["QQQ"] == pytest.approx(100.0)
    # Correlation matrix
    corr = res.correlation_matrix
    assert corr.symbols == ["SPY", "QQQ"]
    assert len(corr.matrix) == 2
    assert corr.matrix[0][0] == pytest.approx(1.0)
    assert corr.matrix[1][1] == pytest.approx(1.0)


def test_compare_api_endpoint(
    monkeypatch: pytest.MonkeyPatch, memory_store: DataStore
) -> None:
    monkeypatch.setattr(memory_store, "ensure_market_data", lambda *a, **k: None)
    monkeypatch.setattr(
        "portfolio_engine.data.store.get_default_datastore",
        lambda *a, **kw: memory_store,
    )
    client = TestClient(app)

    payload = {
        "symbols": ["SPY", "QQQ"],
        "period": "YTD",
    }
    resp = client.post("/api/hub/compare", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["period"] == "YTD"
    assert len(data["assets"]) == 2
    assert "correlation_matrix" in data
    assert "timeseries" in data

