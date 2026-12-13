"""Strictly causal Lot 8 composite models: Redundancy analysis, fixed-weight composites (M0..M4),
purged panel Ridge (M5), purged calibrated Logistic Danger Probability (M6), and Dual Score
Architecture (Attractiveness + Danger).

All models are oriented consistently with Lots 3–5:
  HIGHER score = healthier / more attractive sector
  LOWER  score = higher danger / stronger candidate for exclusion (Bottom 3)
(For M6 Logistic, the raw output is `p_bot3 = P(Bottom 3 in 3M)` in (0, 1); its ranking score is `-p_bot3`.)
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import minimize


def cross_z_df(df: pd.DataFrame) -> pd.DataFrame:
    """Cross-sectional z-score per decision date, clipped at [-2.5, +2.5]."""
    def _row(r: pd.Series) -> pd.Series:
        c = r.dropna()
        if len(c) < 5:
            return pd.Series(np.nan, index=r.index, dtype=float)
        sd = float(c.std(ddof=0))
        if sd <= 1e-12:
            return pd.Series(0.0, index=r.index, dtype=float)
        return ((r - float(c.mean())) / sd).clip(-2.5, 2.5)

    return df.apply(_row, axis=1)


def cross_rank_df(df: pd.DataFrame) -> pd.DataFrame:
    """Cross-sectional centered percentile rank in [-1, +1] per decision date."""
    def _row(r: pd.Series) -> pd.Series:
        if r.isna().any():
            return pd.Series(np.nan, index=r.index, dtype=float)
        rk = r.rank(method="average", pct=True)
        return 2.0 * rk - 1.0

    return df.apply(_row, axis=1)


def compute_degradation_flag_score(mom_6m: pd.DataFrame, slope_accel: pd.DataFrame) -> pd.DataFrame:
    """Continuous causal trend-degradation score capturing Lot 3's confirmed danger quadrant.

    Assigns:
      -2.0 on exact transition Essoufflement (Mom>=0, Acc<0 at t-1) -> Dégradation (Mom<0, Acc<0 at t)
      -1.0 on persistent Dégradation (Mom<0, Acc<0)
       0.0 on Essoufflement or Redressement
      +1.0 on Leadership (Mom>=0, Acc>=0)
    Strictly uses `t` and `t-1` (both <= cutoff[t]).
    """
    common = mom_6m.index.intersection(slope_accel.index)
    m = mom_6m.loc[common]
    a = slope_accel.loc[common]
    out: dict[pd.Timestamp, pd.Series] = {}
    prev_essouf = pd.Series(False, index=m.columns)
    for dt in common:
        mrow = m.loc[dt]
        arow = a.loc[dt]
        if mrow.isna().any() or arow.isna().any():
            out[dt] = pd.Series(np.nan, index=m.columns, dtype=float)
            prev_essouf = pd.Series(False, index=m.columns)
            continue
        is_lead = (mrow >= 0.0) & (arow >= 0.0)
        is_essouf = (mrow >= 0.0) & (arow < 0.0)
        is_degrad = (mrow < 0.0) & (arow < 0.0)
        is_trans = prev_essouf & is_degrad

        sc = pd.Series(0.0, index=m.columns, dtype=float)
        sc[is_lead] = 1.0
        sc[is_degrad] = -1.0
        sc[is_trans] = -2.0
        out[dt] = sc
        prev_essouf = is_essouf
    return pd.DataFrame.from_dict(out, orient="index")[m.columns]


def compute_redundancy_matrix(
    bricks: dict[str, pd.DataFrame],
    fwd_sec_3m: pd.DataFrame,
    k_exclude: int = 3,
) -> pd.DataFrame:
    """Compute pairwise score correlation, Bottom-3 Jaccard overlap, and active exclusion return correlation."""
    names = list(bricks.keys())
    common = fwd_sec_3m.index
    for df in bricks.values():
        common = common.intersection(df.dropna().index)

    # Precompute monthly active exclusion return series and Bottom-3 sets per brick
    active_series: dict[str, pd.Series] = {}
    bot3_sets: dict[str, list[set[str]]] = {}
    for name in names:
        sdf = bricks[name].loc[common]
        f = fwd_sec_3m.loc[common]
        acts = []
        bsets = []
        for dt in common:
            order = sdf.loc[dt].sort_values(kind="mergesort").index
            bsets.append(set(order[:k_exclude]))
            kept = order[k_exclude:]
            acts.append(float(f.loc[dt, kept].mean() - f.loc[dt].mean()))
        active_series[name] = pd.Series(acts, index=common, dtype=float)
        bot3_sets[name] = bsets

    rows = []
    for i, n1 in enumerate(names):
        for j, n2 in enumerate(names):
            if j <= i:
                continue
            s1 = bricks[n1].loc[common]
            s2 = bricks[n2].loc[common]
            sc_corrs = [float(s1.loc[dt].corr(s2.loc[dt], method="spearman")) for dt in common]
            jaccards = [
                len(a & b) / len(a | b) for a, b in zip(bot3_sets[n1], bot3_sets[n2]) if len(a | b) > 0
            ]
            act_corr = float(active_series[n1].corr(active_series[n2]))
            rows.append(
                {
                    "signal_a": n1,
                    "signal_b": n2,
                    "n_dates": len(common),
                    "mean_rank_corr": round(float(np.nanmean(sc_corrs)), 3),
                    "bot3_jaccard": round(float(np.mean(jaccards)), 3),
                    "active_ret_corr": round(act_corr, 3),
                }
            )
    return pd.DataFrame(rows).sort_values("mean_rank_corr", ascending=False)


def build_fixed_composites(bricks: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Build M0..M4 and the Dual Score components (Attractiveness + Danger) on common valid dates."""
    z = {k: cross_z_df(v) for k, v in bricks.items()}
    rk = {k: cross_rank_df(v) for k, v in bricks.items()}

    # Intersect valid dates across all bricks
    valid = None
    for df in z.values():
        idx_ok = df.dropna().index
        valid = idx_ok if valid is None else valid.intersection(idx_ok)
    if valid is None or len(valid) == 0:
        raise ValueError("No common valid decision dates across bricks")
    z = {k: v.loc[valid] for k, v in z.items()}
    rk = {k: v.loc[valid] for k, v in rk.items()}

    # Family sub-scores (z-score and rank versions)
    fam_mom_z = z["rmom_mkt_12_1m"]
    fam_intl_z = z["intl_other_rmom_12_1m"]
    fam_risk_z = cross_z_df(0.60 * z["neg_vol_ratio_21_126"] + 0.40 * z["fragility_combo"])
    fam_macro_z = cross_z_df(0.55 * z["macro_beta_credit_baa"] + 0.45 * z["macro_fixed_6m"])

    fam_mom_rk = rk["rmom_mkt_12_1m"]
    fam_intl_rk = rk["intl_other_rmom_12_1m"]
    fam_risk_rk = cross_rank_df(0.60 * rk["neg_vol_ratio_21_126"] + 0.40 * rk["fragility_combo"])
    fam_macro_rk = cross_rank_df(0.55 * rk["macro_beta_credit_baa"] + 0.45 * rk["macro_fixed_6m"])

    # M0: Best single-theme baseline from Lots 3–4 (50/50 local + transatlantic residual momentum)
    m0 = cross_z_df(0.55 * z["rmom_mkt_12_1m"] + 0.45 * z["intl_other_rmom_12_1m"])

    # M1: Equal-weight across all 4 validated families (z-scores)
    m1 = cross_z_df(0.25 * fam_mom_z + 0.25 * fam_intl_z + 0.25 * fam_risk_z + 0.25 * fam_macro_z)

    # M2: Equal-weight across all 4 validated families (cross-sectional percentile ranks)
    m2 = cross_z_df(0.25 * fam_mom_rk + 0.25 * fam_intl_rk + 0.25 * fam_risk_rk + 0.25 * fam_macro_rk)

    # M3: Focused Momentum + International + Macro (drops static fragility noise)
    m3 = cross_z_df(
        0.35 * z["rmom_mkt_12_1m"]
        + 0.30 * z["intl_other_rmom_12_1m"]
        + 0.20 * z["macro_beta_credit_baa"]
        + 0.15 * z["macro_fixed_6m"]
    )

    # M4: Dedicated Danger Score (Section 7.3 — emphasizes downside/loser detection!)
    # Higher = safer, Lower = strong danger / exclusion candidate
    m4_danger = cross_z_df(
        0.25 * z["rmom_mkt_12_1m"]
        + 0.20 * z["intl_other_rmom_12_1m"]
        + 0.15 * z["intl_double_weak_rmom"]
        + 0.10 * z["trend_degrad_flag"]
        + 0.10 * z["neg_vol_ratio_21_126"]
        + 0.12 * z["macro_beta_credit_baa"]
        + 0.08 * z["macro_fixed_6m"]
    )

    # Attractiveness Score (Section 7.3 — emphasizes trend quality, residual alpha, and macro tailwinds among survivors)
    attr_score = cross_z_df(
        0.30 * z["rmom_mkt_12_1m"]
        + 0.20 * z["rmom_mkt_style_6m"]
        + 0.25 * z["intl_other_rmom_12_1m"]
        + 0.15 * z["macro_beta_credit_baa"]
        + 0.10 * z["macro_fixed_6m"]
    )

    return {
        "M0_Baseline_RmomIntl": m0,
        "M1_EW_4Families_Z": m1,
        "M2_RankAvg_4Families": m2,
        "M3_Rmom_Intl_Macro": m3,
        "M4_Danger_Score": m4_danger,
        "Score_Attractiveness": attr_score,
    }


