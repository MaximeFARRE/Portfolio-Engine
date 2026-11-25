"""Exercise the public data boundary against a disposable Data Engine database."""

import importlib

import financial_data as fd
import pytest

from portfolio_engine import data


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("FINANCIAL_DATA_HOME", str(tmp_path / "data"))
    fd.init()
    fd.register_series("TEST", "Synthetic index", "fred", "TEST", "D", "index")
    return importlib.import_module("financial_data.sync")


def test_read_and_incremental_refresh(store, monkeypatch):
    requests = []

    def fetch(code, start, request):
        requests.append((code, start))
        return {"frequency": "D", "unit": "index", "observations": [
            {"observation_date": "2024-01-02", "value": 100.0},
            {"observation_date": "2024-01-03", "value": 110.0},
        ]}

    monkeypatch.setitem(store.PROVIDERS, "fred", fetch)
    first = data.refresh("TEST")
    second = data.refresh(["TEST"])
    assert first[0]["status"] == second[0]["status"] == "success"
    assert first[0]["rows_new"] == 2
    assert second[0]["rows_new"] == 0
    assert requests == [("TEST", None), ("TEST", "2024-01-03")]
    assert data.search("Synthetic").series_id.tolist() == ["TEST"]
    assert data.metadata("TEST")["unit"] == "index"
    assert data.get("TEST", start="2024-01-03").tolist() == [110.0]
    assert data.status().iloc[0]["status"] == "success"
    assert not data.search_catalog("VIX").empty
    assert data.refresh("TEST", due_only=True) == []


def test_market_prices_preserve_missing_adjusted_values(store):
    from financial_data.database import write_prices, write_series

    write_series({"series_id": "MARKET", "name": "Synthetic market", "kind": "market",
                  "provider": "test", "provider_code": "MARKET", "currency": "USD",
                  "value_kind": "price", "adjustment": "unadjusted"})
    write_prices([{"series_id": "MARKET", "session_date": "2024-01-02", "close": 100.0,
                   "fetched_at": "2024-01-03T00:00:00Z"}])
    prices = data.get_prices("MARKET")
    assert prices["close"].tolist() == [100.0]
    assert prices["adjusted_close"].isna().all()
    with pytest.raises(ValueError, match="Not a market series"):
        data.get_prices("TEST")


def test_refresh_reports_partial_failure(store, monkeypatch):
    def fetch(code, start, request):
        return {"frequency": "D", "unit": "index", "observations": [
            {"observation_date": "2024-01-02", "value": 100.0}
        ]}

    monkeypatch.setitem(store.PROVIDERS, "fred", fetch)
    result = data.refresh(["TEST", "MISSING"])
    assert [row["status"] for row in result] == ["success", "error"]
    assert result[1]["series_id"] == "MISSING"
    assert data.get("TEST").tolist() == [100.0]
    with pytest.raises(KeyError):
        data.get("MISSING")
    with pytest.raises(ValueError):
        data.refresh(full=True, due_only=True)


def test_ensure_delegates_to_data_engine(store, monkeypatch):
    def fetch(code, start, request):
        return {"frequency": "D", "unit": "index", "observations": [
            {"observation_date": "2024-01-02", "value": 100.0}
        ]}
    monkeypatch.setitem(store.PROVIDERS, "fred", fetch)
    result = data.ensure("TEST")
    assert result["series_id"] == "TEST" and result["observations"] == 1
    assert data.get("TEST").tolist() == [100.0]
