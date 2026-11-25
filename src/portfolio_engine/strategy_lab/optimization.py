"""Portfolio allocations via Skfolio; historical execution remains in BT."""

from dataclasses import dataclass
import hashlib
import warnings
from typing import Mapping

import cvxpy as cp
import numpy as np
import pandas as pd
from skfolio import RiskMeasure
from skfolio.optimization import (EqualWeighted, HierarchicalRiskParity, MaximumDiversification,
                                  MeanRisk, ObjectiveFunction, RiskBudgeting)

from portfolio_engine.strategy_lab.backtest import _load_inputs, run_backtest


METHODS = ("equal_weight", "min_variance", "markowitz", "max_sharpe", "risk_parity", "hrp", "max_diversification", "min_cvar")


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
        if method not in {"min_variance", "markowitz", "min_cvar"}:
            raise ValueError("Global turnover constraint is not supported for this method")
    if frontier_size is not None and max_turnover is not None:
        raise ValueError("Frontier with turnover limit is not supported")
    constraints, right = [], []
    if max_exposure is not None:
        constraints.append(factors); right.append(max_exposure)
    if min_exposure is not None:
        constraints.append(-factors); right.append(-min_exposure)
    common = {"min_weights": lower, "max_weights": upper}
    if constraints and method not in {"equal_weight", "hrp"}:
        common.update(left_inequality=np.array(constraints), right_inequality=np.array(right))
    if max_turnover is not None:
        common["add_constraints"] = lambda w: cp.norm1(w - previous) <= 2 * max_turnover
    if method == "equal_weight":
        model = EqualWeighted()
    elif method == "risk_parity":
        model = RiskBudgeting(**common)
    elif method == "hrp":
        model = HierarchicalRiskParity(**common)
    elif method == "max_diversification":
        model = MaximumDiversification(**common)
    else:
        kwargs = dict(common)
        if method == "markowitz":
            kwargs.update(objective_function=ObjectiveFunction.MAXIMIZE_UTILITY, risk_aversion=risk_aversion)
        elif method == "max_sharpe":
            kwargs.update(objective_function=ObjectiveFunction.MAXIMIZE_RATIO,
                          risk_measure=RiskMeasure.STANDARD_DEVIATION,
                          risk_free_rate=(1 + risk_free) ** (1 / annualization) - 1)
        elif method == "min_cvar":
            kwargs.update(risk_measure=RiskMeasure.CVAR, cvar_beta=cvar_confidence, solver="SCIPY")
        if frontier_size is not None:
            kwargs["efficient_frontier_size"] = frontier_size
        model = MeanRisk(**kwargs)
    with warnings.catch_warnings():
        warnings.filterwarnings("error", message="Solution may be inaccurate.*", category=UserWarning)
        try:
            model.fit(returns)
        except UserWarning as exc:
            raise ValueError("Optimizer returned an inaccurate solution") from exc
    raw = np.asarray(model.weights_, dtype=float)
    rows = np.atleast_2d(raw)
    if not np.isfinite(rows).all() or (rows < -1e-6).any() or (rows > 1 + 1e-6).any():
        raise ValueError("Solver returned invalid weights")
    # Correct floating-point residue only, then verify all constraints again.
    clean = np.clip(rows, 0, 1)
    clean = clean / clean.sum(axis=1, keepdims=True)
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
    frontier = [{"weights": dict(zip(names, row.tolist())), "expected_return": float(row @ mean * annualization),
                 "volatility": float(np.sqrt(row @ cov @ row * annualization))} for row in clean] if frontier_size else None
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
             allow_index_proxy: bool = False, **options) -> OptimizationResult:
    """Optimize one Data Engine sample; this is in-sample descriptive research."""
    if len(set(assets)) != len(assets):
        raise ValueError("Assets must be unique")
    levels, metadata = _load_inputs(dict.fromkeys(assets, 0.0), start, end, currency, None, allow_index_proxy)
    if levels.isna().any().any() or not np.isfinite(levels.to_numpy(dtype=float)).all() or (levels <= 0).any().any():
        raise ValueError("Prices must be finite, positive and share all sessions")
    result = optimize_returns(levels.pct_change(fill_method=None).iloc[1:], method, **options)
    result.metadata.update({"series": metadata, "currency": currency, "index_proxy": allow_index_proxy,
                            "input_hash_sha256": hashlib.sha256(pd.util.hash_pandas_object(levels, index=True).values.tobytes()).hexdigest(),
                            "warning": "In-sample descriptive optimization; revisions and historical availability are not verified."})
    return result


def historical_backtest(assets: list[str], start: str, end: str, *, currency: str, method: str,
                        lookback: int = 252, frequency: str = "monthly", availability: str | None = None,
                        allow_index_proxy: bool = False, benchmark: str | None = None,
                        fee_rate: float = 0.0, leverage: Mapping[str, float] | None = None,
                        **options):
    """Reoptimize using trailing, lagged returns and delegate execution to BT."""
    if availability != "assumed_next_session":
        raise ValueError("Historical optimization requires exploratory availability='assumed_next_session'")
    if options.get("max_turnover") is not None or options.get("previous_weights") is not None:
        raise ValueError("Historical turnover constraints require actual pre-trade weights and are not supported")
    if isinstance(lookback, bool) or not isinstance(lookback, int) or lookback < 3:
        raise ValueError("lookback must be at least three returns")
    if frequency not in {"monthly", "quarterly", "yearly"}:
        raise ValueError("Unsupported reoptimization frequency")
    if len(assets) < 2 or len(set(assets)) != len(assets):
        raise ValueError("At least two distinct assets are required")
    if leverage is not None:
        if options.get("exposure_factors") is not None and options["exposure_factors"] != leverage:
            raise ValueError("Optimization and backtest exposure factors must match")
        options.setdefault("exposure_factors", leverage)
    universe = dict.fromkeys(assets, 0.0)
    levels, metadata = _load_inputs(universe, start, end, currency, benchmark, allow_index_proxy)
    if levels.isna().any().any() or not np.isfinite(levels.to_numpy(dtype=float)).all() or (levels <= 0).any().any():
        raise ValueError("Prices must be finite, positive and share all sessions")
    returns = levels[assets].pct_change(fill_method=None)
    periods = levels.index.to_period({"monthly": "M", "quarterly": "Q", "yearly": "Y"}[frequency])
    decisions = {}
    for i in range(len(levels) - 1):
        if i and periods[i] == periods[i - 1]:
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
                            fee_rate=fee_rate, leverage=leverage, allow_index_proxy=allow_index_proxy,
                            availability=availability)
    # Refuse a result if the source changed between the optimization and BT reads.
    fingerprint = hashlib.sha256(pd.util.hash_pandas_object(levels, index=True).values.tobytes()).hexdigest()
    if backtest.metadata["input_hash_sha256"] != fingerprint:
        raise RuntimeError("Data changed between optimization and backtest")
    backtest.metadata.update({"optimization": {"method": method, "lookback": lookback, "frequency": frequency,
                                               "options": options, "series": metadata},
                              "warning": "Exploratory historical optimization; revisions and historical availability are not verified."})
    return backtest
