"""HTTP contracts, financial entry-point parity and local registry concurrency."""

from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3
import sys
from threading import Barrier, Event

import financial_data as fd
from fastapi.testclient import TestClient
import numpy as np
import pandas as pd
import pytest

from portfolio_engine import cli, data
from portfolio_engine.api import create_app
from portfolio_engine.strategy_lab.runs import ExperimentStore, _stable_result, execute, json_ready

API = "/api/v1"
BACKTEST = {"initial_weights": {"Z": 1, "A": 0}, "currency": "USD",
            "start": "2024-01-01", "end": "2024-06-28", "fee_rate": .001,
            "strategy": {"name": "sma", "params": {"window": 5}, "frequency": "weekly"},
            "availability": "assumed_next_session"}
STUDY = {"base_config": {"initial_weights": {"Z": 1, "A": 0}, "currency": "USD"},
         "space": {"initial_weights.Z": [.5, 1]}, "protocol": "http-holdout",
         "periods": {"research": ["2024-01-01", "2024-02-29"], "validation": ["2024-03-01", "2024-04-30"],
                     "test": ["2024-05-01", "2024-06-28"]}}


@pytest.fixture
def registry(research_db):
    return ExperimentStore(research_db)


@pytest.fixture
def client(registry):
    with TestClient(create_app(registry), base_url="http://localhost") as http:
        yield http


@pytest.fixture
def prices(market_prices):
    dates = pd.bdate_range("2024-01-01", "2024-06-28")
    x = np.arange(len(dates))
    return market_prices(pd.DataFrame({"Z": 100 + .25 * x + 2 * np.sin(x / 4),
                                       "A": 90 + .14 * x + 3 * np.cos(x / 7)}, index=dates))


def test_data_discovery_and_openapi(client, tmp_path, monkeypatch):
    monkeypatch.setenv("FINANCIAL_DATA_HOME", str(tmp_path / "data"))
    assert client.get(f"{API}/series").status_code == 503
    fd.init()
    for name in ("Z_TEST", "A_TEST"):
        fd.register_price_series(name, "Test security", name, "USD", metadata={})
    page = client.get(f"{API}/series", params={"q": "test", "limit": 1}).json()
    assert [entry["series_id"] for entry in page["items"]] == ["A_TEST"]
    assert page["next_offset"] == 1
    assert client.get(f"{API}/series", params={"offset": 1, "limit": 1}).json()["next_offset"] is None
    assert client.get(f"{API}/series/Z_TEST").json()["adjustment"] == "raw"
    assert client.get(f"{API}/series/ABSENT").status_code == 404
    assert client.get(f"{API}/series?limit=101").status_code == 422

    tr_meta = {"adjusted_close": "split and dividend adjusted"}
    fd.register_price_series("YAHOO_GLD", "SPDR Gold Shares", "GLD", "USD", metadata=tr_meta)
    fd.register_price_series("YAHOO_QQQ", "Invesco QQQ Trust", "QQQ", "USD", metadata=tr_meta)
    fd.register_price_series("SSGA_SPY_NAV", "SPDR S&P 500 ETF Trust", "SPY", "USD", metadata=tr_meta)
    fd.register_series("MACRO_CPI", "US CPI", "fred", "CPI", "M", "index", metadata={})
    assert [entry["series_id"] for entry in client.get(f"{API}/series", params={"q": "or", "assets_only": True}).json()["items"]] == ["YAHOO_GLD"]
    assert [entry["series_id"] for entry in client.get(f"{API}/series", params={"q": "nasdaq", "assets_only": True}).json()["items"]] == ["YAHOO_QQQ"]
    assert [entry["series_id"] for entry in client.get(f"{API}/series", params={"q": "sp500", "assets_only": True}).json()["items"]] == ["SSGA_SPY_NAV"]
    selectable_ids = [entry["series_id"] for entry in client.get(f"{API}/series", params={"assets_only": True}).json()["items"]]
    assert "MACRO_CPI" not in selectable_ids
    assert "Z_TEST" not in selectable_ids
    assert "A_TEST" not in selectable_ids
    assert data.is_selectable_asset({"series_id": "IDX", "kind": "macro", "value_kind": "index level", "frequency": "D", "currency": "USD", "adjustment": "net total return"}, allow_index_proxy=False) is False
    assert data.is_selectable_asset({"series_id": "IDX", "kind": "macro", "value_kind": "index level", "frequency": "D", "currency": "USD", "adjustment": "net total return"}, allow_index_proxy=True) is True
    assert data.is_selectable_asset({"series_id": "IDX_PRICE", "kind": "macro", "value_kind": "index level", "frequency": "D", "currency": "USD", "adjustment": "price return"}, allow_index_proxy=True) is False

    families = {family["name"]: family for family in client.get(f"{API}/strategy-families").json()}
    assert families["sma"]["parameters"]["window"] == 20
    assert "min_cvar" in client.get(f"{API}/optimizers").json()
    assert client.get("/docs").status_code == 200
    schema = client.get("/openapi.json").json()
    request = schema["paths"][f"{API}/runs"]["post"]["requestBody"]["content"]["application/json"]["schema"]
    assert set(request["discriminator"]["mapping"]) == {"backtest", "analytics", "optimize", "strategy-search", "validate"}
    assert client.get("/docs", headers={"Host": "example.org"}).status_code == 400


