"""Covariance estimators for synchronized asset simple returns."""

from __future__ import annotations

from math import isfinite

import numpy as np
import pandas as pd


def sample_covariance(
    returns: pd.DataFrame, periods_per_year: float | None = None
) -> pd.DataFrame:
    """Estimate sample covariance, optionally annualized by a stated frequency."""
    values = _validate_returns_frame(returns)
    centered = values - values.mean(axis=0)
    covariance = centered.T @ centered / (len(values) - 1)
    return _as_covariance_frame(covariance, returns.columns, periods_per_year)


def ewma_covariance(
    returns: pd.DataFrame,
    decay: float = 0.94,
    demean: bool = True,
    periods_per_year: float | None = None,
) -> pd.DataFrame:
    """Estimate normalized exponentially weighted covariance.

    The newest observation has proportional weight ``1 - decay`` before
    normalization. Set ``demean=False`` for the RiskMetrics-style weighted
    second moment around zero instead of a weighted covariance estimate.
    """
    values = _validate_returns_frame(returns)
    if not isfinite(decay) or not 0.0 < decay < 1.0:
        raise ValueError("decay must be finite and strictly between zero and one")
    weights = (1.0 - decay) * decay ** np.arange(len(values) - 1, -1, -1)
    weights /= weights.sum()
    centered = (
        values - np.average(values, axis=0, weights=weights) if demean else values
    )
    covariance = (centered * weights[:, None]).T @ centered
    return _as_covariance_frame(covariance, returns.columns, periods_per_year)


def ledoit_wolf_covariance(
    returns: pd.DataFrame, periods_per_year: float | None = None
) -> pd.DataFrame:
    """Estimate Ledoit-Wolf covariance with an identity-target shrinkage.

    This is the analytical Ledoit-Wolf estimator using a maximum-likelihood
    empirical covariance and a scaled identity target. No external estimator
    dependency is required.
    """
    values = _validate_returns_frame(returns)
    observations, assets = values.shape
    centered = values - values.mean(axis=0)
    empirical = centered.T @ centered / observations
    target_scale = float(np.trace(empirical)) / assets
    target = np.eye(assets) * target_scale
    delta = float(np.sum((empirical - target) ** 2) / assets)
    fourth_moment = float(np.sum((centered**2).T @ (centered**2)))
    beta = float(
        (fourth_moment / observations - np.sum(empirical**2)) / (assets * observations)
    )
    shrinkage = 0.0 if delta == 0.0 else float(np.clip(beta / delta, 0.0, 1.0))
    covariance = (1.0 - shrinkage) * empirical + shrinkage * target
    return _as_covariance_frame(covariance, returns.columns, periods_per_year)


def _validate_returns_frame(returns: pd.DataFrame) -> np.ndarray:
    if not isinstance(returns, pd.DataFrame):
        raise TypeError("returns must be a pandas DataFrame")
    if not isinstance(returns.index, pd.DatetimeIndex):
        raise TypeError("returns must have a DatetimeIndex")
    if len(returns) < 2 or not len(returns.columns):
        raise ValueError("returns must have at least two observations and one asset")
    if (
        returns.index.hasnans
        or returns.index.has_duplicates
        or not returns.index.is_monotonic_increasing
    ):
        raise ValueError(
            "returns index must be strictly increasing, unique, and non-missing"
        )
    if returns.columns.has_duplicates:
        raise ValueError("returns columns must be unique")
    try:
        values = returns.to_numpy(dtype=float)
    except (TypeError, ValueError) as error:
        raise ValueError("returns must be numeric") from error
    if not np.isfinite(values).all() or (values < -1.0).any():
        raise ValueError("returns must be finite and no less than -100%")
    return values


def _as_covariance_frame(
    covariance: np.ndarray, columns: pd.Index, periods_per_year: float | None
) -> pd.DataFrame:
    if periods_per_year is not None:
        if not isfinite(periods_per_year) or periods_per_year <= 0.0:
            raise ValueError("periods_per_year must be positive and finite")
        covariance = covariance * periods_per_year
    return pd.DataFrame(covariance, index=columns, columns=columns, dtype=float)
