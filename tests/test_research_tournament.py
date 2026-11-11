"""Tests for Research Tournament Engine, Pareto dominance, and Experiment Registry."""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import pandas as pd

from portfolio_engine.data.store import DataStore
from portfolio_engine.research.pareto import non_dominated_sort
from portfolio_engine.research.registry import (
    CandidateRecord,
    ExperimentRecord,
    ExperimentRegistry,
)
from portfolio_engine.research.tournament import (
    ResearchTournament,
    TournamentConfig,
)
from portfolio_engine.strategies.strategy import OptimizationStrategy


def test_non_dominated_sort_ranks_pareto_front() -> None:
    # 4 candidates with (Sharpe, MaxDD). We want high Sharpe, low MaxDD (closer to 0).
    # A: Sharpe=1.5, MaxDD=-0.10 (dominant on both)
    # B: Sharpe=1.2, MaxDD=-0.08 (better drawdown than A since -0.08 > -0.10)
    # C: Sharpe=0.8, MaxDD=-0.25 (dominated by A and B)
    # D: Sharpe=1.0, MaxDD=-0.30 (dominated by A)
    scores = np.array(
        [
            [1.5, -0.10],  # A
            [1.2, -0.08],  # B
            [0.8, -0.25],  # C
            [1.0, -0.30],  # D
        ]
    )
    # Maximize Sharpe (True), Maximize MaxDD (True, because -0.08 > -0.10 > -0.25)
    is_pareto, ranks = non_dominated_sort(scores, maximize=[True, True])

    assert is_pareto[0]  # A is Pareto
    assert is_pareto[1]  # B is Pareto
    assert not is_pareto[2]  # C is dominated
    assert not is_pareto[3]  # D is dominated

    assert ranks[0] == 1
    assert ranks[1] == 1
    assert ranks[2] >= 2
    assert ranks[3] >= 2


def test_experiment_registry_lifecycle() -> None:
    store = DataStore(":memory:")
    registry = ExperimentRegistry(store)

    cand1 = CandidateRecord(
        candidate_id="c1",
        experiment_id="exp1",
        name="EW",
        method="equal_weight",
        parameters={},
        train_metrics={"sharpe_ratio": 1.1, "cagr": 0.12},
        is_pareto=True,
        pareto_rank=1,
        status="PARETO_OPTIMAL",
    )
    cand2 = CandidateRecord(
        candidate_id="c2",
        experiment_id="exp1",
        name="MinVar",
        method="minimum_variance",
        parameters={},
        train_metrics={"sharpe_ratio": 0.9, "cagr": 0.08},
        is_pareto=False,
        pareto_rank=2,
        status="QUALIFIED",
    )

    exp = ExperimentRecord(
        experiment_id="exp1",
        name="Test Experiment",
        created_at=datetime.now(UTC),
        universe=["SPY", "TLT"],
        benchmark="SPY",
        train_start="2020-01-01",
        train_end="2021-12-31",
        val_start="2022-01-01",
        val_end="2022-12-31",
        oos_start="2023-01-01",
        oos_end="2023-12-31",
        holdout_start="2024-01-01",
        holdout_end="2024-12-31",
        holdout_revealed=False,
        candidates=[cand1, cand2],
    )

    registry.save_experiment(exp)

    loaded = registry.get_experiment("exp1")
    assert loaded is not None
    assert loaded.experiment_id == "exp1"
    assert loaded.name == "Test Experiment"
    assert loaded.universe == ["SPY", "TLT"]
    assert not loaded.holdout_revealed
    assert len(loaded.candidates) == 2
    assert loaded.candidates[0].candidate_id == "c1"
    assert loaded.candidates[0].is_pareto is True

    # Test reveal holdout
    registry.reveal_holdout(
        "exp1",
        {
            "c1": {"sharpe_ratio": 1.05, "cagr": 0.11},
            "c2": {"sharpe_ratio": 0.88, "cagr": 0.07},
        },
    )

    updated = registry.get_experiment("exp1")
    assert updated is not None
    assert updated.holdout_revealed is True
    assert updated.candidates[0].holdout_metrics is not None
    assert updated.candidates[0].holdout_metrics["sharpe_ratio"] == 1.05