def _fit_l2_logistic(X: np.ndarray, y: np.ndarray, l2_reg: float = 25.0) -> tuple[float, np.ndarray]:
    """Deterministic L2-regularized logistic regression (no penalty on intercept)."""
    n_samples, n_feat = X.shape

    def _loss_and_grad(params: np.ndarray) -> tuple[float, np.ndarray]:
        b = params[0]
        w = params[1:]
        z = np.clip(b + X @ w, -30.0, 30.0)
        p = 1.0 / (1.0 + np.exp(-z))
        # Stable log-loss + L2 penalty on weights
        loss = float(np.mean(np.logaddexp(0.0, z) - y * z) + 0.5 * (l2_reg / n_samples) * np.dot(w, w))
        diff = (p - y) / n_samples
        grad_b = float(np.sum(diff))
        grad_w = X.T @ diff + (l2_reg / n_samples) * w
        return loss, np.concatenate([[grad_b], grad_w])

    p0 = float(np.clip(np.mean(y), 0.05, 0.95))
    init = np.zeros(n_feat + 1, dtype=float)
    init[0] = float(np.log(p0 / (1.0 - p0)))
    res = minimize(_loss_and_grad, init, jac=True, method="L-BFGS-B", options={"maxiter": 200, "ftol": 1e-10})
    return float(res.x[0]), res.x[1:]


