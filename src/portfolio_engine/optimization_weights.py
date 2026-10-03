"""Constrained portfolio construction from separately estimated inputs."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd
from scipy.optimize import minimize  # type: ignore[import-untyped]

from portfolio_engine.risk_metrics import component_risk_contribution


def equal_weight(assets: pd.Index) -> pd.Series[float]:
    """Return deterministic long-only equal weights summing to one."""
    _validate_assets(assets)
    return pd.Series(1.0 / len(assets), index=assets, dtype=float)


def minimum_variance(covariance: pd.DataFrame) -> pd.Series[float]:
    """Minimize long-only portfolio variance under a full-investment constraint."""
    matrix = _validate_covariance(covariance)
    initial_weights = np.full(len(covariance), 1.0 / len(covariance))
    solution = minimize(
        lambda weights: float(weights @ matrix @ weights),
        initial_weights,
        method="SLSQP",
        bounds=[(0.0, 1.0)] * len(covariance),
        constraints={"type": "eq", "fun": lambda weights: weights.sum() - 1.0},
        options={"ftol": 1e-12, "maxiter": 1_000},
    )
    if not solution.success:
        raise RuntimeError(f"minimum-variance optimization failed: {solution.message}")
    return _as_weights(solution.x, covariance.index)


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
    if target_return is None:
        if not np.isfinite(risk_aversion) or risk_aversion <= 0.0:
            raise ValueError("risk_aversion must be finite and positive")

        def objective(weights: np.ndarray) -> float:
            return float(
                risk_aversion * (weights @ matrix @ weights) / 2.0 - weights @ means
            )

        constraints: list[dict[str, object]] = [_full_investment_constraint()]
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