def test_final_uses_frozen_candidate_and_rejects_development_drift(client, registry, market_prices, monkeypatch):
    from portfolio_engine.strategy_lab import runs
    dates = pd.bdate_range("2024-01-01", "2024-06-28")
    panel = pd.DataFrame({"Z": np.linspace(100, 140, len(dates)),
                          "A": np.linspace(100, 110, len(dates))}, index=dates)
    market_prices(panel)
    spec = {**STUDY, "search": {"objectives": ["cagr"]}}
    response = client.post(f"{API}/runs?details=true", json={"kind": "validate", "config": spec})
    assert response.status_code == 201, response.text
    record = response.json()
    frozen = record["result"]["selected_config"]
    original_versions = runs._versions
    monkeypatch.setattr(runs, "_versions", lambda: {"changed": True})
    assert client.post(f"{API}/experiments/{record['id']}/final", json={}).status_code == 409
    monkeypatch.setattr(runs, "_versions", original_versions)
    panel.loc["2024-03-01":"2024-04-30", "Z"] *= .7
    assert client.post(f"{API}/experiments/{record['id']}/final", json={}).status_code == 409
    panel.loc["2024-03-01":"2024-04-30", "Z"] /= .7
    # Restore exactly to avoid floating-point changes in the fingerprint.
    panel["Z"] = np.linspace(100, 140, len(dates))
    opened = client.post(f"{API}/experiments/{record['id']}/final", json={})
    assert opened.status_code == 201, opened.text
    assert opened.json()["result"]["selected_config"] == frozen
    assert opened.json()["parent_id"] == record["id"]
    assert client.post(f"{API}/experiments/{record['id']}/final", json={}).status_code == 409


def test_immutable_strategy_versions_and_registry_lifecycle(client):
    response = client.post(f"{API}/strategies", json={"name": "Trend", "config": {"name": "sma"}})
    assert response.status_code == 201
    draft = response.json()
    assert draft["summary"] == {"status": "draft"}
    assert "result" not in draft
    response = client.post(f"{API}/strategies/{draft['id']}/versions",
                           json={"config": {"name": "sma", "params": {"window": 13}}})
    assert response.status_code == 201
    version = response.json()
    assert version["parent_id"] == draft["id"]
    assert version["name"] == "Trend"
    original = client.get(f"{API}/experiments/{draft['id']}?details=true").json()
    assert original["result"]["strategy_config"] == {"name": "sma"}
    assert len(client.get(f"{API}/experiments?kind=strategy&q=Trend").json()) == 2
    assert client.delete(f"{API}/experiments/{draft['id']}").status_code == 204
    assert client.get(f"{API}/experiments/{draft['id']}").status_code == 404
    assert client.get(f"{API}/experiments/{version['id']}").json()["parent_id"] == draft["id"]


def test_saved_strategy_backtest_uses_common_coverage(client, prices, monkeypatch):
    monkeypatch.setattr(data, "inspect_market", lambda assets, currency, **kwargs: {"items": [
        {"series_id": name, "metadata_compatible": True,
         "coverage": {"first_data_date": "2024-01-01", "last_data_date": "2024-06-28"}}
        for name in assets
    ]})
    spec = {"name": "buy_hold"}
    config = {**BACKTEST, "strategy": spec, "start": "2024-02-01", "end": "2024-03-01"}
    saved = client.post(f"{API}/strategies", json={"name": "Allocation", "config": spec, "backtest": config}).json()
    listed = client.get(f"{API}/experiments?kind=strategy").json()
    assert listed[0]["result"]["backtest_config"]["initial_weights"] == {"Z": 1, "A": 0}
    response = client.post(f"{API}/strategies/{saved['id']}/backtest", json={})
    assert response.status_code == 201, response.text
    result = response.json()
    assert result["config"]["start"] == "2024-01-01"
    assert result["config"]["end"] == "2024-06-28"
    assert result["parent_id"] == saved["id"]
    assert result["result"]["metadata"]["coverage"]["first"] == "2024-01-01"


