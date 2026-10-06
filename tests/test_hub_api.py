"""Tests for the Hub d'Actifs API endpoints and service layer."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from portfolio_engine.app.api import app
from portfolio_engine.app.schemas import HubAssetItem
from portfolio_engine.app.services import (
    add_hub_asset_service,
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
    # 5 days for QQQ
    for i in range(5):
        ts = now - timedelta(days=5 - i)
        bars.append(
            MarketBar(
                symbol="QQQ",
                timestamp=ts,
                open=350.0,
                high=355.0,
                low=348.0,
                close=352.0 + i,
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


def test_hub_api_endpoints(monkeypatch: pytest.MonkeyPatch, memory_store: DataStore) -> None:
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
