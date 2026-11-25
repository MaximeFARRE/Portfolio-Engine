"""Independent timing, statistical and integration checks for validation."""

import json
import sys
from statistics import NormalDist

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.strategy_lab import strategy_optimization, validation
from portfolio_engine.strategy_lab.backtest import _simulate


def test_walk_forward_exact_boundaries_and_embargo():
    dates = pd.date_range("2024-01-01", periods=24)
    options = dict(train_size=4, validation_size=3, test_size=3, label_horizon=1, embargo=1)
    fixed = list(validation.walk_forward_splits(dates, **options))
    growing = list(validation.walk_forward_splits(dates, expanding=True, **options))
    assert fixed[0] == {"research": ["2024-01-01", "2024-01-04"],
                        "validation": ["2024-01-07", "2024-01-09"],
                        "test": ["2024-01-12", "2024-01-14"]}
    assert fixed[1]["test"] == ["2024-01-16", "2024-01-18"]
    assert fixed[1]["research"] == ["2024-01-05", "2024-01-08"]
    assert growing[1]["research"] == ["2024-01-01", "2024-01-08"]


def test_pbo_rank_reversal_and_dsr_against_formula():
    # Every balanced split except the four mixed combinations sees a reversal.
    pattern = np.tile([-.01, .01], 10)
    a = np.concatenate([pattern + offset for offset in [.008, .007, -.005, -.006]])
    b = np.concatenate([pattern + offset for offset in [-.004, -.003, .010, .009]])
    panel = pd.DataFrame({"a": a, "b": b})
    report = validation.selection_bias(panel, complete_cohort=True, dsr_assumptions=True, n_blocks=4)
    # Independent ranking: each pair containing a positive and a negative
    # block ranks b above a, while pairing the first two reverses the rank.
    assert report["pbo"]["probability"] == pytest.approx(2 / 6)
    ratios = [x.mean() / x.std(ddof=1) for x in [a, b]]
    normal = NormalDist()
    gamma = .5772156649015329
    hurdle = np.std(ratios, ddof=1) * ((1 - gamma) * normal.inv_cdf(.5) + gamma * normal.inv_cdf(1 - .5 / np.e))
    sr = ratios[1]
    variance = 1 - panel.b.skew() * sr + (panel.b.kurt() + 2) * sr**2 / 4
    expected = normal.cdf((sr - hurdle) * np.sqrt(len(b) - 1) / np.sqrt(variance))
    assert report["dsr"]["winner"] == "b"
    assert report["dsr"]["probability"] == pytest.approx(expected)


def test_insufficient_diagnostic_inputs_are_reported():
    matrix = pd.DataFrame({"a": [.01, .02] * 40, "b": [.02, .01] * 40})
    assert "reason" in validation.selection_bias(matrix)["pbo"]
    assert "reason" in validation.selection_bias(matrix, complete_cohort=True)["dsr"]
    matrix.iloc[3, 0] = np.nan
    assert "reason" in validation.selection_bias(matrix, complete_cohort=True)["pbo"]


def test_bootstrap_seed_and_block_invariants():
    returns = pd.Series([.1, -.1] * 20)
    options = dict(block_size=2, simulations=20, seed=9)
    one = validation.bootstrap_paths(returns, **options)
    two = validation.bootstrap_paths(returns, **options)
    pd.testing.assert_frame_equal(one["wealth_quantiles"], two["wealth_quantiles"])
    assert one["terminal_returns"] == pytest.approx([.99**20 - 1] * 20)
    assert "reason" in validation.bootstrap_paths(returns.iloc[:10], **options)


def test_cli_runs_development_only_and_final_is_explicit(monkeypatch, tmp_path, capsys):
    from portfolio_engine import cli

    index = pd.bdate_range("2023-01-02", "2024-06-28")
    prices = pd.DataFrame({"A": 100 * 1.001 ** np.arange(len(index))}, index=index)
    calls = []

    def backtest(initial_weights, start, end, currency, fee_rate=0, rebalance=None):
        calls.append((start, end))
        result = _simulate(prices.loc[start:end], initial_weights, fee_rate=fee_rate, rebalance=rebalance)
        result.metadata.update(input_hash_sha256=start, warning="exploratory")
        return result

    monkeypatch.setattr(strategy_optimization, "run_backtest", backtest)
    monkeypatch.setattr(validation, "_load_inputs", lambda *args: (prices.loc[args[1]:args[2]], {}))
    config = {
        "base_config": {"initial_weights": {"A": 1.0}, "currency": "USD"},
        "space": {"initial_weights.A": [0.5, 1]},
        "periods": {"research": ["2023-01-02", "2023-08-31"],
                    "validation": ["2023-09-01", "2023-12-29"],
                    "test": ["2024-01-02", "2024-06-28"]},
        "search": {"objectives": ["cagr"]},
        "walk_forward": {"train_size": 60, "validation_size": 25, "test_size": 20, "expanding": True},
        "label_horizon": 2, "embargo": 2,
        "sensitivity": {"fee_rates": [0, .01], "frequencies": [None, "monthly"]},
        "stress_periods": {"stress": ["2023-09-05", "2023-10-20"]},
        "subperiods": {"later": ["2023-10-23", "2023-11-24"]},
        "bootstrap": {"block_size": 5, "simulations": 8},
        "selection_diagnostics": {"complete_cohort": True},
    }
    path = tmp_path / "validation.json"
    path.write_text(json.dumps(config))
    monkeypatch.setattr(sys, "argv", ["pe", "validate", str(path)])
    cli.main()
    report = json.loads(capsys.readouterr().out)
    assert report["final_test"] is None
    assert all(end < "2024-01-02" for _, end in calls)
    assert report["assessment"] == "diagnostic_only"
    assert report["walk_forward"] and report["stress"] and report["subperiods"]
    assert len(report["sensitivity"]) == 4
    assert report["validation_bootstrap"]["bootstrap"]["simulations"] == 8

    with_final = validation.validate_strategy(**config, evaluate_final=True)
    assert with_final["study"]["selected"] == report["study"]["selected"]
    assert with_final["final_test"]["metadata"]["warning"] == "exploratory"
    assert calls.count(("2024-01-02", "2024-06-28")) == 1
    config["stress_periods"]["holdout"] = config["periods"]["test"]
    with pytest.raises(ValueError, match="development"):
        validation.validate_strategy(**config)
