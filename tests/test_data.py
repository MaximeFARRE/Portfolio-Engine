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


def test_refresh_all_summarizes_results(monkeypatch):
    monkeypatch.setattr(data, "refresh", lambda *, due_only=False: [
        {"series_id": "A", "status": "success", "rows_new": 5},
        {"series_id": "B", "status": "success", "rows_new": 0},
        {"series_id": "C", "status": "error", "error": "Timeout"},
    ])
    summary = data.refresh_all(due_only=False)
    assert summary == {
        "due_only": False,
        "total": 3,
        "succeeded": 2,
        "failed": 1,
        "rows_new": 5,
        "errors": [{"series_id": "C", "error": "Timeout"}],
    }


def test_ensure_delegates_to_data_engine(store, monkeypatch):
    def fetch(code, start, request):
        return {"frequency": "D", "unit": "index", "observations": [
            {"observation_date": "2024-01-02", "value": 100.0}
        ]}
    monkeypatch.setitem(store.PROVIDERS, "fred", fetch)
    result = data.ensure("TEST")
    assert result["series_id"] == "TEST" and result["observations"] == 1
    assert data.get("TEST").tolist() == [100.0]


def test_multi_asset_backtest_reads_adjusted_prices_and_quality(store, research_db):
    from financial_data.database import write_prices, write_series
    from portfolio_engine.strategy_lab.backtest import run_backtest

    for name in ("STOCK", "BOND"):
        write_series({"series_id": name, "name": name, "kind": "market", "provider": "yahoo",
                      "provider_code": name, "currency": "USD", "frequency": "D",
                      "value_kind": "price", "adjustment": "split-adjusted",
                      "metadata": {"adjusted_close": "split and dividend adjusted"}})
    rows = []
    for day, stock, bond in [("2024-01-02", 100, 100), ("2024-01-03", 110, 98),
                             ("2024-01-04", 120, 105)]:
        for name, adjusted in (("STOCK", stock), ("BOND", bond)):
            rows.append({"series_id": name, "session_date": day, "close": 100,
                         "adjusted_close": adjusted, "fetched_at": "2024-01-05T00:00:00Z"})
    write_prices(rows)
    result = run_backtest({"STOCK": .6, "BOND": .4}, "2024-01-02", "2024-01-04",
                          currency="USD", expected_sessions=["2024-01-02", "2024-01-03", "2024-01-04"])
    assert result.nav.iloc[-1] == pytest.approx(1_000_000 * (.6 * 120 / 100 + .4 * 105 / 100))
    assert result.metadata["price_fields"] == {"STOCK": "adjusted_close", "BOND": "adjusted_close"}
    assert "never_synced" in result.metadata["series"]["STOCK"]["data_quality"]["warning"]
    from portfolio_engine.strategy_lab.runs import ExperimentStore
    saved = ExperimentStore(research_db).run("backtest", {
        "initial_weights": {"STOCK": .6, "BOND": .4}, "start": "2024-01-02",
        "end": "2024-01-04", "currency": "USD",
    })
    assert any("STOCK: never_synced" in warning for warning in saved["warnings"])


def test_yahoo_never_falls_back_to_close(market_prices, monkeypatch):
    import pandas as pd

    market_prices(pd.DataFrame({"Y": [100., 110.]}, index=pd.to_datetime(["2024-01-02", "2024-01-03"])))
    monkeypatch.setattr(data, "metadata", lambda _: {
        "kind": "market", "provider": "yahoo", "value_kind": "price", "currency": "USD",
        "frequency": "D", "metadata": {"close": "total return"},
    })
    with pytest.raises(ValueError, match="Total-return price field"):
        data.load_market_inputs(["Y"], "2024-01-02", "2024-01-03", "USD")