def test_strategy_benchmark_uses_same_sessions_and_compounds_allocations(client, market_prices, monkeypatch):
    dates = pd.bdate_range("2024-01-02", periods=5)
    market_prices(pd.DataFrame({"Z": [100, 110, 120, 110, 120],
                                "MSCI_WORLD_NET_USD": [100, 105, 110, 115, 120],
                                "YAHOO_AGG": [100, 100, 100, 100, 100]}, index=dates))
    monkeypatch.setattr(data, "inspect_market", lambda assets, currency, **kwargs: {"items": [
        {"series_id": name, "metadata_compatible": True,
         "coverage": {"first_data_date": "2024-01-02", "last_data_date": "2024-01-08"}}
        for name in assets
    ]})
    spec = {"name": "buy_hold"}
    config = {"initial_weights": {"Z": 1}, "currency": "USD", "start": "2024-01-02",
              "end": "2024-01-08", "strategy": spec}
    saved = client.post(f"{API}/strategies", json={"name": "Test", "config": spec, "backtest": config}).json()
    response = client.post(f"{API}/strategies/{saved['id']}/benchmark", json={"equity_percent": 80})
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["first"] == "2024-01-02" and report["last"] == "2024-01-08"
    assert report["sessions"] == 5
    assert list(report["strategy"]["base_100"].values())[-1] == pytest.approx(120)
    assert list(report["benchmark"]["base_100"].values())[-1] == pytest.approx(116)
    assert report["benchmark"]["metrics"]["total_return"] == pytest.approx(.16)
    assert client.post(f"{API}/strategies/{saved['id']}/benchmark", json={"equity_percent": 60}).status_code == 422


def test_backtest_python_cli_and_http_match(client, registry, prices, tmp_path, monkeypatch, capsys):
    response = client.post(f"{API}/runs", json={"kind": "backtest", "config": BACKTEST})
    assert response.status_code == 201
    saved = response.json()
    assert list(saved["config"]["initial_weights"]) == ["Z", "A"]
    assert "result" not in saved
    details = client.get(f"{API}/experiments/{saved['id']}?details=true").json()
    python_result = json_ready(execute("backtest", BACKTEST))
    assert python_result == {key: details["result"][key] for key in python_result}
    assert details["summary"]["metrics"] == details["result"]["analytics"]["metrics"]
    assert details["result"]["metadata"]["warning"] in details["warnings"]
    assert details["data_fingerprints"]
    assert "result" not in client.get(f"{API}/experiments/{saved['id']}").json()

    config = tmp_path / "run.json"
    config.write_text(json.dumps(BACKTEST))
    monkeypatch.setattr(sys, "argv", ["pe", "backtest", str(config), "--save"])
    cli.main()
    cli_record = json.loads(capsys.readouterr().out)
    assert saved["summary"] == cli_record["summary"]
    assert saved["result_sha256"] == cli_record["result_sha256"]
    assert details == registry.get(saved["id"])
    compared = client.post(f"{API}/experiments/compare", json={"ids": [saved["id"], cli_record["id"]]}).json()
    assert [item["summary"] for item in compared["experiments"]] == [saved["summary"]] * 2

    response = client.post(f"{API}/experiments/{saved['id']}/rerun")
    assert response.status_code == 201
    assert response.json()["replay"] == {"data_inputs": "match", "versions_match": True,
                                         "recorded_result_matches": True}
    assert response.json()["experiment"]["parent_id"] == saved["id"]


