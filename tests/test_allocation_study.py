from itertools import product

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.strategy_lab.runs import ExperimentStore, ProtocolConflict
from portfolio_engine.strategy_lab.strategy_optimization import allocation_grid


@pytest.mark.parametrize('frequency', ['monthly', 'quarterly', 'yearly'])
@pytest.mark.parametrize('fee', [0, .001])
def test_batched_allocation_paths_match_bt_and_performance(frequency, fee):
    from portfolio_engine.strategy_lab.strategy_optimization import _allocation_nav
    from portfolio_engine.strategy_lab.backtest import _simulate
    from portfolio_engine.strategy_lab.analytics import analyze
    from copy import deepcopy

    rng = np.random.default_rng(100)
    dates = pd.bdate_range('2017-01-02', periods=800)
    prices = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(.0002, .012, (len(dates), 3)), axis=0)),
                          index=dates, columns=list('ABC'))
    weights = np.array([[.2, .3, .5], [0, 1, 0], [.75, 0, .25]])
    paths, fees = _allocation_nav(prices, weights, frequency=frequency, fee_rate=fee)
    for i, row in enumerate(weights):
        reference = _simulate(prices, dict(zip(prices.columns, row)), rebalance=frequency,
                              fee_rate=fee, initial_cash=1)
        np.testing.assert_allclose(paths[:, i], reference.nav, rtol=1e-10, atol=1e-10)
        actual = analyze(reference, risk_free=.02)
        assert fees[i] == pytest.approx(actual.metrics['fees'], abs=1e-10)
        candidate = deepcopy(reference)
        candidate.nav[:] = paths[:, i]
        compared = analyze(candidate, risk_free=.02)
        for metric in ('total_return', 'cagr', 'volatility', 'sharpe', 'sortino', 'max_drawdown', 'calmar'):
            assert compared.metrics[metric] == pytest.approx(actual.metrics[metric], abs=1e-9)


def test_allocation_grid_matches_independent_integer_enumeration():
    spec = {"step": .25, "assets": {"A": {"min": .25, "max": .75}},
            "classes": {"growth": {"assets": ["A", "B"], "min": .5, "max": .75}}}
    got = allocation_grid(["A", "B", "C"], spec)
    expected = [{a: n / 4 for a, n in zip("ABC", values)}
                for values in product(range(5), repeat=3)
                if sum(values) == 4 and 1 <= values[0] <= 3 and 2 <= sum(values[:2]) <= 3]
    assert got == expected
    with pytest.raises(ValueError, match="divide"):
        allocation_grid(["A", "B"], {"step": .3})
    with pytest.raises(ValueError, match="No admissible"):
        allocation_grid(["A", "B"], {"step": .5, "assets": {"A": {"min": .6, "max": .9}}})


def test_overlapping_classes_match_brute_force():
    all_weights = [v for v in product(range(5), repeat=3) if sum(v) == 4]
    for first in range(5):
        for second in range(5):
            expected = [v for v in all_weights if v[0] + v[1] <= first and v[1] + v[2] >= second]
            spec = {"step": .25, "classes": {
                "first": {"assets": ["A", "B"], "max": first / 4},
                "second": {"assets": ["B", "C"], "min": second / 4}}}
            if not expected:
                with pytest.raises(ValueError, match="No admissible"):
                    allocation_grid(list("ABC"), spec)
            else:
                assert [tuple(round(row[a] * 4) for a in "ABC") for row in allocation_grid(list("ABC"), spec)] == expected


def test_allocation_cardinality_and_bounds_match_independent_enumeration():
    spec = {"step": .25, "max_assets": 2,
            "assets": {"A": {"min": .25}},
            "classes": {"group": {"assets": ["B", "C"], "max": .5}}}
    expected = [v for v in product(range(5), repeat=3)
                if sum(v) == 4 and v[0] >= 1 and v[1] + v[2] <= 2
                and sum(x > 0 for x in v) <= 2]
    got = allocation_grid(list("ABC"), spec)
    assert [tuple(round(row[a] * 4) for a in "ABC") for row in got] == expected
    with pytest.raises(ValueError, match="max_assets"):
        allocation_grid(list("ABC"), {"step": .25, "max_assets": 4})


