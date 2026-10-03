"""Long-only equal-weight and minimum-variance portfolio construction."""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import minimize  # type: ignore[import-untyped]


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
