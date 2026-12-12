"""Persistence checks using existing engines and deterministic local fixtures."""

import json
import sqlite3
import sys

import pandas as pd
import pytest

from portfolio_engine import cli
from portfolio_engine.strategy_lab import runs
from portfolio_engine.strategy_lab.backtest import _simulate


@pytest.fixture
def store(tmp_path, monkeypatch):
    path = tmp_path / "research.db"
    monkeypatch.setenv("PORTFOLIO_ENGINE_EXPERIMENTS_DB", str(path))
    return runs.ExperimentStore()


def test_historical_optimization_uses_requested_analytics_conventions(monkeypatch):
    import numpy as np
    from portfolio_engine.strategy_lab import optimization

    prices = pd.DataFrame({"A": [100, 110, 99, 108]},
                          index=pd.date_range("2024-01-01", periods=4))
    result = _simulate(prices, {"A": 1})
    monkeypatch.setattr(optimization, "historical_backtest", lambda **kwargs: result)
    report = runs.execute("optimize", {"mode": "historical", "risk_free": .03,
                                      "annualization": 365}, details=False)["analytics"]
    returns = np.array([.1, -.1, 108 / 99 - 1])
    expected = (returns.mean() - (1.03 ** (1 / 365) - 1)) / returns.std(ddof=1) * np.sqrt(365)
    assert report.metrics["sharpe"] == pytest.approx(expected)
    assert report.metadata["annualization"] == 365
    assert report.metadata["risk_free"] == .03


def test_backtest_round_trip_replay_and_input_drift(store, monkeypatch, tmp_path):
    prices = pd.DataFrame({"Z": [100, 110, 99], "A": [100, 102, 106]},
                          index=pd.date_range("2024-01-01", periods=3))
    config = {"initial_weights": {"Z": .75, "A": .25}, "currency": "USD"}
    calls = []

    def backtest(initial_weights, currency):
        calls.append(list(initial_weights))
        result = _simulate(prices, initial_weights)
        result.metadata.update(currency=currency, input_hash_sha256=str(prices.iloc[-1, 0]),
                               warning="Exploratory index proxy")
        return result

    monkeypatch.setattr(runs, "run_backtest", backtest)
    first = store.run("backtest", config, name="Étude Z")
    reopened = runs.ExperimentStore(store.path)
    assert reopened.get(first["id"]) == first
    assert reopened.list(kind="backtest", query="Étude", limit=1)[0]["id"] == first["id"]
    assert not reopened.list(since="2099-01-01")
    assert "result" not in reopened.list()[0]
    assert first["summary"]["metrics"]["total_return"] == pytest.approx(.0075)
    assert first["result"]["transactions"][0]["price"] == pytest.approx(100)
    assert first["versions"]["packages"]["skfolio"]
    assert "Exploratory index proxy" in first["warnings"]
    path = tmp_path / "export.json"
    reopened.export(first["id"], path)
    assert json.loads(path.read_text()) == first
    with pytest.raises(FileExistsError):
        reopened.export(first["id"], path)
    assert len(calls) == 1

    monkeypatch.setattr(sys, "argv", ["pe", "backtest", str(tmp_path / "run.json"), "--save"])
    (tmp_path / "run.json").write_text(json.dumps({"initial_weights": {"Z": 2}, "currency": "USD"}))
    with pytest.raises(SystemExit) as error:
        cli.main()
    assert error.value.code == 1
    assert len(reopened.list()) == 1
    calls.pop()

    second = reopened.rerun(first["id"])
    assert second["replay"] == {"data_inputs": "match", "versions_match": True,
                                "recorded_result_matches": True}
    assert calls[-1] == ["Z", "A"]
    second_id = second["experiment"]["id"]
    prices.iloc[-1, 0] = 103
    third = reopened.rerun(first["id"])
    assert third["replay"]["data_inputs"] == "changed"
    assert not third["replay"]["recorded_result_matches"]

    compared = reopened.compare(first["id"], second_id)
    assert [item["id"] for item in compared["experiments"]] == [first["id"], second_id]
    assert len(calls) == 3
    reopened.delete(first["id"])
    with pytest.raises(KeyError):
        reopened.get(first["id"])
    assert reopened.get(second_id)["parent_id"] == first["id"]
    with sqlite3.connect(store.path) as conn:
        assert conn.execute("SELECT count(*) FROM experiments").fetchone()[0] == 2