@pytest.mark.parametrize("frequency", ["monthly", "quarterly", "yearly"])
def test_allocation_api_accepts_periodic_rebalancing_and_cardinality(frequency):
    from portfolio_engine.api_models import SearchConfig, check_workload

    config = SearchConfig.model_validate({
        "base_config": {"initial_weights": {"A": 0, "B": 0}, "currency": "USD", "rebalance": frequency},
        "allocation": {"step": .5, "max_assets": 1},
        "periods": {"research": ["2020-01-01", "2020-12-31"],
                    "validation": ["2021-01-01", "2021-12-31"], "test": ["2022-01-01", "2022-12-31"]},
    })
    check_workload(config)


def test_auto_confirms_profiles_and_constraints_with_bt(market_prices, research_db):
    from portfolio_engine.strategy_lab.strategy_optimization import search_strategies
    dates = pd.bdate_range('2019-01-01', '2021-12-31')
    rng = np.random.default_rng(123)
    prices = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(.0003, .01, (len(dates), 3)), axis=0)),
                          index=dates, columns=list('ABC'))
    calls = market_prices(prices)
    base = {'initial_weights': dict.fromkeys('ABC', 0), 'currency': 'USD', 'rebalance': 'yearly', 'fee_rate': .001}
    periods = {'research': ['2019-01-01', '2019-12-31'], 'validation': ['2020-01-01', '2020-12-31'],
               'test': ['2021-01-01', '2021-12-31']}
    common = dict(base_config=base, space={}, periods=periods, allocation={'step': .5},
                  objectives=['cagr'], constraints=[{'metric': 'volatility', 'op': '<=', 'value': .3}],
                  profiles={'risk': {'objective': 'sharpe', 'constraints': [{'metric': 'max_drawdown', 'op': '>=', 'value': -.4}]},
                            'growth': {'objective': 'sortino', 'constraints': [{'metric': 'volatility', 'op': '<=', 'value': .2}]}})
    exhaustive = search_strategies(**common, protocol='auto-check')
    auto = search_strategies(**common, method='auto', protocol='auto-check')
    assert auto['coverage'] == 'best_found'
    assert auto['trials'][auto['selected']]['validation']['cagr'] == pytest.approx(exhaustive['trials'][exhaustive['selected']]['validation']['cagr'])
    selected = auto['trials'][auto['selected_profiles']['risk']]
    assert all(selected[phase]['max_drawdown'] >= -.4 for phase in ('research', 'validation'))
    growth = auto['trials'][auto['selected_profiles']['growth']]
    assert all(growth[phase]['volatility'] <= .2 for phase in ('research', 'validation'))
    assert all(end == '2020-12-31' for _, _, end in calls)
    from fastapi.testclient import TestClient
    from portfolio_engine.api import create_app
    client = TestClient(create_app(), base_url='http://localhost')
    response = client.post('/api/v1/runs?details=true', json={
        'kind': 'strategy-search', 'config': {**common, 'method': 'auto', 'protocol': 'auto-check'}})
    assert response.status_code == 201, response.text
    assert response.json()['result']['final_test'] is None
    assert response.json()['result']['selected_profiles']['risk'] is not None
    assert response.json()['result']['selected_profiles']['growth'] is not None


def test_sampled_allocations_obey_individual_and_class_bounds():
    from portfolio_engine.strategy_lab.strategy_optimization import _sample_allocations
    spec = {'step': .05, 'max_assets': 3, 'assets': {'A': {'min': .25, 'max': .5}},
            'classes': {'group': {'assets': ['B', 'C'], 'min': .2, 'max': .6}}}
    rows, feasible, units = _sample_allocations(list('ABCDE'), spec, seed=7, count=80)
    assert len(rows) == 80
    for row in rows:
        assert feasible(np.array(row)) and sum(row) == units and 5 <= row[0] <= 10
        assert 4 <= row[1] + row[2] <= 12 and sum(x > 0 for x in row) <= 3