def test_research_tournament_full_run() -> None:
    store = DataStore(":memory:")
    registry = ExperimentRegistry(store)

    # 4 years of business days
    dates = pd.date_range("2020-01-01", "2023-12-31", freq="B")
    n = len(dates)
    np.random.seed(42)
    # Generate prices
    spy_p = 100.0 * np.exp(np.cumsum(np.random.normal(0.0004, 0.01, n)))
    tlt_p = 100.0 * np.exp(np.cumsum(np.random.normal(0.0001, 0.006, n)))
    gld_p = 100.0 * np.exp(np.cumsum(np.random.normal(0.0002, 0.008, n)))

    prices = pd.DataFrame(
        {"SPY": spy_p, "TLT": tlt_p, "GLD": gld_p},
        index=dates,
    )

    # Fast candidates for testing
    custom_candidates = [
        OptimizationStrategy(name="Equal Weight", method="equal_weight"),
        OptimizationStrategy(
            name="Min Variance (LW)",
            method="minimum_variance",
            covariance_estimator="ledoit_wolf",
        ),
        OptimizationStrategy(
            name="Hierarchical Risk Parity",
            method="hierarchical_risk_parity",
            covariance_estimator="ledoit_wolf",
        ),
    ]

    config = TournamentConfig(
        universe=["SPY", "TLT", "GLD"],
        train_start="2020-01-01",
        train_end="2021-12-31",
        val_start="2022-01-01",
        val_end="2022-12-31",
        oos_start="2023-01-01",
        oos_end="2023-06-30",
        holdout_start="2023-07-01",
        holdout_end="2023-12-31",
        initial_cash=50_000.0,
        rebalance_frequency="monthly",
        custom_candidates=custom_candidates,
    )

    tournament = ResearchTournament(config, store, registry)
    experiment = tournament.run_tournament(prices, experiment_name="Test Tournament")

    assert experiment.experiment_id.startswith("exp_")
    assert experiment.holdout_revealed is False
    assert len(experiment.candidates) == 3

    for cand in experiment.candidates:
        assert "sharpe_ratio" in cand.train_metrics
        assert cand.val_metrics is not None
        assert "sharpe_ratio" in cand.val_metrics
        assert cand.oos_metrics is not None
        assert "sharpe_ratio" in cand.oos_metrics
        # Crucial: Holdout metrics MUST be quarantined and None
        assert cand.holdout_metrics is None

    # Check at least one candidate is Pareto optimal
    assert any(c.is_pareto for c in experiment.candidates)

    # Now reveal holdout explicitly
    revealed_exp = tournament.reveal_holdout(experiment.experiment_id, prices)
    assert revealed_exp.holdout_revealed is True
    for cand in revealed_exp.candidates:
        assert cand.holdout_metrics is not None
        assert "sharpe_ratio" in cand.holdout_metrics


def test_tournament_keeps_running_when_one_candidate_is_infeasible() -> None:
    store = DataStore(":memory:")
    registry = ExperimentRegistry(store)
    dates = pd.date_range("2020-01-01", periods=80, freq="B")
    rng = np.random.default_rng(7)
    returns = np.column_stack(
        [
            rng.normal(0.0002, 0.001, len(dates)),
            rng.normal(0.0002, 0.020, len(dates)),
            rng.normal(0.0002, 0.030, len(dates)),
        ]
    )
    prices = pd.DataFrame(
        100.0 * np.cumprod(1.0 + returns, axis=0),
        index=dates,
        columns=["SPY", "TLT", "GLD"],
    )
    candidates = [
        OptimizationStrategy(name="Equal Weight", method="equal_weight"),
        OptimizationStrategy(
            name="Infeasible ERC",
            method="equal_risk_contribution",
            lower_bounds=0.20,
            upper_bounds=0.60,
        ),
    ]
    config = TournamentConfig(
        universe=list(prices.columns),
        train_start=dates[0].strftime("%Y-%m-%d"),
        train_end=dates[-1].strftime("%Y-%m-%d"),
        val_start=None,
        val_end=None,
        oos_start=None,
        oos_end=None,
        holdout_start=None,
        holdout_end=None,
        custom_candidates=candidates,
    )

    experiment = ResearchTournament(config, store, registry).run_tournament(prices)

    records = {candidate.name: candidate for candidate in experiment.candidates}
    assert records["Equal Weight"].is_pareto
    assert records["Equal Weight"].train_metrics
    failed = records["Infeasible ERC"]
    assert failed.status == "FAILED"
    assert not failed.is_pareto
    assert failed.train_metrics == {}
    assert "evaluation_error" in failed.parameters


def test_tournament_ranking_does_not_depend_on_oos_prices() -> None:
    dates = pd.date_range("2020-01-01", periods=220, freq="B")
    rng = np.random.default_rng(14)
    values = 100 * np.cumprod(1 + rng.normal(0.0003, 0.01, (len(dates), 2)), axis=0)
    prices = pd.DataFrame(values, index=dates, columns=["SPY", "TLT"])
    candidates = [
        OptimizationStrategy(name="Equal", method="equal_weight"),
        OptimizationStrategy(name="Fixed", method="fixed_allocation", fixed_weights={"SPY": 0.8, "TLT": 0.2}),
    ]
    config = TournamentConfig(
        universe=list(prices.columns), train_start=str(dates[0].date()),
        train_end=str(dates[79].date()), val_start=str(dates[80].date()),
        val_end=str(dates[139].date()), oos_start=str(dates[140].date()),
        oos_end=str(dates[-1].date()), holdout_start=None, holdout_end=None,
        custom_candidates=candidates,
    )
    store = DataStore(":memory:")
    tournament = ResearchTournament(config, store)
    first = tournament.run_tournament(prices)
    changed = prices.copy()
    changed.loc[dates[140]:, "SPY"] *= np.linspace(1, 3, len(dates[140:]))
    second = tournament.run_tournament(changed)
    assert {c.name: (c.pareto_rank, c.status) for c in first.candidates} == {
        c.name: (c.pareto_rank, c.status) for c in second.candidates
    }