def compute_purged_panel_models(
    feature_bricks: dict[str, pd.DataFrame],
    tradable_levels: pd.DataFrame,
    schedule_df: pd.DataFrame,
    *,
    horizon_months: int = 3,
    k_exclude: int = 3,
    min_train_months: int = 48,
    ridge_alpha: float = 200.0,
    logistic_l2: float = 40.0,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Fit M5 (Purged Panel Ridge predicting 3M relative return) and M6 (Purged Logistic predicting P(Bottom 3)).

    Strict causal purge:
      At decision `t`, training uses ONLY past decisions `s` whose 3-month realized return `[exec[s], exec[s+3]]`
      finishes strictly <= `cutoff[t]`. Pooled across all sectors so slope weights are universal across sectors
      (prevents sector-specific overfitting!).

    Returns:
      - m5_ridge_score: predicted relative return (higher = better)
      - m6_danger_score: `-p_bot3` (higher = safer, lower = higher predicted probability of Bottom 3)
      - m6_prob_bot3: calibrated probability P(Bottom 3 in 3M) in (0, 1)
      - weights_history_df: learned M5 & M6 feature coefficients over time
    """
    feat_names = list(feature_bricks.keys())
    z_bricks = {k: cross_z_df(v) for k, v in feature_bricks.items()}
    sectors = list(tradable_levels.columns[:-1])
    parent_col = tradable_levels.columns[-1]
    idx = tradable_levels.index

    cutoffs = [pd.Timestamp(d) for d in schedule_df["cutoff"]]
    decisions = [pd.Timestamp(d) for d in schedule_df["decision"]]
    execs = [pd.Timestamp(d) for d in schedule_df["execution"]]
    n_dec = len(decisions)
    n_sec = len(sectors)
    n_feat = len(feat_names)

    # Assemble feature cube (n_dec, n_sec, n_feat) and realized 3M targets + completion dates
    X_cube = np.full((n_dec, n_sec, n_feat), np.nan, dtype=float)
    for fi, fname in enumerate(feat_names):
        df = z_bricks[fname]
        for t, dec_ts in enumerate(decisions):
            if dec_ts in df.index:
                X_cube[t, :, fi] = df.loc[dec_ts, sectors].to_numpy(dtype=float)

    Y_rel = np.full((n_dec, n_sec), np.nan, dtype=float)
    Y_bot3 = np.full((n_dec, n_sec), np.nan, dtype=float)
    end_dates: list[pd.Timestamp | None] = [None] * n_dec
    for s in range(n_dec - horizon_months):
        t0, t1 = execs[s], execs[s + horizon_months]
        if t0 in idx and t1 in idx:
            r_sec = (tradable_levels.loc[t1, sectors] / tradable_levels.loc[t0, sectors] - 1.0).to_numpy(dtype=float)
            r_par = float(tradable_levels.loc[t1, parent_col] / tradable_levels.loc[t0, parent_col] - 1.0)
            rel = r_sec - r_par
            Y_rel[s, :] = rel
            order = np.argsort(rel, kind="mergesort")
            flags = np.zeros(n_sec, dtype=float)
            flags[order[:k_exclude]] = 1.0
            Y_bot3[s, :] = flags
            end_dates[s] = t1

    m5_rows: dict[pd.Timestamp, pd.Series] = {}
    m6_score_rows: dict[pd.Timestamp, pd.Series] = {}
    m6_prob_rows: dict[pd.Timestamp, pd.Series] = {}
    coef_records: list[dict[str, float | str]] = []

    for t in range(n_dec):
        cut_ts = cutoffs[t]
        dec_ts = decisions[t]
        x_now = X_cube[t]  # (n_sec, n_feat)
        if not np.isfinite(x_now).all():
            nan_s = pd.Series(np.nan, index=sectors, dtype=float)
            m5_rows[dec_ts] = nan_s
            m6_score_rows[dec_ts] = nan_s
            m6_prob_rows[dec_ts] = nan_s
            continue

        # Strictly purged training dates: execution[s+h] <= cutoff[t]
        train_s = [
            s
            for s in range(t)
            if end_dates[s] is not None
            and end_dates[s] <= cut_ts
            and np.isfinite(X_cube[s]).all()
            and np.isfinite(Y_rel[s]).all()
        ]
        if len(train_s) < min_train_months:
            nan_s = pd.Series(np.nan, index=sectors, dtype=float)
            m5_rows[dec_ts] = nan_s
            m6_score_rows[dec_ts] = nan_s
            m6_prob_rows[dec_ts] = nan_s
            continue

        X_tr = X_cube[train_s].reshape(-1, n_feat)
        y_rel_tr = Y_rel[train_s].reshape(-1)
        y_bot_tr = Y_bot3[train_s].reshape(-1)

        # Standardize features strictly inside the training panel
        mu = X_tr.mean(axis=0)
        sd = X_tr.std(axis=0, ddof=1)
        sd = np.where(sd > 1e-12, sd, 1.0)
        X_tr_s = (X_tr - mu) / sd
        x_now_s = (x_now - mu) / sd

        # M5: Pooled Ridge regression predicting 3M relative return
        Xc = np.column_stack([np.ones(len(X_tr_s)), X_tr_s])
        pen = np.diag([0.0] + [ridge_alpha] * n_feat)
        beta_r = np.linalg.solve(Xc.T @ Xc + pen, Xc.T @ y_rel_tr)
        pred_r = beta_r[0] + x_now_s @ beta_r[1:]
        m5_rows[dec_ts] = pd.Series(pred_r, index=sectors, dtype=float)

        # M6: Pooled L2-Logistic regression predicting P(Bottom 3 in 3M)
        b_log, w_log = _fit_l2_logistic(X_tr_s, y_bot_tr, l2_reg=logistic_l2)
        logits = np.clip(b_log + x_now_s @ w_log, -20.0, 20.0)
        p_bot3 = 1.0 / (1.0 + np.exp(-logits))
        m6_prob_rows[dec_ts] = pd.Series(p_bot3, index=sectors, dtype=float)
        m6_score_rows[dec_ts] = pd.Series(-p_bot3, index=sectors, dtype=float)

        rec: dict[str, float | str] = {"decision": str(dec_ts.date()), "n_train_months": len(train_s)}
        for fi, fname in enumerate(feat_names):
            rec[f"ridge_{fname}"] = float(beta_r[1 + fi])
            rec[f"log_neg_{fname}"] = float(-w_log[fi])  # positive => higher feature reduces danger
        coef_records.append(rec)

    return (
        pd.DataFrame.from_dict(m5_rows, orient="index")[sectors],
        pd.DataFrame.from_dict(m6_score_rows, orient="index")[sectors],
        pd.DataFrame.from_dict(m6_prob_rows, orient="index")[sectors],
        pd.DataFrame(coef_records),
    )


def evaluate_probability_calibration(
    prob_df: pd.DataFrame,
    fwd_sec: pd.DataFrame,
    k_exclude: int = 3,
    n_bins: int = 5,
) -> tuple[dict[str, float], pd.DataFrame]:
    """Evaluate Brier Score, Brier Skill Score vs base rate, and quintile calibration curve for P(Bottom 3)."""
    common = prob_df.dropna().index.intersection(fwd_sec.dropna().index)
    preds = []
    actuals = []
    for dt in common:
        p = prob_df.loc[dt].to_numpy(dtype=float)
        r = fwd_sec.loc[dt].to_numpy(dtype=float)
        order = np.argsort(r, kind="mergesort")
        y = np.zeros(len(r), dtype=float)
        y[order[:k_exclude]] = 1.0
        preds.append(p)
        actuals.append(y)
    p_all = np.concatenate(preds)
    y_all = np.concatenate(actuals)
    base_rate = float(np.mean(y_all))
    brier = float(np.mean((p_all - y_all) ** 2))
    brier_ref = float(base_rate * (1.0 - base_rate))
    bss = float(1.0 - brier / brier_ref) if brier_ref > 0 else float("nan")

    # Calibration by predicted-probability quantiles
    df_cal = pd.DataFrame({"p_pred": p_all, "y_obs": y_all})
    df_cal["bin"] = pd.qcut(df_cal["p_pred"], q=n_bins, labels=False, duplicates="drop") + 1
    cal_tbl = (
        df_cal.groupby("bin", as_index=False)
        .agg(n=("y_obs", "size"), mean_pred_pct=("p_pred", lambda s: round(float(s.mean()) * 100.0, 2)), obs_bot3_pct=("y_obs", lambda s: round(float(s.mean()) * 100.0, 2)))
    )
    summary = {
        "n_sector_months": int(len(y_all)),
        "base_rate_pct": round(base_rate * 100.0, 2),
        "brier_score": round(brier, 5),
        "brier_ref": round(brier_ref, 5),
        "brier_skill_pct": round(bss * 100.0, 2),
        "top_bin_obs_pct": float(cal_tbl.iloc[-1]["obs_bot3_pct"]),
        "bot_bin_obs_pct": float(cal_tbl.iloc[0]["obs_bot3_pct"]),
    }
    return summary, cal_tbl