@pytest.mark.parametrize('frequency', ['monthly', 'quarterly', 'yearly'])
def test_screen_metrics_match_bt(frequency):
    from portfolio_engine.data import MarketInputs
    from portfolio_engine.strategy_lab.backtest import _simulate
    from portfolio_engine.strategy_lab.analytics import analyze
    from portfolio_engine.strategy_lab.strategy_optimization import _screen_allocations, _periods
    rng = np.random.default_rng(824)
    dates = pd.bdate_range('2018-01-01', periods=600)
    prices = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(.0003, .012, (len(dates), 3)), axis=0)),
                          index=dates, columns=list('ABC'))
    inputs = MarketInputs(prices, {}, dict.fromkeys('ABC', 'adjusted_close'))
    periods = _periods({'research': [str(dates[0].date()), str(dates[299].date())],
                        'validation': [str(dates[300].date()), str(dates[-1].date())],
                        'test': ['2022-01-01', '2022-12-31']})
    weights = np.array([[.3, .7, 0], [.2, .3, .5]])
    base = {'rebalance': frequency, 'fee_rate': .001, 'initial_cash': 1}
    screened = _screen_allocations(inputs, periods, list('ABC'), weights, base, .02, 252)
    for i, row in enumerate(weights):
        for phase, name in enumerate(('research', 'validation')):
            start, end = periods[name]
            frame = prices.loc[start.isoformat():end.isoformat()]
            metrics = analyze(_simulate(frame, dict(zip('ABC', row)), rebalance=frequency,
                                        fee_rate=.001, initial_cash=1), risk_free=.02).metrics
            for metric in ('cagr', 'sharpe', 'sortino', 'calmar', 'max_drawdown', 'volatility', 'fees'):
                assert screened[i][phase][metric] == pytest.approx(metrics[metric], abs=1e-9)


def test_profiles_share_trials_and_final_test_is_consumed_together(market_prices, research_db):
    from fastapi.testclient import TestClient
    from portfolio_engine.api import create_app

    index = pd.bdate_range("2020-01-01", "2022-12-30")
    t = np.arange(len(index))
    prices = pd.DataFrame({"A": 100 * np.exp(.0008*t + .005*np.sin(t)),
                           "B": 100 * np.exp(.0001*t + .003*np.sin(t))}, index=index)
    calls = market_prices(prices)
    base = {"initial_weights": {"A": .5, "B": .5}, "currency": "USD", "rebalance": "quarterly"}
    periods = {"research": ["2020-01-01", "2020-12-31"],
               "validation": ["2021-01-01", "2021-12-31"],
               "test": ["2022-01-03", "2022-12-30"]}
    store = ExperimentStore()
    common = {"base_config": base, "space": {}, "periods": periods, "allocation": {"step": .25},
              "search": {"objectives": ["cagr", "volatility"]}, "protocol": "multi"}
    exploratory = store.run("validate", common)
    trials = exploratory["result"]["study"]["trials"]
    assert len(trials) == 5
    # CAGR ranges isolate one allocation in both development periods.
    profiles = {}
    for i, trial in enumerate(trials[:4]):
        values = [trial[p]["cagr"] for p in ("research", "validation")]
        previous = [trials[i-1][p]["cagr"] for p in ("research", "validation")] if i else [0, 0]
        following = [trials[i+1][p]["cagr"] for p in ("research", "validation")]
        lower = max((previous[j] + values[j]) / 2 for j in range(2))
        upper = min((following[j] + values[j]) / 2 for j in range(2))
        assert lower < min(values) <= max(values) < upper
        profiles[f"profile{i}"] = {"objective": "cagr", "constraints": [
            {"metric": "cagr", "op": ">=", "value": lower},
            {"metric": "cagr", "op": "<=", "value": upper}]}
    saved = store.run("validate", {**common, "profiles": profiles})
    assert len(saved["result"]["selected_configs"]) == 4
    assert len(saved["result"]["study"]["trials"]) == 5
    assert len(calls) == 4  # two assets, one development read per validation
    choices = saved["result"]["study"]["selected_profiles"]
    client = TestClient(create_app(store), base_url="http://localhost")
    response = client.post(f"/api/v1/experiments/{exploratory['id']}/profiles", json={"selections": choices})
    assert response.status_code == 201, response.text
    frozen = response.json()
    assert frozen["result"]["study"]["selected_profiles"] == choices
    assert frozen["parent_id"] == exploratory["id"]
    with pytest.raises(ValueError, match="distinct"):
        store.freeze_profiles(exploratory["id"], {"one": 1, "two": 1})
    original = prices.loc["2020-06-01", "A"]
    prices.loc["2020-06-01", "A"] = original * 1.01
    rejected = client.post(f"/api/v1/experiments/{frozen['id']}/final")
    assert rejected.status_code == 409
    prices.loc["2020-06-01", "A"] = original
    response = client.post(f"/api/v1/experiments/{frozen['id']}/final")
    assert response.status_code == 201, response.text
    final = response.json()
    assert len(final["result"]["final_test"]["profiles"]) == 4
    assert all("backtest" in item for item in final["result"]["final_test"]["profiles"].values())
    exported = client.get(f"/api/v1/experiments/{final['id']}?details=true").json()
    assert exported["result"]["final_test"] == final["result"]["final_test"]
    assert len(calls) == 12  # freeze, two fingerprint rereads, one final read
    with pytest.raises(ProtocolConflict):
        store.open_final(frozen["id"])


