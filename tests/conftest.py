import pandas as pd
import pytest

from portfolio_engine import data


@pytest.fixture
def research_db(tmp_path, monkeypatch):
    path = tmp_path / "research.db"
    monkeypatch.setenv("PORTFOLIO_ENGINE_EXPERIMENTS_DB", str(path))
    return path


@pytest.fixture
def market_prices(monkeypatch):
    def install(prices):
        calls = []

        def read(asset, *, start, end):
            calls.append((asset, start, end))
            # Raw close diverges deliberately from the qualified adjusted field.
            return pd.DataFrame({"close": 42.0, "adjusted_close": prices.loc[start:end, asset]})

        monkeypatch.setattr(data, "metadata", lambda asset: {
            "kind": "market", "value_kind": "price", "frequency": "D", "currency": "USD",
            "adjustment": "raw", "metadata": {"adjusted_close": "split and dividend adjusted"},
        })
        monkeypatch.setattr(data, "get_prices", read)
        monkeypatch.setattr(data, "health", lambda: pd.DataFrame([
            {"series_id": name, "issues": "", "stale": False, "last_sync_status": "success"}
            for name in prices.columns
        ]))
        return calls

    return install
