"""Independent tests for automatic coverage, multi-optimizer comparison and read-only robustness."""

import numpy as np
import pandas as pd
import pytest

from portfolio_engine import data
from portfolio_engine.strategy_lab.optimization import DEFAULT_COMPARE_METHODS, compare_optimizations
from portfolio_engine.strategy_lab.periods import (
    auto_train_test_split,
    auto_walk_forward_windows,
    common_coverage,
    detect_currency,
    split_sessions_train_test,
)
from portfolio_engine.strategy_lab.runs import ExperimentStore
from portfolio_engine.strategy_lab.validation import strategy_robustness


def _synthetic_prices(n_sessions: int = 600, *, negative_drift: bool = False, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2020-01-02", periods=n_sessions)
    if negative_drift:
        drifts = np.array([-0.0012, -0.0010, -0.0008])
    else:
        drifts = np.array([0.0012, 0.0008, 0.0005])
    vols = np.array([0.012, 0.008, 0.005])
    shocks = rng.normal(0.0, 1.0, size=(n_sessions, 3)) * vols + drifts
    levels = 100.0 * np.exp(np.cumsum(shocks, axis=0))
    return pd.DataFrame(levels, index=dates, columns=["EQ", "BOND", "GOLD"])


def _market_inputs(prices: pd.DataFrame, currency: str = "USD") -> data.MarketInputs:
    series = {
        col: {"currency": currency, "frequency": "D", "kind": "market", "value_kind": "price"}
        for col in prices.columns
    }
    fields = {col: "adjusted_close" for col in prices.columns}
    return data.MarketInputs(prices.copy(), series, fields, calendar_verified=False, calendar_policy="intersection")


# ---------------------------------------------------------------------------
# periods.py
# ---------------------------------------------------------------------------


def test_detect_currency_infers_common_or_rejects_mixed(monkeypatch):
    meta = {
        "A": {"currency": "USD"},
        "B": {"currency": "USD"},
        "C": {"currency": "EUR"},
    }
    monkeypatch.setattr(data, "metadata", lambda name: meta[name])
    assert detect_currency(["A", "B"]) == "USD"
    assert detect_currency(["A", "C"], currency="USD") == "USD"
    with pytest.raises(ValueError, match="Mixed currencies"):
        detect_currency(["A", "C"])


def test_common_coverage_uses_tightest_overlap(monkeypatch):
    monkeypatch.setattr(data, "metadata", lambda name: {
        "kind": "market", "value_kind": "price", "frequency": "D", "currency": "USD",
        "adjustment": "raw", "metadata": {"adjusted_close": "split and dividend adjusted"},
    })
    monkeypatch.setattr(data, "health", lambda: pd.DataFrame([
        {"series_id": "A", "first_data_date": "2010-01-04", "last_data_date": "2025-12-31", "issues": "", "stale": False, "last_sync_status": "success"},
        {"series_id": "B", "first_data_date": "2015-03-02", "last_data_date": "2024-06-28", "issues": "", "stale": False, "last_sync_status": "success"},
    ]))
    cov = common_coverage(["A", "B"])
    assert cov == {"first": "2015-03-02", "last": "2024-06-28", "currency": "USD", "assets": ["A", "B"]}


def test_auto_train_test_split_is_strictly_disjoint():
    split = auto_train_test_split("2015-01-01", "2025-01-01", train_ratio=0.70)
    assert split["train"][0] == "2015-01-01"
    assert split["test"][1] == "2025-01-01"
    assert split["train"][1] < split["test"][0]

    with pytest.raises(ValueError, match="train_ratio"):
        auto_train_test_split("2015-01-01", "2025-01-01", train_ratio=0.95)
    with pytest.raises(ValueError, match="too short"):
        auto_train_test_split("2025-01-01", "2025-01-05")


def test_split_sessions_train_test_disjoint_and_sized():
    sessions = pd.bdate_range("2020-01-02", periods=100)
    split = split_sessions_train_test(sessions, train_ratio=0.70)
    assert split["train_sessions"] == 70
    assert split["test_sessions"] == 30
    assert split["train"][1] < split["test"][0]

    with pytest.raises(ValueError, match="At least 6"):
        split_sessions_train_test(pd.bdate_range("2020-01-02", periods=5))


@pytest.mark.parametrize("n_sessions", [150, 504, 1260, 2520, 5040])
def test_auto_walk_forward_windows_chronological_and_bounded(n_sessions):
    sessions = pd.bdate_range("2000-01-03", periods=n_sessions)
    windows = auto_walk_forward_windows(sessions)
    assert 3 <= len(windows) <= 8
    for idx, win in enumerate(windows):
        assert win["index"] == idx + 1
        assert win["train"][0] <= win["train"][1] < win["test"][0] <= win["test"][1]
        if idx > 0:
            assert windows[idx - 1]["test"][1] < win["test"][0]


def test_auto_walk_forward_windows_rejects_short_history():
    with pytest.raises(ValueError, match="At least 90"):
        auto_walk_forward_windows(pd.bdate_range("2024-01-02", periods=60))


# ---------------------------------------------------------------------------
# optimization.compare_optimizations
# ---------------------------------------------------------------------------


def test_compare_optimizations_runs_all_eight_methods_and_frontier():
    prices = _synthetic_prices(400, seed=7)
    inputs = _market_inputs(prices)

    out = compare_optimizations(["EQ", "BOND", "GOLD"], _inputs=inputs)
    assert out["currency"] == "USD"
    assert out["periods"]["train"][1] < out["periods"]["test"][0]
    assert out["periods"]["train_sessions"] == 280
    assert out["periods"]["test_sessions"] == 120
    assert [r["method"] for r in out["results"]] == list(DEFAULT_COMPARE_METHODS)
    assert all(r["status"] == "ok" for r in out["results"])
    for r in out["results"]:
        assert np.isclose(sum(r["weights"].values()), 1.0, atol=1e-6)
        assert r["test_metrics"] is not None
        assert "cagr" in r["test_metrics"]
        assert len(r["test_base_100"]) == 120
        assert np.isclose(r["test_base_100"].iloc[0], 100.0, atol=1e-6)
    assert out["frontier"] is not None and len(out["frontier"]) >= 2


def test_compare_optimizations_has_no_lookahead_from_test_period():
    prices = _synthetic_prices(300, seed=11)
    mutated = prices.copy()
    # Wildly alter test-period prices (last 90 sessions) while keeping train untouched.
    mutated.iloc[210:] = mutated.iloc[210:] * np.linspace(1.0, 5.0, 90)[:, None]

    base_out = compare_optimizations(["EQ", "BOND", "GOLD"], _inputs=_market_inputs(prices))
    mut_out = compare_optimizations(["EQ", "BOND", "GOLD"], _inputs=_market_inputs(mutated))

    for r1, r2 in zip(base_out["results"], mut_out["results"]):
        assert r1["method"] == r2["method"]
        assert r1["status"] == r2["status"] == "ok"
        for asset in ["EQ", "BOND", "GOLD"]:
            assert np.isclose(r1["weights"][asset], r2["weights"][asset], atol=1e-12)


def test_compare_optimizations_isolates_infeasible_method_errors():
    prices = _synthetic_prices(300, negative_drift=True, seed=3)
    out = compare_optimizations(["EQ", "BOND", "GOLD"], _inputs=_market_inputs(prices))
    by_method = {r["method"]: r for r in out["results"]}
    assert by_method["max_sharpe"]["status"] == "error"
    assert "positive expected excess return" in by_method["max_sharpe"]["error"]
    for method in DEFAULT_COMPARE_METHODS:
        if method != "max_sharpe":
            assert by_method[method]["status"] == "ok"


def test_compare_optimizations_supports_method_subset_and_rejects_overlap():
    prices = _synthetic_prices(200, seed=5)
    subset = compare_optimizations(["EQ", "BOND"], methods=["equal_weight", "min_variance"], _inputs=_market_inputs(prices))
    assert [r["method"] for r in subset["results"]] == ["equal_weight", "min_variance"]

    with pytest.raises(ValueError, match="strictly disjoint"):
        compare_optimizations(
            ["EQ", "BOND"],
            train_start=prices.index[0].date().isoformat(),
            train_end=prices.index[120].date().isoformat(),
            test_start=prices.index[100].date().isoformat(),
            test_end=prices.index[-1].date().isoformat(),
            _inputs=_market_inputs(prices),
        )


# ---------------------------------------------------------------------------
# validation.strategy_robustness
# ---------------------------------------------------------------------------


def test_strategy_robustness_walk_forward_summary_and_read_only(research_db):
    prices = _synthetic_prices(600, seed=19)
    inputs = _market_inputs(prices)
    backtest_config = {
        "currency": "USD",
        "initial_weights": {"EQ": 0.5, "BOND": 0.3, "GOLD": 0.2},
        "fee_rate": 0.001,
        "initial_cash": 100_000.0,
        "strategy": {"name": "fixed_allocation", "frequency": "quarterly", "availability_lag": 1},
    }

    report = strategy_robustness(backtest_config, bootstrap_simulations=40, _inputs=inputs)

    assert report["period"]["sessions"] == 600
    assert report["full_metrics"]["cagr"] is not None
    assert 3 <= len(report["walk_forward"]) <= 8
    for win in report["walk_forward"]:
        assert win["error"] is None
        assert win["train_period"][1] < win["test_period"][0]
        # Entry fee (0.1%) applies on day 1 of each fresh-cash window.
        assert np.isclose(win["base_100"].iloc[0], 100.0 / 1.001, atol=1e-6)

    # Independent verification of walk-forward aggregate statistics.
    cagrs = [w["metrics"]["cagr"] for w in report["walk_forward"]]
    summary = report["walk_forward_summary"]
    assert summary["window_count"] == len(report["walk_forward"])
    assert summary["completed_windows"] == len(report["walk_forward"])
    assert np.isclose(summary["mean_cagr"], np.mean(cagrs), atol=1e-12)
    assert np.isclose(summary["median_cagr"], np.median(cagrs), atol=1e-12)
    assert summary["positive_windows"] == sum(1 for c in cagrs if c > 0)

    # Bootstrap & sensitivity populated.
    assert "wealth_quantiles" in report["bootstrap"]
    assert len(report["sensitivity"]) == 9  # 3 fee rates x 3 rebalance frequencies

    # Strictly read-only: no experiment or protocol saved in ExperimentStore.
    store = ExperimentStore()
    assert store.list() == []


def test_strategy_robustness_buy_hold_sensitivity_varies_fees_only():
    prices = _synthetic_prices(250, seed=23)
    backtest_config = {
        "currency": "USD",
        "initial_weights": {"EQ": 0.6, "BOND": 0.4},
        "fee_rate": 0.0,
        "initial_cash": 100_000.0,
        "strategy": {"name": "buy_hold", "frequency": "monthly", "availability_lag": 1},
    }
    report = strategy_robustness(backtest_config, bootstrap_simulations=20, _inputs=_market_inputs(prices))
    assert len(report["sensitivity"]) == 3
    assert [row["fee_rate"] for row in report["sensitivity"]] == [0.0, 0.001, 0.0025]
    assert all(row["frequency"] is None for row in report["sensitivity"])