def test_explicit_intersection_records_dropped_dates_without_hiding_missing_values(market_prices, monkeypatch):
    import pandas as pd

    dates = pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"])
    market_prices(pd.DataFrame({"A": [100., 101., 102.], "B": [100., 101., 102.]}, index=dates))
    original = data.get_prices
    monkeypatch.setattr(data, "get_prices", lambda name, **kwargs: (
        original(name, **kwargs).drop(dates[1]) if name == "B" else original(name, **kwargs)))
    with pytest.raises(ValueError, match="finite, positive"):
        data.load_market_inputs(["A", "B"], "2024-01-02", "2024-01-04", "USD")
    result = data.load_market_inputs(["A", "B"], "2024-01-02", "2024-01-04", "USD",
                                     calendar_policy="intersection")
    assert result.levels.index.tolist() == [dates[0], dates[2]]
    assert result.provenance("2024-01-02", "2024-01-04")["coverage"]["calendar_exclusions"] == {
        "A": [], "B": ["2024-01-03"]}
    monkeypatch.setattr(data, "get_prices", lambda name, **kwargs: original(name, **kwargs).assign(adjusted_close=float("nan")))
    with pytest.raises(ValueError, match="Observed price values"):
        data.load_market_inputs(["A", "B"], "2024-01-02", "2024-01-04", "USD",
                                calendar_policy="intersection")


def test_inspect_market_reuses_qualification_without_reading_prices(market_prices, monkeypatch, capsys):
    import json
    import pandas as pd
    import sys
    from portfolio_engine import cli

    calls = market_prices(pd.DataFrame({"A": [100., 101.]}, index=pd.to_datetime(["2020-01-01", "2020-01-02"])))
    original = data.metadata
    def metadata(name):
        if name == "MISSING":
            raise KeyError(name)
        if name == "INDEX":
            return {"kind": "macro", "currency": "USD", "frequency": "D", "value_kind": "index level",
                    "adjustment": "net total return", "metadata": {}}
        return original(name)
    monkeypatch.setattr(data, "metadata", metadata)
    original_health = data.health
    health_calls = []
    def health():
        health_calls.append(True)
        report = original_health()
        return pd.concat([report, pd.DataFrame([{"series_id": "INDEX", "issues": "", "stale": False,
                                                "last_sync_status": "success"}])], ignore_index=True)
    monkeypatch.setattr(data, "health", health)
    report = data.inspect_market(["A", "INDEX", "MISSING"], "USD")
    assert [item["metadata_compatible"] for item in report["items"]] == [True, False, False]
    assert report["items"][0]["field"] == "adjusted_close"
    assert "index" in report["items"][1]["reason"]
    assert calls == []
    assert len(health_calls) == 1
    allowed = data.inspect_market(["INDEX"], "USD", allow_index_proxy=True)
    assert allowed["items"][0]["metadata_compatible"] and allowed["items"][0]["field"] == "value"
    assert calls == []
    monkeypatch.setattr(sys, "argv", ["pe", "data", "inspect", "A", "--currency", "USD"])
    cli.main()
    assert json.loads(capsys.readouterr().out)["items"][0]["field"] == "adjusted_close"
    assert calls == []


