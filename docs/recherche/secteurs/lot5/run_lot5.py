"""Lot 5: Fixed & Dynamic Regional Macro Models — Complete Study Runner.

Evaluates:
  - Approach A: Fixed theoretical sensitivity matrix (4 variants)
  - Approach B: Rolling 2Y/3Y/5Y dynamic macro betas + 7 single-factor macro projections
  - Approach C: Strictly causal purged expanding Ridge predicting 3M forward relative sector returns
  - Cross-region macro influence: US macro factors predicting European sectors vs native EU macro
  - Exploratory non-PIT sensitivity: lagged monthly economic releases (45-day lag)
  - Incremental orthogonality audit vs Lot 4 universal winner (`D1_Rmom_IntlConfirm`)
  - Combined models (`M0`..`M4`), exact Portfolio Engine backtests (`0/10/25 bps`), & 11-sector post-2016 check.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
LOT1_DIR = ROOT / "docs/recherche/secteurs/lot1"
LOT3_DIR = ROOT / "docs/recherche/secteurs/lot3"
LOT4_DIR = ROOT / "docs/recherche/secteurs/lot4"
LOT5_DIR = Path(__file__).resolve().parent
for _p in (ROOT / "src", LOT1_DIR, LOT3_DIR, LOT4_DIR, LOT5_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from run_lot3 import (  # noqa: E402
    HORIZONS,
    SUBPERIODS,
    _backtest_bottom3_exclusion,
    _build_factor_returns,
    _estimate_exploratory_cap_weights,
    _forward_returns,
    _load_lot1_region,
)
from run_lot4 import _load_11_sector_region  # noqa: E402
from signals import compute_all_lot3_signals  # noqa: E402
from signals_lot4 import compute_international_signals, orthogonalize_signal  # noqa: E402
from signals_lot5 import (  # noqa: E402
    LOT5_FAMILIES,
    MACRO_BETA_COLS,
    compute_dynamic_macro_signals,
    compute_econ_lag45_sensitivity,
    compute_fixed_macro_signals,
    compute_predictive_macro_signals,
    load_macro_daily,
    sector_to_gics_key,
)
from stats_lab import block_bootstrap_ci, evaluate_by_sector, evaluate_signal  # noqa: E402


def _z_df(df: pd.DataFrame) -> pd.DataFrame:
    def _row(r: pd.Series) -> pd.Series:
        c = r.dropna()
        if len(c) < 5:
            return pd.Series(np.nan, index=r.index, dtype=float)
        sd = float(c.std(ddof=0))
        if sd <= 1e-12:
            return pd.Series(0.0, index=r.index, dtype=float)
        return ((r - float(c.mean())) / sd).clip(-2.5, 2.5)

    return df.apply(_row, axis=1)


def run_lot5(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    # Step 1: Load Lot 1 validated 10-sector panels, Lot 3/4 baselines, and Lot 5 macro daily panels
    reg: dict[str, dict] = {}
    for region in ("US", "EU"):
        _, tradable, sched = _load_lot1_region(region)
        factors = _build_factor_returns(region, tradable)
        lot3_sigs = compute_all_lot3_signals(tradable, sched, factor_returns=factors)
        cap_w, r2_oos, te_oos = _estimate_exploratory_cap_weights(tradable, sched)
        capw_meta = {"r2_oos": round(r2_oos, 5), "te_oos_pct": round(te_oos, 2)}
        macro_d = load_macro_daily(region, tradable.index)
        reg[region] = {
            "tradable": tradable,
            "sched": sched,
            "factors": factors,
            "lot3": lot3_sigs,
            "cap_w": cap_w,
            "capw_meta": capw_meta,
            "macro_d": macro_d,
            "fwd_by_h": {h: _forward_returns(tradable, sched, h) for h in HORIZONS},
        }

    # Build Lot 4 D1_Rmom_IntlConfirm baseline for both regions (strictly <= cutoff)
    for region, other in (("US", "EU"), ("EU", "US")):
        local_sectors = list(reg[region]["tradable"].columns[:-1])
        intl = compute_international_signals(
            reg[region]["lot3"],
            reg[other]["tradable"],
            reg[other]["factors"],
            reg[region]["sched"],
            local_sectors,
            extra_lag_sessions=0,
        )
        z_loc = _z_df(reg[region]["lot3"]["rmom_mkt_12_1m"])
        z_oth = _z_df(intl["intl_other_rmom_12_1m"])
        reg[region]["d1_baseline"] = 0.55 * z_loc + 0.45 * z_oth

    # Step 2: Compute all 20 Lot 5 macro signals per region + empirical 3Y betas summary
    beta_summaries: list[pd.DataFrame] = []
    for region in ("US", "EU"):
        tradable = reg[region]["tradable"]
        sched = reg[region]["sched"]
        macro_d = reg[region]["macro_d"]
        sectors = list(tradable.columns[:-1])

        s_fixed = compute_fixed_macro_signals(macro_d, sectors, sched)
        s_dyn, beta_df = compute_dynamic_macro_signals(tradable, macro_d, sched)
        s_pred = compute_predictive_macro_signals(tradable, macro_d, sched, horizon_months=3, min_train_obs=60, ridge_alpha=50.0)
        s_econ = {"macro_econ_lag45_fixed": compute_econ_lag45_sensitivity(region, sectors, sched, lag_days=45)}

        all_l5 = {**s_fixed, **s_dyn, **s_pred, **s_econ}
        reg[region]["all_lot5"] = all_l5

        # Summarize average empirical 3Y standardized beta per GICS sector
        if not beta_df.empty:
            beta_df["gics"] = beta_df["sector"].map(sector_to_gics_key)
            summary = beta_df.groupby("gics", sort=True)[MACRO_BETA_COLS].mean().round(3).reset_index()
            summary.insert(0, "region", region)
            beta_summaries.append(summary)

    df_betas = pd.concat(beta_summaries, ignore_index=True)
    df_betas.to_csv(out_dir / "macro_betas_summary.csv", index=False)

    # Step 3: Cross-region macro test — US macro factors predicting EU sectors (strictly <= EU cutoff)
    eu_tradable = reg["EU"]["tradable"]
    eu_sched = reg["EU"]["sched"]
    eu_sectors = list(eu_tradable.columns[:-1])
    us_macro_on_eu_cal = load_macro_daily("US", eu_tradable.index)
    us_on_eu_fixed = compute_fixed_macro_signals(us_macro_on_eu_cal, eu_sectors, eu_sched)
    us_on_eu_dyn, _ = compute_dynamic_macro_signals(eu_tradable, us_macro_on_eu_cal, eu_sched)
    us_on_eu_pred = compute_predictive_macro_signals(
        eu_tradable, us_macro_on_eu_cal, eu_sched, horizon_months=3, min_train_obs=60, ridge_alpha=50.0
    )
    us_on_eu_all = {**us_on_eu_fixed, **us_on_eu_dyn, **us_on_eu_pred}

    cross_rows = []
    eu_fwd3, eu_par3 = reg["EU"]["fwd_by_h"][3]
    for sname in ("macro_fixed_3m", "macro_fixed_6m", "macro_dyn_3y_3m", "macro_dyn_5y_3m", "macro_pred_ridge_lvl", "macro_pred_ridge_full"):
        m_eu = evaluate_signal(reg["EU"]["all_lot5"][sname], eu_fwd3, eu_par3, horizon_months=3, k_exclude=3, run_perm=True)
        m_us = evaluate_signal(us_on_eu_all[sname], eu_fwd3, eu_par3, horizon_months=3, k_exclude=3, run_perm=True)
        cross_rows.append(
            {
                "signal": sname,
                "eu_macro_ic_3m": m_eu["ic_mean"],
                "eu_macro_t_nw": m_eu["ic_t_nw"],
                "eu_macro_excl_ew_ann": m_eu["excl_gain_ew_ann_pct"],
                "eu_macro_perm_p": m_eu["perm_p_excl"],
                "us_macro_on_eu_ic_3m": m_us["ic_mean"],
                "us_macro_on_eu_t_nw": m_us["ic_t_nw"],
                "us_macro_on_eu_excl_ew_ann": m_us["excl_gain_ew_ann_pct"],
                "us_macro_on_eu_perm_p": m_us["perm_p_excl"],
            }
        )
    df_cross = pd.DataFrame(cross_rows)
    df_cross.to_csv(out_dir / "us_macro_on_eu_3m.csv", index=False)

    # Step 4: Full scorecards across 1M / 3M / 6M / 12M
    scorecards: dict[str, pd.DataFrame] = {}
    for region in ("US", "EU"):
        rows = []
        for sig_name, fam in LOT5_FAMILIES.items():
            sdf = reg[region]["all_lot5"][sig_name]
            for h in HORIZONS:
                fwd_sec, fwd_par = reg[region]["fwd_by_h"][h]
                m = evaluate_signal(
                    sdf,
                    fwd_sec,
                    fwd_par,
                    horizon_months=h,
                    k_exclude=3,
                    run_perm=(h == 3),
                    cap_weights=reg[region]["cap_w"] if h == 3 else None,
                )
                rows.append({"region": region, "signal": sig_name, "family": fam, "horizon_m": h, **m})
        df_sc = pd.DataFrame(rows)
        df_sc.to_csv(out_dir / f"{region}_scorecard.csv", index=False)
        scorecards[region] = df_sc

    # Step 5: Cross-region 3M ranking with joint US+EU block bootstrap
    us3 = scorecards["US"][scorecards["US"]["horizon_m"] == 3].set_index("signal")
    eu3 = scorecards["EU"][scorecards["EU"]["horizon_m"] == 3].set_index("signal")
    rank_rows = []
    for sig_name in LOT5_FAMILIES:
        ur = us3.loc[sig_name]
        er = eu3.loc[sig_name]
        common_dates = (
            reg["US"]["all_lot5"][sig_name].dropna().index
            .intersection(reg["EU"]["all_lot5"][sig_name].dropna().index)
            .intersection(reg["US"]["fwd_by_h"][3][0].index)
            .intersection(reg["EU"]["fwd_by_h"][3][0].index)
        )
        joint_excl = []
        for dt in common_dates:
            vals = []
            for r_code in ("US", "EU"):
                sdf = reg[r_code]["all_lot5"][sig_name]
                f_sec, _ = reg[r_code]["fwd_by_h"][3]
                if dt in sdf.index and dt in f_sec.index and sdf.loc[dt].notna().all():
                    kept = sdf.loc[dt].sort_values(kind="mergesort").index[3:]
                    vals.append(float(f_sec.loc[dt, kept].mean() - f_sec.loc[dt].mean()) * 400.0)
            if len(vals) == 2:
                joint_excl.append(float(np.mean(vals)))
        j_lo, j_hi = block_bootstrap_ci(np.asarray(joint_excl, dtype=float), block_size=12, simulations=500, seed=42)
        rank_rows.append(
            {
                "signal": sig_name,
                "family": LOT5_FAMILIES[sig_name],
                "us_n": int(ur["n_obs"]),
                "us_ic_3m": ur["ic_mean"],
                "us_t_nw": ur["ic_t_nw"],
                "us_excl_ew_ann": ur["excl_gain_ew_ann_pct"],
                "us_excl_cap_ann": ur["excl_gain_cap_ann_pct"],
                "us_lift3": ur["lift_at_3"],
                "us_perm_p": ur["perm_p_excl"],
                "eu_n": int(er["n_obs"]),
                "eu_ic_3m": er["ic_mean"],
                "eu_t_nw": er["ic_t_nw"],
                "eu_excl_ew_ann": er["excl_gain_ew_ann_pct"],
                "eu_excl_cap_ann": er["excl_gain_cap_ann_pct"],
                "eu_lift3": er["lift_at_3"],
                "eu_perm_p": er["perm_p_excl"],
                "avg_ic_3m": round((float(ur["ic_mean"]) + float(er["ic_mean"])) / 2.0, 4),
                "avg_excl_ew_ann": round((float(ur["excl_gain_ew_ann_pct"]) + float(er["excl_gain_ew_ann_pct"])) / 2.0, 2),
                "avg_lift3": round((float(ur["lift_at_3"]) + float(er["lift_at_3"])) / 2.0, 3),
                "joint_excl_ci95_lo": round(j_lo, 2),
                "joint_excl_ci95_hi": round(j_hi, 2),
            }
        )
    df_rank = pd.DataFrame(rank_rows).sort_values("avg_excl_ew_ann", ascending=False)
    df_rank.to_csv(out_dir / "ranking_3m.csv", index=False)

    # Step 6: Incremental Orthogonality Audit — orthogonalize every Lot 5 macro signal vs D1_Rmom_IntlConfirm
    ortho_rows = []
    for region in ("US", "EU"):
        fwd_sec, fwd_par = reg[region]["fwd_by_h"][3]
        d1 = reg[region]["d1_baseline"]
        for sig_name, fam in LOT5_FAMILIES.items():
            raw_df = reg[region]["all_lot5"][sig_name]
            orth_df = orthogonalize_signal(raw_df, [d1])
            m_raw = evaluate_signal(raw_df, fwd_sec, fwd_par, horizon_months=3, k_exclude=3, run_perm=False)
            m_orth = evaluate_signal(orth_df, fwd_sec, fwd_par, horizon_months=3, k_exclude=3, run_perm=True)
            # Also measure average cross-sectional rank correlation with D1
            common = raw_df.dropna().index.intersection(d1.dropna().index)
            corrs = [float(raw_df.loc[dt].corr(d1.loc[dt], method="spearman")) for dt in common]
            mean_corr = float(np.nanmean(corrs)) if corrs else float("nan")
            ortho_rows.append(
                {
                    "region": region,
                    "signal": sig_name,
                    "family": fam,
                    "corr_with_d1": round(mean_corr, 3),
                    "raw_ic_3m": m_raw["ic_mean"],
                    "raw_excl_ew_ann": m_raw["excl_gain_ew_ann_pct"],
                    "orth_ic_3m": m_orth["ic_mean"],
                    "orth_t_nw": m_orth["ic_t_nw"],
                    "orth_excl_ew_ann": m_orth["excl_gain_ew_ann_pct"],
                    "orth_lift3": m_orth["lift_at_3"],
                    "orth_perm_p": m_orth["perm_p_excl"],
                }
            )
    df_ortho = pd.DataFrame(ortho_rows)
    df_ortho.to_csv(out_dir / "incremental_macro_vs_d1_3m.csv", index=False)

    # Step 7: Combined Models (M0 baseline vs M1 Fixed Macro vs M2 Dynamic Macro vs M3 Best Orthogonal Macro vs M4 Pred Ridge)
    # Select best signal per approach cleanly on mean 3M exclusion gain across US & EU (strictly zero-revision daily macro only)
    fixed_candidates = [k for k, v in LOT5_FAMILIES.items() if v.startswith("A —")]
    dyn_candidates = [k for k, v in LOT5_FAMILIES.items() if v.startswith("B — Bêtas")]
    pred_candidates = [k for k, v in LOT5_FAMILIES.items() if v.startswith("C —")]
    zero_rev_candidates = [k for k, v in LOT5_FAMILIES.items() if not v.startswith("Sensibilité")]

    best_fixed = df_rank[df_rank["signal"].isin(fixed_candidates)].iloc[0]["signal"]
    best_dyn = df_rank[df_rank["signal"].isin(dyn_candidates)].iloc[0]["signal"]
    best_pred = df_rank[df_rank["signal"].isin(pred_candidates)].iloc[0]["signal"]
    best_orth_macro = (
        df_ortho[df_ortho["signal"].isin(zero_rev_candidates)]
        .groupby("signal")["orth_excl_ew_ann"]
        .mean()
        .sort_values(ascending=False)
        .index[0]
    )

    combined_models: dict[str, dict[str, pd.DataFrame]] = {"US": {}, "EU": {}}
    for region in ("US", "EU"):
        z_d1 = _z_df(reg[region]["d1_baseline"])
        z_fix = _z_df(reg[region]["all_lot5"][best_fixed])
        z_dyn = _z_df(reg[region]["all_lot5"][best_dyn])
        z_orth = _z_df(reg[region]["all_lot5"][best_orth_macro])
        z_pred = _z_df(reg[region]["all_lot5"][best_pred])

        # Group 1 (Full post-2004/2006 common valid window for M0/M1/M2/M3)
        vm_main = z_d1.notna().all(axis=1) & z_fix.notna().all(axis=1) & z_dyn.notna().all(axis=1) & z_orth.notna().all(axis=1)
        combined_models[region]["M0_D1_RmomIntl"] = z_d1.loc[vm_main]
        combined_models[region]["M1_D1_Plus_MacroFixed"] = (0.75 * z_d1 + 0.25 * z_fix).loc[vm_main]
        combined_models[region]["M2_D1_Plus_MacroDyn"] = (0.75 * z_d1 + 0.25 * z_dyn).loc[vm_main]
        combined_models[region]["M3_D1_Plus_MacroBestOrth"] = (0.75 * z_d1 + 0.25 * z_orth).loc[vm_main]

        # Group 2 (Post-warmup predictive Ridge window, ~2007-12+, aligned apples-to-apples)
        vm_pred = z_d1.notna().all(axis=1) & z_pred.notna().all(axis=1)
        combined_models[region]["M0_D1_PostPredWarmup"] = z_d1.loc[vm_pred]
        combined_models[region]["M4_D1_Plus_MacroPred"] = (0.75 * z_d1 + 0.25 * z_pred).loc[vm_pred]

    model_rows = []
    sub_rows = []
    bt_rows = []
    sec_frames = []
    for region, ccy in (("US", "USD"), ("EU", "EUR")):
        tradable = reg[region]["tradable"]
        sched = reg[region]["sched"]
        cap_w = reg[region]["cap_w"]
        fwd_sec, fwd_par = reg[region]["fwd_by_h"][3]

        for mname, mdf in combined_models[region].items():
            sc = evaluate_signal(mdf, fwd_sec, fwd_par, horizon_months=3, k_exclude=3, run_perm=True, cap_weights=cap_w)
            model_rows.append({"region": region, "model": mname, **sc})

            for sp_lbl, sp_s, sp_e in SUBPERIODS:
                msp = evaluate_signal(mdf.loc[sp_s:sp_e], fwd_sec, fwd_par, horizon_months=3, k_exclude=3, run_perm=False)
                sub_rows.append({"region": region, "model": mname, "subperiod": sp_lbl, **msp})

            if not mname.endswith("PostPredWarmup"):
                sb = evaluate_by_sector(mdf, fwd_sec, fwd_par, horizon_months=3, k_exclude=3)
                sb.insert(0, "model", mname)
                sb.insert(0, "region", region)
                sec_frames.append(sb)

            for qtr, freq_lbl in ((False, "M"), (True, "Q")):
                for bps in (0, 10, 25):
                    bm = _backtest_bottom3_exclusion(
                        tradable, sched, mdf, currency=ccy, quarterly=qtr, fee_rate=bps / 10_000.0, cap_weights=None
                    )
                    bt_rows.append({"region": region, "model": mname, "weighting": "EW_Bot3_QualA", "freq": freq_lbl, "fee_bps": bps, **bm})
            bm_cap = _backtest_bottom3_exclusion(
                tradable, sched, mdf, currency=ccy, quarterly=True, fee_rate=0.001, cap_weights=cap_w
            )
            bt_rows.append({"region": region, "model": mname, "weighting": "CapW_Bot3_ExplQualC", "freq": "Q", "fee_bps": 10, **bm_cap})

    df_models = pd.DataFrame(model_rows)
    df_models.to_csv(out_dir / "combined_models_3m.csv", index=False)
    pd.DataFrame(sub_rows).to_csv(out_dir / "combined_models_subperiods_3m.csv", index=False)
    pd.DataFrame(bt_rows).to_csv(out_dir / "combined_models_backtests.csv", index=False)
    pd.concat(sec_frames, ignore_index=True).to_csv(out_dir / "combined_models_sector_breakdown.csv", index=False)

    # Step 8: 11-sector post-2016 sensitivity (with Real Estate!)
    trad11_us, sched11_us = _load_11_sector_region("US")
    trad11_eu, sched11_eu = _load_11_sector_region("EU")
    fac11_us = _build_factor_returns("US", trad11_us)
    fac11_eu = _build_factor_returns("EU", trad11_eu)
    l3_11 = {
        "US": compute_all_lot3_signals(trad11_us, sched11_us, factor_returns=fac11_us),
        "EU": compute_all_lot3_signals(trad11_eu, sched11_eu, factor_returns=fac11_eu),
    }
    intl11 = {
        "US": compute_international_signals(l3_11["US"], trad11_eu, fac11_eu, sched11_us, list(trad11_us.columns[:-1])),
        "EU": compute_international_signals(l3_11["EU"], trad11_us, fac11_us, sched11_eu, list(trad11_eu.columns[:-1])),
    }
    sens11_rows = []
    for region, t11, s11 in (("US", trad11_us, sched11_us), ("EU", trad11_eu, sched11_eu)):
        fsec11, fpar11 = _forward_returns(t11, s11, 3)
        secs11 = list(t11.columns[:-1])
        m11 = load_macro_daily(region, t11.index)
        s_fix11 = compute_fixed_macro_signals(m11, secs11, s11)
        s_dyn11, _ = compute_dynamic_macro_signals(t11, m11, s11)
        all11 = {**s_fix11, **s_dyn11}

        zd1 = _z_df(0.55 * _z_df(l3_11[region]["rmom_mkt_12_1m"]) + 0.45 * _z_df(intl11[region]["intl_other_rmom_12_1m"]))
        zfix = _z_df(all11[best_fixed])
        zdyn = _z_df(all11[best_dyn])
        zorth = _z_df(all11[best_orth_macro]) if best_orth_macro in all11 else zdyn

        vm = zd1.notna().all(axis=1) & zfix.notna().all(axis=1) & zdyn.notna().all(axis=1) & zorth.notna().all(axis=1)
        for mname, mdf in [
            ("M0_D1_RmomIntl", zd1.loc[vm]),
            ("M1_D1_Plus_MacroFixed", (0.75 * zd1 + 0.25 * zfix).loc[vm]),
            ("M2_D1_Plus_MacroDyn", (0.75 * zd1 + 0.25 * zdyn).loc[vm]),
            ("M3_D1_Plus_MacroBestOrth", (0.75 * zd1 + 0.25 * zorth).loc[vm]),
            (f"Pure_{best_fixed}", zfix.loc[vm]),
            (f"Pure_{best_dyn}", zdyn.loc[vm]),
        ]:
            sc = evaluate_signal(mdf, fsec11, fpar11, horizon_months=3, k_exclude=3, run_perm=True)
            sens11_rows.append({"region": region, "model": mname, **sc})
    df_s11 = pd.DataFrame(sens11_rows)
    df_s11.to_csv(out_dir / "universe_11_sensitivity_3m.csv", index=False)

    (out_dir / "meta.json").write_text(
        json.dumps(
            {
                "selected_signals": {
                    "best_fixed": best_fixed,
                    "best_dynamic": best_dyn,
                    "best_predictive": best_pred,
                    "best_orthogonal_vs_d1": best_orth_macro,
                },
                "capw": {k: reg[k]["capw_meta"] for k in ("US", "EU")},
            },
            indent=2,
        )
        + "\n"
    )

    print("=== LOT 5 COMPLETE ===")
    print(f"Selected: fixed={best_fixed} | dyn={best_dyn} | pred={best_pred} | best_orth={best_orth_macro}")
    print("\n--- ALL 20 LOT 5 MACRO SIGNALS RANKED (3M, USA & EUROPE) ---")
    cols = ["signal", "family", "us_n", "us_ic_3m", "us_t_nw", "us_excl_ew_ann", "us_perm_p", "eu_ic_3m", "eu_t_nw", "eu_excl_ew_ann", "eu_perm_p", "avg_excl_ew_ann"]
    print(df_rank[cols].to_string(index=False))
    print("\n--- US MACRO ON EU SECTORS VS NATIVE EU MACRO (3M) ---")
    print(df_cross.to_string(index=False))
    print("\n--- INCREMENTAL ORTHOGONALITY VS D1_Rmom_IntlConfirm (TOP 10 BY MEAN ORTH EXCL) ---")
    top_orth = (
        df_ortho.groupby("signal")[["corr_with_d1", "orth_ic_3m", "orth_excl_ew_ann"]]
        .mean()
        .round(3)
        .sort_values("orth_excl_ew_ann", ascending=False)
        .head(10)
    )
    print(top_orth.to_string())
    print("\n--- COMBINED MODELS SYNTHESIS (10 SECTORS, 3M) ---")
    print(df_models[["region", "model", "n_obs", "ic_mean", "ic_t_nw", "excl_gain_ew_ann_pct", "excl_gain_cap_ann_pct", "lift_at_3", "perm_p_excl"]].to_string(index=False))
    print("\n--- COMBINED MODELS BACKTESTS (10 bps, Quarterly, Bottom-3 Exclusion) ---")
    df_bt = pd.DataFrame(bt_rows)
    print(df_bt[(df_bt["freq"] == "Q") & (df_bt["fee_bps"] == 10)][
        ["region", "model", "weighting", "start_exec", "cagr_pct", "ew_cagr_pct", "ex_vs_ew_pct", "ex_vs_parent_pct", "sharpe", "max_dd_pct", "ir_vs_ew", "turnover_pct"]
    ].to_string(index=False))
    print("\n--- 11-SECTOR POST-2016 SENSITIVITY ---")
    print(df_s11[["region", "model", "n_obs", "ic_mean", "ic_t_nw", "excl_gain_ew_ann_pct", "lift_at_3", "perm_p_excl"]].to_string(index=False))


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else (LOT5_DIR / "results")
    run_lot5(target)
