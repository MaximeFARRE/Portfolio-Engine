"""Factor risk decomposition (systematic vs. idiosyncratic risk)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True, slots=True)
class FactorRiskDecomposition:
    """Decomposition of portfolio variance into systematic and specific risk."""

    total_variance: float
    total_volatility: float
    systematic_variance: float
    systematic_volatility: float
    idiosyncratic_variance: float
    idiosyncratic_volatility: float
    systematic_ratio: float
    idiosyncratic_ratio: float
    portfolio_betas: pd.Series[float]
    factor_variance_contributions: pd.Series[float]
    factor_volatility_contributions: pd.Series[float]
    factor_pct_contributions: pd.Series[float]


def factor_risk_decomposition(
    weights: pd.Series[float] | Mapping[str, float],
    factor_loadings: pd.DataFrame,
    factor_covariance: pd.DataFrame,
    idiosyncratic_variances: pd.Series[float] | Mapping[str, float],
    *,
    periods_per_year: float = 252.0,
) -> FactorRiskDecomposition:
    """Decompose portfolio risk into systematic factor risks and specific risk.

    Model:
        r_i = sum_k beta_{i,k} f_k + epsilon_i
        Sigma = B Sigma_F B' + D
        sigma_p^2 = beta_p' Sigma_F beta_p + sum_i w_i^2 d_i^2

    Args:
        weights: Portfolio asset weights vector.
        factor_loadings: Betas where rows are assets and columns are factors.
        factor_covariance: Covariance matrix of factor returns (K x K).
        idiosyncratic_variances: Specific variance per asset (N,).
        periods_per_year: Annualization factor.

    Returns:
        FactorRiskDecomposition with systematic and idiosyncratic breakdowns.
    """
    _validate_inputs(
        weights, factor_loadings, factor_covariance, idiosyncratic_variances
    )

    if isinstance(weights, pd.Series):
        w_series = weights
    else:
        w_series = pd.Series(dict(weights), dtype=float)

    if isinstance(idiosyncratic_variances, pd.Series):
        idio_series = idiosyncratic_variances
    else:
        idio_series = pd.Series(dict(idiosyncratic_variances), dtype=float)

    assets = list(w_series.index)
    factors = list(factor_covariance.columns)

    w = w_series.to_numpy(dtype=float)
    b = factor_loadings.loc[assets, factors].to_numpy(dtype=float)
    cov_f = factor_covariance.loc[factors, factors].to_numpy(dtype=float)
    d = idio_series.loc[assets].to_numpy(dtype=float)

    # Annualize covariances and idiosyncratic variances
    cov_f_ann = cov_f * periods_per_year
    d_ann = d * periods_per_year

    # Portfolio factor beta vector: beta_p = B' w
    beta_p = b.T @ w

    # Systematic variance: beta_p' Sigma_F beta_p
    sys_var = float(beta_p.T @ cov_f_ann @ beta_p)
    sys_var = max(0.0, sys_var)
    sys_vol = float(np.sqrt(sys_var))

    # Idiosyncratic variance: sum_i w_i^2 * d_i
    idio_var = float(np.sum((w**2) * d_ann))
    idio_var = max(0.0, idio_var)
    idio_vol = float(np.sqrt(idio_var))

    # Total portfolio variance
    tot_var = sys_var + idio_var
    tot_vol = float(np.sqrt(tot_var)) if tot_var > 0.0 else 0.0

    sys_ratio = sys_var / tot_var if tot_var > 0.0 else 0.0
    idio_ratio = idio_var / tot_var if tot_var > 0.0 else 0.0

    # Per-factor variance contributions: beta_p,k * (Sigma_F * beta_p)_k
    marginal_factor_var = cov_f_ann @ beta_p
    factor_var_contrib = beta_p * marginal_factor_var
    factor_vol_contrib = (
        factor_var_contrib / tot_vol if tot_vol > 0.0 else np.zeros_like(beta_p)
    )
    factor_pct_contrib = (
        factor_var_contrib / tot_var if tot_var > 0.0 else np.zeros_like(beta_p)
    )

    return FactorRiskDecomposition(
        total_variance=tot_var,
        total_volatility=tot_vol,
        systematic_variance=sys_var,
        systematic_volatility=sys_vol,
        idiosyncratic_variance=idio_var,
        idiosyncratic_volatility=idio_vol,
        systematic_ratio=sys_ratio,
        idiosyncratic_ratio=idio_ratio,
        portfolio_betas=pd.Series(beta_p, index=factors, dtype=float),
        factor_variance_contributions=pd.Series(
            factor_var_contrib, index=factors, dtype=float
        ),
        factor_volatility_contributions=pd.Series(
            factor_vol_contrib, index=factors, dtype=float
        ),
        factor_pct_contributions=pd.Series(
            factor_pct_contrib, index=factors, dtype=float
        ),
    )


def _validate_inputs(
    weights: pd.Series[float] | Mapping[str, float],
    factor_loadings: pd.DataFrame,
    factor_covariance: pd.DataFrame,
    idiosyncratic_variances: pd.Series[float] | Mapping[str, float],
) -> None:
    if not isinstance(factor_loadings, pd.DataFrame):
        raise TypeError("factor_loadings must be a pandas DataFrame")
    if not isinstance(factor_covariance, pd.DataFrame):
        raise TypeError("factor_covariance must be a pandas DataFrame")

    if isinstance(weights, pd.Series):
        assets = list(weights.index)
        w_vals = weights.to_numpy(dtype=float)
    elif isinstance(weights, Mapping):
        assets = list(weights.keys())
        w_vals = np.array(list(weights.values()), dtype=float)
    else:
        raise TypeError("weights must be a pandas Series or Mapping")

    if not assets:
        raise ValueError("weights must not be empty")
    if not np.isfinite(w_vals).all():
        raise ValueError("weights must be finite")

    if isinstance(idiosyncratic_variances, pd.Series):
        idio_assets = set(idiosyncratic_variances.index)
    elif isinstance(idiosyncratic_variances, Mapping):
        idio_assets = set(idiosyncratic_variances.keys())
    else:
        raise TypeError("idiosyncratic_variances must be a Series or Mapping")

    missing_idio = set(assets) - idio_assets
    if missing_idio:
        raise ValueError(f"missing idiosyncratic variances for assets: {missing_idio}")

    missing_loadings = set(assets) - set(factor_loadings.index)
    if missing_loadings:
        raise ValueError(f"missing factor loadings for assets: {missing_loadings}")

    factors = set(factor_covariance.columns)
    if not factors.issubset(set(factor_loadings.columns)):
        missing_f = factors - set(factor_loadings.columns)
        raise ValueError(f"factor_loadings missing factor columns: {missing_f}")

    if factor_covariance.shape[0] != factor_covariance.shape[1]:
        raise ValueError("factor_covariance must be a square matrix")
