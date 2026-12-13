"""Reusable statistical validation laboratory for GICS sector indicators (Phase 4 / Lot 3)."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy.stats import spearmanr


def newey_west_tstat(values: np.ndarray, *, lags: int) -> tuple[float, float]:
    """Return (mean, Newey-West HAC t-statistic) with Bartlett kernel."""
    x = np.asarray(values, dtype=float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 5:
        return float("nan"), float("nan")
    mu = float(x.mean())
    centered = x - mu
    gamma0 = float(np.dot(centered, centered) / n)
    var_lrv = gamma0
    max_lag = min(max(0, int(lags)), n - 2)
    for lag in range(1, max_lag + 1):
        weight = 1.0 - lag / (max_lag + 1.0)
        cov = float(np.dot(centered[lag:], centered[:-lag]) / n)
        var_lrv += 2.0 * weight * cov
    if var_lrv <= 1e-18:
        return mu, 0.0
    se = math.sqrt(var_lrv / n)
    return mu, mu / se


def block_bootstrap_ci(
    values: np.ndarray,
    *,
    block_size: int = 12,
    simulations: int = 500,
    seed: int = 42,
) -> tuple[float, float]:
    """Circular block bootstrap 95% confidence interval for the mean."""
    x = np.asarray(values, dtype=float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < max(24, block_size * 2):
        return float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    n_blocks = (n + block_size - 1) // block_size
    starts = rng.integers(0, n, size=(simulations, n_blocks))
    offsets = np.arange(block_size)[None, None, :]
    idx = (starts[:, :, None] + offsets).reshape(simulations, -1)[:, :n] % n
    means = x[idx].mean(axis=1)
    lo, hi = np.quantile(means, [0.025, 0.975])
    return float(lo), float(hi)


def permutation_pvalue_exclusion(
    scores_df: pd.DataFrame,
    fwd_sec: pd.DataFrame,
    *,
    k_exclude: int = 3,
    simulations: int = 1000,
    seed: int = 42,
) -> float:
    """One-sided permutation p-value: probability random k-sector exclusion beats observed EW exclusion gain."""
    common = scores_df.index.intersection(fwd_sec.index)
    if len(common) < 12:
        return float("nan")
    s_mat = scores_df.loc[common].to_numpy(dtype=float)
    r_mat = fwd_sec.loc[common].to_numpy(dtype=float)
    valid = np.isfinite(s_mat).all(axis=1) & np.isfinite(r_mat).all(axis=1)
    s_mat, r_mat = s_mat[valid], r_mat[valid]
    n_t, n_s = r_mat.shape
    if n_t < 12 or n_s <= k_exclude:
        return float("nan")

    ew_all = r_mat.mean(axis=1)
    # Observed exclusion gain: Top (n_s - k_exclude) EW minus All EW
    order = np.argsort(s_mat, axis=1)
    kept_idx = order[:, k_exclude:]
    kept_mean = np.take_along_axis(r_mat, kept_idx, axis=1).mean(axis=1)
    obs_gain = float((kept_mean - ew_all).mean())

    rng = np.random.default_rng(seed)
    # Vectorized random exclusions: draw random scores and pick bottom k_exclude each period
    ge_count = 0
    for _ in range(simulations):
        rand_scores = rng.random((n_t, n_s))
        r_kept = np.argpartition(rand_scores, k_exclude, axis=1)[:, k_exclude:]
        r_gain = float((np.take_along_axis(r_mat, r_kept, axis=1).mean(axis=1) - ew_all).mean())
        if r_gain >= obs_gain:
            ge_count += 1
    return float((ge_count + 1) / (simulations + 1))


def evaluate_signal(
    scores_df: pd.DataFrame,
    fwd_sec: pd.DataFrame,
    fwd_parent: pd.Series,
    *,
    horizon_months: int,
    k_exclude: int = 3,
    run_perm: bool = True,
    cap_weights: pd.DataFrame | None = None,
) -> dict[str, float | int | str | None]:
    """Compute a complete research scorecard for one indicator at one forward horizon."""
    common = scores_df.index.intersection(fwd_sec.index).intersection(fwd_parent.dropna().index)
    s_df = scores_df.loc[common]
    r_df = fwd_sec.loc[common]
    p_ser = fwd_parent.loc[common]
    valid_mask = s_df.notna().all(axis=1) & r_df.notna().all(axis=1) & p_ser.notna()
    s_df = s_df.loc[valid_mask]
    r_df = r_df.loc[valid_mask]
    p_ser = p_ser.loc[valid_mask]

    n_obs = len(s_df)
    n_sec = s_df.shape[1]
    if n_obs < 12:
        return {"n_obs": n_obs}

    ann_factor = 12.0 / horizon_months
    nw_lags = max(1, horizon_months - 1)
    random_base = k_exclude / n_sec

    ics: list[float] = []
    top_ex: list[float] = []
    bot_ex: list[float] = []
    ls_spreads: list[float] = []
    excl_gains_ew: list[float] = []
    excl_gains_cap: list[float] = []
    prec_hits: list[float] = []
    fp_top_hits: list[float] = []
    sev5_hits: list[float] = []
    sev10_hits: list[float] = []
    worst_excl_err = 0.0

    for dt in s_df.index:
        sc = s_df.loc[dt]
        ret = r_df.loc[dt]
        par = float(p_ser.loc[dt])
        rel = ret - par
        ew = float(ret.mean())

        rho, _ = spearmanr(sc.to_numpy(dtype=float), ret.to_numpy(dtype=float))
        ics.append(float(rho) if np.isfinite(rho) else np.nan)

        ranked_sc = sc.sort_values(kind="mergesort").index.tolist()
        bot_k = ranked_sc[:k_exclude]
        top_k = ranked_sc[-k_exclude:]
        kept = ranked_sc[k_exclude:]

        ranked_real = ret.sort_values(kind="mergesort").index.tolist()
        real_bot_k = set(ranked_real[:k_exclude])
        real_top_k = set(ranked_real[-k_exclude:])

        r_top = float(ret[top_k].mean())
        r_bot = float(ret[bot_k].mean())
        r_kept = float(ret[kept].mean())

        top_ex.append(r_top - par)
        bot_ex.append(r_bot - par)
        ls_spreads.append(r_top - r_bot)
        excl_gains_ew.append(r_kept - ew)

        if cap_weights is not None and dt in cap_weights.index:
            bw = cap_weights.loc[dt].reindex(ret.index).fillna(0.0)
            bm_r = float((bw * ret).sum())
            kept_w = bw.where(bw.index.isin(kept), 0.0)
            if kept_w.sum() > 1e-9:
                kept_w = kept_w / kept_w.sum()
                excl_gains_cap.append(float((kept_w * ret).sum()) - bm_r)

        prec_hits.append(len(set(bot_k) & real_bot_k) / k_exclude)
        fp_top_hits.append(len(set(bot_k) & real_top_k) / k_exclude)
        sev5_hits.append(float((rel[bot_k] < -0.05).mean()))
        sev10_hits.append(float((rel[bot_k] < -0.10).mean()))

        # Worst single exclusion error: maximum excess return of an excluded sector vs EW
        err = float((ret[bot_k] - ew).max())
        if err > worst_excl_err:
            worst_excl_err = err

    ic_arr = np.asarray(ics, dtype=float)
    ic_clean = ic_arr[np.isfinite(ic_arr)]
    ic_mean, ic_t_nw = newey_west_tstat(ic_clean, lags=nw_lags)
    ic_std = float(ic_clean.std(ddof=1)) if len(ic_clean) > 1 else float("nan")
    ic_ir = ic_mean / ic_std if (np.isfinite(ic_std) and ic_std > 1e-12) else 0.0
    ic_ci_lo, ic_ci_hi = block_bootstrap_ci(ic_clean, block_size=12, simulations=500, seed=42)

    # Non-overlapping slice (every `horizon_months`-th observation)
    nonov = ic_clean[::horizon_months]
    ic_nonov_mean = float(nonov.mean()) if len(nonov) > 2 else float("nan")
    ic_nonov_t = (
        float(nonov.mean() / (nonov.std(ddof=1) / math.sqrt(len(nonov))))
        if (len(nonov) > 2 and nonov.std(ddof=1) > 1e-12)
        else float("nan")
    )

    excl_arr = np.asarray(excl_gains_ew, dtype=float)
    excl_mean, excl_t_nw = newey_west_tstat(excl_arr, lags=nw_lags)
    ls_arr = np.asarray(ls_spreads, dtype=float)
    ls_mean, ls_t_nw = newey_west_tstat(ls_arr, lags=nw_lags)

    prec_mean = float(np.mean(prec_hits))
    perm_p = (
        permutation_pvalue_exclusion(s_df, r_df, k_exclude=k_exclude, simulations=1000, seed=42)
        if run_perm
        else float("nan")
    )

    out: dict[str, float | int | str | None] = {
        "n_obs": n_obs,
        "first_decision": s_df.index[0].date().isoformat(),
        "last_decision": s_df.index[-1].date().isoformat(),
        "ic_mean": round(ic_mean, 4),
        "ic_ir": round(ic_ir, 3),
        "ic_t_nw": round(ic_t_nw, 2),
        "ic_pos_pct": round(float((ic_clean > 0).mean() * 100.0), 1),
        "ic_ci95_lo": round(ic_ci_lo, 4),
        "ic_ci95_hi": round(ic_ci_hi, 4),
        "ic_nonov_mean": round(ic_nonov_mean, 4),
        "ic_nonov_t": round(ic_nonov_t, 2),
        "top3_ex_ann_pct": round(float(np.mean(top_ex) * ann_factor * 100.0), 2),
        "bot3_ex_ann_pct": round(float(np.mean(bot_ex) * ann_factor * 100.0), 2),
        "ls_spread_ann_pct": round(ls_mean * ann_factor * 100.0, 2),
        "ls_t_nw": round(ls_t_nw, 2),
        "excl_gain_ew_ann_pct": round(excl_mean * ann_factor * 100.0, 2),
        "excl_t_nw": round(excl_t_nw, 2),
        "precision_at_3_pct": round(prec_mean * 100.0, 1),
        "lift_at_3": round(prec_mean / random_base, 3),
        "fp_top3_pct": round(float(np.mean(fp_top_hits) * 100.0), 1),
        "sev_under5_pct": round(float(np.mean(sev5_hits) * 100.0), 1),
        "sev_under10_pct": round(float(np.mean(sev10_hits) * 100.0), 1),
        "worst_excl_err_pct": round(worst_excl_err * 100.0, 1),
        "perm_p_excl": round(perm_p, 4) if np.isfinite(perm_p) else None,
    }
    if excl_gains_cap:
        cap_mean, cap_t = newey_west_tstat(np.asarray(excl_gains_cap, dtype=float), lags=nw_lags)
        out["excl_gain_cap_ann_pct"] = round(cap_mean * ann_factor * 100.0, 2)
        out["excl_cap_t_nw"] = round(cap_t, 2)
    return out


def evaluate_quadrants(
    mom_df: pd.DataFrame,
    accel_df: pd.DataFrame,
    fwd_sec: pd.DataFrame,
    fwd_parent: pd.Series,
    *,
    horizon_months: int = 3,
    k_exclude: int = 3,
) -> pd.DataFrame:
    """Measure forward excess return & Bottom-3 probability across the 4 trend quadrants and transition."""
    common = mom_df.index.intersection(accel_df.index).intersection(fwd_sec.index).intersection(fwd_parent.dropna().index)
    ann_factor = 12.0 / horizon_months

    records: list[dict] = []
    prev_quad: dict[str, str] = {}
    for dt in common:
        m_row = mom_df.loc[dt]
        a_row = accel_df.loc[dt]
        r_row = fwd_sec.loc[dt]
        par = float(fwd_parent.loc[dt])
        if m_row.isna().any() or a_row.isna().any() or r_row.isna().any():
            continue
        real_bot = set(r_row.sort_values(kind="mergesort").index[:k_exclude])
        cur_quad: dict[str, str] = {}
        for sec in m_row.index:
            m_pos = float(m_row[sec]) >= 0.0
            a_pos = float(a_row[sec]) >= 0.0
            if m_pos and a_pos:
                q = "Leadership"
            elif m_pos and not a_pos:
                q = "Essoufflement"
            elif not m_pos and a_pos:
                q = "Redressement"
            else:
                q = "Degradation"
            cur_quad[sec] = q
            rel_r = float(r_row[sec]) - par
            records.append(
                {
                    "date": dt,
                    "sector": sec,
                    "quadrant": q,
                    "trans_ess_to_deg": prev_quad.get(sec) == "Essoufflement" and q == "Degradation",
                    "rel_ret": rel_r,
                    "is_bot3": sec in real_bot,
                    "is_sev5": rel_r < -0.05,
                }
            )
        prev_quad = cur_quad

    df = pd.DataFrame(records)
    rows = []
    for label, sub in [
        ("Leadership (Mom>=0, Acc>=0)", df[df["quadrant"] == "Leadership"]),
        ("Essoufflement (Mom>=0, Acc<0)", df[df["quadrant"] == "Essoufflement"]),
        ("Redressement (Mom<0, Acc>=0)", df[df["quadrant"] == "Redressement"]),
        ("Degradation (Mom<0, Acc<0)", df[df["quadrant"] == "Degradation"]),
        ("Transition Essoufflement->Degradation", df[df["trans_ess_to_deg"]]),
    ]:
        n = len(sub)
        if n == 0:
            continue
        rows.append(
            {
                "quadrant": label,
                "n_sector_months": n,
                "mean_rel_ann_pct": round(float(sub["rel_ret"].mean() * ann_factor * 100.0), 2),
                "prob_bot3_pct": round(float(sub["is_bot3"].mean() * 100.0), 1),
                "lift_bot3": round(float(sub["is_bot3"].mean() / (k_exclude / fwd_sec.shape[1])), 3),
                "prob_sev5_pct": round(float(sub["is_sev5"].mean() * 100.0), 1),
            }
        )
    return pd.DataFrame(rows)


def evaluate_by_sector(
    scores_df: pd.DataFrame,
    fwd_sec: pd.DataFrame,
    fwd_parent: pd.Series,
    *,
    horizon_months: int = 3,
    k_exclude: int = 3,
) -> pd.DataFrame:
    """Sector-by-sector OW / UW / Exclusion accuracy table."""
    common = scores_df.index.intersection(fwd_sec.index).intersection(fwd_parent.dropna().index)
    s_df = scores_df.loc[common].dropna()
    r_df = fwd_sec.loc[s_df.index]
    p_ser = fwd_parent.loc[s_df.index]
    ann_factor = 12.0 / horizon_months

    # Determine top3 (OW) and bot3 (Excluded) per date
    ow_rets: dict[str, list[float]] = {c: [] for c in s_df.columns}
    uw_rets: dict[str, list[float]] = {c: [] for c in s_df.columns}
    excl_hits: dict[str, list[bool]] = {c: [] for c in s_df.columns}
    for dt in s_df.index:
        order = s_df.loc[dt].sort_values(kind="mergesort").index.tolist()
        real_bot = set(r_df.loc[dt].sort_values(kind="mergesort").index[:k_exclude])
        par = float(p_ser.loc[dt])
        for sec in order[-k_exclude:]:
            ow_rets[sec].append(float(r_df.loc[dt, sec]) - par)
        for sec in order[:k_exclude]:
            uw_rets[sec].append(float(r_df.loc[dt, sec]) - par)
            excl_hits[sec].append(sec in real_bot)

    rows = []
    for sec in s_df.columns:
        ow = ow_rets[sec]
        uw = uw_rets[sec]
        ow_ann = float(np.mean(ow) * ann_factor * 100.0) if ow else float("nan")
        uw_ann = float(np.mean(uw) * ann_factor * 100.0) if uw else float("nan")
        rows.append(
            {
                "sector": sec,
                "ow_ann_ex_pct": round(ow_ann, 2) if np.isfinite(ow_ann) else None,
                "uw_ann_ex_pct": round(uw_ann, 2) if np.isfinite(uw_ann) else None,
                "spread_ow_uw_pct": round(ow_ann - uw_ann, 2) if (np.isfinite(ow_ann) and np.isfinite(uw_ann)) else None,
                "excl_precision_pct": round(float(np.mean(excl_hits[sec]) * 100.0), 1) if excl_hits[sec] else None,
                "n_ow": len(ow),
                "n_excl": len(uw),
            }
        )
    return pd.DataFrame(rows)