@pytest.mark.parametrize(("kind", "config", "detail_key"), [
    ("analytics", {"runs": {"trend": BACKTEST}}, "runs"),
    ("optimize", {"assets": ["Z", "A"], "currency": "USD", "start": BACKTEST["start"],
                  "end": BACKTEST["end"], "method": "min_variance"}, "weights"),
    ("optimize", {"mode": "historical", "assets": ["Z", "A"], "currency": "USD",
                  "start": BACKTEST["start"], "end": BACKTEST["end"], "method": "equal_weight",
                  "lookback": 10, "availability": "assumed_next_session"}, "analytics"),
    ("strategy-search", {**STUDY, "objectives": ["cagr"]}, "trials"),
    ("validate", {**STUDY, "search": {"objectives": ["cagr"]}}, "study"),
])
def test_other_calculations_use_the_same_engine(client, prices, kind, config, detail_key,
                                                tmp_path, monkeypatch, capsys):
    response = client.post(f"{API}/runs?details=true", json={"kind": kind, "config": config})
    assert response.status_code == 201, response.text
    result = response.json()["result"]
    expected = _stable_result(json_ready(execute(kind, config)))
    assert _stable_result(result) == expected
    assert detail_key in expected
    path = tmp_path / "parity.json"
    path.write_text(json.dumps(config))
    monkeypatch.setattr(sys, "argv", ["pe", kind, str(path), "--details"])
    cli.main()
    assert _stable_result(json.loads(capsys.readouterr().out)) == expected
    if kind in {"validate", "strategy-search"}:
        assert result["final_test"] is None
        assert all(end < STUDY["periods"]["test"][0] for _, _, end in prices)


def test_historical_sharpe_independent_reference_across_entry_points(client, prices, tmp_path, monkeypatch, capsys):
    config = {"mode": "historical", "assets": ["Z", "A"], "currency": "USD",
              "start": BACKTEST["start"], "end": BACKTEST["end"], "method": "equal_weight",
              "lookback": 10, "availability": "assumed_next_session", "risk_free": .03,
              "annualization": 365}
    response = client.post(f"{API}/runs?details=true", json={"kind": "optimize", "config": config})
    assert response.status_code == 201, response.text
    result = response.json()["result"]
    nav = np.array(list(result["nav"].values()))
    returns = nav[1:] / nav[:-1] - 1
    expected = (returns.mean() - (1.03 ** (1 / 365) - 1)) / returns.std(ddof=1) * np.sqrt(365)
    assert result["analytics"]["metrics"]["sharpe"] == pytest.approx(expected)
    path = tmp_path / "historical.json"
    path.write_text(json.dumps(config))
    monkeypatch.setattr(sys, "argv", ["pe", "optimize", str(path), "--details"])
    cli.main()
    assert json.loads(capsys.readouterr().out)["analytics"]["metrics"]["sharpe"] == pytest.approx(expected)
    assert execute("optimize", config)["analytics"].metrics["sharpe"] == pytest.approx(expected)


def test_final_period_stays_protected_across_interfaces(client, registry, prices, tmp_path, monkeypatch, capsys):
    config = {**STUDY, "search": {"objectives": ["cagr"]}}
    response = client.post(f"{API}/runs?details=true", json={"kind": "validate", "config": config})
    assert response.status_code == 201
    record = response.json()
    opened = client.post(f"{API}/experiments/{record['id']}/final")
    assert opened.status_code == 201
    final = opened.json()
    assert final["summary"]["protocol"]["consumed_at"]
    assert client.post(f"{API}/experiments/{record['id']}/final").status_code == 409
    assert client.post(f"{API}/experiments/{final['id']}/rerun").status_code == 409
    assert registry.get(final["id"])["result"]["final_test"]["metrics"]
    assert client.delete(f"{API}/experiments/{final['id']}").status_code == 204
    assert client.post(f"{API}/experiments/{record['id']}/final").status_code == 409
    request = tmp_path / "protected.json"
    request.write_text(json.dumps({**STUDY, "evaluate_test": True}))
    monkeypatch.setattr(sys, "argv", ["pe", "strategy-search", str(request)])
    with pytest.raises(SystemExit) as failed:
        cli.main()
    assert failed.value.code == 1
    assert "saved validation" in capsys.readouterr().err
    assert len(prices) == 6  # two development reads and one final read


@pytest.mark.parametrize(("kind", "flag"), [("strategy-search", "evaluate_test"), ("validate", "evaluate_final")])
def test_direct_final_flags_are_rejected_before_read(client, prices, kind, flag):
    response = client.post(f"{API}/runs", json={"kind": kind, "config": {**STUDY, flag: True}})
    assert response.status_code == 422
    assert "saved validation" in response.json()["detail"]
    assert not prices


