"""Factor regression models and exposure estimation (CAPM, multi-factor)."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import cast

import numpy as np
import pandas as pd
from scipy.stats import t as student_t  # type: ignore[import-untyped]


@dataclass(frozen=True, slots=True)
class FactorRegressionResult:
    """Statistical summary of an OLS factor regression model."""

    alpha: float
    alpha_annualized: float
    betas: pd.Series[float]
    t_stats: pd.Series[float]
    p_values: pd.Series[float]
    r_squared: float
    adj_r_squared: float
    residual_volatility: float
    residual_volatility_annualized: float
    residuals: pd.Series[float]


def fit_factor_model(
    asset_returns: pd.Series[float],
    factor_returns: pd.DataFrame,
    *,
    annual_risk_free_rate: float = 0.0,
    periods_per_year: float = 252.0,
    robust_se: bool = False,
) -> FactorRegressionResult:
    """Fit a multi-factor regression model via Ordinary Least Squares (OLS).

    Regression specification:
        (R_i,t - R_f,t) = alpha + sum_k beta_k * (F_k,t - R_f,t) + epsilon_t

    Args:
        asset_returns: Asset simple returns Series with DatetimeIndex.
        factor_returns: DataFrame of factor returns with DatetimeIndex.
        annual_risk_free_rate: Constant annual risk-free rate.
        periods_per_year: Annualization factor (e.g. 252 for daily data).
        robust_se: If True, uses White (1980) HC0 standard errors.

    Returns:
        FactorRegressionResult with alpha, betas, t-stats, p-values, R2, and residuals.
    """
    _validate_factor_inputs(asset_returns, factor_returns, periods_per_year)

    # Inner-align on common dates
    idx = cast(pd.DatetimeIndex, asset_returns.index)
    f_idx = cast(pd.DatetimeIndex, factor_returns.index)
    common_idx = idx.intersection(f_idx)
    num_f = factor_returns.shape[1]
    if len(common_idx) < num_f + 2:
        raise ValueError(
            f"insufficient common observations ({len(common_idx)}) for {num_f} factors"
        )

    y_series = asset_returns.loc[common_idx]
    x_df = factor_returns.loc[common_idx]

    # Periodic risk-free rate conversion: (1 + Rf)^(1/N) - 1
    periodic_rf = (
        float((1.0 + annual_risk_free_rate) ** (1.0 / periods_per_year) - 1.0)
        if annual_risk_free_rate > 0.0
        else 0.0
    )

    y = (y_series - periodic_rf).to_numpy(dtype=float)
    x_factors = x_df.to_numpy(dtype=float)
    n_obs, k_factors = x_factors.shape

    # Design matrix with constant column: X = [1, F1, F2, ...]
    ones = np.ones((n_obs, 1), dtype=float)
    x = np.hstack([ones, x_factors])

    # OLS Solution: beta_hat = (X'X)^(-1) X'y
    xtx = x.T @ x
    try:
        xtx_inv = np.linalg.inv(xtx)
    except np.linalg.LinAlgError:
        raise ValueError("singular factor matrix; factors may be collinear") from None

    beta_hat = xtx_inv @ (x.T @ y)
    alpha = float(beta_hat[0])
    factor_betas = beta_hat[1:]

    # Residuals & variance
    fitted = x @ beta_hat
    residuals = y - fitted
    df_resid = n_obs - k_factors - 1
    if df_resid <= 0:
        raise ValueError("degrees of freedom must be strictly positive")

    sse = float(np.sum(residuals**2))
    s2 = sse / df_resid
    resid_vol = float(np.sqrt(s2))
    resid_vol_ann = resid_vol * float(np.sqrt(periods_per_year))

    # Annualized alpha: arithmetic alpha * periods_per_year
    alpha_ann = float(alpha * periods_per_year)

    # Standard errors
    if robust_se:
        # White HC0 covariance: (X'X)^(-1) X' diag(e^2) X (X'X)^(-1)
        omega = np.diag(residuals**2)
        cov_beta = xtx_inv @ (x.T @ omega @ x) @ xtx_inv
        se = np.sqrt(np.diag(cov_beta))
    else:
        se = np.sqrt(s2 * np.diag(xtx_inv))

    t_stats = beta_hat / se
    p_vals = 2.0 * student_t.sf(np.abs(t_stats), df=df_resid)

    # R-squared & Adjusted R-squared
    sst = float(np.sum((y - np.mean(y)) ** 2))
    r2 = 1.0 - (sse / sst) if sst > 1e-15 else 0.0
    r2 = max(0.0, min(1.0, r2))
    adj_r2 = 1.0 - (1.0 - r2) * (n_obs - 1) / df_resid

    factor_names = list(x_df.columns)
    all_names = ["ALPHA"] + factor_names

    return FactorRegressionResult(
        alpha=alpha,
        alpha_annualized=alpha_ann,
        betas=pd.Series(factor_betas, index=factor_names, dtype=float),
        t_stats=pd.Series(t_stats, index=all_names, dtype=float),
        p_values=pd.Series(p_vals, index=all_names, dtype=float),
        r_squared=float(r2),
        adj_r_squared=float(adj_r2),
        residual_volatility=resid_vol,
        residual_volatility_annualized=resid_vol_ann,
        residuals=pd.Series(residuals, index=common_idx, dtype=float),
    )


def capm_regression(
    asset_returns: pd.Series[float],
    market_returns: pd.Series[float],
    *,
    annual_risk_free_rate: float = 0.0,
    periods_per_year: float = 252.0,
    robust_se: bool = False,
) -> FactorRegressionResult:
    """Fit a single-factor CAPM regression model against market excess return."""
    if not isinstance(market_returns, pd.Series):
        raise TypeError("market_returns must be a pandas Series")
    periodic_rf = (
        float((1.0 + annual_risk_free_rate) ** (1.0 / periods_per_year) - 1.0)
        if annual_risk_free_rate > 0.0
        else 0.0
    )
    market_excess = market_returns - periodic_rf
    market_df = market_excess.to_frame(name="MKT")
    return fit_factor_model(
        asset_returns,
        market_df,
        annual_risk_free_rate=annual_risk_free_rate,
        periods_per_year=periods_per_year,
        robust_se=robust_se,
    )


def _validate_factor_inputs(
    asset_returns: pd.Series[float],
    factor_returns: pd.DataFrame,
    periods_per_year: float,
) -> None:
    if not isinstance(asset_returns, pd.Series):
        raise TypeError("asset_returns must be a pandas Series")
    if not isinstance(factor_returns, pd.DataFrame):
        raise TypeError("factor_returns must be a pandas DataFrame")
    if asset_returns.empty or factor_returns.empty:
        raise ValueError("inputs must not be empty")
    if not isinstance(asset_returns.index, pd.DatetimeIndex) or not isinstance(
        factor_returns.index, pd.DatetimeIndex
    ):
        raise ValueError("inputs must have a DatetimeIndex")
    if not isfinite(periods_per_year) or periods_per_year <= 0.0:
        raise ValueError("periods_per_year must be positive and finite")
    if not np.isfinite(asset_returns.to_numpy(dtype=float)).all():
        raise ValueError("asset_returns must contain only finite values")
    if not np.isfinite(factor_returns.to_numpy(dtype=float)).all():
        raise ValueError("factor_returns must contain only finite values")
