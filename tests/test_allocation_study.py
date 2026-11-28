from itertools import product

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.strategy_lab.runs import ExperimentStore, ProtocolConflict
from portfolio_engine.strategy_lab.strategy_optimization import allocation_grid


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
