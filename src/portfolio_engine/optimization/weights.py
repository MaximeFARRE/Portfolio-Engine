"""Constrained portfolio construction from separately estimated inputs."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd
import scipy.cluster.hierarchy as sch  # type: ignore[import-untyped]
from scipy.optimize import linprog, minimize  # type: ignore[import-untyped]
from scipy.spatial.distance import pdist  # type: ignore[import-untyped]

from portfolio_engine.risk.metrics import component_risk_contribution


def equal_weight(assets: pd.Index) -> pd.Series[float]:
    """Return deterministic long-only equal weights summing to one."""
    _validate_assets(assets)
    return pd.Series(1.0 / len(assets), index=assets, dtype=float)


def minimum_variance(
    covariance: pd.DataFrame,
    *,
    lower_bounds: float | pd.Series[float] = 0.0,
    upper_bounds: float | pd.Series[float] = 1.0,
) -> pd.Series[float]:
    """Minimize portfolio variance under full investment and supplied bounds."""
    matrix = _validate_covariance(covariance)
    lower, upper = _validate_bounds(covariance.index, lower_bounds, upper_bounds)
    initial_weights = _initial_weights(lower, upper)
    objective_scale = max(float(np.max(np.abs(matrix))), 1e-16)
    solution = minimize(
        lambda weights: float(weights @ matrix @ weights / objective_scale),
        initial_weights,
        method="SLSQP",
        bounds=list(zip(lower, upper, strict=True)),
        constraints={"type": "eq", "fun": lambda weights: weights.sum() - 1.0},
        options={"ftol": 1e-12, "maxiter": 1_000},
    )
    if not solution.success:
        raise RuntimeError(f"minimum-variance optimization failed: {solution.message}")
    return _as_bounded_weights(solution.x, covariance.index, lower, upper)


def mean_variance(
    expected_returns: pd.Series[float],
    covariance: pd.DataFrame,
    *,
    risk_aversion: float = 1.0,
    lower_bounds: float | pd.Series[float] = 0.0,
    upper_bounds: float | pd.Series[float] = 1.0,
    target_return: float | None = None,
) -> pd.Series[float]:
    """Construct a fully invested constrained mean-variance portfolio.

    Expected returns and covariance must be expressed over the same period.  Without
    ``target_return``, this maximizes ``w' mu - risk_aversion * w' Sigma w / 2``.
    With a target return, it instead minimizes variance subject to achieving that
    exact return, the conventional Markowitz target-return formulation.
    """
    matrix = _validate_covariance(covariance)
    means = _validate_expected_returns(expected_returns, covariance.index)
    lower, upper = _validate_bounds(covariance.index, lower_bounds, upper_bounds)
    initial_weights = _initial_weights(lower, upper)

    objective: Callable[[np.ndarray], float]
    gradient: Callable[[np.ndarray], np.ndarray] | None = None
    if target_return is None:
        if not np.isfinite(risk_aversion) or risk_aversion <= 0.0:
            raise ValueError("risk_aversion must be finite and positive")

        def objective(weights: np.ndarray) -> float:
            return float(
                risk_aversion * (weights @ matrix @ weights) / 2.0 - weights @ means
            )

        constraints: list[dict[str, object]] = [_full_investment_constraint()]

        def objective_gradient(weights: np.ndarray) -> np.ndarray:
            return np.asarray(risk_aversion * matrix @ weights - means, dtype=float)

        gradient = objective_gradient
    else:
        if not np.isfinite(target_return):
            raise ValueError("target_return must be finite")
        minimum_return = _bounded_extreme_return(means, lower, upper, maximize=False)
        maximum_return = _bounded_extreme_return(means, lower, upper, maximize=True)
        if (
            target_return < minimum_return - 1e-10
            or target_return > maximum_return + 1e-10
        ):
            raise ValueError(
                "target_return is infeasible under the supplied weight bounds "
                f"[{minimum_return}, {maximum_return}]"
            )

        def objective(weights: np.ndarray) -> float:
            return float(weights @ matrix @ weights)

        constraints = [
            _full_investment_constraint(),
            {
                "type": "eq",
                "fun": lambda weights: float(weights @ means - target_return),
            },
        ]

    solution = minimize(
        objective,
        initial_weights,
        method="SLSQP",
        bounds=list(zip(lower, upper, strict=True)),
        constraints=constraints,
        jac=gradient,
        options={"ftol": 1e-12, "maxiter": 1_000},
    )
    if not solution.success:
        raise RuntimeError(f"mean-variance optimization failed: {solution.message}")
    weights = _as_bounded_weights(solution.x, covariance.index, lower, upper)
    if target_return is not None and not np.isclose(
        float(weights @ means), target_return, atol=1e-8
    ):
        raise RuntimeError("mean-variance optimizer did not achieve target_return")
    return weights


def feasible_return_range(
    expected_returns: pd.Series[float],
    *,
    lower_bounds: float | pd.Series[float] = 0.0,
    upper_bounds: float | pd.Series[float] = 1.0,
) -> tuple[float, float]:
    """Return the attainable expected-return interval under supplied bounds."""
    if not isinstance(expected_returns, pd.Series) or expected_returns.empty:
        raise ValueError("expected_returns must be a non-empty pandas Series")
    if expected_returns.index.has_duplicates:
        raise ValueError("expected_returns asset labels must be unique")
    means = expected_returns.to_numpy(dtype=float)
    if not np.isfinite(means).all():
        raise ValueError("expected_returns must be finite")
    lower, upper = _validate_bounds(
        expected_returns.index, lower_bounds, upper_bounds
    )
    return (
        _bounded_extreme_return(means, lower, upper, maximize=False),
        _bounded_extreme_return(means, lower, upper, maximize=True),
    )


def maximum_sharpe(
    expected_returns: pd.Series[float],
    covariance: pd.DataFrame,
    *,
    risk_free_rate: float = 0.0,
    lower_bounds: float | pd.Series[float] = 0.0,
    upper_bounds: float | pd.Series[float] = 1.0,
) -> pd.Series[float]:
    """Maximize portfolio Sharpe ratio subject to full investment and bounds.

    Expected returns, covariance, and ``risk_free_rate`` must use the same period.
    The returned weights maximize ``(w' mu - risk_free_rate) / sqrt(w' Sigma w)``.
    """
    matrix = _validate_covariance(covariance)
    means = _validate_expected_returns(expected_returns, covariance.index)
    if not np.isfinite(risk_free_rate):
        raise ValueError("risk_free_rate must be finite")
    lower, upper = _validate_bounds(covariance.index, lower_bounds, upper_bounds)
    initial_weights = _positive_variance_initial_weights(matrix, lower, upper)
    if initial_weights is None:
        raise ValueError("maximum-Sharpe optimization requires positive volatility")

    def negative_sharpe(weights: np.ndarray) -> float:
        variance = float(weights @ matrix @ weights)
        if variance <= 1e-16:
            return float("inf")
        return -float((weights @ means - risk_free_rate) / np.sqrt(variance))

    solution = minimize(
        negative_sharpe,
        initial_weights,
        method="SLSQP",
        bounds=list(zip(lower, upper, strict=True)),
        constraints=[_full_investment_constraint()],
        options={"ftol": 1e-12, "maxiter": 1_000},
    )
    if not solution.success:
        raise RuntimeError(f"maximum-Sharpe optimization failed: {solution.message}")
    weights = _as_bounded_weights(solution.x, covariance.index, lower, upper)
    if float(weights @ matrix @ weights) <= 1e-16:
        raise RuntimeError("maximum-Sharpe portfolio has zero volatility")
    return weights


def equal_risk_contribution(
    covariance: pd.DataFrame,
    *,
    lower_bounds: float | pd.Series[float] = 0.0,
    upper_bounds: float | pd.Series[float] = 1.0,
    tolerance: float = 1e-6,
) -> pd.Series[float]:
    """Construct a long-only portfolio with equal volatility contributions.

    The optimizer equalizes each asset's actual component contribution
    ``w_i * (Sigma w)_i / sqrt(w' Sigma w)``. Bounds must be non-negative and
    permit an equal-risk solution; otherwise an error is raised. ``tolerance``
    is the maximum absolute difference in normalized risk budget.
    """
    matrix = _validate_covariance(covariance)
    lower, upper = _validate_bounds(covariance.index, lower_bounds, upper_bounds)
    _validate_long_only_bounds(lower)
    if not np.isfinite(tolerance) or tolerance <= 0.0:
        raise ValueError("tolerance must be finite and positive")
    initial_weights = _positive_variance_initial_weights(matrix, lower, upper)
    if initial_weights is None:
        raise ValueError(
            "equal-risk-contribution optimization requires positive volatility"
        )

    def unequal_risk_penalty(weights: np.ndarray) -> float:
        variance = float(weights @ matrix @ weights)
        if variance <= 1e-16:
            return float("inf")
        normalized_contributions = weights * (matrix @ weights) / variance
        return float(np.sum((normalized_contributions - 1.0 / len(weights)) ** 2))

    solution = minimize(
        unequal_risk_penalty,
        initial_weights,
        method="SLSQP",
        bounds=list(zip(lower, upper, strict=True)),
        constraints=[_full_investment_constraint()],
        options={"ftol": 1e-12, "maxiter": 1_000},
    )
    if not solution.success:
        raise RuntimeError(
            f"equal-risk-contribution optimization failed: {solution.message}"
        )
    weights = _as_bounded_weights(solution.x, covariance.index, lower, upper)
    contributions = component_risk_contribution(weights, covariance)
    normalized_contributions = contributions / float(contributions.sum())
    if not np.allclose(
        normalized_contributions, 1.0 / len(contributions), atol=tolerance, rtol=0.0
    ):
        raise RuntimeError(
            "equal risk contributions are infeasible under the supplied bounds"
        )
    return weights


def maximum_diversification(
    covariance: pd.DataFrame,
    *,
    lower_bounds: float | pd.Series[float] = 0.0,
    upper_bounds: float | pd.Series[float] = 1.0,
) -> pd.Series[float]:
    """Maximize the long-only diversification ratio under supplied bounds.

    The diversification ratio is ``(w' sigma) / sqrt(w' Sigma w)``, where
    ``sigma`` is the vector of individual asset volatilities implied by the
    covariance diagonal.
    """
    matrix = _validate_covariance(covariance)
    lower, upper = _validate_bounds(covariance.index, lower_bounds, upper_bounds)
    _validate_long_only_bounds(lower)
    initial_weights = _positive_variance_initial_weights(matrix, lower, upper)
    if initial_weights is None:
        raise ValueError(
            "maximum-diversification optimization requires positive volatility"
        )
    individual_volatility = np.sqrt(np.clip(np.diag(matrix), 0.0, None))

    def negative_diversification_ratio(weights: np.ndarray) -> float:
        variance = float(weights @ matrix @ weights)
        if variance <= 1e-16:
            return float("inf")
        return -float(weights @ individual_volatility / np.sqrt(variance))

    solution = minimize(
        negative_diversification_ratio,
        initial_weights,
        method="SLSQP",
        bounds=list(zip(lower, upper, strict=True)),
        constraints=[_full_investment_constraint()],
        options={"ftol": 1e-12, "maxiter": 1_000},
    )
    if not solution.success:
        raise RuntimeError(
            f"maximum-diversification optimization failed: {solution.message}"
        )
    weights = _as_bounded_weights(solution.x, covariance.index, lower, upper)
    if float(weights @ matrix @ weights) <= 1e-16:
        raise RuntimeError("maximum-diversification portfolio has zero volatility")
    return weights


def hierarchical_risk_parity(
    covariance: pd.DataFrame,
    *,
    linkage_method: str = "single",
) -> pd.Series[float]:
    """Construct a Hierarchical Risk Parity (HRP) portfolio.

    Implements the three-stage algorithm from López de Prado (2016):
    1. Tree Clustering based on correlation distance.
    2. Quasi-Diagonalization of the covariance matrix.
    3. Recursive Bisection using inverse-variance cluster allocation.
    """
    matrix = _validate_covariance(covariance)
    num_assets = len(covariance)
    if num_assets == 1:
        return pd.Series([1.0], index=covariance.index, dtype=float)

    diag_var = np.diag(matrix)
    if (diag_var <= 1e-16).any():
        raise ValueError(
            "hierarchical-risk-parity optimization requires "
            "positive volatility for all assets"
        )

    volatilities = np.sqrt(diag_var)
    outer_vols = np.outer(volatilities, volatilities)
    correlation = np.clip(matrix / outer_vols, -1.0, 1.0)
    np.fill_diagonal(correlation, 1.0)

    dist_matrix = np.sqrt(np.clip(0.5 * (1.0 - correlation), 0.0, 1.0))
    np.fill_diagonal(dist_matrix, 0.0)

    condensed_dist = pdist(dist_matrix, metric="euclidean")

    supported_linkages = {"single", "complete", "average", "ward"}
    if linkage_method not in supported_linkages:
        raise ValueError(
            f"unsupported linkage_method '{linkage_method}'; "
            f"must be one of {sorted(supported_linkages)}"
        )

    linkage_tree = sch.linkage(condensed_dist, method=linkage_method)
    ordered_indices = _get_quasi_diagonal_indices(linkage_tree)

    weights = np.ones(num_assets, dtype=float)
    clusters: list[list[int]] = [ordered_indices]

    while len(clusters) > 0:
        new_clusters: list[list[int]] = []
        for cluster in clusters:
            if len(cluster) <= 1:
                continue
            split_idx = len(cluster) // 2
            left_cluster = cluster[:split_idx]
            right_cluster = cluster[split_idx:]

            left_var = _cluster_variance(matrix, left_cluster)
            right_var = _cluster_variance(matrix, right_cluster)

            total_var = left_var + right_var
            if total_var <= 1e-16:
                alpha_left = 0.5
            else:
                alpha_left = right_var / total_var
            alpha_right = 1.0 - alpha_left

            weights[left_cluster] *= alpha_left
            weights[right_cluster] *= alpha_right

            if len(left_cluster) > 1:
                new_clusters.append(left_cluster)
            if len(right_cluster) > 1:
                new_clusters.append(right_cluster)
        clusters = new_clusters

    return _as_weights(weights, covariance.index)


def _get_quasi_diagonal_indices(linkage_tree: np.ndarray) -> list[int]:
    """Return ordered leaf indices from dendrogram linkage tree."""
    tree = sch.to_tree(linkage_tree, rd=False)

    def _extract_leaves(node: sch.ClusterNode | None) -> list[int]:
        if node is None:
            return []
        if node.is_leaf():
            return [node.id]
        return _extract_leaves(node.left) + _extract_leaves(node.right)

    return _extract_leaves(tree)


def _cluster_variance(covariance: np.ndarray, cluster_indices: list[int]) -> float:
    """Compute the variance of a sub-cluster using inverse-variance weighting."""
    sub_cov = covariance[np.ix_(cluster_indices, cluster_indices)]
    diag_var = np.diag(sub_cov)
    inv_var = 1.0 / diag_var
    inv_weights = inv_var / float(inv_var.sum())
    return float(inv_weights @ sub_cov @ inv_weights)


def minimum_cvar(
    returns: pd.DataFrame,
    *,
    confidence_level: float = 0.95,
    lower_bounds: float | pd.Series[float] = 0.0,
    upper_bounds: float | pd.Series[float] = 1.0,
    target_return: float | None = None,
    expected_returns: pd.Series[float] | None = None,
) -> pd.Series[float]:
    """Construct a portfolio minimizing Conditional Value-at-Risk (Expected Shortfall).

    Solves the Rockafellar & Uryasev (2000) linear program:
        min_{w, gamma, u} gamma + 1 / ((1 - beta) * T) * sum_{t=1}^T u_t
    subject to:
        u_t >= - r_t' w - gamma
        u_t >= 0
        sum(w) == 1
        lower <= w <= upper
        (optional) mu' w >= target_return
    """
    matrix = _validate_returns(returns)
    num_periods, num_assets = matrix.shape
    if num_assets == 1:
        return pd.Series([1.0], index=returns.columns, dtype=float)

    if not np.isfinite(confidence_level) or not (0.0 < confidence_level < 1.0):
        raise ValueError("confidence_level must be in (0, 1)")

    lower, upper = _validate_bounds(returns.columns, lower_bounds, upper_bounds)

    if expected_returns is not None:
        means = _validate_expected_returns(expected_returns, returns.columns)
    else:
        means = matrix.mean(axis=0)

    if target_return is not None:
        if not np.isfinite(target_return):
            raise ValueError("target_return must be finite")
        minimum_return = _bounded_extreme_return(means, lower, upper, maximize=False)
        maximum_return = _bounded_extreme_return(means, lower, upper, maximize=True)
        if (
            target_return < minimum_return - 1e-10
            or target_return > maximum_return + 1e-10
        ):
            raise ValueError(
                "target_return is infeasible under the supplied weight bounds "
                f"[{minimum_return}, {maximum_return}]"
            )

    num_vars = num_assets + 1 + num_periods
    c = np.zeros(num_vars, dtype=float)
    c[num_assets] = 1.0
    tail_weight = 1.0 / ((1.0 - confidence_level) * num_periods)
    c[num_assets + 1 :] = tail_weight

    A_ub_list = [
        np.hstack(
            [
                -matrix,
                -np.ones((num_periods, 1)),
                -np.eye(num_periods),
            ]
        )
    ]
    b_ub_list = [np.zeros(num_periods, dtype=float)]

    if target_return is not None:
        target_row = np.zeros((1, num_vars), dtype=float)
        target_row[0, :num_assets] = -means
        A_ub_list.append(target_row)
        b_ub_list.append(np.array([-target_return], dtype=float))

    A_ub = np.vstack(A_ub_list)
    b_ub = np.concatenate(b_ub_list)

    A_eq = np.zeros((1, num_vars), dtype=float)
    A_eq[0, :num_assets] = 1.0
    b_eq = np.array([1.0], dtype=float)

    bounds: list[tuple[float | None, float | None]] = []
    for i in range(num_assets):
        bounds.append((float(lower[i]), float(upper[i])))
    bounds.append((None, None))
    for _ in range(num_periods):
        bounds.append((0.0, None))

    result = linprog(
        c,
        A_ub=A_ub,
        b_ub=b_ub,
        A_eq=A_eq,
        b_eq=b_eq,
        bounds=bounds,
        method="highs",
    )
    if not result.success:
        raise RuntimeError(f"minimum-CVaR optimization failed: {result.message}")

    weights = result.x[:num_assets]
    return _as_bounded_weights(weights, returns.columns, lower, upper)


def _validate_returns(returns: pd.DataFrame) -> np.ndarray:
    if not isinstance(returns, pd.DataFrame):
        raise TypeError("returns must be a pandas DataFrame")
    if returns.empty or returns.columns.empty:
        raise ValueError("returns must be non-empty")
    if returns.columns.has_duplicates:
        raise ValueError("returns asset labels must be unique")
    matrix = returns.to_numpy(dtype=float)
    if not np.isfinite(matrix).all():
        raise ValueError("returns must be finite")
    return matrix


def _validate_covariance(covariance: pd.DataFrame) -> np.ndarray:
    if not isinstance(covariance, pd.DataFrame):
        raise TypeError("covariance must be a pandas DataFrame")
    if covariance.empty or not covariance.index.equals(covariance.columns):
        raise ValueError("covariance must be non-empty with matching labels")
    if covariance.index.has_duplicates:
        raise ValueError("covariance asset labels must be unique")
    matrix = covariance.to_numpy(dtype=float)
    if not np.isfinite(matrix).all() or not np.allclose(matrix, matrix.T, atol=1e-12):
        raise ValueError("covariance must be finite and symmetric")
    if np.linalg.eigvalsh(matrix).min() < -1e-10:
        raise ValueError("covariance must be positive semidefinite")
    return matrix


def _validate_assets(assets: pd.Index) -> None:
    if not isinstance(assets, pd.Index):
        raise TypeError("assets must be a pandas Index")
    if assets.empty or assets.has_duplicates:
        raise ValueError("assets must be non-empty and unique")


def _validate_expected_returns(
    expected_returns: pd.Series[float], assets: pd.Index
) -> np.ndarray:
    if not isinstance(expected_returns, pd.Series):
        raise TypeError("expected_returns must be a pandas Series")
    if expected_returns.index.has_duplicates or not expected_returns.index.equals(
        assets
    ):
        raise ValueError("expected_returns labels must exactly match covariance labels")
    values = expected_returns.to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ValueError("expected_returns must be finite")
    return values


def _validate_bounds(
    assets: pd.Index,
    lower_bounds: float | pd.Series[float],
    upper_bounds: float | pd.Series[float],
) -> tuple[np.ndarray, np.ndarray]:
    lower = _bound_values(lower_bounds, assets, "lower_bounds")
    upper = _bound_values(upper_bounds, assets, "upper_bounds")
    if (lower > upper).any():
        raise ValueError("lower_bounds must not exceed upper_bounds")
    if lower.sum() > 1.0 + 1e-12 or upper.sum() < 1.0 - 1e-12:
        raise ValueError("weight bounds cannot satisfy the full-investment constraint")
    return lower, upper


def _validate_long_only_bounds(lower: np.ndarray) -> None:
    if (lower < 0.0).any():
        raise ValueError("this optimizer requires non-negative lower_bounds")


def _bound_values(
    bounds: float | pd.Series[float], assets: pd.Index, name: str
) -> np.ndarray:
    if isinstance(bounds, pd.Series):
        if bounds.index.has_duplicates or not bounds.index.equals(assets):
            raise ValueError(f"{name} labels must exactly match covariance labels")
        values = bounds.to_numpy(dtype=float)
    elif isinstance(bounds, (int, float, np.integer, np.floating)):
        values = np.full(len(assets), float(bounds))
    else:
        raise TypeError(f"{name} must be a scalar or pandas Series")
    if not np.isfinite(values).all():
        raise ValueError(f"{name} must be finite")
    return values


def _initial_weights(lower: np.ndarray, upper: np.ndarray) -> np.ndarray:
    capacity = upper - lower
    remaining = 1.0 - float(lower.sum())
    if np.isclose(remaining, 0.0, atol=1e-12):
        return lower.copy()
    return np.asarray(lower + remaining * capacity / float(capacity.sum()), dtype=float)


def _positive_variance_initial_weights(
    covariance: np.ndarray, lower: np.ndarray, upper: np.ndarray
) -> np.ndarray | None:
    initial = _initial_weights(lower, upper)
    if float(initial @ covariance @ initial) > 1e-16:
        return initial

    for first_asset in range(len(lower)):
        weights = lower.copy()
        remaining = 1.0 - float(weights.sum())
        order = np.roll(np.arange(len(lower)), -first_asset)
        for asset in order:
            allocation = min(remaining, upper[asset] - lower[asset])
            weights[asset] += allocation
            remaining -= allocation
        if float(weights @ covariance @ weights) > 1e-16:
            return weights
    return None


def _full_investment_constraint() -> dict[str, object]:
    return {"type": "eq", "fun": lambda weights: float(weights.sum() - 1.0)}


def _bounded_extreme_return(
    means: np.ndarray, lower: np.ndarray, upper: np.ndarray, *, maximize: bool
) -> float:
    weights = lower.copy()
    remaining = 1.0 - float(weights.sum())
    for position in np.argsort(means if maximize else -means)[::-1]:
        allocation = min(remaining, upper[position] - lower[position])
        weights[position] += allocation
        remaining -= allocation
    return float(weights @ means)


def _as_weights(values: np.ndarray, assets: pd.Index) -> pd.Series[float]:
    if not np.isfinite(values).all() or (values < -1e-8).any():
        raise RuntimeError("optimizer returned invalid weights")
    weights = np.clip(values, 0.0, None)
    total = float(weights.sum())
    if not np.isclose(total, 1.0, atol=1e-8):
        raise RuntimeError("optimizer weights do not sum to one")
    return pd.Series(weights / total, index=assets, dtype=float)


def _as_bounded_weights(
    values: np.ndarray, assets: pd.Index, lower: np.ndarray, upper: np.ndarray
) -> pd.Series[float]:
    if not np.isfinite(values).all() or not np.isclose(values.sum(), 1.0, atol=1e-8):
        raise RuntimeError("optimizer returned invalid weights")
    if (values < lower - 1e-8).any() or (values > upper + 1e-8).any():
        raise RuntimeError("optimizer returned weights outside the supplied bounds")
    return pd.Series(np.clip(values, lower, upper), index=assets, dtype=float)
