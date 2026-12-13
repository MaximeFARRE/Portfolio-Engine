"""Strictly causal Lot 4 signals: Asymmetric Sector Risk / Fragility and International Confirmation.

All signals are oriented consistently with Lot 3:
  HIGHER score = healthier / more attractive sector
  LOWER  score = higher danger / stronger candidate for exclusion (Bottom 3)

Timezone / cutoff safety for international signals:
  For any regional decision at `decision[t]`, cross-region observations are restricted strictly
  to `other_index <= cutoff[t]` (strictly prior to the decision date — guaranteeing US closes
  from `decision[t]` can NEVER leak into an earlier European close on `decision[t]`).
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd


def _cross_z(row: pd.Series) -> pd.Series:
    clean = row.dropna()
    if len(clean) < 5:
        return pd.Series(np.nan, index=row.index, dtype=float)
    std = float(clean.std(ddof=0))
    if std <= 1e-12:
        return pd.Series(0.0, index=row.index, dtype=float)
    return ((row - float(clean.mean())) / std).clip(-2.5, 2.5)


def compute_asymmetric_risk_signals(
    tradable_levels: pd.DataFrame,
    schedule_df: pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    """Compute 10 individual asymmetric risk & fragility signals strictly on observations <= cutoff."""
    sectors = list(tradable_levels.columns[:-1])
    parent_col = tradable_levels.columns[-1]
    sec_lvl = tradable_levels[sectors].astype(float)
    par_lvl = tradable_levels[parent_col].astype(float)

    rs = sec_lvl.div(par_lvl, axis=0)
    sec_rets = sec_lvl.pct_change(fill_method=None)
    par_rets = par_lvl.pct_change(fill_method=None)
    rel_rets = sec_rets.sub(par_rets, axis=0)

    idx = tradable_levels.index
    names = [
        "neg_downside_vol_126d",
        "neg_downside_beta_126d",
        "upside_minus_downside_beta",
        "neg_downside_capture_126d",
        "neg_vol_ratio_21_126",
        "cvar_5_126d",
        "rel_drawdown_252d",
        "neg_time_underwater_252d",
        "neg_down_corr_126d",
        "fragility_combo",
        "neg_vol_126d",  # control variable for incremental value audit (low-vol factor)
    ]
    buckets: dict[str, dict[pd.Timestamp, pd.Series]] = {k: {} for k in names}

    for cut_d, dec_d in zip(schedule_df["cutoff"], schedule_df["decision"]):
        cut_ts = pd.Timestamp(cut_d)
        dec_ts = pd.Timestamp(dec_d)
        pos = int(idx.searchsorted(cut_ts, side="right")) - 1
        if pos < 126:
            for k in names:
                buckets[k][dec_ts] = pd.Series(np.nan, index=sectors, dtype=float)
            continue

        # Strictly past windows ending at `pos` inclusive
        r_126 = sec_rets.iloc[pos - 125 : pos + 1]
        m_126 = par_rets.iloc[pos - 125 : pos + 1]
        rel_126 = rel_rets.iloc[pos - 125 : pos + 1]
        rel_21 = rel_rets.iloc[pos - 20 : pos + 1]

        # 1. Negative downside volatility (126d)
        dvol = r_126.clip(upper=0.0).std(ddof=1) * math.sqrt(252.0)
        neg_dvol = -dvol

        # Low-vol control (126d total vol)
        neg_vol126 = -(r_126.std(ddof=1) * math.sqrt(252.0))

        # 2, 3, 4, 9: Conditional down-market & up-market metrics
        down_mask = m_126 < 0.0
        up_mask = m_126 > 0.0
        m_down = m_126[down_mask]
        m_up = m_126[up_mask]

        if len(m_down) >= 20 and float(m_down.var(ddof=1)) > 1e-12:
            r_down = r_126.loc[down_mask]
            var_md = float(m_down.var(ddof=1))
            beta_down = pd.Series(
                {c: float(r_down[c].cov(m_down)) / var_md for c in sectors},
                index=sectors,
                dtype=float,
            )
            sum_md = float(m_down.sum())
            down_cap = r_down.sum() / sum_md if abs(sum_md) > 1e-12 else pd.Series(np.nan, index=sectors)
            down_corr = r_down.corrwith(m_down)
        else:
            beta_down = pd.Series(np.nan, index=sectors, dtype=float)
            down_cap = pd.Series(np.nan, index=sectors, dtype=float)
            down_corr = pd.Series(np.nan, index=sectors, dtype=float)

        if len(m_up) >= 20 and float(m_up.var(ddof=1)) > 1e-12:
            r_up = r_126.loc[up_mask]
            var_mu = float(m_up.var(ddof=1))
            beta_up = pd.Series(
                {c: float(r_up[c].cov(m_up)) / var_mu for c in sectors},
                index=sectors,
                dtype=float,
            )
        else:
            beta_up = pd.Series(np.nan, index=sectors, dtype=float)

        # 5. Relative volatility regime shift: vol_21d / vol_126d (negated -> spike = danger)
        rv21 = rel_21.std(ddof=1)
        rv126 = rel_126.std(ddof=1).replace(0.0, np.nan)
        neg_vol_ratio = -(rv21 / rv126)

        # 6. Historical CVaR 5% of relative daily returns over 126d (<= 0; more negative = worse)
        k_tail = max(3, int(math.floor(len(rel_126) * 0.05)))
        cvar5 = pd.Series(
            [float(np.sort(rel_126[c].dropna().to_numpy(dtype=float))[:k_tail].mean()) for c in sectors],
            index=sectors,
            dtype=float,
        )

        # 7 & 8: Relative drawdown & time underwater over trailing 252d
        win_start = max(0, pos - 251)
        rs_win = rs.iloc[win_start : pos + 1]
        if len(rs_win) >= 180:
            peak = rs_win.max()
            rel_dd = rs.iloc[pos] / peak - 1.0
            # Days since rolling peak (0 = at new high; larger = longer weakness -> negated)
            tuw_vals = []
            for c in sectors:
                arr = rs_win[c].to_numpy(dtype=float)
                peak_idx = int(np.argmax(arr))
                tuw_vals.append(-float(len(arr) - 1 - peak_idx))
            neg_tuw = pd.Series(tuw_vals, index=sectors, dtype=float)
        else:
            rel_dd = pd.Series(np.nan, index=sectors, dtype=float)
            neg_tuw = pd.Series(np.nan, index=sectors, dtype=float)

        # 10. Priority fragility combination from research plan:
        # persistent relative drawdown + vol spike + rising downside beta
        frag = (_cross_z(rel_dd) + _cross_z(neg_vol_ratio) + _cross_z(-beta_down)) / 3.0

        buckets["neg_downside_vol_126d"][dec_ts] = neg_dvol
        buckets["neg_downside_beta_126d"][dec_ts] = -beta_down
        buckets["upside_minus_downside_beta"][dec_ts] = beta_up - beta_down
        buckets["neg_downside_capture_126d"][dec_ts] = -down_cap
        buckets["neg_vol_ratio_21_126"][dec_ts] = neg_vol_ratio
        buckets["cvar_5_126d"][dec_ts] = cvar5
        buckets["rel_drawdown_252d"][dec_ts] = rel_dd
        buckets["neg_time_underwater_252d"][dec_ts] = neg_tuw
        buckets["neg_down_corr_126d"][dec_ts] = -down_corr
        buckets["fragility_combo"][dec_ts] = frag
        buckets["neg_vol_126d"][dec_ts] = neg_vol126

    return {k: pd.DataFrame.from_dict(v, orient="index")[sectors] for k, v in buckets.items()}


def compute_international_signals(
    local_signals: dict[str, pd.DataFrame],
    other_tradable: pd.DataFrame,
    other_factors: pd.DataFrame,
    local_schedule: pd.DataFrame,
    local_sectors: list[str],
    *,
    extra_lag_sessions: int = 0,
) -> dict[str, pd.DataFrame]:
    """Compute 7 cross-region confirmation signals strictly on `other_index <= cutoff[t]` (zero timezone leak!).

    Maps sectors cleanly by GICS sector key (matching the 10 identical GICS branches across US & EU).
    """
    # Import Lot 3 residual momentum helper lazily to avoid tight coupling
    from signals import _residual_momentum_at_cutoff  # noqa: PLC0415

    other_sectors = list(other_tradable.columns[:-1])
    if len(other_sectors) != len(local_sectors):
        raise ValueError("Cross-region sector count mismatch")

    sec_lvl = other_tradable[other_sectors].astype(float)
    par_lvl = other_tradable.iloc[:, -1].astype(float)
    log_rs_other = np.log(sec_lvl.div(par_lvl, axis=0))
    mom6_other_daily = log_rs_other - log_rs_other.shift(126)
    sec_rets_other = sec_lvl.pct_change(fill_method=None)
    idx_other = other_tradable.index
    fac_other = other_factors.reindex(idx_other)

    names = [
        "intl_other_mom_6m",
        "intl_other_rmom_12_1m",
        "intl_other_rmom_3m",
        "intl_confirm_rmom_12_1m",
        "intl_confirm_mom_6m",
        "intl_double_weak_rmom",
        "intl_divergence_rmom",
    ]
    buckets: dict[str, dict[pd.Timestamp, pd.Series]] = {k: {} for k in names}

    local_rmom = local_signals["rmom_mkt_12_1m"]
    local_mom6 = local_signals["mom_6m"]

    for cut_d, dec_d in zip(local_schedule["cutoff"], local_schedule["decision"]):
        cut_ts = pd.Timestamp(cut_d)
        dec_ts = pd.Timestamp(dec_d)
        pos = int(idx_other.searchsorted(cut_ts, side="right")) - 1 - extra_lag_sessions
        if pos < 0:
            for k in names:
                buckets[k][dec_ts] = pd.Series(np.nan, index=local_sectors, dtype=float)
            continue

        # Align column names to local sector IDs (both Lot 1 panels share identical GICS ordering!)
        o_mom6 = pd.Series(mom6_other_daily.iloc[pos].to_numpy(dtype=float), index=local_sectors, dtype=float)
        o_rmom_12_1 = pd.Series(
            _residual_momentum_at_cutoff(
                sec_rets_other, fac_other[["mkt"]], pos, accum_days=252, skip_days=21, est_days=252
            ).to_numpy(dtype=float),
            index=local_sectors,
            dtype=float,
        )
        o_rmom_3m = pd.Series(
            _residual_momentum_at_cutoff(
                sec_rets_other, fac_other[["mkt"]], pos, accum_days=63, skip_days=0, est_days=252
            ).to_numpy(dtype=float),
            index=local_sectors,
            dtype=float,
        )

        z_loc_r = _cross_z(local_rmom.loc[dec_ts]) if dec_ts in local_rmom.index else pd.Series(np.nan, index=local_sectors)
        z_oth_r = _cross_z(o_rmom_12_1)
        z_loc_m = _cross_z(local_mom6.loc[dec_ts]) if dec_ts in local_mom6.index else pd.Series(np.nan, index=local_sectors)
        z_oth_m = _cross_z(o_mom6)

        # Joint confirmation: equal-weight cross-region z-scores
        confirm_r = (z_loc_r + z_oth_r) / 2.0
        confirm_m = (z_loc_m + z_oth_m) / 2.0

        # Double weakness detector: fires strongly negative ONLY when BOTH regions show negative z-score!
        # Oriented higher = safer (0 when not doubly weak, negative product when both weak)
        both_weak = -(z_loc_r.clip(upper=0.0).abs() * z_oth_r.clip(upper=0.0).abs())
        # Add mild tie-breaker from confirm_r so non-weak sectors retain sensible ranking
        double_weak = both_weak + 0.15 * confirm_r

        # Regional divergence (local minus foreign)
        div_r = z_loc_r - z_oth_r

        buckets["intl_other_mom_6m"][dec_ts] = o_mom6
        buckets["intl_other_rmom_12_1m"][dec_ts] = o_rmom_12_1
        buckets["intl_other_rmom_3m"][dec_ts] = o_rmom_3m
        buckets["intl_confirm_rmom_12_1m"][dec_ts] = confirm_r
        buckets["intl_confirm_mom_6m"][dec_ts] = confirm_m
        buckets["intl_double_weak_rmom"][dec_ts] = double_weak
        buckets["intl_divergence_rmom"][dec_ts] = div_r

    return {k: pd.DataFrame.from_dict(v, orient="index")[local_sectors] for k, v in buckets.items()}


def orthogonalize_signal(
    target_df: pd.DataFrame,
    control_dfs: list[pd.DataFrame],
) -> pd.DataFrame:
    """Cross-sectionally orthogonalize `target_df` against `control_dfs` at each decision date."""
    common = target_df.index
    for c in control_dfs:
        common = common.intersection(c.index)
    out = {}
    for dt in common:
        y = target_df.loc[dt].to_numpy(dtype=float)
        xs = [c.loc[dt].to_numpy(dtype=float) for c in control_dfs]
        X = np.column_stack([np.ones(len(y)), *xs])
        if not (np.isfinite(y).all() and np.isfinite(X).all()):
            out[dt] = pd.Series(np.nan, index=target_df.columns, dtype=float)
            continue
        coef, *_ = np.linalg.lstsq(X, y, rcond=None)
        resid = y - X @ coef
        out[dt] = pd.Series(resid, index=target_df.columns, dtype=float)
    return pd.DataFrame.from_dict(out, orient="index")[target_df.columns]


LOT4_FAMILIES: dict[str, str] = {
    "neg_downside_vol_126d": "Risque asymétrique",
    "neg_downside_beta_126d": "Risque asymétrique",
    "upside_minus_downside_beta": "Risque asymétrique",
    "neg_downside_capture_126d": "Risque asymétrique",
    "neg_vol_ratio_21_126": "Risque asymétrique",
    "cvar_5_126d": "Risque asymétrique",
    "rel_drawdown_252d": "Risque asymétrique",
    "neg_time_underwater_252d": "Risque asymétrique",
    "neg_down_corr_126d": "Risque asymétrique",
    "fragility_combo": "Risque asymétrique",
    "intl_other_mom_6m": "Confirmation internationale",
    "intl_other_rmom_12_1m": "Confirmation internationale",
    "intl_other_rmom_3m": "Confirmation internationale",
    "intl_confirm_rmom_12_1m": "Confirmation internationale",
    "intl_confirm_mom_6m": "Confirmation internationale",
    "intl_double_weak_rmom": "Confirmation internationale",
    "intl_divergence_rmom": "Confirmation internationale",
}
