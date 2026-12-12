"""Portfolio allocations via Skfolio; historical execution remains in BT."""

from dataclasses import dataclass
import warnings
from typing import Mapping

import cvxpy as cp
import numpy as np
import pandas as pd
from scipy.optimize import linprog
from skfolio import RiskMeasure
from skfolio.exceptions import OptimizationError
from skfolio.optimization import (EqualWeighted, HierarchicalRiskParity, MaximumDiversification,
                                  MeanRisk, NestedClustersOptimization, ObjectiveFunction, RiskBudgeting)
from skfolio.prior import BlackLitterman

from portfolio_engine import data
from portfolio_engine.strategy_lab.analytics import analyze
from portfolio_engine.strategy_lab.backtest import run_backtest
from portfolio_engine.strategy_lab.periods import common_coverage, split_sessions_train_test


METHODS = (
    "equal_weight", "min_variance", "markowitz", "max_sharpe",
    "risk_parity", "hrp", "max_diversification", "min_cvar",
    "min_cdar", "nco", "black_litterman",
)
DEFAULT_COMPARE_METHODS = tuple(m for m in METHODS if m != "black_litterman")


@dataclass
class OptimizationResult:
    """Weights and ex-ante estimates for a single training sample."""

    weights: dict[str, float]
    expected_return: float
    volatility: float
    risk_contributions: dict[str, float]
    metadata: dict


def _vector(value, names, default, label):
    if isinstance(value, Mapping):
        if set(value) - set(names):
            raise ValueError(f"Unknown asset in {label}")
        values = np.array([value.get(n, default) for n in names], dtype=float)
    else:
        values = np.full(len(names), default if value is None else float(value))
    if not np.isfinite(values).all():
        raise ValueError(f"Invalid {label}")
    return values