def test_python_save_keeps_nested_trials_without_rerunning(store, monkeypatch):
    monkeypatch.setattr(runs, "execute", lambda *args: pytest.fail("Unexpected recomputation"))
    study = {"trials": [{"id": 0, "status": "rejected", "error": "Constraint violated"}],
             "periods": {}, "objectives": {}, "selected": None, "risk_free": 0, "annualization": 252}
    result = {"study": study, "final_test": None, "limitations": ["Exploratory"],
              "walk_forward": [{"evaluation": {"base_100": pd.Series([100., 105.])}}]}
    record = store.save("validate", {"bootstrap": {"seed": 7}}, result)
    reopened = store.get(record["id"])
    assert reopened["result"]["study"]["trials"][0]["status"] == "rejected"
    assert reopened["result"]["walk_forward"][0]["evaluation"]["base_100"]["1"] == 105
    assert reopened["summary"]["trial_count"] == 1
    assert reopened["config"]["bootstrap"]["seed"] == 7


def test_cli_strategy_lifecycle(store, tmp_path, monkeypatch, capsys):
    spec = tmp_path / "sma.json"
    spec.write_text(json.dumps({"name": "sma", "params": {"window": 45}}))

    def command(*args):
        monkeypatch.setattr(sys, "argv", ["pe", *args])
        cli.main()
        return json.loads(capsys.readouterr().out)

    saved = command("strategy", str(spec), "--name", "SMA")
    identifier = saved["id"]
    assert "result" not in saved
    assert command("experiments", "list", "--kind", "strategy")[0]["id"] == identifier
    assert command("experiments", "show", identifier)["result"]["strategy_config"]["name"] == "sma"
    assert command("experiments", "export", identifier)["id"] == identifier
    replay = command("experiments", "rerun", identifier)
    assert replay["replay"]["data_inputs"] == "unknown"
    assert replay["experiment"]["parent_id"] == identifier
    assert command("experiments", "delete", identifier) == {"deleted": identifier}


def test_sealed_period_is_shared_across_python_cli_and_survives_deletion(market_prices, monkeypatch, tmp_path, capsys):
    index = pd.bdate_range("2024-01-01", "2024-06-28")
    reads = market_prices(pd.DataFrame({"A": range(100, 100 + len(index))}, index=index))
    registry = tmp_path / "custom.db"
    monkeypatch.setenv("PORTFOLIO_ENGINE_EXPERIMENTS_DB", str(registry))
    store = runs.ExperimentStore(registry)
    config = {"base_config": {"initial_weights": {"A": 1}, "currency": "USD"},
              "space": {"initial_weights.A": [.5, 1]}, "objectives": ["cagr"],
              "protocol": "world-monthly",
              "periods": {"research": ["2024-01-01", "2024-02-29"], "validation": ["2024-03-01", "2024-04-30"],
                          "test": ["2024-05-01", "2024-06-28"]}}
    validation = {key: value for key, value in config.items() if key != "objectives"}
    validation["search"] = {"objectives": ["cagr"]}
    draft = store.run("validate", validation)
    record = store.open_final(draft["id"])
    assert record["summary"]["protocol"]["consumed_at"]
    with pytest.raises(ValueError, match="consumed"):
        store.rerun(record["id"])
    store.delete(record["id"])
    shifted = {**config, "periods": {"research": ["2024-01-01", "2024-02-29"],
                                    "validation": ["2024-05-01", "2024-06-28"],
                                    "test": ["2024-07-01", "2024-08-30"]}}
    with pytest.raises(ValueError, match="sealed test period"):
        store.run("strategy-search", shifted)
    monkeypatch.setattr(sys, "argv", ["pe", "experiments", "open-final", draft["id"]])
    with pytest.raises(SystemExit) as error:
        cli.main()
    assert error.value.code == 1
    assert "already consumed" in capsys.readouterr().err
    assert all(start <= "2024-05-01" for _, start, _ in reads)


