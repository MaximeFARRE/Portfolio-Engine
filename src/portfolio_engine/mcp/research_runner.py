"""Research tournament orchestrator and Pareto frontier tools for MCP."""

from __future__ import annotations

from typing import Any

import pandas as pd

from portfolio_engine.data.store import DataStore
from portfolio_engine.mcp.errors import McpError, McpErrorCode
from portfolio_engine.research.registry import (
    CandidateRecord,
    ExperimentRegistry,
)
from portfolio_engine.research.tournament import (
    ResearchTournament,
    TournamentConfig,
)
from portfolio_engine.strategies.definition import (
    AllocationSpec,
    ConstraintsSpec,
    StrategyDefinition,
)
from portfolio_engine.strategies.registry import StrategyRegistry


def run_tournament_research(
    universe: list[str],
    benchmark: str | None = None,
    train_start: str = "2018-01-01",
    train_end: str = "2020-12-31",
    val_start: str | None = "2021-01-01",
    val_end: str | None = "2021-12-31",
    oos_start: str | None = "2022-01-01",
    oos_end: str | None = "2023-12-31",
    holdout_start: str | None = "2024-01-01",
    holdout_end: str | None = "2024-12-31",
    rebalance_frequency: str = "monthly",
    transaction_cost_bps: float = 5.0,
    slippage_bps: float = 5.0,
    min_weight: float = 0.0,
    max_weight: float = 1.0,
    experiment_name: str | None = None,
    data_store: DataStore | None = None,
) -> dict[str, Any]:
    """Execute research tournament across candidates and temporal splits."""
    clean_universe = [s.strip().upper() for s in universe if s.strip()]
    if len(clean_universe) < 2:
        raise McpError(
            code=McpErrorCode.INVALID_ARGUMENTS,
            message="Universe must contain at least 2 instruments.",
            suggestion="Provide at least 2 symbols, e.g. ['SPY', 'TLT'].",
        )

    store = data_store or DataStore()
    symbols_to_load = list(clean_universe)
    if benchmark and benchmark.strip().upper() not in symbols_to_load:
        symbols_to_load.append(benchmark.strip().upper())

    try:
        market_prices, tr_prices = store.get_aligned_prices(
            symbols_to_load, start=train_start, end=holdout_end or oos_end or train_end
        )
    except Exception as exc:  # noqa: BLE001
        raise McpError(
            code=McpErrorCode.INSUFFICIENT_HISTORY,
            message=f"Failed to fetch market data: {exc}",
            suggestion="Verify instrument history via get_data_quality.",
        ) from exc

    if len(market_prices) < 40:
        raise McpError(
            code=McpErrorCode.INSUFFICIENT_HISTORY,
            message=(
                f"Insufficient market observations ({len(market_prices)}) "
                f"for tournament. At least 40 observations required."
            ),
            suggestion="Broaden date range or ingest older historical bars.",
        )

    config = TournamentConfig(
        universe=clean_universe,
        benchmark=benchmark.strip().upper() if benchmark else None,
        train_start=train_start,
        train_end=train_end,
        val_start=val_start,
        val_end=val_end,
        oos_start=oos_start,
        oos_end=oos_end,
        holdout_start=holdout_start,
        holdout_end=holdout_end,
        rebalance_frequency=rebalance_frequency,
        transaction_cost_rate=transaction_cost_bps / 10_000.0,
        slippage_rate=slippage_bps / 10_000.0,
        min_weight=min_weight,
        max_weight=max_weight,
    )

    registry = ExperimentRegistry(store)
    tournament = ResearchTournament(
        config=config, datastore=store, registry=registry
    )

    strat_market = market_prices[clean_universe].copy()
    strat_tr = tr_prices[clean_universe].copy()

    if getattr(strat_market.index, "tz", None) is not None:
        strat_market.index = pd.DatetimeIndex(strat_market.index).tz_localize(None)
    if getattr(strat_tr.index, "tz", None) is not None:
        strat_tr.index = pd.DatetimeIndex(strat_tr.index).tz_localize(None)

    record = tournament.run_tournament(
        prices=strat_market,
        total_return_prices=strat_tr,
        experiment_name=experiment_name,
    )

    candidates_summary: list[dict[str, Any]] = []
    for c in record.candidates:
        tr_m = c.train_metrics or {}
        val_m = c.val_metrics or {}
        oos_m = c.oos_metrics or {}
        candidates_summary.append(
            {
                "candidate_id": c.candidate_id,
                "name": c.name,
                "method": c.method,
                "is_pareto": c.is_pareto,
                "pareto_rank": c.pareto_rank,
                "status": c.status,
                "train_sharpe": tr_m.get("sharpe_ratio"),
                "val_sharpe": (
                    val_m.get("sharpe_ratio") if c.val_metrics else None
                ),
                "oos_sharpe": (
                    oos_m.get("sharpe_ratio") if c.oos_metrics else None
                ),
                "oos_max_drawdown": (
                    oos_m.get("max_drawdown") if c.oos_metrics else None
                ),
                "oos_cagr": oos_m.get("cagr") if c.oos_metrics else None,
            }
        )

    # Sort candidates by pareto_rank ascending, then oos_sharpe descending
    candidates_summary.sort(
        key=lambda x: (
            x["pareto_rank"],
            -(x["oos_sharpe"] if x["oos_sharpe"] is not None else -999.0),
        )
    )

    pareto_count = sum(1 for c in record.candidates if c.is_pareto)

    return {
        "status": "COMPLETED",
        "experiment_id": record.experiment_id,
        "name": record.name,
        "universe": record.universe,
        "benchmark": record.benchmark,
        "candidates_count": len(record.candidates),
        "pareto_candidates_count": pareto_count,
        "splits": {
            "train": [record.train_start, record.train_end],
            "val": [record.val_start, record.val_end],
            "oos": [record.oos_start, record.oos_end],
            "holdout_quarantined": True,
        },
        "top_candidates": candidates_summary,
    }


