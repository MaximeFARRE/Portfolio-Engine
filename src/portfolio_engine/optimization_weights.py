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


def _as_weights(values: np.ndarray, assets: pd.Index) -> pd.Series[float]:
    if not np.isfinite(values).all() or (values < -1e-8).any():
        raise RuntimeError("optimizer returned invalid weights")
    weights = np.clip(values, 0.0, None)
    total = float(weights.sum())
    if not np.isclose(total, 1.0, atol=1e-8):
        raise RuntimeError("optimizer weights do not sum to one")
    return pd.Series(weights / total, index=assets, dtype=float)