def test_concurrent_consumption_has_exactly_one_winner(research_db):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    bounds = ["2024-01-01", "2024-12-31"]
    barrier = Barrier(2)

    def consume(asset):
        store = runs.ExperimentStore(research_db)
        store.register_protocol("parallel", bounds)
        barrier.wait(timeout=5)
        try:
            return store.register_protocol("parallel", bounds, candidate={"asset": asset})["consumed_at"]
        except ValueError as exc:
            assert "already consumed" in str(exc)
            return None

    with ThreadPoolExecutor(max_workers=2) as executor:
        claims = list(executor.map(consume, ["A", "B"]))
    assert sum(claim is not None for claim in claims) == 1


def test_renaming_does_not_reopen_overlapping_final_period(store):
    store.register_protocol("first", ["2024-01-01", "2024-06-30"], candidate={"A": 1})
    with pytest.raises(runs.ProtocolConflict, match="overlaps"):
        store.register_protocol("renamed", ["2024-06-01", "2024-12-31"], candidate={"A": 1})


def test_concurrent_different_names_have_one_final_winner(research_db):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    barrier = Barrier(2)
    def consume(name):
        store = runs.ExperimentStore(research_db)
        store.register_protocol(name, ["2024-01-01", "2024-06-30"])
        barrier.wait(timeout=5)
        try:
            store.register_protocol(name, ["2024-01-01", "2024-06-30"], candidate={"A": 1})
            return True
        except runs.ProtocolConflict:
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(consume, ["first", "renamed"])) == 1


def test_consumed_final_and_development_cannot_overlap_across_protocols(store):
    store.register_protocol("first", ["2024-01-01", "2024-06-30"], candidate={"A": 1})
    with pytest.raises(runs.ProtocolConflict, match="Development overlaps"):
        store.register_protocol("renamed", ["2025-01-01", "2025-06-30"],
                                development=["2023-01-01", "2024-01-01"])
    store.register_protocol("exploration", ["2026-01-01", "2026-06-30"],
                            development=["2024-07-01", "2024-12-31"])
    with pytest.raises(runs.ProtocolConflict, match="development"):
        store.register_protocol("other", ["2024-12-01", "2025-06-30"], candidate={"A": 1})


def test_saved_legacy_development_blocks_final_even_without_access_log(store):
    periods = {"research": ["2023-01-01", "2023-06-30"],
               "validation": ["2023-07-01", "2023-12-31"], "test": ["2024-01-01", "2024-06-30"]}
    result = {"periods": periods, "objectives": {"cagr": "maximize"}, "risk_free": 0,
              "annualization": 252, "trials": [], "selected": None, "final_test": None}
    store.save("strategy-search", {}, result)
    with pytest.raises(runs.ProtocolConflict, match="recorded development"):
        store.register_protocol("new", ["2023-12-01", "2024-02-01"], candidate={"A": 1})


def test_legacy_final_results_cannot_be_reopened(store):
    periods = {"research": ["2023-01-01", "2023-06-30"],
               "validation": ["2023-07-01", "2023-12-31"], "test": ["2024-01-01", "2024-06-30"]}
    legacy = {"periods": periods, "objectives": {"cagr": "maximize"}, "risk_free": 0, "annualization": 252,
              "trials": [], "selected": None, "final_test": {"metrics": {"total_return": .01}}}
    original = store.save("strategy-search", {}, legacy)
    with pytest.raises(ValueError, match="consumed"):
        store.rerun(original["id"])
    with pytest.raises(ValueError, match="legacy test"):
        store.register_protocol("legacy-overlap", ["2024-06-30", "2024-12-31"], candidate={"A": 1})
    available = store.register_protocol("legacy-overlap", ["2024-07-01", "2024-12-31"], candidate={"A": 1})
    assert available["consumed_at"]


