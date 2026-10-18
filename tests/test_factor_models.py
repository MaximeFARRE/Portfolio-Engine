"""Tests for OLS factor regression models and CAPM."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.factors.models import capm_regression, fit_factor_model


@pytest.fixture
def sample_factor_data() -> tuple[pd.Series[float], pd.DataFrame]:
    dates = pd.date_range("2020-01-01", periods=250, freq="B")
    np.random.seed(42)

    # True factor returns
    mkt = np.random.normal(0.0004, 0.01, size=250)
    smb = np.random.normal(0.0001, 0.005, size=250)
    hml = np.random.normal(-0.0001, 0.005, size=250)

    # True parameters: alpha = 0.0001, beta_mkt = 1.2, beta_smb = 0.5, beta_hml = -0.3
    eps = np.random.normal(0.0, 0.002, size=250)
    asset_ret = 0.0001 + 1.2 * mkt + 0.5 * smb - 0.3 * hml + eps

    asset_series = pd.Series(asset_ret, index=dates)
    factor_df = pd.DataFrame({"MKT": mkt, "SMB": smb, "HML": hml}, index=dates)
    return asset_series, factor_df


def test_fit_factor_model_parameters(
    sample_factor_data: tuple[pd.Series[float], pd.DataFrame],
) -> None:
    asset_series, factor_df = sample_factor_data

    res = fit_factor_model(asset_series, factor_df)

    assert np.isclose(res.alpha, 0.0001, atol=3e-4)
    assert np.isclose(res.betas["MKT"], 1.2, atol=0.05)
    assert np.isclose(res.betas["SMB"], 0.5, atol=0.08)
    assert np.isclose(res.betas["HML"], -0.3, atol=0.08)

    assert res.r_squared > 0.90
    assert res.adj_r_squared > 0.90
    assert len(res.t_stats) == 4
    assert len(res.p_values) == 4
    assert res.t_stats["MKT"] > 10.0  # highly significant


def test_capm_regression(
    sample_factor_data: tuple[pd.Series[float], pd.DataFrame],
) -> None:
    asset_series, factor_df = sample_factor_data

    res = capm_regression(asset_series, factor_df["MKT"])
    assert "MKT" in res.betas.index
    assert len(res.betas) == 1
    assert np.isclose(res.betas["MKT"], 1.2, atol=0.15)


def test_capm_regression_with_non_zero_risk_free_rate() -> None:
    dates = pd.date_range("2024-01-01", periods=250, freq="B")
    rf_annual = 0.04
    rf_daily = (1.0 + rf_annual) ** (1.0 / 252.0) - 1.0

    mkt = np.random.normal(0.0004, 0.01, size=250)
    true_alpha = 0.0002
    true_beta = 1.10
    asset_ret = rf_daily + true_alpha + true_beta * (mkt - rf_daily)

    asset_s = pd.Series(asset_ret, index=dates)
    mkt_s = pd.Series(mkt, index=dates)

    res = capm_regression(
        asset_s,
        mkt_s,
        annual_risk_free_rate=rf_annual,
        periods_per_year=252.0,
    )
    assert np.isclose(res.betas["MKT"], true_beta, atol=1e-5)
    assert np.isclose(res.alpha, true_alpha, atol=1e-5)



def test_robust_se(
    sample_factor_data: tuple[pd.Series[float], pd.DataFrame],
) -> None:
    asset_series, factor_df = sample_factor_data
    res_ols = fit_factor_model(asset_series, factor_df, robust_se=False)
    res_rob = fit_factor_model(asset_series, factor_df, robust_se=True)

    # Point estimates identical
    assert np.allclose(res_ols.betas, res_rob.betas)
    assert np.isclose(res_ols.alpha, res_rob.alpha)
    # Standard errors slightly differ
    assert not np.allclose(res_ols.t_stats, res_rob.t_stats)


def test_factor_model_invalid_inputs(
    sample_factor_data: tuple[pd.Series[float], pd.DataFrame],
) -> None:
    asset_series, factor_df = sample_factor_data

    with pytest.raises(ValueError, match="inputs must not be empty"):
        fit_factor_model(pd.Series(dtype=float), factor_df)

    with pytest.raises(ValueError, match="inputs must have a DatetimeIndex"):
        fit_factor_model(
            asset_series.reset_index(drop=True),
            factor_df.reset_index(drop=True),
        )