def test_invalid_types_and_workloads_are_rejected_before_reading(client, monkeypatch, registry):
    monkeypatch.setattr(data, "metadata", lambda _: pytest.fail("Invalid request reached the data source"))
    invalid = [
        {**BACKTEST, "_inputs": {}},
        {**BACKTEST, "allow_index_proxy": "false"},
        {**BACKTEST, "initial_weights": {"Z": True}},
        {**BACKTEST, "start": "2024-02-30"},
        {**BACKTEST, "start": "1980-01-01"},
        {**BACKTEST, "strategy": {"name": "sma", "params": {"window": "5"}}},
    ]
    for config in invalid:
        assert client.post(f"{API}/runs", json={"kind": "backtest", "config": config}).status_code == 422
    nonfinite = json.dumps({"kind": "backtest", "config": {**BACKTEST, "fee_rate": float("nan")}})
    assert client.post(f"{API}/runs", content=nonfinite,
                       headers={"Content-Type": "application/json"}).status_code == 422
    oversized = {**STUDY, "space": {"initial_weights.Z": list(range(9)), "initial_weights.A": list(range(9))}}
    response = client.post(f"{API}/runs", json={"kind": "strategy-search", "config": oversized})
    assert response.status_code == 422
    assert "64 trials" in response.json()["detail"]

    choices = {**STUDY, "space": {"initial_weights.Z": ["1"]}}
    response = client.post(f"{API}/runs", json={"kind": "strategy-search", "config": choices})
    assert response.status_code == 422
    assert "Invalid choices" in response.json()["detail"]
    folds = {**STUDY, "space": {"initial_weights.Z": [.25, .5, .75, 1]},
             "walk_forward": {"train_size": 10, "validation_size": 5, "test_size": 2}}
    response = client.post(f"{API}/runs", json={"kind": "validate", "config": folds})
    assert response.status_code == 422
    assert "simulation budget" in response.json()["detail"]

    old = registry.save("backtest", invalid[4], {"metrics": {}})
    assert client.post(f"{API}/experiments/{old['id']}/rerun").status_code == 422
    assert len(registry.list()) == 1


def test_concurrent_sqlite_writes_and_worker_backpressure(client, registry, prices, monkeypatch):
    entered, release = Event(), Event()
    original = registry.run

    def slow_run(*args, **kwargs):
        entered.set()
        assert release.wait(10)
        return original(*args, **kwargs)

    monkeypatch.setattr(registry, "run", slow_run)
    calculation = {"kind": "backtest", "config": BACKTEST}
    count = 6
    barrier = Barrier(count)

    def write_draft(index):
        barrier.wait(timeout=10)
        return client.post(f"{API}/strategies", json={"name": f"Draft {index}", "config": {"name": "buy_hold"}})

    with ThreadPoolExecutor(max_workers=count + 1) as pool:
        running = pool.submit(client.post, f"{API}/runs", json=calculation)
        try:
            assert entered.wait(10)
            paused = client.post(f"{API}/runs", json=calculation)
            assert paused.status_code == 429
            assert paused.headers["Retry-After"] == "1"
            responses = list(pool.map(write_draft, range(count)))
        finally:
            release.set()
        assert running.result().status_code == 201
    assert all(response.status_code == 201 for response in responses)
    assert len({response.json()["id"] for response in responses}) == count
    assert len(registry.list()) == count + 1
    with sqlite3.connect(registry.path) as con:
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert client.post(f"{API}/runs", json=calculation).status_code == 201


def test_complete_strategy_draft_versions_and_replay(client):
    spec = {"name": "sma", "params": {"window": 5}, "frequency": "weekly"}
    config = {**BACKTEST, "strategy": spec}
    response = client.post(f"{API}/strategies", json={"name": "Complete", "config": spec, "backtest": config})
    assert response.status_code == 201, response.text
    identifier = response.json()["id"]
    record = client.get(f"{API}/experiments/{identifier}?details=true").json()
    assert record["result"]["backtest_config"] == config
    version = client.post(f"{API}/strategies/{identifier}/versions", json={"config": spec, "backtest": config}).json()
    assert version["parent_id"] == identifier
    replay = client.post(f"{API}/experiments/{identifier}/rerun?details=true").json()
    assert replay["experiment"]["result"]["backtest_config"] == config
    assert replay["replay"]["recorded_result_matches"]
    bad = client.post(f"{API}/strategies", json={"config": {"name": "buy_hold"}, "backtest": config})
    assert bad.status_code == 422