def test_allocation_http_contract_and_optuna_deduplicates(market_prices, research_db):
    from fastapi.testclient import TestClient
    from portfolio_engine.api import create_app

    dates = pd.bdate_range("2020-01-01", "2022-12-30")
    t = np.arange(len(dates))
    market_prices(pd.DataFrame({"A": 100 * np.exp(.0005*t + .01*np.sin(t)),
                                "B": 100 * np.exp(.0002*t + .01*np.cos(t))}, index=dates))
    config = {"base_config": {"initial_weights": {"A": .5, "B": .5}, "currency": "USD",
                              "rebalance": "quarterly"},
              "allocation": {"step": .5}, "periods": {"research": ["2020-01-01", "2020-12-31"],
              "validation": ["2021-01-01", "2021-12-31"], "test": ["2022-01-03", "2022-12-30"]},
              "method": "optuna", "n_trials": 8, "objectives": ["cagr", "volatility"]}
    client = TestClient(create_app(), base_url="http://localhost")
    response = client.post("/api/v1/runs?details=true", json={"kind": "strategy-search", "config": config})
    assert response.status_code == 201, response.text
    trials = response.json()["result"]["trials"]
    assert 1 <= len(trials) <= 3
    assert len({tuple(t["parameters"].values()) for t in trials}) == len(trials)
    assert all(abs(sum(t["effective_config"]["initial_weights"].values()) - 1) < 1e-12 for t in trials)


def test_final_read_keeps_intersection_exclusions_and_protocol_seal(market_prices, research_db, monkeypatch):
    from portfolio_engine import data

    dates = pd.bdate_range("2020-01-01", "2022-12-30")
    t = np.arange(len(dates))
    calls = market_prices(pd.DataFrame({"A": 100 * np.exp(.0004 * t),
                                      "B": 100 * np.exp(.0001 * t)}, index=dates))
    original = data.get_prices
    missing = pd.to_datetime(["2020-02-03", "2022-02-03"])
    def read(name, **kwargs):
        frame = original(name, **kwargs)
        return frame.drop(missing.intersection(frame.index)) if name == "B" else frame
    monkeypatch.setattr(data, "get_prices", read)
    periods = {"research": ["2020-01-01", "2020-12-31"],
               "validation": ["2021-01-01", "2021-12-31"],
               "test": ["2022-01-01", "2022-12-30"]}
    config = {"base_config": {"initial_weights": {"A": .5, "B": .5}, "currency": "USD",
                              "calendar_policy": "intersection", "rebalance": "quarterly"},
              "space": {}, "allocation": {"step": .5}, "periods": periods,
              "search": {"objectives": ["cagr"]}, "protocol": "intersection"}
    store = ExperimentStore(research_db)
    validation = store.run("validate", config)
    assert all(end == "2021-12-31" for _, _, end in calls)
    frozen = store.freeze_profiles(validation["id"], {"profile": 1})
    assert frozen["result"]["profile_details"]["profile"]["validation"]["metrics"]["cagr"] is not None
    final = store.open_final(frozen["id"])
    assert final["summary"]["final_test"]["profiles"]["profile"]["metrics"]["cagr"] is not None
    coverage = final["result"]["final_test"]["profiles"]["profile"]["metadata"]["coverage"]
    assert coverage["calendar_exclusions"]["B"] == ["2020-02-03", "2022-02-03"]
    with pytest.raises(ProtocolConflict):
        store.open_final(frozen["id"])


