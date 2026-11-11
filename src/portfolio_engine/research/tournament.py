"""Research Tournament Engine for Train/Val/OOS validation and Pareto ranking."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd

from portfolio_engine.analytics.returns import (
    annualized_volatility,
    cagr,
    calmar_ratio,
    maximum_drawdown,
    sharpe_ratio,
    simple_returns,
    sortino_ratio,
)
from portfolio_engine.backtest.engine import (
    annualized_turnover,
    run_backtest,
    total_transaction_cost,
)
from portfolio_engine.backtest.execution import ExecutionConfig
from portfolio_engine.data.store import DataStore, get_default_datastore
from portfolio_engine.research.pareto import non_dominated_sort
from portfolio_engine.research.registry import (
    CandidateRecord,
    ExperimentRecord,
    ExperimentRegistry,
)
from portfolio_engine.risk.metrics import historical_cvar
from portfolio_engine.strategies.strategy import OptimizationStrategy
from portfolio_engine.validation.splits import walk_forward_splits
from portfolio_engine.validation.walk_forward import walk_forward_backtest

if TYPE_CHECKING:
    from portfolio_engine.backtest.types import BacktestResult


@dataclass(frozen=True, slots=True)
class TournamentConfig:
    """Specification of universe, temporal splits, and cost assumptions."""

    universe: list[str]
    benchmark: str | None = None
    train_start: str = "2015-01-01"
    train_end: str = "2019-12-31"
    val_start: str | None = "2020-01-01"
    val_end: str | None = "2021-12-31"
    oos_start: str | None = "2022-01-01"
    oos_end: str | None = "2023-12-31"
    holdout_start: str | None = "2024-01-01"
    holdout_end: str | None = "2024-12-31"
    initial_cash: float = 100_000.0
    rebalance_frequency: str = "monthly"
    transaction_cost_rate: float = 0.0005  # 5 bps
    slippage_rate: float = 0.0005  # 5 bps
    risk_free_rate: float = 0.02
    min_weight: float = 0.0
    max_weight: float = 1.0
    baseline_weights: dict[str, float] | None = None
    custom_candidates: list[OptimizationStrategy] | None = None


def get_default_candidate_pool(
    config: TournamentConfig,
) -> list[OptimizationStrategy]:
    """Build candidate strategies across the 8 optimization methods."""
    candidates: list[OptimizationStrategy] = [
        OptimizationStrategy(
            name="Equal Weight",
            method="equal_weight",
        ),
        OptimizationStrategy(
            name="Min Variance (Ledoit-Wolf)",
            method="minimum_variance",
            covariance_estimator="ledoit_wolf",
            lower_bounds=config.min_weight,
            upper_bounds=config.max_weight,
        ),
        OptimizationStrategy(
            name="Min Variance (Sample)",
            method="minimum_variance",
            covariance_estimator="sample",
            lower_bounds=config.min_weight,
            upper_bounds=config.max_weight,
        ),
        OptimizationStrategy(
            name="Max Sharpe (Ledoit-Wolf)",
            method="maximum_sharpe",
            covariance_estimator="ledoit_wolf",
            risk_free_rate=config.risk_free_rate,
            lower_bounds=config.min_weight,
            upper_bounds=config.max_weight,
        ),
        OptimizationStrategy(
            name="Max Sharpe (Sample)",
            method="maximum_sharpe",
            covariance_estimator="sample",
            risk_free_rate=config.risk_free_rate,
            lower_bounds=config.min_weight,
            upper_bounds=config.max_weight,
        ),
        OptimizationStrategy(
            name="Equal Risk Contribution",
            method="equal_risk_contribution",
            covariance_estimator="ledoit_wolf",
        ),
        OptimizationStrategy(
            name="Maximum Diversification",
            method="maximum_diversification",
            covariance_estimator="ledoit_wolf",
            lower_bounds=config.min_weight,
            upper_bounds=config.max_weight,
        ),
        OptimizationStrategy(
            name="Hierarchical Risk Parity",
            method="hierarchical_risk_parity",
            covariance_estimator="ledoit_wolf",
        ),
        OptimizationStrategy(
            name="Minimum CVaR (95%)",
            method="minimum_cvar",
            cvar_confidence=0.95,
            lower_bounds=config.min_weight,
            upper_bounds=config.max_weight,
        ),
    ]

    if config.baseline_weights:
        candidates.insert(
            0,
            OptimizationStrategy(
                name="Baseline Allocation",
                method="fixed_allocation",
                fixed_weights=config.baseline_weights,
            ),
        )

    return candidates


def compute_evaluation_metrics(
    result: BacktestResult,
    risk_free_rate: float = 0.0,
    annualization_factor: float = 252.0,
) -> dict[str, float]:
    """Extract standard performance, risk, and turnover metrics from BacktestResult."""
    nav = result.nav
    if len(nav) < 2:
        return {
            "cagr": 0.0,
            "annualized_volatility": 0.0,
            "sharpe_ratio": 0.0,
            "sortino_ratio": 0.0,
            "max_drawdown": 0.0,
            "calmar_ratio": 0.0,
            "cvar_95": 0.0,
            "turnover": 0.0,
            "total_commission": 0.0,
        }

    rets = simple_returns(nav).dropna()
    if len(rets) < 2:
        return {
            "cagr": 0.0,
            "annualized_volatility": 0.0,
            "sharpe_ratio": 0.0,
            "sortino_ratio": 0.0,
            "max_drawdown": 0.0,
            "calmar_ratio": 0.0,
            "cvar_95": 0.0,
            "turnover": 0.0,
            "total_commission": 0.0,
        }

    cagr_val = cagr(nav)
    vol_val = annualized_volatility(rets, periods_per_year=annualization_factor)
    try:
        sharpe_val = sharpe_ratio(
            rets,
            periods_per_year=annualization_factor,
            annual_risk_free_rate=risk_free_rate,
        )
    except Exception:
        sharpe_val = 0.0

    try:
        sortino_val = sortino_ratio(
            rets,
            periods_per_year=annualization_factor,
            annual_risk_free_rate=risk_free_rate,
        )
    except Exception:
        sortino_val = 0.0

    max_dd_val = maximum_drawdown(rets)
    try:
        calmar_val = calmar_ratio(rets, periods_per_year=annualization_factor)
    except Exception:
        calmar_val = 0.0

    try:
        cvar_val = float(historical_cvar(rets, confidence=0.95))
    except Exception:
        cvar_val = 0.0

    turnover_val = annualized_turnover(result, annualization_factor)
    total_commission = total_transaction_cost(result)

    return {
        "cagr": round(cagr_val, 6),
        "annualized_volatility": round(vol_val, 6),
        "sharpe_ratio": round(sharpe_val, 6),
        "sortino_ratio": round(sortino_val, 6),
        "max_drawdown": round(max_dd_val, 6),
        "calmar_ratio": round(calmar_val, 6),
        "cvar_95": round(cvar_val, 6),
        "turnover": round(turnover_val, 6),
        "total_commission": round(total_commission, 2),
    }


def _get_rebalance_dates(
    index: pd.DatetimeIndex | pd.Index[Any],
    frequency: str = "monthly",
) -> list[pd.Timestamp]:
    dt_index = pd.DatetimeIndex(index)
    if len(dt_index) < 2:
        return []

    freq_code = {
        "monthly": "M",
        "quarterly": "Q",
        "annual": "Y",
    }.get(frequency.lower(), "M")

    period_ends = (
        pd.Series(dt_index, index=dt_index)
        .groupby(dt_index.to_period(freq_code))
        .last()
    )

    dates: list[pd.Timestamp] = [dt_index[0]]
    for pe in period_ends:
        ts = pd.Timestamp(pe)
        if ts > dt_index[0] and ts < dt_index[-1]:
            dates.append(ts)
    return dates


class ResearchTournament:
    """Orchestrator for candidate strategy tournaments and Pareto evaluations."""

    def __init__(
        self,
        config: TournamentConfig,
        datastore: DataStore | None = None,
        registry: ExperimentRegistry | None = None,
    ) -> None:
        self.config = config
        self.store = datastore or get_default_datastore()
        self.registry = registry or ExperimentRegistry(self.store)

    def run_tournament(
        self,
        prices: pd.DataFrame,
        total_return_prices: pd.DataFrame | None = None,
        experiment_name: str | None = None,
    ) -> ExperimentRecord:
        """Run candidate tournament across Train, Val, and Walk-Forward OOS windows.

        The final holdout period is strictly quarantined and NOT revealed here.
        """
        if not isinstance(prices.index, pd.DatetimeIndex):
            raise TypeError("prices must have a pd.DatetimeIndex")

        candidates = self.config.custom_candidates or get_default_candidate_pool(
            self.config
        )
        exec_cfg = ExecutionConfig(
            transaction_cost_rate=self.config.transaction_cost_rate,
            slippage_rate=self.config.slippage_rate,
        )

        exp_id = f"exp_{uuid.uuid4().hex[:10]}"
        exp_name = (
            experiment_name
            or f"Tournament {datetime.now(UTC).strftime('%Y-%m-%d %H:%M')}"
        )

        # 1. Train Window Evaluation
        tr_mask = (prices.index >= pd.Timestamp(self.config.train_start)) & (
            prices.index <= pd.Timestamp(self.config.train_end)
        )
        tr_prices = prices.loc[tr_mask]
        tr_tr_prices = (
            total_return_prices.loc[tr_mask]
            if total_return_prices is not None
            else None
        )
        tr_rebal_dates = _get_rebalance_dates(
            tr_prices.index, self.config.rebalance_frequency
        )

        train_metrics_map: dict[str, dict[str, float]] = {}
        candidate_errors: dict[str, str] = {}
        for cand in candidates:
            try:
                signals = cand.generate_signals(tr_prices, tr_rebal_dates)
                res = run_backtest(
                    prices=tr_prices,
                    signals=signals,
                    initial_cash=self.config.initial_cash,
                    execution_config=exec_cfg,
                    total_return_prices=tr_tr_prices,
                )
                train_metrics_map[cand.name] = compute_evaluation_metrics(
                    res, self.config.risk_free_rate
                )
            except (ArithmeticError, RuntimeError, ValueError) as exc:
                candidate_errors[cand.name] = f"train: {exc}"

        # 2. Validation Window Evaluation (if specified)
        val_metrics_map: dict[str, dict[str, float]] = {}
        if self.config.val_start and self.config.val_end:
            val_mask = (prices.index >= pd.Timestamp(self.config.val_start)) & (
                prices.index <= pd.Timestamp(self.config.val_end)
            )
            val_prices = prices.loc[val_mask]
            val_tr_prices = (
                total_return_prices.loc[val_mask]
                if total_return_prices is not None
                else None
            )
            val_rebal_dates = _get_rebalance_dates(
                val_prices.index, self.config.rebalance_frequency
            )
            for cand in candidates:
                if cand.name in candidate_errors:
                    continue
                try:
                    signals = {}
                    for signal_date in val_rebal_dates:
                        signals.update(cand.generate_signals(prices.loc[:signal_date], [signal_date]))
                    res = run_backtest(
                        prices=val_prices,
                        signals=signals,
                        initial_cash=self.config.initial_cash,
                        execution_config=exec_cfg,
                        total_return_prices=val_tr_prices,
                    )
                    val_metrics_map[cand.name] = compute_evaluation_metrics(
                        res, self.config.risk_free_rate
                    )
                except (ArithmeticError, RuntimeError, ValueError) as exc:
                    candidate_errors[cand.name] = f"validation: {exc}"

        # 3. Walk-Forward OOS Window Evaluation (if specified)
        oos_errors: dict[str, str] = {}
        oos_metrics_map: dict[str, dict[str, float]] = {}
        if self.config.oos_start and self.config.oos_end:
            oos_mask = (prices.index >= pd.Timestamp(self.config.oos_start)) & (
                prices.index <= pd.Timestamp(self.config.oos_end)
            )
            oos_prices = prices.loc[oos_mask]
            oos_tr_prices = (
                total_return_prices.loc[oos_mask]
                if total_return_prices is not None
                else None
            )

            # Generate chronological folds adaptively
            n_obs = len(oos_prices)
            train_size = max(min(126, n_obs // 2), 5)
            test_size = max(min(63, n_obs // 4), 3)
            while train_size + test_size > n_obs and train_size > 5:
                train_size -= 1
            while train_size + test_size > n_obs and test_size > 2:
                test_size -= 1
            step_size = test_size

            folds = (
                walk_forward_splits(
                    pd.DatetimeIndex(oos_prices.index),
                    train_size=train_size,
                    test_size=test_size,
                    step_size=step_size,
                )
                if (
                    train_size + test_size <= n_obs
                    and train_size >= 5
                    and test_size >= 2
                )
                else ()
            )

            if folds:
                for cand in candidates:
                    if cand.name in candidate_errors:
                        continue
                    try:
                        res_oos = walk_forward_backtest(
                            prices=oos_prices,
                            strategy=cand,
                            folds=folds,
                            initial_cash=self.config.initial_cash,
                            execution_config=exec_cfg,
                            total_return_prices=oos_tr_prices,
                            rebalance_frequency=self.config.rebalance_frequency,
                        )
                        oos_metrics_map[cand.name] = compute_evaluation_metrics(
                            res_oos, self.config.risk_free_rate
                        )
                    except (ArithmeticError, RuntimeError, ValueError) as exc:
                        oos_errors[cand.name] = f"walk-forward OOS: {exc}"

        # 4. Multi-Objective Pareto Sorting
        # Select on validation (or training); OOS metrics remain an evaluation.
        ranking_source = val_metrics_map or train_metrics_map
        eligible_indices = [
            i
            for i, cand in enumerate(candidates)
            if cand.name in ranking_source and cand.name not in candidate_errors
        ]
        if not eligible_indices:
            reasons = "; ".join(candidate_errors.values())
            raise ValueError(f"all tournament candidates failed: {reasons}")

        scores_list: list[list[float]] = []
        for candidate_index in eligible_indices:
            m = ranking_source[candidates[candidate_index].name]
            # Objectives: Sharpe, MaxDD closest to zero, CAGR, and low turnover.
            scores_list.append(
                [
                    m["sharpe_ratio"],
                    m["max_drawdown"],
                    m["cagr"],
                    m["turnover"],
                ]
            )

        scores_arr = np.array(scores_list, dtype=float)
        eligible_pareto, eligible_ranks = non_dominated_sort(
            scores_arr, maximize=[True, True, True, False]
        )
        is_pareto = np.zeros(len(candidates), dtype=bool)
        pareto_ranks = np.full(len(candidates), len(eligible_indices) + 1, dtype=int)
        for result_index, candidate_index in enumerate(eligible_indices):
            is_pareto[candidate_index] = eligible_pareto[result_index]
            pareto_ranks[candidate_index] = eligible_ranks[result_index]

        candidate_records: list[CandidateRecord] = []
        for i, cand in enumerate(candidates):
            c_id = f"cand_{uuid.uuid4().hex[:8]}"
            is_p = bool(is_pareto[i])
            p_rank = int(pareto_ranks[i])
            eval_metrics = ranking_source.get(cand.name, {})
            sh = eval_metrics.get("sharpe_ratio", 0.0)
            dd = eval_metrics.get("max_drawdown", -1.0)

            if cand.name in candidate_errors:
                status = "FAILED"
            elif is_p:
                status = "PARETO_OPTIMAL"
            elif sh > 0.0 and dd > -0.60:
                status = "QUALIFIED"
            else:
                status = "REJECTED"

            params: dict[str, Any] = {
                "method": cand.method,
                "covariance_estimator": cand.covariance_estimator,
                "lookback_periods": cand.lookback_periods,
                "lower_bounds": cand.lower_bounds,
                "upper_bounds": cand.upper_bounds,
            }
            if cand.name in candidate_errors:
                params["evaluation_error"] = candidate_errors[cand.name]

            if cand.name in oos_errors:
                params["oos_error"] = oos_errors[cand.name]

            candidate_records.append(
                CandidateRecord(
                    candidate_id=c_id,
                    experiment_id=exp_id,
                    name=cand.name,
                    method=cand.method,
                    parameters=params,
                    train_metrics=train_metrics_map.get(cand.name, {}),
                    val_metrics=val_metrics_map.get(cand.name)
                    if val_metrics_map
                    else None,
                    oos_metrics=oos_metrics_map.get(cand.name)
                    if oos_metrics_map
                    else None,
                    holdout_metrics=None,  # Quarantined
                    is_pareto=is_p,
                    pareto_rank=p_rank,
                    status=status,
                )
            )

        # Sort candidate records: Pareto first, then by rank, then Sharpe
        candidate_records.sort(
            key=lambda c: (
                0 if c.is_pareto else 1,
                c.pareto_rank,
                -c.train_metrics.get("sharpe_ratio", 0.0),
            )
        )

        experiment = ExperimentRecord(
            experiment_id=exp_id,
            name=exp_name,
            created_at=datetime.now(UTC),
            universe=self.config.universe,
            benchmark=self.config.benchmark,
            train_start=self.config.train_start,
            train_end=self.config.train_end,
            val_start=self.config.val_start,
            val_end=self.config.val_end,
            oos_start=self.config.oos_start,
            oos_end=self.config.oos_end,
            holdout_start=self.config.holdout_start,
            holdout_end=self.config.holdout_end,
            holdout_revealed=False,
            config={
                "initial_cash": self.config.initial_cash,
                "rebalance_frequency": self.config.rebalance_frequency,
                "transaction_cost_rate": self.config.transaction_cost_rate,
                "slippage_rate": self.config.slippage_rate,
                "risk_free_rate": self.config.risk_free_rate,
            },
            candidates=candidate_records,
        )

        self.registry.save_experiment(experiment)
        return experiment

    def reveal_holdout(
        self,
        experiment_id: str,
        prices: pd.DataFrame,
        total_return_prices: pd.DataFrame | None = None,
    ) -> ExperimentRecord:
        """Explicitly reveal and compute quarantined Holdout performance."""
        experiment = self.registry.get_experiment(experiment_id)
        if experiment is None:
            raise ValueError(f"Experiment {experiment_id} not found")

        if not experiment.holdout_start or not experiment.holdout_end:
            raise ValueError("Experiment does not specify holdout dates")

        h_mask = (prices.index >= pd.Timestamp(experiment.holdout_start)) & (
            prices.index <= pd.Timestamp(experiment.holdout_end)
        )
        h_prices = prices.loc[h_mask]
        h_tr_prices = (
            total_return_prices.loc[h_mask] if total_return_prices is not None else None
        )
        h_rebal_dates = _get_rebalance_dates(
            h_prices.index, self.config.rebalance_frequency
        )

        exec_cfg = ExecutionConfig(
            transaction_cost_rate=self.config.transaction_cost_rate,
            slippage_rate=self.config.slippage_rate,
        )

        candidate_map = {
            c.name: c
            for c in (
                self.config.custom_candidates or get_default_candidate_pool(self.config)
            )
        }

        holdout_results: dict[str, dict[str, float]] = {}
        for cand_record in experiment.candidates:
            if cand_record.status == "FAILED":
                holdout_results[cand_record.candidate_id] = {}
                continue
            strategy = candidate_map.get(cand_record.name)
            if strategy is not None:
                signals = {}
                for signal_date in h_rebal_dates:
                    signals.update(strategy.generate_signals(prices.loc[:signal_date], [signal_date]))
                res = run_backtest(
                    prices=h_prices,
                    signals=signals,
                    initial_cash=self.config.initial_cash,
                    execution_config=exec_cfg,
                    total_return_prices=h_tr_prices,
                )
                metrics = compute_evaluation_metrics(res, self.config.risk_free_rate)
            else:
                metrics = {}
            holdout_results[cand_record.candidate_id] = metrics

        self.registry.reveal_holdout(experiment_id, holdout_results)
        updated_experiment = self.registry.get_experiment(experiment_id)
        assert updated_experiment is not None
        return updated_experiment
