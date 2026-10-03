"""Historical loss and covariance-based portfolio risk metrics."""

from __future__ import annotations

from math import isfinite

import numpy as np
import pandas as pd


def historical_var(returns: pd.Series[float], confidence: float = 0.95) -> float:
    """Return historical Value at Risk as a positive-loss quantile.

    The quantile uses the conservative ``higher`` interpolation method. A
    negative result means the selected historical loss quantile was a gain.
    """
    losses = _validated_losses(returns, confidence)
    return float(np.quantile(losses, confidence, method="higher"))


def historical_cvar(returns: pd.Series[float], confidence: float = 0.95) -> float:
    """Return historical CVaR as the mean loss at or beyond historical VaR."""
    losses = _validated_losses(returns, confidence)
    value_at_risk = float(np.quantile(losses, confidence, method="higher"))
    return float(losses[losses >= value_at_risk].mean())


def portfolio_volatility(weights: pd.Series[float], covariance: pd.DataFrame) -> float:
    """Return portfolio volatility implied by a covariance matrix."""
    values, matrix = _validated_weights_and_covariance(weights, covariance)
    variance = float(values @ matrix @ values)
    if variance < -1e-12:
        raise ValueError("covariance implies a negative portfolio variance")
    return float(np.sqrt(max(variance, 0.0)))


def marginal_risk_contribution(
    weights: pd.Series[float], covariance: pd.DataFrame
) -> pd.Series[float]:
    """Return each asset's marginal contribution to portfolio volatility."""
    values, matrix = _validated_weights_and_covariance(weights, covariance)
    volatility = portfolio_volatility(weights, covariance)
    if volatility == 0.0:
        raise ValueError("marginal risk is undefined for zero portfolio volatility")
    return pd.Series(matrix @ values / volatility, index=weights.index, dtype=float)


def component_risk_contribution(
    weights: pd.Series[float], covariance: pd.DataFrame
) -> pd.Series[float]:
    """Return each asset's additive contribution to portfolio volatility."""
    return weights * marginal_risk_contribution(weights, covariance)


def risk_contributions(
    weights: pd.Series[float], covariance: pd.DataFrame
) -> pd.Series[float]:
    """Return component risk contributions as fractions summing to one."""
    volatility = portfolio_volatility(weights, covariance)
    if volatility == 0.0:
        raise ValueError(
            "risk contributions are undefined for zero portfolio volatility"
        )
    return component_risk_contribution(weights, covariance) / volatility


def _validated_losses(returns: pd.Series[float], confidence: float) -> np.ndarray:
    if not isinstance(returns, pd.Series):
        raise TypeError("returns must be a pandas Series")
    if not isinstance(returns.index, pd.DatetimeIndex):
        raise TypeError("returns must have a DatetimeIndex")
    if len(returns) < 2 or returns.isna().any():
        raise ValueError("returns must have at least two complete observations")
    if (
        returns.index.hasnans
        or returns.index.has_duplicates
        or not returns.index.is_monotonic_increasing
    ):
        raise ValueError(
            "returns index must be strictly increasing, unique, and non-missing"
        )
    if not isfinite(confidence) or not 0.0 < confidence < 1.0:
        raise ValueError("confidence must be strictly between zero and one")
    values = returns.to_numpy(dtype=float)
    if not np.isfinite(values).all() or (values < -1.0).any():
        raise ValueError("returns must be finite and no less than -100%")
    return -values


def _validated_weights_and_covariance(
    weights: pd.Series[float], covariance: pd.DataFrame
) -> tuple[np.ndarray, np.ndarray]:
    if not isinstance(weights, pd.Series) or not isinstance(covariance, pd.DataFrame):
        raise TypeError("weights must be a Series and covariance must be a DataFrame")
    if weights.empty or covariance.empty:
        raise ValueError("weights and covariance must not be empty")
    if not covariance.index.equals(covariance.columns) or not weights.index.equals(
        covariance.index
    ):
        raise ValueError("weights and covariance labels must match exactly")
    values = weights.to_numpy(dtype=float)
    matrix = covariance.to_numpy(dtype=float)
    if not np.isfinite(values).all() or not np.isfinite(matrix).all():
        raise ValueError("weights and covariance must be finite")
    if not np.allclose(matrix, matrix.T, rtol=0.0, atol=1e-12):
        raise ValueError("covariance must be symmetric")
    eigenvalues = np.linalg.eigvalsh(matrix)
    scale = max(float(np.max(np.abs(eigenvalues))), np.finfo(float).eps)
    if float(eigenvalues.min()) < -1e-10 * scale:
        raise ValueError("covariance must be positive semidefinite")
    return values, matrix