def test_cli_freezes_existing_trials_without_repeating_grid(market_prices, research_db, monkeypatch, tmp_path, capsys):
    import json
    import sys
    from portfolio_engine import cli
    from portfolio_engine.strategy_lab import strategy_optimization

    dates = pd.bdate_range("2020-01-01", "2021-12-31")
    t = np.arange(len(dates))
    calls = market_prices(pd.DataFrame({"A": 100 * np.exp(.0003 * t),
                                        "B": 100 * np.exp(.0001 * t)}, index=dates))
    config = {"base_config": {"initial_weights": {"A": .5, "B": .5}, "currency": "USD", "rebalance": "quarterly"},
              "allocation": {"step": .5}, "periods": {"research": ["2020-01-01", "2020-12-31"],
              "validation": ["2021-01-01", "2021-12-31"], "test": ["2022-01-01", "2022-12-31"]}}
    store = ExperimentStore(research_db)
    saved = store.run("validate", config)
    path = tmp_path / "choices.json"
    path.write_text(json.dumps({"first": 0, "second": 1}))
    monkeypatch.setattr(strategy_optimization, "search_strategies", lambda *a, **k: pytest.fail("Search repeated"))
    monkeypatch.setattr(sys, "argv", ["pe", "experiments", "freeze-profiles", saved["id"], str(path)])
    cli.main()
    frozen = json.loads(capsys.readouterr().out)
    assert frozen["parent_id"] == saved["id"] and "result" not in frozen
    assert all(end == "2021-12-31" for _, _, end in calls)


def test_auto_custom_n_trials_and_iterative_local_search(market_prices, research_db):
    from portfolio_engine.api_models import SearchConfig, check_workload
    from portfolio_engine.strategy_lab.strategy_optimization import search_strategies

    dates = pd.bdate_range("2019-01-01", "2021-12-31")
    t = np.arange(len(dates))
    # Asset A strictly dominates on CAGR with smooth positive drift; optimum is 100% A.
    prices = pd.DataFrame({
        "A": 100 * np.exp(0.0012 * t + 0.002 * np.sin(t)),
        "B": 100 * np.exp(0.0005 * t + 0.002 * np.cos(t)),
        "C": 100 * np.exp(0.0002 * t + 0.002 * np.sin(2 * t)),
        "D": 100 * np.exp(0.0001 * t + 0.002 * np.cos(2 * t)),
        "E": 100 * np.exp(0.0000 * t + 0.002 * np.sin(3 * t)),
    }, index=dates)
    market_prices(prices)
    base = {"initial_weights": dict.fromkeys("ABCDE", 0.2), "currency": "USD",
            "rebalance": "quarterly", "fee_rate": 0.0006}
    periods = {"research": ["2019-01-01", "2019-12-31"],
               "validation": ["2020-01-01", "2020-12-31"],
               "test": ["2021-01-01", "2021-12-31"]}
    # step=0.10 over 5 assets has C(14, 4) = 1001 allocations > n_trials=25, forcing sampling + iterative local search.
    study = search_strategies(
        base, {}, periods, allocation={"step": 0.1}, objectives=["cagr"],
        method="auto", n_trials=25, seed=0, protocol="auto-local-search",
    )
    assert study["screened_candidates"] > 25
    winner = study["trials"][study["selected"]]
    assert winner["parameters"]["initial_weights.A"] == pytest.approx(1.0)
    assert winner["validation"]["fees"] > 0

    with pytest.raises(ValueError, match="positive n_trials"):
        search_strategies(base, {}, periods, allocation={"step": 0.5}, method="auto", n_trials=0)

    # API workload accepts high screening budget (e.g. 50,000) for auto without hitting Optuna/BT limits.
    cfg = SearchConfig.model_validate({
        "base_config": base, "allocation": {"step": 0.05}, "method": "auto", "n_trials": 50000,
        "periods": {"research": ["2015-01-01", "2020-12-31"],
                    "validation": ["2021-01-01", "2023-12-31"],
                    "test": ["2024-01-01", "2024-12-31"]},
    })
    check_workload(cfg)
    with pytest.raises(ValueError, match="omit n_trials"):
        check_workload(SearchConfig.model_validate({
            "base_config": base, "allocation": {"step": 0.5}, "method": "grid", "n_trials": 10,
            "periods": periods,
        }))