def optimize_returns(
    returns: pd.DataFrame, method: str, *, min_weights=0.0, max_weights=1.0,
    exposure_factors: Mapping[str, float] | None = None,
    min_exposure: float | None = None, max_exposure: float | None = None,
    previous_weights: Mapping[str, float] | None = None, max_turnover: float | None = None,
    risk_aversion: float = 1.0, risk_free: float = 0.0, annualization: int = 252,
    cvar_confidence: float = 0.95, frontier_size: int | None = None,
    views: list[str] | None = None, view_confidences: list[float] | None = None,
    bl_tau: float = 0.05,
) -> OptimizationResult:
    """Optimize historical simple returns; no synthetic leverage or shorting.

    Weight and exposure limits apply at the decision. Turnover is half the
    sum of absolute changes from supplied previous fully invested weights.
    """
    if method not in METHODS:
        raise ValueError(f"Unknown optimization method: {method}")
    if not isinstance(returns, pd.DataFrame) or len(returns) < 3 or returns.shape[1] < 2:
        raise ValueError("At least three return observations and two assets are required")
    if returns.columns.has_duplicates or returns.index.has_duplicates or not returns.index.is_monotonic_increasing:
        raise ValueError("Returns must have unique, ordered dates and unique assets")
    if not np.isfinite(returns.to_numpy(dtype=float)).all() or (returns <= -1).any().any():
        raise ValueError("Returns must be finite, greater than -100%, and have no gaps")
    if isinstance(annualization, bool) or not isinstance(annualization, int) or annualization < 1:
        raise ValueError("annualization must be positive")
    if not np.isfinite(risk_free) or risk_free <= -1 or not np.isfinite(risk_aversion) or risk_aversion <= 0:
        raise ValueError("Invalid risk-free rate or risk aversion")
    if not np.isfinite(cvar_confidence) or not 0 < cvar_confidence < 1:
        raise ValueError("CVaR confidence must be between zero and one")
    if frontier_size is not None and (method != "min_variance" or isinstance(frontier_size, bool) or not isinstance(frontier_size, int) or frontier_size < 2):
        raise ValueError("Efficient frontier needs min_variance and at least two points")
    names = list(returns.columns)
    lower = _vector(min_weights, names, 0, "min_weights")
    upper = _vector(max_weights, names, 1, "max_weights")
    if (lower < 0).any() or (upper > 1).any() or (lower > upper).any() or lower.sum() > 1 or upper.sum() < 1:
        raise ValueError("Infeasible long-only fully invested weight bounds")
    factors = None if exposure_factors is None else _vector(exposure_factors, names, np.nan, "exposure_factors")
    if factors is not None and (factors < 0).any():
        raise ValueError("Exposure factors must be non-negative")
    if min_exposure is not None or max_exposure is not None:
        if factors is None or any(not np.isfinite(v) or v < 0 for v in (min_exposure, max_exposure) if v is not None):
            raise ValueError("Exposure limits require factors for every asset")
        if min_exposure is not None and max_exposure is not None and min_exposure > max_exposure:
            raise ValueError("Exposure bounds are infeasible")
    previous = None if previous_weights is None else _vector(previous_weights, names, np.nan, "previous_weights")
    if previous is not None and ((previous < 0).any() or not np.isclose(previous.sum(), 1, atol=1e-9)):
        raise ValueError("Previous weights must be long-only and fully invested")
    if max_turnover is not None:
        if previous is None or not np.isfinite(max_turnover) or not 0 <= max_turnover <= 1:
            raise ValueError("Turnover limit requires previous weights and a value between zero and one")
        if method not in {"min_variance", "markowitz", "min_cvar", "min_cdar", "black_litterman"}:
            raise ValueError("Global turnover constraint is not supported for this method")
    if frontier_size is not None and max_turnover is not None:
        raise ValueError("Frontier with turnover limit is not supported")
    if method == "black_litterman":
        if not views or not all(isinstance(v, str) and v.strip() for v in views):
            raise ValueError("black_litterman requires at least one non-empty view string")
        if not np.isfinite(bl_tau) or bl_tau <= 0:
            raise ValueError("bl_tau must be positive")
        if view_confidences is not None and (
            len(view_confidences) != len(views)
            or any(not np.isfinite(c) or not 0 < c <= 1 for c in view_confidences)
        ):
            raise ValueError("view_confidences must match views length with values in (0, 1]")
    constraints, right = [], []
    if max_exposure is not None:
        constraints.append(factors); right.append(max_exposure)
    if min_exposure is not None:
        constraints.append(-factors); right.append(-min_exposure)
    common = {"min_weights": lower, "max_weights": upper}
    if constraints and method not in {"equal_weight", "hrp", "nco"}:
        common.update(left_inequality=np.array(constraints), right_inequality=np.array(right))
    if max_turnover is not None:
        common["add_constraints"] = lambda w: cp.norm1(w - previous) <= 2 * max_turnover
    per_session_rf = (1 + risk_free) ** (1 / annualization) - 1
    if method == "max_sharpe" and (returns.mean() <= per_session_rf).all():
        raise ValueError("Maximum Sharpe requires a portfolio with positive expected excess return")
    if method == "equal_weight":
        model = EqualWeighted()
    elif method == "risk_parity":
        model = RiskBudgeting(**common)
    elif method == "hrp":
        model = HierarchicalRiskParity(**common)
    elif method == "nco":
        model = NestedClustersOptimization(inner_estimator=MeanRisk(), outer_estimator=MeanRisk())
    elif method == "max_diversification":
        model = MaximumDiversification(**common)
    else:
        kwargs = dict(common)
        if method == "markowitz":
            kwargs.update(objective_function=ObjectiveFunction.MAXIMIZE_UTILITY, risk_aversion=risk_aversion)
        elif method == "max_sharpe":
            kwargs.update(objective_function=ObjectiveFunction.MAXIMIZE_RATIO,
                          risk_measure=RiskMeasure.STANDARD_DEVIATION,
                          risk_free_rate=per_session_rf)
        elif method == "min_cvar":
            kwargs.update(risk_measure=RiskMeasure.CVAR, cvar_beta=cvar_confidence, solver="SCIPY")
        elif method == "min_cdar":
            kwargs.update(risk_measure=RiskMeasure.CDAR, cdar_beta=cvar_confidence, solver="SCIPY")
        elif method == "black_litterman":
            kwargs.update(
                objective_function=ObjectiveFunction.MAXIMIZE_UTILITY,
                risk_aversion=risk_aversion,
                prior_estimator=BlackLitterman(
                    views=list(views or ()),
                    view_confidences=list(view_confidences) if view_confidences is not None else None,
                    tau=bl_tau,
                    risk_free_rate=per_session_rf,
                ),
            )
        if frontier_size is not None:
            kwargs["efficient_frontier_size"] = frontier_size
        model = MeanRisk(**kwargs)
    with warnings.catch_warnings():
        warnings.filterwarnings("error", message="Solution may be inaccurate.*", category=UserWarning)
        try:
            model.fit(returns)
        except OptimizationError as exc:
            if method == "max_sharpe":
                excess = returns.mean().to_numpy() - per_session_rf
                feasible = linprog(-excess, A_ub=constraints or None, b_ub=right or None,
                                   A_eq=[np.ones(len(names))], b_eq=[1],
                                   bounds=list(zip(lower, upper)), method="highs")
                if feasible.success and -feasible.fun <= 0:
                    raise ValueError("Maximum Sharpe requires a feasible portfolio with positive expected excess return") from exc
            raise ValueError(f"{method} optimization failed: {exc}") from exc
        except UserWarning as exc:
            raise ValueError("Optimizer returned an inaccurate solution") from exc
    raw = np.asarray(model.weights_, dtype=float)
    rows = np.atleast_2d(raw)
    if not np.isfinite(rows).all() or (rows < -1e-6).any() or (rows > 1 + 1e-6).any():
        raise ValueError("Solver returned invalid weights")
    # Correct floating-point residue only, then verify all constraints again.
    clean = np.clip(rows, 0, 1)
    totals = clean.sum(axis=1, keepdims=True)
    if not np.allclose(totals, 1, rtol=0, atol=1e-5):
        raise ValueError("Solver did not return a fully invested solution")
    clean = clean / totals
    tol = 1e-5
    if (clean < lower - tol).any() or (clean > upper + tol).any():
        raise ValueError("Solution violates weight bounds")
    if factors is not None:
        exposures = clean @ factors
        if (min_exposure is not None and (exposures < min_exposure - tol).any()) or (max_exposure is not None and (exposures > max_exposure + tol).any()):
            raise ValueError("Method did not satisfy exposure limits")
    if max_turnover is not None and (np.abs(clean - previous).sum(axis=1) / 2 > max_turnover + tol).any():
        raise ValueError("Solution violates global turnover limit")
    prior = getattr(model, "prior_estimator_", None)
    distribution = getattr(prior, "return_distribution_", None)
    mean = returns.mean().to_numpy() if distribution is None else np.asarray(distribution.mu)
    cov = returns.cov().to_numpy() if distribution is None else np.asarray(distribution.covariance)
    weights = clean[0]
    variance = float(weights @ cov @ weights)
    if not np.isfinite(variance) or variance <= 0:
        raise ValueError("Portfolio variance must be positive")
    volatility = float(np.sqrt(variance * annualization))
    contributions = weights * (cov @ weights) / np.sqrt(variance) * np.sqrt(annualization)
    frontier = None
    if frontier_size:
        frontier = []
        for row in clean:
            row_variance = float(row @ cov @ row)
            if not np.isfinite(row_variance) or row_variance <= 0:
                raise ValueError("Portfolio variance must be positive")
            frontier.append({"weights": dict(zip(names, row.tolist())),
                             "expected_return": float(row @ mean * annualization),
                             "volatility": float(np.sqrt(row_variance * annualization))})
    return OptimizationResult(dict(zip(names, weights.tolist())), float(weights @ mean * annualization), volatility,
                              dict(zip(names, contributions.tolist())),
                              {"method": method, "annualization": annualization, "risk_free": risk_free,
                               "cvar_confidence": cvar_confidence, "risk_aversion": risk_aversion,
                               "training_start": str(returns.index[0]), "training_end": str(returns.index[-1]),
                               "frontier": frontier, "covariance": "Skfolio empirical sample covariance (ddof=1; PSD correction possible)", "numerical_cleanup": True,
                               "constraints": {"min_weights": min_weights, "max_weights": max_weights,
                                               "exposure_factors": exposure_factors, "min_exposure": min_exposure,
                                               "max_exposure": max_exposure},
                               "turnover_limit": max_turnover, "previous_weights": previous_weights})