def test_recorded_analytics_endpoint(client, prices):
    config = {**BACKTEST, "strategy": {"name": "buy_hold"}}
    first = client.post(f"{API}/runs", json={"kind": "backtest", "config": config}).json()
    second = client.post(f"{API}/runs", json={"kind": "backtest", "config": config}).json()
    response = client.post(f"{API}/experiments/analytics", json={"ids": [first["id"], second["id"]]})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["correlation"][first["id"]][second["id"]] == pytest.approx(1)
    assert data["cash_weights"][first["id"]]
    assert client.post(f"{API}/experiments/analytics", json={"ids": [first["id"], first["id"]]}).status_code == 422


def test_historical_optimization_is_available_to_recorded_analytics(client, prices):
    config = {"mode": "historical", "assets": ["Z", "A"], "currency": "USD",
              "start": BACKTEST["start"], "end": BACKTEST["end"], "method": "equal_weight",
              "lookback": 10, "availability": "assumed_next_session", "calendar_policy": "intersection"}
    response = client.post(f"{API}/runs", json={"kind": "optimize", "config": config})
    assert response.status_code == 201, response.text
    identifier = response.json()["id"]
    report = client.post(f"{API}/experiments/analytics", json={"ids": [identifier]})
    assert report.status_code == 200
    assert report.json()["cash_weights"][identifier]
    single = client.post(f"{API}/runs", json={"kind": "optimize", "config": {
        "assets": ["Z", "A"], "currency": "USD", "start": BACKTEST["start"],
        "end": BACKTEST["end"], "method": "equal_weight", "calendar_policy": "intersection"}})
    assert single.status_code == 201, single.text
    assert client.post(f"{API}/experiments/analytics", json={"ids": [single.json()["id"]]}).status_code == 422


def test_series_coverage_and_optimize_compare_endpoints(client, market_prices, monkeypatch):
    dates = pd.bdate_range("2022-01-03", periods=300)
    rng = np.random.default_rng(13)
    frame = pd.DataFrame({
        "Z": 100.0 * np.exp(np.cumsum(rng.normal(0.001, 0.01, len(dates)))),
        "A": 90.0 * np.exp(np.cumsum(rng.normal(0.0007, 0.007, len(dates)))),
        "B": 80.0 * np.exp(np.cumsum(rng.normal(0.0005, 0.005, len(dates)))),
    }, index=dates)
    market_prices(frame)
    first, last = dates[0].date().isoformat(), dates[-1].date().isoformat()
    monkeypatch.setattr(data, "health", lambda: pd.DataFrame([
        {"series_id": name, "first_data_date": first, "last_data_date": last,
         "issues": "", "stale": False, "last_sync_status": "success"}
        for name in frame.columns
    ]))

    cov = client.post(f"{API}/series/coverage", json={"assets": ["Z", "A", "B"]})
    assert cov.status_code == 200, cov.text
    cov_data = cov.json()
    assert cov_data["currency"] == "USD"
    assert cov_data["first"] == first
    assert cov_data["last"] == last
    assert cov_data["train"][1] < cov_data["test"][0]

    compared = client.post(f"{API}/optimize/compare", json={"assets": ["Z", "A", "B"]})
    assert compared.status_code == 200, compared.text
    body = compared.json()
    from portfolio_engine.strategy_lab.optimization import DEFAULT_COMPARE_METHODS
    assert len(body["results"]) == len(DEFAULT_COMPARE_METHODS)
    assert body["periods"]["train"][1] < body["periods"]["test"][0]
    assert all(r["status"] == "ok" for r in body["results"])
    assert body["frontier"] is not None

    # Validation errors: partial dates or overlapping dates rejected with 422.
    bad_partial = client.post(f"{API}/optimize/compare", json={"assets": ["Z", "A"], "train_start": first})
    assert bad_partial.status_code == 422
    bad_overlap = client.post(f"{API}/optimize/compare", json={
        "assets": ["Z", "A"],
        "train_start": first, "train_end": dates[150].date().isoformat(),
        "test_start": dates[140].date().isoformat(), "test_end": last,
    })
    assert bad_overlap.status_code == 422


