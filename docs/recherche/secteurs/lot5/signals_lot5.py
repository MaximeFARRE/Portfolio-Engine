"""Strictly causal Lot 5 macro signals: Fixed Theory Matrix (A), Dynamic Rolling Betas (B),
and Purged Direct Predictive Ridge (C), plus US-on-EU cross-region macro and non-PIT sensitivity.

All signals are oriented consistently with Lots 3 & 4:
  HIGHER score = macro environment favorable for the sector
  LOWER  score = macro headwind / stronger candidate for exclusion (Bottom 3)

Zero-revision causality discipline:
  - Primary macro universe uses exclusively daily market-priced series (rates, curve, BAA credit,
    VIX/VSTOXX, Brent, Copper/Gold, EUR/USD) available since 2000-09-01 with zero publication lag
    and zero retroactive revision.
  - Every standardization, rolling beta, and Ridge regression at `decision[t]` uses strictly
    observations <= `cutoff[t]`.
  - Approach C (direct predictive Ridge) additionally purges all training observations `s` whose
    3-month realized forward return (`execution[s+3]`) ends after `cutoff[t]`.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from portfolio_engine import data

# Exact theoretical sensitivity matrix from the research plan (Section 5, Indicateur 4A)
# Columns: [Growth, Inflation, Rising Rates, Credit/Vol Stress]
THEORETICAL_MATRIX: dict[str, tuple[float, float, float, float]] = {
    "TECHNOLOGY": (1.0, -1.0, -2.0, -1.0),
    "FINANCIALS": (2.0, 0.0, 0.0, -2.0),
    "INDUSTRIALS": (2.0, 0.0, -1.0, -2.0),
    "ENERGY": (1.0, 2.0, 0.0, -1.0),
    "MATERIALS": (2.0, 1.0, -1.0, -2.0),
    "HEALTH_CARE": (0.0, 0.0, -1.0, 1.0),
    "CONSUMER_STAPLES": (-1.0, 0.0, -1.0, 1.0),
    "CONSUMER_DISCRETIONARY": (2.0, -2.0, -2.0, -2.0),
    "REAL_ESTATE": (1.0, 0.0, -2.0, -2.0),
    "UTILITIES": (-1.0, 0.0, -2.0, 1.0),
    "COMMUNICATION": (1.0, 0.0, -1.0, -1.0),
}

GICS_KEYS = (
    "CONSUMER_DISCRETIONARY",
    "CONSUMER_STAPLES",
    "HEALTH_CARE",
    "REAL_ESTATE",
    "TECHNOLOGY",
    "FINANCIALS",
    "INDUSTRIALS",
    "COMMUNICATION",
    "ENERGY",
    "MATERIALS",
    "UTILITIES",
)


def sector_to_gics_key(col_name: str) -> str:
    upper = col_name.upper()
    for key in GICS_KEYS:
        if key in upper:
            return key
    raise KeyError(f"Cannot map sector column '{col_name}' to GICS key")


def _load_clean_series(series_id: str, start: str = "2000-09-01", end: str = "2026-12-11") -> pd.Series:
    s = data.get(series_id, start=start, end=end).dropna().astype(float)
    s.index = pd.DatetimeIndex(s.index)
    return s.sort_index()


def load_macro_daily(region: str, target_index: pd.DatetimeIndex) -> pd.DataFrame:
    """Load 8 zero-revision daily market-priced macro series aligned causally (ffill only) onto target_index."""
    if region == "US":
        r10 = _load_clean_series("UST_NOMINAL_10Y")
        r2 = _load_clean_series("UST_NOMINAL_2Y")
        vol = _load_clean_series("CBOE_VIX")
    elif region == "EU":
        r10 = _load_clean_series("BBK_BUND_10Y")
        r2 = _load_clean_series("BBK_BUND_2Y")
        vol = _load_clean_series("STOXX_VSTOXX")
    else:
        raise ValueError(f"Unsupported region: {region}")

    credit = _load_clean_series("FRED_PUBLIC_BAA10Y")
    brent = _load_clean_series("FRED_PUBLIC_DCOILBRENTEU")
    copper = _load_clean_series("YAHOO_HG_F")
    gold = _load_clean_series("GOLDPRICE_GOLD_USD")
    eurusd = _load_clean_series("ECB_EXR_D_USD_EUR_SP00_A")

    # Build causal daily union first, forward-fill strictly backward in time, then reindex onto target_index
    raw = pd.DataFrame(
        {
            "rate_10y": r10,
            "rate_2y": r2,
            "credit_baa": credit,
            "vol_stress": vol,
            "brent": brent,
            "copper": copper,
            "gold": gold,
            "eurusd": eurusd,
        }
    ).sort_index()
    raw = raw.ffill()
    aligned = raw.reindex(target_index, method="ffill")

    out = pd.DataFrame(
        {
            "rate_10y": aligned["rate_10y"],
            "rate_2y": aligned["rate_2y"],
            "curve_10y2y": aligned["rate_10y"] - aligned["rate_2y"],
            "credit_baa": aligned["credit_baa"],
            "vol_stress": np.log(aligned["vol_stress"].clip(lower=1.0)),
            "log_brent": np.log(aligned["brent"].clip(lower=1.0)),
            "log_cu_au": np.log((aligned["copper"] / aligned["gold"]).clip(lower=1e-6)),
            "log_eurusd": np.log(aligned["eurusd"].clip(lower=0.1)),
        },
        index=target_index,
    )
    return out


def _causal_z_scalar(series: pd.Series, pos: int, window: int = 756, min_obs: int = 126) -> float:
    start = max(0, pos - window + 1)
    hist = series.iloc[start : pos + 1].dropna()
    if len(hist) < min_obs:
        return float("nan")
    std = float(hist.std(ddof=1))
    if std <= 1e-12:
        return 0.0
    val = float(series.iloc[pos])
    if not np.isfinite(val):
        return float("nan")
    return float(np.clip((val - float(hist.mean())) / std, -2.5, 2.5))


def compute_fixed_macro_signals(
    macro_daily: pd.DataFrame,
    sectors: list[str],
    schedule_df: pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    """Approach A: Fixed theoretical sensitivity matrix applied to strictly causal macro impulses & levels."""
    idx = macro_daily.index
    M = np.asarray([THEORETICAL_MATRIX[sector_to_gics_key(s)] for s in sectors], dtype=float)  # (N_sec, 4)

    # Precompute daily changes strictly backwards (diff(h) at pos uses only pos and pos-h)
    d3_cuau = macro_daily["log_cu_au"].diff(63)
    d3_curve = macro_daily["curve_10y2y"].diff(63)
    d3_brent = macro_daily["log_brent"].diff(63)
    d3_r10 = macro_daily["rate_10y"].diff(63)
    d3_cred = macro_daily["credit_baa"].diff(63)
    d3_vol = macro_daily["vol_stress"].diff(63)

    d6_cuau = macro_daily["log_cu_au"].diff(126)
    d6_curve = macro_daily["curve_10y2y"].diff(126)
    d6_brent = macro_daily["log_brent"].diff(126)
    d6_r10 = macro_daily["rate_10y"].diff(126)
    d6_cred = macro_daily["credit_baa"].diff(126)
    d6_vol = macro_daily["vol_stress"].diff(126)

    # Acceleration = 3M change minus half of 6M change (i.e. recent 3M vs prior 3M)
    acc_cuau = d3_cuau - 0.5 * d6_cuau
    acc_curve = d3_curve - 0.5 * d6_curve
    acc_brent = d3_brent - 0.5 * d6_brent
    acc_r10 = d3_r10 - 0.5 * d6_r10
    acc_cred = d3_cred - 0.5 * d6_cred
    acc_vol = d3_vol - 0.5 * d6_vol

    names = ["macro_fixed_3m", "macro_fixed_6m", "macro_fixed_accel", "macro_fixed_level"]
    buckets: dict[str, dict[pd.Timestamp, pd.Series]] = {k: {} for k in names}

    for cut_d, dec_d in zip(schedule_df["cutoff"], schedule_df["decision"]):
        cut_ts = pd.Timestamp(cut_d)
        dec_ts = pd.Timestamp(dec_d)
        pos = int(idx.searchsorted(cut_ts, side="right")) - 1
        if pos < 252:
            for k in names:
                buckets[k][dec_ts] = pd.Series(np.nan, index=sectors, dtype=float)
            continue

        # 4 axes: [Growth, Inflation, Rising Rates, Credit/Vol Stress]
        v3 = np.array(
            [
                0.5 * (_causal_z_scalar(d3_cuau, pos) + _causal_z_scalar(d3_curve, pos)),
                _causal_z_scalar(d3_brent, pos),
                _causal_z_scalar(d3_r10, pos),
                0.5 * (_causal_z_scalar(d3_cred, pos) + _causal_z_scalar(d3_vol, pos)),
            ],
            dtype=float,
        )
        v6 = np.array(
            [
                0.5 * (_causal_z_scalar(d6_cuau, pos) + _causal_z_scalar(d6_curve, pos)),
                _causal_z_scalar(d6_brent, pos),
                _causal_z_scalar(d6_r10, pos),
                0.5 * (_causal_z_scalar(d6_cred, pos) + _causal_z_scalar(d6_vol, pos)),
            ],
            dtype=float,
        )
        vacc = np.array(
            [
                0.5 * (_causal_z_scalar(acc_cuau, pos) + _causal_z_scalar(acc_curve, pos)),
                _causal_z_scalar(acc_brent, pos),
                _causal_z_scalar(acc_r10, pos),
                0.5 * (_causal_z_scalar(acc_cred, pos) + _causal_z_scalar(acc_vol, pos)),
            ],
            dtype=float,
        )
        vlvl = np.array(
            [
                0.5 * (_causal_z_scalar(macro_daily["log_cu_au"], pos) + _causal_z_scalar(macro_daily["curve_10y2y"], pos)),
                _causal_z_scalar(macro_daily["log_brent"], pos),
                _causal_z_scalar(macro_daily["rate_10y"], pos),
                0.5 * (_causal_z_scalar(macro_daily["credit_baa"], pos) + _causal_z_scalar(macro_daily["vol_stress"], pos)),
            ],
            dtype=float,
        )

        for name, vec in zip(names, (v3, v6, vacc, vlvl)):
            if np.isfinite(vec).all():
                buckets[name][dec_ts] = pd.Series(M @ vec, index=sectors, dtype=float)
            else:
                buckets[name][dec_ts] = pd.Series(np.nan, index=sectors, dtype=float)

    return {k: pd.DataFrame.from_dict(v, orient="index")[sectors] for k, v in buckets.items()}


MACRO_BETA_COLS = ["rate_10y", "curve_10y2y", "credit_baa", "log_brent", "log_cu_au", "vol_stress", "log_eurusd"]


def compute_dynamic_macro_signals(
    tradable_levels: pd.DataFrame,
    macro_daily: pd.DataFrame,
    schedule_df: pd.DataFrame,
) -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    """Approach B: Rolling 2Y/3Y/5Y empirical macro betas on 5-day differences, projected onto macro trends.

    Returns (signals_dict, empirical_betas_summary_df).
    """
    sectors = list(tradable_levels.columns[:-1])
    parent_col = tradable_levels.columns[-1]
    sec_lvl = tradable_levels[sectors].astype(float)
    par_lvl = tradable_levels[parent_col].astype(float)
    idx = tradable_levels.index

    # 5-day log relative sector returns and 5-day macro changes (reduces daily timezone/microstructure noise)
    log_rs = np.log(sec_lvl.div(par_lvl, axis=0))
    rel_5d = log_rs.diff(5)
    fac_5d = macro_daily[MACRO_BETA_COLS].diff(5)

    # Trailing macro impulses (3M, 6M, and acceleration)
    imp_3m = macro_daily[MACRO_BETA_COLS].diff(63)
    imp_6m = macro_daily[MACRO_BETA_COLS].diff(126)
    imp_acc = imp_3m - 0.5 * imp_6m

    single_names = [f"macro_beta_{c}" for c in MACRO_BETA_COLS]
    names = [
        "macro_dyn_2y_3m",
        "macro_dyn_3y_3m",
        "macro_dyn_5y_3m",
        "macro_dyn_3y_6m",
        "macro_dyn_3y_accel",
        *single_names,
    ]
    buckets: dict[str, dict[pd.Timestamp, pd.Series]] = {k: {} for k in names}
    beta_records: list[dict[str, float | str]] = []

    def _fit_betas(pos: int, win_days: int) -> np.ndarray | None:
        # Sample non-overlapping 5-day observations ending strictly at `pos` inclusive
        if pos < win_days:
            return None
        sample_idx = np.arange(pos, pos - win_days, -5)[::-1]
        X_raw = fac_5d.iloc[sample_idx].to_numpy(dtype=float)
        Y_raw = rel_5d.iloc[sample_idx].to_numpy(dtype=float)
        mask = np.isfinite(X_raw).all(axis=1) & np.isfinite(Y_raw).all(axis=1)
        if int(mask.sum()) < 45:
            return None
        X_m = X_raw[mask]
        Y_m = Y_raw[mask]
        # Standardize factors on window + light Ridge penalty (lambda=5.0) to stabilize collinearity (rates/curve/vol)
        mu_x = X_m.mean(axis=0)
        sd_x = X_m.std(axis=0, ddof=1)
        sd_x = np.where(sd_x > 1e-12, sd_x, 1.0)
        Xs = (X_m - mu_x) / sd_x
        Xc = np.column_stack([np.ones(len(Xs)), Xs])
        pen = np.diag([0.0] + [5.0] * Xs.shape[1])
        B = np.linalg.solve(Xc.T @ Xc + pen, Xc.T @ Y_m)  # (1 + K, N_sec)
        # Convert standardized betas back to per-unit factor change so projection = beta * delta_factor
        return B[1:, :] / sd_x[:, None]  # (K, N_sec)

    for cut_d, dec_d in zip(schedule_df["cutoff"], schedule_df["decision"]):
        cut_ts = pd.Timestamp(cut_d)
        dec_ts = pd.Timestamp(dec_d)
        pos = int(idx.searchsorted(cut_ts, side="right")) - 1

        d3 = imp_3m.iloc[pos].to_numpy(dtype=float) if pos >= 126 else np.full(len(MACRO_BETA_COLS), np.nan)
        d6 = imp_6m.iloc[pos].to_numpy(dtype=float) if pos >= 126 else np.full(len(MACRO_BETA_COLS), np.nan)
        da = imp_acc.iloc[pos].to_numpy(dtype=float) if pos >= 126 else np.full(len(MACRO_BETA_COLS), np.nan)

        for win_days, key in ((504, "macro_dyn_2y_3m"), (756, "macro_dyn_3y_3m"), (1260, "macro_dyn_5y_3m")):
            B = _fit_betas(pos, win_days)
            if B is not None and np.isfinite(d3).all():
                buckets[key][dec_ts] = pd.Series(d3 @ B, index=sectors, dtype=float)
            else:
                buckets[key][dec_ts] = pd.Series(np.nan, index=sectors, dtype=float)

            if win_days == 756:
                if B is not None and np.isfinite(d6).all():
                    buckets["macro_dyn_3y_6m"][dec_ts] = pd.Series(d6 @ B, index=sectors, dtype=float)
                else:
                    buckets["macro_dyn_3y_6m"][dec_ts] = pd.Series(np.nan, index=sectors, dtype=float)

                if B is not None and np.isfinite(da).all():
                    buckets["macro_dyn_3y_accel"][dec_ts] = pd.Series(da @ B, index=sectors, dtype=float)
                else:
                    buckets["macro_dyn_3y_accel"][dec_ts] = pd.Series(np.nan, index=sectors, dtype=float)

                # Single-factor projections and record standardized 3Y betas for diagnostic summary
                for j, col in enumerate(MACRO_BETA_COLS):
                    sname = f"macro_beta_{col}"
                    if B is not None and np.isfinite(d3[j]):
                        buckets[sname][dec_ts] = pd.Series(d3[j] * B[j, :], index=sectors, dtype=float)
                    else:
                        buckets[sname][dec_ts] = pd.Series(np.nan, index=sectors, dtype=float)

                if B is not None:
                    # Standardized 1-sigma weekly beta for clean cross-factor interpretation
                    sample_idx = np.arange(pos, pos - 756, -5)[::-1]
                    sd_f = fac_5d.iloc[sample_idx].std(ddof=1).to_numpy(dtype=float)
                    for si, sec in enumerate(sectors):
                        rec: dict[str, float | str] = {"decision": str(dec_ts.date()), "sector": sec}
                        for j, col in enumerate(MACRO_BETA_COLS):
                            rec[col] = float(B[j, si] * sd_f[j] * 100.0)  # % weekly rel return per 1-sigma factor shock
                        beta_records.append(rec)

    sigs = {k: pd.DataFrame.from_dict(v, orient="index")[sectors] for k, v in buckets.items()}
    beta_df = pd.DataFrame(beta_records)
    return sigs, beta_df


def compute_predictive_macro_signals(
    tradable_levels: pd.DataFrame,
    macro_daily: pd.DataFrame,
    schedule_df: pd.DataFrame,
    *,
    horizon_months: int = 3,
    min_train_obs: int = 60,
    ridge_alpha: float = 50.0,
) -> dict[str, pd.DataFrame]:
    """Approach C: Strictly causal purged expanding Ridge predicting 3M forward relative sector returns from X_t.

    At decision `t`, training uses ONLY past decisions `s` whose forward return window `[exec[s], exec[s+3]]`
    ends strictly <= `cutoff[t]`. Feature standardization uses strictly the training window.
    """
    sectors = list(tradable_levels.columns[:-1])
    parent_col = tradable_levels.columns[-1]
    idx = tradable_levels.index

    # Precompute monthly macro state matrix strictly at each cutoff[t]
    lvl_cols = ["rate_10y", "curve_10y2y", "credit_baa", "vol_stress", "log_brent", "log_cu_au", "log_eurusd"]
    d3 = macro_daily[lvl_cols].diff(63)
    d6 = macro_daily[lvl_cols].diff(126)
    dacc = d3 - 0.5 * d6

    cutoffs = [pd.Timestamp(d) for d in schedule_df["cutoff"]]
    decisions = [pd.Timestamp(d) for d in schedule_df["decision"]]
    execs = [pd.Timestamp(d) for d in schedule_df["execution"]]

    feat_lvl_rows: list[np.ndarray] = []
    feat_chg_rows: list[np.ndarray] = []
    feat_full_rows: list[np.ndarray] = []
    for cut_ts in cutoffs:
        pos = int(idx.searchsorted(cut_ts, side="right")) - 1
        if pos < 252:
            feat_lvl_rows.append(np.full(len(lvl_cols), np.nan))
            feat_chg_rows.append(np.full(len(lvl_cols) * 2, np.nan))
            feat_full_rows.append(np.full(len(lvl_cols) * 3, np.nan))
            continue
        lv = np.array([_causal_z_scalar(macro_daily[c], pos) for c in lvl_cols], dtype=float)
        c3 = d3.iloc[pos].to_numpy(dtype=float)
        c6 = d6.iloc[pos].to_numpy(dtype=float)
        ca = dacc.iloc[pos].to_numpy(dtype=float)
        feat_lvl_rows.append(lv)
        feat_chg_rows.append(np.concatenate([c3, c6]))
        feat_full_rows.append(np.concatenate([lv, c3, ca]))

    X_sets = {
        "macro_pred_ridge_lvl": np.vstack(feat_lvl_rows),
        "macro_pred_ridge_chg": np.vstack(feat_chg_rows),
        "macro_pred_ridge_full": np.vstack(feat_full_rows),
    }

    # Precompute realized 3M forward relative returns for each decision `s` + its exact completion date `exec[s+h]`
    n_dec = len(decisions)
    Y_rel = np.full((n_dec, len(sectors)), np.nan, dtype=float)
    end_dates: list[pd.Timestamp | None] = [None] * n_dec
    for s in range(n_dec - horizon_months):
        t0 = execs[s]
        t1 = execs[s + horizon_months]
        if t0 in idx and t1 in idx:
            r_sec = (tradable_levels.loc[t1, sectors] / tradable_levels.loc[t0, sectors] - 1.0).to_numpy(dtype=float)
            r_par = float(tradable_levels.loc[t1, parent_col] / tradable_levels.loc[t0, parent_col] - 1.0)
            Y_rel[s, :] = r_sec - r_par
            end_dates[s] = t1

    out: dict[str, dict[pd.Timestamp, pd.Series]] = {k: {} for k in X_sets}
    for name, X_all in X_sets.items():
        for t in range(n_dec):
            cut_ts = cutoffs[t]
            dec_ts = decisions[t]
            x_now = X_all[t]
            if not np.isfinite(x_now).all():
                out[name][dec_ts] = pd.Series(np.nan, index=sectors, dtype=float)
                continue

            # Strictly purged training indices: forward return completed <= cutoff[t]
            train_idx = [
                s
                for s in range(t)
                if end_dates[s] is not None
                and end_dates[s] <= cut_ts
                and np.isfinite(X_all[s]).all()
                and np.isfinite(Y_rel[s]).all()
            ]
            if len(train_idx) < min_train_obs:
                out[name][dec_ts] = pd.Series(np.nan, index=sectors, dtype=float)
                continue

            X_tr = X_all[train_idx]
            Y_tr = Y_rel[train_idx]
            mu = X_tr.mean(axis=0)
            sd = X_tr.std(axis=0, ddof=1)
            sd = np.where(sd > 1e-12, sd, 1.0)
            X_tr_s = np.clip((X_tr - mu) / sd, -3.0, 3.0)
            x_now_s = np.clip((x_now - mu) / sd, -3.0, 3.0)

            Xc = np.column_stack([np.ones(len(X_tr_s)), X_tr_s])
            # Penalize slope coefficients strongly (scale alpha by feature count) to prevent overfitting
            alpha_eff = ridge_alpha * (X_tr_s.shape[1] / 7.0)
            pen = np.diag([0.0] + [alpha_eff] * X_tr_s.shape[1])
            B = np.linalg.solve(Xc.T @ Xc + pen, Xc.T @ Y_tr)
            pred = np.concatenate([[1.0], x_now_s]) @ B
            out[name][dec_ts] = pd.Series(pred, index=sectors, dtype=float)

    return {k: pd.DataFrame.from_dict(v, orient="index")[sectors] for k, v in out.items()}


def compute_econ_lag45_sensitivity(
    region: str,
    sectors: list[str],
    schedule_df: pd.DataFrame,
    lag_days: int = 45,
) -> pd.DataFrame:
    """Exploratory NON-PIT sensitivity using monthly economic releases lagged by 45 calendar days.

    Explicitly flagged as non-PIT (revised series) — NOT used in primary zero-leakage models.
    """
    if region == "US":
        growth = _load_clean_series("FRED_PUBLIC_INDPRO").pct_change(3, fill_method=None)
        unemp = _load_clean_series("FRED_PUBLIC_UNRATE").diff(3)
        infl = _load_clean_series("FRED_PUBLIC_CPIAUCSL").pct_change(12, fill_method=None).diff(3)
    else:
        growth = _load_clean_series("EUROSTAT_ESI_EA21").diff(3)
        unemp = _load_clean_series("EUROSTAT_UNE_RT_M_EA21").diff(3)
        infl = _load_clean_series("EUROSTAT_HICP_YOY_EA").diff(3)

    M = np.asarray([THEORETICAL_MATRIX[sector_to_gics_key(s)] for s in sectors], dtype=float)
    rows: dict[pd.Timestamp, pd.Series] = {}

    def _lag_z(s: pd.Series, eff_cut: pd.Timestamp) -> float:
        sub = s.loc[:eff_cut].dropna().tail(36)
        if len(sub) < 12:
            return float("nan")
        sd = float(sub.std(ddof=1))
        if sd <= 1e-12:
            return 0.0
        return float(np.clip((float(sub.iloc[-1]) - float(sub.mean())) / sd, -2.5, 2.5))

    for cut_d, dec_d in zip(schedule_df["cutoff"], schedule_df["decision"]):
        eff_cut = pd.Timestamp(cut_d) - pd.Timedelta(days=lag_days)
        dec_ts = pd.Timestamp(dec_d)
        zg = 0.5 * (_lag_z(growth, eff_cut) - _lag_z(unemp, eff_cut))
        zi = _lag_z(infl, eff_cut)
        # Only Growth and Inflation axes from monthly economic releases
        vec = np.array([zg, zi, 0.0, 0.0], dtype=float)
        if np.isfinite(vec).all():
            rows[dec_ts] = pd.Series(M @ vec, index=sectors, dtype=float)
        else:
            rows[dec_ts] = pd.Series(np.nan, index=sectors, dtype=float)

    return pd.DataFrame.from_dict(rows, orient="index")[sectors]


LOT5_FAMILIES: dict[str, str] = {
    "macro_fixed_3m": "A — Matrice théorique fixe",
    "macro_fixed_6m": "A — Matrice théorique fixe",
    "macro_fixed_accel": "A — Matrice théorique fixe",
    "macro_fixed_level": "A — Matrice théorique fixe",
    "macro_dyn_2y_3m": "B — Bêtas dynamiques glissants",
    "macro_dyn_3y_3m": "B — Bêtas dynamiques glissants",
    "macro_dyn_5y_3m": "B — Bêtas dynamiques glissants",
    "macro_dyn_3y_6m": "B — Bêtas dynamiques glissants",
    "macro_dyn_3y_accel": "B — Bêtas dynamiques glissants",
    "macro_beta_rate_10y": "B — Facteur unique (3Y)",
    "macro_beta_curve_10y2y": "B — Facteur unique (3Y)",
    "macro_beta_credit_baa": "B — Facteur unique (3Y)",
    "macro_beta_log_brent": "B — Facteur unique (3Y)",
    "macro_beta_log_cu_au": "B — Facteur unique (3Y)",
    "macro_beta_vol_stress": "B — Facteur unique (3Y)",
    "macro_beta_log_eurusd": "B — Facteur unique (3Y)",
    "macro_pred_ridge_lvl": "C — Prédictif Ridge purgé",
    "macro_pred_ridge_chg": "C — Prédictif Ridge purgé",
    "macro_pred_ridge_full": "C — Prédictif Ridge purgé",
    "macro_econ_lag45_fixed": "Sensibilité éco non-PIT (lag 45j)",
}