def optimize(assets: list[str], start: str, end: str, *, currency: str, method: str,
             allow_index_proxy: bool = False, expected_sessions=None,
             calendar_policy: str = "strict", **options) -> OptimizationResult:
    """Optimize one Data Engine sample; this is in-sample descriptive research."""
    if len(set(assets)) != len(assets):
        raise ValueError("Assets must be unique")
    inputs = data.load_market_inputs(assets, start, end, currency,
                                     allow_index_proxy=allow_index_proxy, expected_sessions=expected_sessions,
                                     calendar_policy=calendar_policy)
    result = optimize_returns(inputs.levels.pct_change(fill_method=None).iloc[1:], method, **options)
    result.metadata.update(inputs.provenance(start, end))
    result.metadata.update({"currency": currency,
                            "warning": "In-sample optimization; historical availability and revisions are unverified."})
    return result


def historical_backtest(assets: list[str], start: str, end: str, *, currency: str, method: str,
                        lookback: int = 252, frequency: str = "monthly", availability: str | None = None,
                        allow_index_proxy: bool = False, benchmark: str | None = None,
                        fee_rate: float = 0.0, leverage: Mapping[str, float] | None = None,
                        initial_cash: float = 1_000_000.0, warmup_start=None, expected_sessions=None,
                        calendar_policy: str = "strict", _inputs: data.MarketInputs | None = None, **options):
    """Reoptimize using trailing, lagged returns and delegate execution to BT."""
    if availability != "assumed_next_session":
        raise ValueError("Historical optimization requires exploratory availability='assumed_next_session'")
    if options.get("frontier_size") is not None:
        raise ValueError("An efficient frontier is available only for single-sample allocation estimates")
    if options.get("max_turnover") is not None or options.get("previous_weights") is not None:
        raise ValueError("Historical turnover constraints require actual pre-trade weights and are not supported")
    if isinstance(lookback, bool) or not isinstance(lookback, int) or lookback < 3:
        raise ValueError("lookback must be at least three returns")
    if frequency not in {"monthly", "quarterly", "yearly"}:
        raise ValueError("Unsupported reoptimization frequency")
    if len(assets) < 2 or len(set(assets)) != len(assets):
        raise ValueError("At least two distinct assets are required")
    factors = options.pop("exposure_factors", None)
    if leverage is not None and factors is not None and factors != leverage:
        raise ValueError("Optimization and backtest exposure factors must match")
    factors = leverage if factors is None else factors
    if factors is not None and (not isinstance(factors, Mapping) or set(factors) != set(assets)):
        raise ValueError("Supply an exposure factor for every asset")
    options["exposure_factors"] = factors
    universe = dict.fromkeys(assets, 0.0)
    history_start = start if warmup_start is None else warmup_start
    if pd.Timestamp(history_start) > pd.Timestamp(start):
        raise ValueError("Warmup must start on or before the simulation start")
    inputs = _inputs or data.load_market_inputs(assets, history_start, end, currency,
                                               benchmark, allow_index_proxy, expected_sessions, calendar_policy)
    levels = inputs.window(history_start, end)
    returns = levels[assets].pct_change(fill_method=None)
    periods = levels.index.to_period({"monthly": "M", "quarterly": "Q", "yearly": "Y"}[frequency])
    decisions = {}
    first = levels.index.searchsorted(pd.Timestamp(start))
    for i in range(first, len(levels) - 1):
        if i != first and periods[i] == periods[i - 1]:
            continue
        # Decision on session i only sees returns through session i-1.
        sample = returns.iloc[max(1, i - lookback):i]
        if len(sample) < lookback:
            continue
        result = optimize_returns(sample, method, **options)
        decisions[levels.index[i].date().isoformat()] = result.weights
    if not decisions:
        raise ValueError("Insufficient history for any reoptimization")
    backtest = run_backtest(universe, start, end, currency=currency, benchmark=benchmark, decisions=decisions,
                            fee_rate=fee_rate, initial_cash=initial_cash, leverage=factors,
                            calendar_policy=calendar_policy, _inputs=inputs,
                            warmup_start=history_start, availability=availability)
    backtest.metadata.update({"optimization": {"method": method, "lookback": lookback,
                                               "frequency": frequency, "options": options},
                              "warning": "Exploratory optimization; historical availability and revisions are unverified."})
    return backtest


