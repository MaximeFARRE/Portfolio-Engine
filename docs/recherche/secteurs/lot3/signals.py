"""Strictly causal individual signals for Lot 3: Relative Momentum, Residual Momentum, and Trend Degradation.

Every signal evaluated for a decision date uses EXCLUSIVELY observations on or before `cutoff`
(strictly prior to the decision session). Residual momentum regression betas are estimated
exclusively on the pre-accumulation window [cutoff - h - est_window, cutoff - h - 1].
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd


def _ols_slope(y: np.ndarray) -> float:
    """Fast OLS slope of y on [0, 1, ..., n-1], annualized by 252."""
    n = len(y)
    if n < 5 or not np.isfinite(y).all():
        return float("nan")
    t = np.arange(n, dtype=float)
    t_c = t - t.mean()
    denom = float(np.dot(t_c, t_c))
    if denom <= 0.0:
        return float("nan")
    return float(np.dot(t_c, y - y.mean()) / denom) * 252.0


def _residual_momentum_at_cutoff(
    sec_rets: pd.DataFrame,
    factors: pd.DataFrame,
    pos: int,
    *,
    accum_days: int,
    skip_days: int = 0,
    est_days: int = 252,
) -> pd.Series:
    """Compute strictly out-of-sample residual momentum at integer index `pos` (inclusive).

    - Accumulation window: [pos - accum_days + 1, pos - skip_days]
    - Beta estimation window: [pos - accum_days - est_days + 1, pos - accum_days]
      Strictly disjoint and strictly earlier than the accumulation window!
    """
    acc_end = pos - skip_days
    acc_start = pos - accum_days + 1
    est_end = acc_start - 1
    est_start = est_end - est_days + 1
    if est_start < 1 or acc_end <= acc_start:
        return pd.Series(np.nan, index=sec_rets.columns, dtype=float)

    X_est = factors.iloc[est_start : est_end + 1].to_numpy(dtype=float)
    Y_est = sec_rets.iloc[est_start : est_end + 1].to_numpy(dtype=float)
    X_acc = factors.iloc[acc_start : acc_end + 1].to_numpy(dtype=float)
    Y_acc = sec_rets.iloc[acc_start : acc_end + 1].to_numpy(dtype=float)

    valid_est = np.isfinite(X_est).all(axis=1) & np.isfinite(Y_est).all(axis=1)
    valid_acc = np.isfinite(X_acc).all(axis=1) & np.isfinite(Y_acc).all(axis=1)
    if valid_est.sum() < max(60, est_days // 2) or valid_acc.sum() < max(15, (acc_end - acc_start + 1) // 2):
        return pd.Series(np.nan, index=sec_rets.columns, dtype=float)

    X_e = np.column_stack([np.ones(valid_est.sum()), X_est[valid_est]])
    Y_e = Y_est[valid_est]
    # OLS betas across all sectors simultaneously via least squares
    betas, *_ = np.linalg.lstsq(X_e, Y_e, rcond=None)

    X_a = np.column_stack([np.ones(valid_acc.sum()), X_acc[valid_acc]])
    Y_a = Y_acc[valid_acc]
    resid_acc = Y_a - X_a @ betas
    resid_est = Y_e - X_e @ betas
    sigma = resid_est.std(axis=0, ddof=1)
    n_acc = resid_acc.shape[0]
    with np.errstate(divide="ignore", invalid="ignore"):
        score = resid_acc.sum(axis=0) / (sigma * math.sqrt(n_acc))
    score = np.where(np.isfinite(score), score, np.nan)
    return pd.Series(score, index=sec_rets.columns, dtype=float)


def compute_all_lot3_signals(
    tradable_levels: pd.DataFrame,
    schedule_df: pd.DataFrame,
    *,
    factor_returns: pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    """Compute all 21 individual Lot 3 signals at every scheduled decision date using ONLY data <= cutoff.

    Parameters
    ----------
    tradable_levels : DataFrame
        Columns = 10 sectors + last column = regional parent benchmark, indexed by tradable dates.
    schedule_df : DataFrame
        Lot 1 calendar with columns ['cutoff', 'decision', 'execution', 'quarterly'].
    factor_returns : DataFrame
        Daily factor inputs aligned on `tradable_levels.index` with columns:
        ['mkt', 'd_rate', 'style_vg', 'oil'].
    """
    sectors = list(tradable_levels.columns[:-1])
    parent_col = tradable_levels.columns[-1]
    sec_lvl = tradable_levels[sectors].astype(float)
    par_lvl = tradable_levels[parent_col].astype(float)

    rs = sec_lvl.div(par_lvl, axis=0)
    log_rs = np.log(rs)
    dlog_rs = log_rs.diff()
    sec_rets = sec_lvl.pct_change(fill_method=None)
    par_rets = par_lvl.pct_change(fill_method=None)
    rel_rets = sec_rets.sub(par_rets, axis=0)

    # Precompute daily causal series (at index pos, uses ONLY data <= pos!)
    mom_1m = log_rs - log_rs.shift(21)
    mom_3m = log_rs - log_rs.shift(63)
    mom_6m = log_rs - log_rs.shift(126)
    mom_12m = log_rs - log_rs.shift(252)
    mom_12_1m = log_rs.shift(21) - log_rs.shift(252)
    mom_6_1m = log_rs.shift(21) - log_rs.shift(126)

    rel_vol_63 = rel_rets.rolling(63, min_periods=45).std(ddof=1) * math.sqrt(252.0)
    rel_vol_126 = rel_rets.rolling(126, min_periods=90).std(ddof=1) * math.sqrt(252.0)
    mom_6m_vol = mom_6m / rel_vol_63.replace(0.0, np.nan)
    mom_12_1m_vol = mom_12_1m / rel_vol_126.replace(0.0, np.nan)

    dist_sma200 = rs / rs.rolling(200, min_periods=150).mean() - 1.0
    dist_high_12m = rs / rs.rolling(252, min_periods=180).max() - 1.0

    # Kaufman Efficiency Ratio (signed trend signal-to-noise over 126 trading days)
    path_126 = dlog_rs.abs().rolling(126, min_periods=90).sum().replace(0.0, np.nan)
    trend_snr_126d = mom_6m / path_126

    # Map cutoff date -> integer index in tradable_levels (strictly <= cutoff)
    idx = tradable_levels.index
    fac = factor_returns.reindex(idx)

    signal_names = [
        # Family 1: Relative Momentum (8)
        "mom_1m", "mom_3m", "mom_6m", "mom_12m", "mom_12_1m", "mom_6_1m",
        "mom_6m_vol", "mom_12_1m_vol",
        # Family 2: Residual Momentum (6)
        "rmom_mkt_3m", "rmom_mkt_6m", "rmom_mkt_12_1m",
        "rmom_mkt_rates_6m", "rmom_mkt_style_6m", "rmom_mkt_rates_oil_6m",
        # Family 3: Trend Degradation & Acceleration (7)
        "slope_63d", "slope_126d", "slope_accel",
        "dist_sma200", "dist_high_12m", "pct_pos_months_12m", "trend_snr_126d",
    ]
    buckets: dict[str, dict[pd.Timestamp, pd.Series]] = {k: {} for k in signal_names}

    # Precompute monthly relative returns strictly <= each cutoff for pct_pos_months_12m
    cutoff_timestamps = [pd.Timestamp(d) for d in schedule_df["cutoff"]]
    decision_timestamps = [pd.Timestamp(d) for d in schedule_df["decision"]]

    for cut_ts, dec_ts in zip(cutoff_timestamps, decision_timestamps):
        pos = int(idx.searchsorted(cut_ts, side="right")) - 1
        if pos < 0:
            continue

        # Family 1
        buckets["mom_1m"][dec_ts] = mom_1m.iloc[pos]
        buckets["mom_3m"][dec_ts] = mom_3m.iloc[pos]
        buckets["mom_6m"][dec_ts] = mom_6m.iloc[pos]
        buckets["mom_12m"][dec_ts] = mom_12m.iloc[pos]
        buckets["mom_12_1m"][dec_ts] = mom_12_1m.iloc[pos]
        buckets["mom_6_1m"][dec_ts] = mom_6_1m.iloc[pos]
        buckets["mom_6m_vol"][dec_ts] = mom_6m_vol.iloc[pos]
        buckets["mom_12_1m_vol"][dec_ts] = mom_12_1m_vol.iloc[pos]

        # Family 2 (strictly out-of-sample OLS betas!)
        buckets["rmom_mkt_3m"][dec_ts] = _residual_momentum_at_cutoff(
            sec_rets, fac[["mkt"]], pos, accum_days=63, skip_days=0, est_days=252
        )
        buckets["rmom_mkt_6m"][dec_ts] = _residual_momentum_at_cutoff(
            sec_rets, fac[["mkt"]], pos, accum_days=126, skip_days=0, est_days=252
        )
        buckets["rmom_mkt_12_1m"][dec_ts] = _residual_momentum_at_cutoff(
            sec_rets, fac[["mkt"]], pos, accum_days=252, skip_days=21, est_days=252
        )
        buckets["rmom_mkt_rates_6m"][dec_ts] = _residual_momentum_at_cutoff(
            sec_rets, fac[["mkt", "d_rate"]], pos, accum_days=126, skip_days=0, est_days=252
        )
        buckets["rmom_mkt_style_6m"][dec_ts] = _residual_momentum_at_cutoff(
            sec_rets, fac[["mkt", "style_vg"]], pos, accum_days=126, skip_days=0, est_days=252
        )
        buckets["rmom_mkt_rates_oil_6m"][dec_ts] = _residual_momentum_at_cutoff(
            sec_rets, fac[["mkt", "d_rate", "oil"]], pos, accum_days=126, skip_days=0, est_days=252
        )

        # Family 3 (slopes, acceleration, SMA200 distance, 12M high drawdown, monthly regularity, SNR)
        if pos >= 62:
            s63 = pd.Series(
                [_ols_slope(log_rs[c].iloc[pos - 62 : pos + 1].to_numpy(dtype=float)) for c in sectors],
                index=sectors,
                dtype=float,
            )
        else:
            s63 = pd.Series(np.nan, index=sectors, dtype=float)
        if pos >= 125:
            s126 = pd.Series(
                [_ols_slope(log_rs[c].iloc[pos - 125 : pos + 1].to_numpy(dtype=float)) for c in sectors],
                index=sectors,
                dtype=float,
            )
        else:
            s126 = pd.Series(np.nan, index=sectors, dtype=float)

        buckets["slope_63d"][dec_ts] = s63
        buckets["slope_126d"][dec_ts] = s126
        buckets["slope_accel"][dec_ts] = s63 - s126
        buckets["dist_sma200"][dec_ts] = dist_sma200.iloc[pos]
        buckets["dist_high_12m"][dec_ts] = dist_high_12m.iloc[pos]
        buckets["trend_snr_126d"][dec_ts] = trend_snr_126d.iloc[pos]

        # % positive relative months over trailing 12 non-overlapping 21-day blocks strictly <= pos
        if pos >= 252:
            m_pos_counts = np.zeros(len(sectors), dtype=float)
            for k in range(12):
                p_end = pos - k * 21
                p_beg = p_end - 21
                m_pos_counts += (rs.iloc[p_end].to_numpy(dtype=float) > rs.iloc[p_beg].to_numpy(dtype=float))
            buckets["pct_pos_months_12m"][dec_ts] = pd.Series(m_pos_counts / 12.0, index=sectors, dtype=float)
        else:
            buckets["pct_pos_months_12m"][dec_ts] = pd.Series(np.nan, index=sectors, dtype=float)

    return {k: pd.DataFrame.from_dict(v, orient="index")[sectors] for k, v in buckets.items()}


SIGNAL_FAMILIES: dict[str, str] = {
    "mom_1m": "Momentum relatif",
    "mom_3m": "Momentum relatif",
    "mom_6m": "Momentum relatif",
    "mom_12m": "Momentum relatif",
    "mom_12_1m": "Momentum relatif",
    "mom_6_1m": "Momentum relatif",
    "mom_6m_vol": "Momentum relatif",
    "mom_12_1m_vol": "Momentum relatif",
    "rmom_mkt_3m": "Momentum résiduel",
    "rmom_mkt_6m": "Momentum résiduel",
    "rmom_mkt_12_1m": "Momentum résiduel",
    "rmom_mkt_rates_6m": "Momentum résiduel",
    "rmom_mkt_style_6m": "Momentum résiduel",
    "rmom_mkt_rates_oil_6m": "Momentum résiduel",
    "slope_63d": "Tendance & dégradation",
    "slope_126d": "Tendance & dégradation",
    "slope_accel": "Tendance & dégradation",
    "dist_sma200": "Tendance & dégradation",
    "dist_high_12m": "Tendance & dégradation",
    "pct_pos_months_12m": "Tendance & dégradation",
    "trend_snr_126d": "Tendance & dégradation",
}
