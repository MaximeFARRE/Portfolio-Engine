"""Historical loss and covariance-based portfolio risk metrics."""

from __future__ import annotations

from math import isfinite
from typing import Any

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


def diversification_ratio(
    weights: pd.Series[float], covariance: pd.DataFrame
) -> float:
    """Return Choueifaty diversification ratio: sum(w_i * sigma_i) / sigma_p.

    A value of 1.0 indicates no diversification (e.g. single asset or perfectly
    correlated portfolio). Values > 1.0 indicate diversification benefits.
    """
    values, matrix = _validated_weights_and_covariance(weights, covariance)
    port_vol = portfolio_volatility(weights, covariance)
    if port_vol <= 0.0:
        return 1.0
    asset_vols = np.sqrt(np.maximum(np.diag(matrix), 0.0))
    weighted_vol = float(np.sum(np.abs(values) * asset_vols))
    return float(weighted_vol / port_vol)


def effective_number_of_bets(
    correlation_or_covariance: np.ndarray | pd.DataFrame,
) -> float:
    """Return Meucci's effective number of uncorrelated bets via PCA entropy.

    Ranges from 1.0 (single dominant factor) to N (completely uncorrelated bets).
    """
    if isinstance(correlation_or_covariance, pd.DataFrame):
        mat = correlation_or_covariance.to_numpy(dtype=float)
    else:
        mat = np.asarray(correlation_or_covariance, dtype=float)
    if mat.shape[0] <= 1:
        return 1.0
    diag = np.diag(mat)
    if np.any(diag > 0):
        std_inv = np.where(diag > 0, 1.0 / np.sqrt(diag), 0.0)
        mat = mat * np.outer(std_inv, std_inv)
    eigenvalues = np.linalg.eigvalsh(mat)
    eigenvalues = np.maximum(eigenvalues, 0.0)
    total_var = float(np.sum(eigenvalues))
    if total_var <= 0.0:
        return 1.0
    p = eigenvalues / total_var
    p = p[p > 1e-12]
    entropy = -float(np.sum(p * np.log(p)))
    return float(np.clip(np.exp(entropy), 1.0, float(len(diag))))


def compute_portfolio_correlation_analytics(
    returns_df: pd.DataFrame,
    weights: pd.Series[float] | dict[str, float],
    portfolio_volatility_annual: float | None = None,
    periods_per_year: float = 252.0,
    labels: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Compute pairwise correlation matrix and diversification diagnostics.

    Args:
        returns_df: DataFrame of periodic simple returns (e.g. daily) for assets.
        weights: Weights of the portfolio constituents (can be a subset of returns_df).
        portfolio_volatility_annual: Precomputed annualized portfolio volatility (optional).
        periods_per_year: Annualization factor (e.g. 252 for daily trading days).
        labels: Optional human-readable names for each symbol.

    Returns:
        Dictionary with symbols, matrix, labels, asset_volatilities, average_correlation,
        diversification_ratio, volatility_reduction_pct, effective_number_of_bets,
        min_correlation_pair, and max_correlation_pair.
    """
    symbols = list(returns_df.columns)
    if not symbols:
        return {
            "symbols": [],
            "matrix": [],
            "labels": {},
            "asset_volatilities": {},
            "average_correlation": 1.0,
            "diversification_ratio": 1.0,
            "volatility_reduction_pct": 0.0,
            "effective_number_of_bets": 1.0,
            "min_correlation_pair": None,
            "max_correlation_pair": None,
        }

    corr_df = returns_df.corr()
    matrix: list[list[float]] = []
    for r in symbols:
        row: list[float] = []
        for c in symbols:
            if r == c:
                row.append(1.0)
            else:
                val = corr_df.loc[r, c] if r in corr_df.index and c in corr_df.columns else np.nan
                row.append(round(float(val), 4) if np.isfinite(val) else 0.0)
        matrix.append(row)

    # Asset volatilities (annualized)
    asset_vols: dict[str, float] = {}
    for sym in symbols:
        s_std = float(returns_df[sym].std(ddof=1)) if len(returns_df) > 1 else 0.0
        ann_vol = s_std * np.sqrt(periods_per_year) if np.isfinite(s_std) else 0.0
        asset_vols[sym] = round(ann_vol, 4)

    # Portfolio constituent specific metrics
    weights_dict = weights if isinstance(weights, dict) else weights.to_dict()
    port_symbols = [s for s in symbols if s in weights_dict and abs(weights_dict[s]) > 1e-9]
    if not port_symbols:
        port_symbols = [s for s in symbols if s in weights_dict] or symbols

    # Average pairwise correlation across portfolio constituents
    off_diag_corrs: list[float] = []
    min_pair: dict[str, Any] | None = None
    max_pair: dict[str, Any] | None = None
    min_corr_val = float("inf")
    max_corr_val = float("-inf")

    n_port = len(port_symbols)
    if n_port >= 2:
        for i in range(n_port):
            for j in range(i + 1, n_port):
                sym_i = port_symbols[i]
                sym_j = port_symbols[j]
                val = corr_df.loc[sym_i, sym_j] if sym_i in corr_df.index and sym_j in corr_df.columns else np.nan
                c_val = float(val) if np.isfinite(val) else 0.0
                off_diag_corrs.append(c_val)
                if c_val < min_corr_val:
                    min_corr_val = c_val
                    min_pair = {"asset_a": sym_i, "asset_b": sym_j, "correlation": round(c_val, 4)}
                if c_val > max_corr_val:
                    max_corr_val = c_val
                    max_pair = {"asset_a": sym_i, "asset_b": sym_j, "correlation": round(c_val, 4)}

    avg_corr = float(np.mean(off_diag_corrs)) if off_diag_corrs else 1.0

    # Diversification Ratio (Choueifaty)
    # Sum of weighted individual volatilities
    sum_w = sum(abs(weights_dict.get(s, 0.0)) for s in port_symbols) or 1.0
    weighted_vol = sum((abs(weights_dict.get(s, 0.0)) / sum_w) * asset_vols.get(s, 0.0) for s in port_symbols)

    if portfolio_volatility_annual is not None and portfolio_volatility_annual > 1e-6:
        p_vol = portfolio_volatility_annual
    else:
        # Fallback: estimate from returns if not provided
        port_ret = sum((weights_dict.get(s, 0.0) / sum_w) * returns_df[s] for s in port_symbols)
        p_vol = float(port_ret.std(ddof=1) * np.sqrt(periods_per_year)) if len(returns_df) > 1 else 0.0

    div_ratio = round(float(weighted_vol / p_vol), 3) if p_vol > 1e-6 else 1.0
    vol_reduction = round(max(0.0, float((1.0 - (p_vol / weighted_vol)) * 100.0)), 1) if weighted_vol > 1e-6 else 0.0

    # Effective Number of Bets (PCA entropy on portfolio constituents)
    enb = round(effective_number_of_bets(corr_df.loc[port_symbols, port_symbols]), 2) if n_port >= 2 else 1.0

    return {
        "symbols": symbols,
        "matrix": matrix,
        "labels": labels or {},
        "asset_volatilities": asset_vols,
        "average_correlation": round(avg_corr, 3),
        "diversification_ratio": div_ratio,
        "volatility_reduction_pct": vol_reduction,
        "effective_number_of_bets": enb,
        "min_correlation_pair": min_pair,
        "max_correlation_pair": max_pair,
    }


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