def test_failed_final_read_remains_consumed(market_prices, research_db):
    index = pd.bdate_range("2024-01-01", "2024-04-30")
    reads = market_prices(pd.DataFrame({"A": range(100, 100 + len(index))}, index=index))
    periods = {"research": ["2024-01-01", "2024-02-29"], "validation": ["2024-03-01", "2024-04-30"],
               "test": ["2024-05-01", "2024-06-28"]}
    config = {"base_config": {"initial_weights": {"A": 1}, "currency": "USD"},
              "space": {"initial_weights.A": [.5, 1]}, "periods": periods,
              "search": {"objectives": ["cagr"]}, "protocol": "missing-final"}
    store = runs.ExperimentStore(research_db)
    draft = store.run("validate", config)
    with pytest.raises(ValueError, match="nonempty data"):
        store.open_final(draft["id"])
    with pytest.raises(ValueError, match="already consumed"):
        store.open_final(draft["id"])
    assert len(reads) == 3


def test_preflight_detects_seals_without_modifying_registry(store, tmp_path, monkeypatch, capsys):
    from hashlib import sha256

    store.register_protocol("old", ["2021-02-01", "2021-02-28"])
    store.register_protocol("past", ["2019-01-01", "2019-12-31"], candidate={"asset": "A"})
    store.register_protocol("previous", ["2028-01-01", "2028-12-31"],
                            development=["2023-01-01", "2023-12-31"])
    before = sha256(store.path.read_bytes()).hexdigest()
    periods = {"research": ["2020-01-01", "2020-12-31"],
               "validation": ["2021-01-01", "2021-12-31"],
               "test": ["2023-01-01", "2023-12-31"]}
    report = store.preflight(periods, protocol="new")
    assert not report["compatible"]
    assert any("previous" in item for item in report["conflicts"])
    assert any("old" in item and "unconsumed" in item for item in report["warnings"])
    assert sha256(store.path.read_bytes()).hexdigest() == before
    config = tmp_path / "study.json"
    config.write_text(json.dumps({"periods": periods, "protocol": "new"}))
    monkeypatch.setattr(sys, "argv", ["pe", "experiments", "preflight", str(config)])
    cli.main()
    assert json.loads(capsys.readouterr().out) == report
    assert sha256(store.path.read_bytes()).hexdigest() == before
    with pytest.raises(ValueError, match="Warmup"):
        store.preflight(periods, warmup_start="2020-02-01")


def test_filter_trials_and_compact_cli_without_recalculation(store, monkeypatch, capsys):
    trials = [
        {"id": 0, "status": "complete", "parameters": {"w": .2},
         "research": {"cagr": .04, "volatility": .05}, "validation": {"cagr": .07, "volatility": .06}},
        {"id": 1, "status": "complete", "parameters": {"w": .5},
         "research": {"cagr": .1, "volatility": .12}, "validation": {"cagr": .2, "volatility": .13}},
        {"id": 2, "status": "rejected", "parameters": {"w": 1.}, "research": None, "validation": None},
    ]
    study = {"trials": trials, "periods": {}, "objectives": {"cagr": "maximize"}, "selected": 0,
             "risk_free": 0, "annualization": 252,
             "profiles": {"low": {"constraints": [{"metric": "volatility", "op": "<=", "value": .1}]}},
             "selected_profiles": {"low": 0}, "final_test": None}
    record = store.save("strategy-search", {}, study)
    monkeypatch.setattr(runs, "execute", lambda *args, **kwargs: pytest.fail("Unexpected recalculation"))
    page = store.trials(record["id"], profile="low", sort="cagr", metrics=["cagr"], limit=1)
    assert page["total"] == 1 and page["items"][0]["id"] == 0 and page["next_offset"] is None
    assert page["versions_match"] is True
    assert list(page["items"][0]["validation"]) == ["cagr"]
    assert store.trials(record["id"], status="complete", sort="cagr")["items"][0]["id"] == 1
    with pytest.raises(ValueError, match="Unknown profile"):
        store.trials(record["id"], profile="missing")
    monkeypatch.setattr(sys, "argv", ["pe", "experiments", "show", record["id"], "--summary"])
    cli.main()
    summary = json.loads(capsys.readouterr().out)
    assert "result" not in summary and summary["summary"]["selected_profiles"]["low"]["id"] == 0
    monkeypatch.setattr(sys, "argv", ["pe", "experiments", "trials", record["id"], "--profile", "low"])
    cli.main()
    assert json.loads(capsys.readouterr().out)["items"][0]["id"] == 0
    monkeypatch.setattr(runs, "_versions", lambda: {"changed": True})
    assert store.trials(record["id"])["versions_match"] is False