def test_fx_conversion_and_documented_fde_qualifications(store):
    from financial_data.database import write_observations, write_prices, write_series

    write_series({"series_id": "FRANKFURTER_ECB_EURUSD_D", "name": "EUR/USD", "kind": "macro",
                  "provider": "frankfurter", "provider_code": "EURUSD", "currency": "USD",
                  "frequency": "D", "value_kind": "reference exchange rate"})
    write_series({"series_id": "FRANKFURTER_ECB_EURGBP_D", "name": "EUR/GBP", "kind": "macro",
                  "provider": "frankfurter", "provider_code": "EURGBP", "currency": "GBP",
                  "frequency": "D", "value_kind": "reference exchange rate"})
    write_series({"series_id": "USD_ETF", "name": "US ETF", "kind": "market", "provider": "yahoo",
                  "provider_code": "USD_ETF", "currency": "USD", "frequency": "D",
                  "value_kind": "price", "adjustment": "split-adjusted",
                  "metadata": {"adjusted_close": "split and dividend adjusted"}})
    write_series({"series_id": "GBP_PENCE", "name": "UK Pence ETF", "kind": "market", "provider": "yahoo",
                  "provider_code": "GBP_PENCE", "currency": "GBp", "frequency": "D",
                  "value_kind": "price", "adjustment": "split-adjusted",
                  "metadata": {"adjusted_close": "split and dividend adjusted"}})
    write_series({"series_id": "AMUNDI_NAV", "name": "Amundi NAV", "kind": "macro", "provider": "amundi",
                  "provider_code": "AMUNDI_NAV", "currency": "EUR", "frequency": "D",
                  "value_kind": "adjusted fund NAV level"})
    write_series({"series_id": "HEDGED_IDX", "name": "Hedged Index", "kind": "macro", "provider": "msci",
                  "provider_code": "HEDGED_IDX", "currency": "EUR", "frequency": "D",
                  "value_kind": "index level", "adjustment": "net total return, 100% hedged to EUR"})
    write_series({"series_id": "CHF_ETF", "name": "CHF ETF", "kind": "market", "provider": "yahoo",
                  "provider_code": "CHF_ETF", "currency": "CHF", "frequency": "D",
                  "value_kind": "price", "adjustment": "split-adjusted",
                  "metadata": {"adjusted_close": "split and dividend adjusted"}})

    write_observations([
        {"series_id": "FRANKFURTER_ECB_EURUSD_D", "observation_date": "2024-01-02", "value": 1.10, "fetched_at": "2024-01-05T00:00:00Z"},
        {"series_id": "FRANKFURTER_ECB_EURUSD_D", "observation_date": "2024-01-03", "value": 1.00, "fetched_at": "2024-01-05T00:00:00Z"},
        {"series_id": "FRANKFURTER_ECB_EURGBP_D", "observation_date": "2024-01-02", "value": 0.80, "fetched_at": "2024-01-05T00:00:00Z"},
        {"series_id": "FRANKFURTER_ECB_EURGBP_D", "observation_date": "2024-01-03", "value": 0.80, "fetched_at": "2024-01-05T00:00:00Z"},
        {"series_id": "AMUNDI_NAV", "observation_date": "2024-01-02", "value": 100.0, "fetched_at": "2024-01-05T00:00:00Z"},
        {"series_id": "AMUNDI_NAV", "observation_date": "2024-01-03", "value": 102.0, "fetched_at": "2024-01-05T00:00:00Z"},
        {"series_id": "HEDGED_IDX", "observation_date": "2024-01-02", "value": 50.0, "fetched_at": "2024-01-05T00:00:00Z"},
        {"series_id": "HEDGED_IDX", "observation_date": "2024-01-03", "value": 51.0, "fetched_at": "2024-01-05T00:00:00Z"},
    ])
    write_prices([
        {"series_id": "USD_ETF", "session_date": "2024-01-02", "close": 110.0, "adjusted_close": 110.0, "fetched_at": "2024-01-05T00:00:00Z"},
        {"series_id": "USD_ETF", "session_date": "2024-01-03", "close": 110.0, "adjusted_close": 110.0, "fetched_at": "2024-01-05T00:00:00Z"},
        {"series_id": "GBP_PENCE", "session_date": "2024-01-02", "close": 8000.0, "adjusted_close": 8000.0, "fetched_at": "2024-01-05T00:00:00Z"},
        {"series_id": "GBP_PENCE", "session_date": "2024-01-03", "close": 8000.0, "adjusted_close": 8000.0, "fetched_at": "2024-01-05T00:00:00Z"},
    ])

    inputs = data.load_market_inputs(
        ["USD_ETF", "GBP_PENCE", "AMUNDI_NAV", "HEDGED_IDX"],
        "2024-01-02", "2024-01-03", "EUR", allow_index_proxy=True,
    )
    # USD_ETF stays 110 USD while EUR/USD drops 1.10 -> 1.00 => EUR value rises 100 -> 110 (+10% FX gain).
    assert inputs.levels["USD_ETF"].tolist() == pytest.approx([100.0, 110.0])
    # GBP_PENCE is 8000 pence = 80 GBP / 0.80 EURGBP = 100 EUR.
    assert inputs.levels["GBP_PENCE"].tolist() == pytest.approx([100.0, 100.0])
    assert inputs.levels["AMUNDI_NAV"].tolist() == pytest.approx([100.0, 102.0])
    assert inputs.levels["HEDGED_IDX"].tolist() == pytest.approx([50.0, 51.0])
    prov = inputs.provenance("2024-01-02", "2024-01-03")
    assert set(prov["fx_conversions"]) == {"USD_ETF", "GBP_PENCE"}
    with pytest.raises(ValueError, match="Currency missing or different"):
        data.load_market_inputs(["CHF_ETF"], "2024-01-02", "2024-01-03", "EUR")