def compare_optimizations(
    assets: list[str],
    *,
    currency: str | None = None,
    methods: tuple[str, ...] | list[str] = DEFAULT_COMPARE_METHODS,
    train_start: str | None = None,
    train_end: str | None = None,
    test_start: str | None = None,
    test_end: str | None = None,
    train_ratio: float = 0.70,
    rebalance: str | None = "quarterly",
    fee_rate: float = 0.0,
    initial_cash: float = 1_000_000.0,
    allow_index_proxy: bool = False,
    calendar_policy: str = "intersection",
    min_weights=0.0,
    max_weights=1.0,
    exposure_factors: Mapping[str, float] | None = None,
    min_exposure: float | None = None,
    max_exposure: float | None = None,
    risk_aversion: float = 1.0,
    risk_free: float = 0.0,
    annualization: int = 252,
    cvar_confidence: float = 0.95,
    frontier_size: int | None = 15,
    _inputs: data.MarketInputs | None = None,
) -> dict:
    """Fit allocation optimizers on a training window and evaluate out-of-sample on a disjoint test window."""
    if len(assets) < 2 or len(set(assets)) != len(assets):
        raise ValueError("At least two distinct assets are required")
    selected_methods = list(dict.fromkeys(methods))
    if not selected_methods or any(m not in METHODS for m in selected_methods):
        raise ValueError("Invalid optimization method list")
    if rebalance not in (None, "monthly", "quarterly", "yearly"):
        raise ValueError("Unsupported rebalance frequency")

    explicit_dates = (train_start, train_end, test_start, test_end)
    if any(explicit_dates) and not all(explicit_dates):
        raise ValueError("Provide all four train/test dates or omit all of them for automatic splitting")

    if _inputs is not None:
        inputs = _inputs
        resolved_currency = currency or next(
            (info.get("currency") for info in inputs.series.values() if info.get("currency")), "USD"
        )
        if not all(explicit_dates):
            split = split_sessions_train_test(inputs.levels.index, train_ratio=train_ratio)
            train_start, train_end = split["train"]
            test_start, test_end = split["test"]
    else:
        if all(explicit_dates):
            resolved_currency = currency or common_coverage(
                assets, allow_index_proxy=allow_index_proxy
            )["currency"]
            if pd.Timestamp(train_start) >= pd.Timestamp(train_end):
                raise ValueError("train_start must be before train_end")
            if pd.Timestamp(train_end) >= pd.Timestamp(test_start):
                raise ValueError("test_start must be strictly after train_end")
            if pd.Timestamp(test_start) >= pd.Timestamp(test_end):
                raise ValueError("test_start must be before test_end")
            inputs = data.load_market_inputs(
                assets, train_start, test_end, resolved_currency,
                allow_index_proxy=allow_index_proxy, calendar_policy=calendar_policy,
            )
        else:
            cov = common_coverage(assets, currency=currency, allow_index_proxy=allow_index_proxy)
            resolved_currency = cov["currency"]
            inputs = data.load_market_inputs(
                assets, cov["first"], cov["last"], resolved_currency,
                allow_index_proxy=allow_index_proxy, calendar_policy=calendar_policy,
            )
            split = split_sessions_train_test(inputs.levels.index, train_ratio=train_ratio)
            train_start, train_end = split["train"]
            test_start, test_end = split["test"]

    train_levels = inputs.window(train_start, train_end)[assets]
    test_levels = inputs.window(test_start, test_end)[assets]
    if train_levels.index[-1] >= test_levels.index[0]:
        raise ValueError("Train and test periods must be strictly disjoint with no overlap")
    train_returns = train_levels.pct_change(fill_method=None).iloc[1:]
    if len(train_returns) < 3:
        raise ValueError("Training period requires at least three return observations")
    if len(test_levels) < 2:
        raise ValueError("Test period requires at least two sessions")

    strategy_spec = (
        {"name": "fixed_allocation", "frequency": rebalance, "availability_lag": 1}
        if rebalance is not None
        else {"name": "buy_hold", "frequency": "monthly", "availability_lag": 1}
    )

    results = []
    frontier = None
    base_opt_kwargs = dict(
        min_weights=min_weights,
        max_weights=max_weights,
        exposure_factors=exposure_factors,
        min_exposure=min_exposure,
        max_exposure=max_exposure,
        risk_aversion=risk_aversion,
        risk_free=risk_free,
        annualization=annualization,
        cvar_confidence=cvar_confidence,
    )
    if "min_variance" in selected_methods and frontier_size is not None:
        try:
            frontier_opt = optimize_returns(
                train_returns, "min_variance", frontier_size=frontier_size, **base_opt_kwargs
            )
            frontier = frontier_opt.metadata.get("frontier")
        except (ValueError, ArithmeticError, RuntimeError):
            frontier = None

    for method in selected_methods:
        try:
            opt = optimize_returns(train_returns, method, **base_opt_kwargs)
            bt = run_backtest(
                opt.weights, test_start, test_end,
                currency=resolved_currency,
                strategy=strategy_spec,
                fee_rate=fee_rate,
                initial_cash=initial_cash,
                allow_index_proxy=allow_index_proxy,
                calendar_policy=calendar_policy,
                _inputs=inputs,
            )
            analysis = analyze(bt, risk_free=risk_free, annualization=annualization)
            results.append({
                "method": method,
                "status": "ok",
                "error": None,
                "weights": opt.weights,
                "expected_return": opt.expected_return,
                "volatility": opt.volatility,
                "risk_contributions": opt.risk_contributions,
                "test_metrics": analysis.metrics,
                "test_base_100": analysis.base_100,
                "test_drawdown": analysis.drawdown,
                "strategy_spec": strategy_spec,
            })
        except (ValueError, ArithmeticError, RuntimeError) as exc:
            results.append({
                "method": method,
                "status": "error",
                "error": str(exc),
                "weights": None,
                "expected_return": None,
                "volatility": None,
                "risk_contributions": None,
                "test_metrics": None,
                "test_base_100": None,
                "test_drawdown": None,
                "strategy_spec": strategy_spec,
            })

    warnings_list = [
        info["data_quality"]["warning"]
        for info in inputs.series.values()
        if isinstance(info, dict) and info.get("data_quality", {}).get("warning")
    ]
    return {
        "assets": list(assets),
        "currency": resolved_currency,
        "rebalance": rebalance,
        "fee_rate": float(fee_rate),
        "initial_cash": float(initial_cash),
        "allow_index_proxy": bool(allow_index_proxy),
        "calendar_policy": calendar_policy,
        "periods": {
            "train": [train_levels.index[0].date().isoformat(), train_levels.index[-1].date().isoformat()],
            "test": [test_levels.index[0].date().isoformat(), test_levels.index[-1].date().isoformat()],
            "train_sessions": len(train_levels),
            "test_sessions": len(test_levels),
        },
        "results": results,
        "frontier": frontier,
        "warnings": warnings_list,
    }