def get_pareto_frontier(
    experiment_id: str,
    data_store: DataStore | None = None,
) -> dict[str, Any]:
    """Retrieve non-dominated Pareto frontier candidates for a research experiment."""
    store = data_store or DataStore()
    registry = ExperimentRegistry(store)

    clean_id = experiment_id.strip()
    exp = registry.get_experiment(clean_id)
    if not exp:
        raise McpError(
            code=McpErrorCode.INSTRUMENT_NOT_FOUND,
            message=f"Research experiment '{clean_id}' does not exist.",
            suggestion="Verify experiment_id returned by run_strategy_tournament.",
        )

    pareto_candidates: list[dict[str, Any]] = []
    for c in exp.candidates:
        if c.is_pareto:
            pareto_candidates.append(
                {
                    "candidate_id": c.candidate_id,
                    "name": c.name,
                    "method": c.method,
                    "parameters": c.parameters,
                    "pareto_rank": c.pareto_rank,
                    "status": c.status,
                    "train_metrics": c.train_metrics,
                    "val_metrics": c.val_metrics,
                    "oos_metrics": c.oos_metrics,
                }
            )

    return {
        "experiment_id": exp.experiment_id,
        "experiment_name": exp.name,
        "universe": exp.universe,
        "pareto_count": len(pareto_candidates),
        "pareto_candidates": pareto_candidates,
    }


def save_candidate_as_strategy(
    experiment_id: str,
    candidate_id: str,
    strategy_name: str | None = None,
    data_store: DataStore | None = None,
    strategy_registry: StrategyRegistry | None = None,
) -> dict[str, Any]:
    """Promote a research tournament candidate into a registered strategy."""
    store = data_store or DataStore()
    exp_reg = ExperimentRegistry(store)
    strat_reg = strategy_registry or StrategyRegistry(store)

    clean_eid = experiment_id.strip()
    clean_cid = candidate_id.strip()

    exp = exp_reg.get_experiment(clean_eid)
    if not exp:
        raise McpError(
            code=McpErrorCode.INSTRUMENT_NOT_FOUND,
            message=f"Research experiment '{clean_eid}' not found.",
            suggestion="Call list_experiments to inspect valid experiment IDs.",
        )

    target_candidate: CandidateRecord | None = None
    for c in exp.candidates:
        if c.candidate_id == clean_cid:
            target_candidate = c
            break

    if not target_candidate:
        raise McpError(
            code=McpErrorCode.INSTRUMENT_NOT_FOUND,
            message=f"Candidate '{clean_cid}' not found in experiment '{clean_eid}'.",
            suggestion="Call get_pareto_front to inspect candidate IDs.",
        )

    # Convert candidate to StrategyDefinition
    final_name = (
        strategy_name.strip()
        if strategy_name and strategy_name.strip()
        else f"{exp.name} - {target_candidate.name}"
    )

    rebalance_freq = exp.config.get("rebalance_frequency", "monthly")
    lower_b = float(target_candidate.parameters.get("lower_bounds", 0.0))
    upper_b = float(target_candidate.parameters.get("upper_bounds", 1.0))

    cov_raw = target_candidate.parameters.get("covariance_estimator")
    cov_est: Any = (
        cov_raw if cov_raw in ("ledoit_wolf", "sample", "ewma") else "ledoit_wolf"
    )
    lookback = int(target_candidate.parameters.get("lookback_periods", 252))

    strat_def = StrategyDefinition(
        name=final_name,
        universe=list(exp.universe),
        allocation=AllocationSpec(
            type=target_candidate.method,
            covariance_estimator=cov_est,
            lookback_periods=lookback,
            parameters=target_candidate.parameters,
        ),
        constraints=ConstraintsSpec(
            lower_bounds=lower_b,
            upper_bounds=upper_b,
        ),
        rebalance=rebalance_freq,
        metadata={
            "source": "research_tournament",
            "notes": (
                f"Promoted from research experiment {clean_eid} "
                f"(candidate {clean_cid}, Pareto rank {target_candidate.pareto_rank})"
            ),
        },
    )

    strategy_id = strat_reg.save_strategy(strat_def)

    return {
        "status": "CREATED",
        "strategy_id": strategy_id,
        "name": final_name,
        "candidate_id": clean_cid,
        "experiment_id": clean_eid,
        "definition": strat_def.model_dump(),
    }