def test_strategy_robustness_endpoint_is_read_only(client, registry, market_prices, monkeypatch):
    dates = pd.bdate_range("2022-01-03", periods=300)
    rng = np.random.default_rng(29)
    frame = pd.DataFrame({
        "Z": 100.0 * np.exp(np.cumsum(rng.normal(0.0008, 0.01, len(dates)))),
        "A": 90.0 * np.exp(np.cumsum(rng.normal(0.0005, 0.006, len(dates)))),
    }, index=dates)
    market_prices(frame)
    first, last = dates[0].date().isoformat(), dates[-1].date().isoformat()
    monkeypatch.setattr(data, "health", lambda: pd.DataFrame([
        {"series_id": name, "first_data_date": first, "last_data_date": last,
         "issues": "", "stale": False, "last_sync_status": "success"}
        for name in frame.columns
    ]))

    spec = {"name": "fixed_allocation", "frequency": "quarterly", "availability_lag": 1}
    bt_cfg = {"initial_weights": {"Z": 0.6, "A": 0.4}, "currency": "USD",
              "start": first, "end": last, "fee_rate": 0.001, "strategy": spec}
    saved = client.post(f"{API}/strategies", json={"name": "60/40", "config": spec, "backtest": bt_cfg})
    assert saved.status_code == 201, saved.text
    strategy_id = saved.json()["id"]

    count_before = len(registry.list())
    rob = client.post(f"{API}/strategies/{strategy_id}/robustness", json={"bootstrap_simulations": 30})
    assert rob.status_code == 200, rob.text
    data_rob = rob.json()
    assert data_rob["period"]["sessions"] == 300
    assert 3 <= len(data_rob["walk_forward"]) <= 8
    assert data_rob["walk_forward_summary"]["completed_windows"] == len(data_rob["walk_forward"])
    assert data_rob["bootstrap"]["wealth_quantiles"] is not None
    assert len(data_rob["sensitivity"]) == 9
    # Read-only diagnostic must not create any experiment or protocol entry.
    assert len(registry.list()) == count_before

    missing = client.post(f"{API}/strategies/{'0' * 32}/robustness", json={})
    assert missing.status_code == 404


def test_data_refresh_endpoints_lifecycle_and_cache_clear(client, monkeypatch):
    from portfolio_engine.terminal import store as terminal_store

    assert client.get(f"{API}/data/refresh").json()["status"] == "idle"

    started = Event()
    release = Event()
    calls = []
    cache_cleared = Event()
    orig_clear = terminal_store.clear_cache

    def fake_refresh(*, due_only=False):
        calls.append(due_only)
        started.set()
        release.wait(timeout=5)
        return {
            "due_only": due_only,
            "total": 3,
            "succeeded": 2,
            "failed": 1,
            "rows_new": 14,
            "errors": [{"series_id": "BAD_SERIES", "error": "HTTP 503"}],
        }

    def tracked_clear():
        orig_clear()
        cache_cleared.set()

    monkeypatch.setattr(data, "refresh_all", fake_refresh)
    monkeypatch.setattr(terminal_store, "clear_cache", tracked_clear)

    first = client.post(f"{API}/data/refresh")
    assert first.status_code == 202
    assert first.json()["status"] == "running"
    assert first.json()["due_only"] is True
    assert started.wait(timeout=2)

    # Duplicate trigger while running returns the active job without starting a second run.
    second = client.post(f"{API}/data/refresh", json={"due_only": False})
    assert second.status_code == 202
    assert second.json()["status"] == "running"
    assert calls == [True]

    release.set()
    assert cache_cleared.wait(timeout=2)

    final = client.get(f"{API}/data/refresh").json()
    assert final["status"] == "completed"
    assert final["total"] == 3
    assert final["succeeded"] == 2
    assert final["failed"] == 1
    assert final["rows_new"] == 14
    assert final["errors"] == [{"series_id": "BAD_SERIES", "error": "HTTP 503"}]
    assert final["finished_at"] is not None


def test_data_refresh_endpoint_reports_failure(client, monkeypatch):
    done = Event()

    def failing_refresh(*, due_only=False):
        done.set()
        raise RuntimeError("Could not acquire the sync lock for this database")

    monkeypatch.setattr(data, "refresh_all", failing_refresh)
    res = client.post(f"{API}/data/refresh", json={})
    assert res.status_code == 202
    assert done.wait(timeout=2)

    for _ in range(50):
        status = client.get(f"{API}/data/refresh").json()
        if status["status"] != "running":
            break
    assert status["status"] == "failed"
    assert "sync lock" in (status["message"] or "")
