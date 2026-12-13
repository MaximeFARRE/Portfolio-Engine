"""Lot 8: Indicator Selection, Redundancy Analysis, Composite Models (M0..M6),
and Dual-Score Architecture (Attractiveness + Danger).

Exports frozen monthly composite score panels in `results/panels/` for direct reuse by Lots 9–11.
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
LOT5_DIR = ROOT / "docs/recherche/secteurs/lot5"
LOT8_DIR = Path(__file__).resolve().parent
for _p in (ROOT / "src", LOT1_DIR, LOT3_DIR, LOT4_DIR, LOT5_DIR, LOT8_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from composites_lot8 import (  # noqa: E402
    build_fixed_composites,
    compute_degradation_flag_score,
    compute_purged_panel_models,
    compute_redundancy_matrix,
    cross_z_df,
    evaluate_probability_calibration,
)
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
from signals_lot4 import compute_asymmetric_risk_signals, compute_international_signals  # noqa: E402
from signals_lot5 import compute_dynamic_macro_signals, compute_fixed_macro_signals, load_macro_daily  # noqa: E402
from stats_lab import evaluate_by_sector, evaluate_signal  # noqa: E402


def _assemble_bricks(
    lot3: dict[str, pd.DataFrame],
    risk: dict[str, pd.DataFrame],
    intl: dict[str, pd.DataFrame],
    macro_fix: dict[str, pd.DataFrame],
    macro_dyn: dict[str, pd.DataFrame],
) -> dict[str, pd.DataFrame]:
    return {
        "rmom_mkt_12_1m": lot3["rmom_mkt_12_1m"],
        "rmom_mkt_style_6m": lot3["rmom_mkt_style_6m"],
        "trend_degrad_flag": compute_degradation_flag_score(lot3["mom_6m"], lot3["slope_accel"]),
        "intl_other_rmom_12_1m": intl["intl_other_rmom_12_1m"],
        "intl_double_weak_rmom": intl["intl_double_weak_rmom"],
        "neg_vol_ratio_21_126": risk["neg_vol_ratio_21_126"],
        "fragility_combo": risk["fragility_combo"],
        "macro_beta_credit_baa": macro_dyn["macro_beta_credit_baa"],
        "macro_fixed_6m": macro_fix["macro_fixed_6m"],
    }


def run_lot8(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    panels_dir = out_dir / "panels"
    panels_dir.mkdir(parents=True, exist_ok=True)

    # Step 1: Load Lot 1 validated 10-sector panels & compute all validated Lot 3/4/5 bricks
    reg: dict[str, dict] = {}
    for region in ("US", "EU"):
        _, tradable, sched = _load_lot1_region(region)
        factors = _build_factor_returns(region, tradable)
        lot3 = compute_all_lot3_signals(tradable, sched, factor_returns=factors)
        risk = compute_asymmetric_risk_signals(tradable, sched)
        macro_d = load_macro_daily(region, tradable.index)
        sectors = list(tradable.columns[:-1])
        m_fix = compute_fixed_macro_signals(macro_d, sectors, sched)
        m_dyn, _ = compute_dynamic_macro_signals(tradable, macro_d, sched)
        cap_w, r2_oos, te_oos = _estimate_exploratory_cap_weights(tradable, sched)
        reg[region] = {
            "tradable": tradable,
            "sched": sched,
            "factors": factors,
            "lot3": lot3,
            "risk": risk,
            "m_fix": m_fix,
            "m_dyn": m_dyn,
            "cap_w": cap_w,
            "capw_meta": {"r2_oos": round(r2_oos, 5), "te_oos_pct": round(te_oos, 2)},
            "fwd_by_h": {h: _forward_returns(tradable, sched, h) for h in HORIZONS},
        }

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
        reg[region]["intl"] = intl
        reg[region]["bricks"] = _assemble_bricks(
            reg[region]["lot3"],
            reg[region]["risk"],
            intl,
            reg[region]["m_fix"],
            reg[region]["m_dyn"],
        )

    # Step 2: Redundancy Analysis (Section 7.1)
    for region in ("US", "EU"):
        fwd3, _ = reg[region]["fwd_by_h"][3]
        red = compute_redundancy_matrix(reg[region]["bricks"], fwd3, k_exclude=3)
        red.to_csv(out_dir / f"redundancy_{region}.csv", index=False)

    # Step 3: Build Fixed Composites (M0..M4 + Attractiveness) & Purged Panel ML Models (M5 Ridge + M6 Logistic)
    ml_feature_keys = [
        "rmom_mkt_12_1m",
        "rmom_mkt_style_6m",
        "trend_degrad_flag",
        "intl_other_rmom_12_1m",
        "neg_vol_ratio_21_126",
        "macro_beta_credit_baa",
        "macro_fixed_6m",
    ]
    model_rows = []
    sub_rows = []
    bt_rows = []
    sec_frames = []
    cal_summaries = []
    cal_bins_frames = []
    coef_summaries = []

    for region, ccy in (("US", "USD"), ("EU", "EUR")):
        tradable = reg[region]["tradable"]
        sched = reg[region]["sched"]
        cap_w = reg[region]["cap_w"]
        fwd3, par3 = reg[region]["fwd_by_h"][3]
        bricks = reg[region]["bricks"]

        fixed_models = build_fixed_composites(bricks)
        ml_feats = {k: bricks[k] for k in ml_feature_keys}
        m5_ridge, m6_score, m6_prob, coef_hist = compute_purged_panel_models(
            ml_feats,
            tradable,
            sched,
            horizon_months=3,
            k_exclude=3,
            min_train_months=48,
            ridge_alpha=200.0,
            logistic_l2=40.0,
        )

        # Save calibration & learned weights diagnostics
        cal_sum, cal_tbl = evaluate_probability_calibration(m6_prob, fwd3, k_exclude=3, n_bins=5)
        cal_summaries.append({"region": region, **cal_sum})
        cal_tbl.insert(0, "region", region)
        cal_bins_frames.append(cal_tbl)

        if not coef_hist.empty:
            mean_c = coef_hist.drop(columns=["decision", "n_train_months"]).mean().round(4).to_dict()
            last_c = coef_hist.iloc[-1].drop(labels=["decision", "n_train_months"]).astype(float).round(4).to_dict()
            coef_summaries.append({"region": region, "stat": "mean_2008_2026", **mean_c})
            coef_summaries.append({"region": region, "stat": "last_2026_11", **last_c})

        # Export frozen score panels for Lots 9–11 (strictly valid dates!)
        fixed_models["M0_Baseline_RmomIntl"].to_csv(panels_dir / f"{region}_M0_Baseline_RmomIntl.csv")
        fixed_models["M3_Rmom_Intl_Macro"].to_csv(panels_dir / f"{region}_M3_Rmom_Intl_Macro.csv")
        fixed_models["M4_Danger_Score"].to_csv(panels_dir / f"{region}_M4_Danger_Score.csv")
        fixed_models["Score_Attractiveness"].to_csv(panels_dir / f"{region}_Score_Attractiveness.csv")
        m5_ridge.dropna().to_csv(panels_dir / f"{region}_M5_Purged_Ridge.csv")
        m6_score.dropna().to_csv(panels_dir / f"{region}_M6_Purged_Logistic_Score.csv")
        m6_prob.dropna().to_csv(panels_dir / f"{region}_M6_Prob_Bot3.csv")

        # Group A: Full common window (2004-01 -> 2026-11) for M0..M4 + Score_Attractiveness
        eval_dict: dict[str, tuple[str, pd.DataFrame]] = {
            k: ("full_2004_2026", v) for k, v in fixed_models.items()
        }
        # Group B: Purged ML post-warmup window (~2008-03 -> 2026-11), strictly aligned apples-to-apples!
        ml_valid = m5_ridge.dropna().index.intersection(m6_score.dropna().index).intersection(fixed_models["M0_Baseline_RmomIntl"].index)
        eval_dict["M0_PostMLWarmup"] = ("ml_2008_2026", fixed_models["M0_Baseline_RmomIntl"].loc[ml_valid])
        eval_dict["M3_PostMLWarmup"] = ("ml_2008_2026", fixed_models["M3_Rmom_Intl_Macro"].loc[ml_valid])
        eval_dict["M4_PostMLWarmup"] = ("ml_2008_2026", fixed_models["M4_Danger_Score"].loc[ml_valid])
        eval_dict["M5_Purged_Ridge_Panel"] = ("ml_2008_2026", m5_ridge.loc[ml_valid])
        eval_dict["M6_Purged_Logistic_Danger"] = ("ml_2008_2026", m6_score.loc[ml_valid])

        for mname, (grp, mdf) in eval_dict.items():
            sc = evaluate_signal(mdf, fwd3, par3, horizon_months=3, k_exclude=3, run_perm=True, cap_weights=cap_w)
            model_rows.append({"region": region, "window_group": grp, "model": mname, **sc})

            if grp == "full_2004_2026" or mname in ("M5_Purged_Ridge_Panel", "M6_Purged_Logistic_Danger"):
                for sp_lbl, sp_s, sp_e in SUBPERIODS:
                    msp = evaluate_signal(mdf.loc[sp_s:sp_e], fwd3, par3, horizon_months=3, k_exclude=3, run_perm=False)
                    sub_rows.append({"region": region, "model": mname, "subperiod": sp_lbl, **msp})

                sb = evaluate_by_sector(mdf, fwd3, par3, horizon_months=3, k_exclude=3)
                sb.insert(0, "model", mname)
                sb.insert(0, "region", region)
                sec_frames.append(sb)

            for qtr, freq_lbl in ((False, "M"), (True, "Q")):
                for bps in (0, 10, 25):
                    bm = _backtest_bottom3_exclusion(
                        tradable, sched, mdf, currency=ccy, quarterly=qtr, fee_rate=bps / 10_000.0, cap_weights=None
                    )
                    bt_rows.append({"region": region, "window_group": grp, "model": mname, "weighting": "EW_Bot3_QualA", "freq": freq_lbl, "fee_bps": bps, **bm})
            bm_cap = _backtest_bottom3_exclusion(
                tradable, sched, mdf, currency=ccy, quarterly=True, fee_rate=0.001, cap_weights=cap_w
            )
            bt_rows.append({"region": region, "window_group": grp, "model": mname, "weighting": "CapW_Bot3_ExplQualC", "freq": "Q", "fee_bps": 10, **bm_cap})

    df_models = pd.DataFrame(model_rows)
    df_models.to_csv(out_dir / "composite_models_3m.csv", index=False)
    pd.DataFrame(sub_rows).to_csv(out_dir / "composite_models_subperiods_3m.csv", index=False)
    pd.DataFrame(bt_rows).to_csv(out_dir / "composite_models_backtests.csv", index=False)
    pd.concat(sec_frames, ignore_index=True).to_csv(out_dir / "composite_models_sector_breakdown.csv", index=False)
    pd.DataFrame(cal_summaries).to_csv(out_dir / "calibration_M6_summary.csv", index=False)
    pd.concat(cal_bins_frames, ignore_index=True).to_csv(out_dir / "calibration_M6_bins.csv", index=False)
    pd.DataFrame(coef_summaries).to_csv(out_dir / "learned_weights_summary.csv", index=False)

    # Step 4: 11-sector post-2016 sensitivity (with Real Estate!)
    trad11_us, sched11_us = _load_11_sector_region("US")
    trad11_eu, sched11_eu = _load_11_sector_region("EU")
    fac11_us = _build_factor_returns("US", trad11_us)
    fac11_eu = _build_factor_returns("EU", trad11_eu)
    l3_11 = {
        "US": compute_all_lot3_signals(trad11_us, sched11_us, factor_returns=fac11_us),
        "EU": compute_all_lot3_signals(trad11_eu, sched11_eu, factor_returns=fac11_eu),
    }
    r11 = {
        "US": compute_asymmetric_risk_signals(trad11_us, sched11_us),
        "EU": compute_asymmetric_risk_signals(trad11_eu, sched11_eu),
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
        mf11 = compute_fixed_macro_signals(m11, secs11, s11)
        md11, _ = compute_dynamic_macro_signals(t11, m11, s11)
        bricks11 = _assemble_bricks(l3_11[region], r11[region], intl11[region], mf11, md11)
        comp11 = build_fixed_composites(bricks11)
        # Also export 11-sector frozen panels for Lot 9/10 sensitivity
        for pname in ("M0_Baseline_RmomIntl", "M3_Rmom_Intl_Macro", "M4_Danger_Score", "Score_Attractiveness"):
            comp11[pname].to_csv(panels_dir / f"{region}11_{pname}.csv")
        for mname, mdf in comp11.items():
            sc = evaluate_signal(mdf, fsec11, fpar11, horizon_months=3, k_exclude=3, run_perm=True)
            sens11_rows.append({"region": region, "model": mname, **sc})
    df_s11 = pd.DataFrame(sens11_rows)
    df_s11.to_csv(out_dir / "universe_11_sensitivity_3m.csv", index=False)

    # Also test cross-sectional correlation between Attractiveness & Danger scores
    dual_corr = {}
    for region in ("US", "EU"):
        comp = build_fixed_composites(reg[region]["bricks"])
        a = cross_z_df(comp["Score_Attractiveness"])
        d = cross_z_df(comp["M4_Danger_Score"])
        corrs = [float(a.loc[dt].corr(d.loc[dt], method="spearman")) for dt in a.index]
        dual_corr[region] = round(float(np.nanmean(corrs)), 3)

    (out_dir / "meta.json").write_text(
        json.dumps(
            {
                "ml_features": ml_feature_keys,
                "dual_score_attr_vs_danger_rank_corr": dual_corr,
                "capw": {k: reg[k]["capw_meta"] for k in ("US", "EU")},
            },
            indent=2,
        )
        + "\n"
    )

    print("=== LOT 8 COMPLETE ===")
    print(f"Dual score rank correlation (Attractiveness vs Danger): {dual_corr}")
    print("\n--- COMPOSITE MODELS 3M (10 SECTORS) ---")
    cols = ["region", "window_group", "model", "n_obs", "ic_mean", "ic_t_nw", "excl_gain_ew_ann_pct", "excl_gain_cap_ann_pct", "lift_at_3", "fp_top3_pct", "perm_p_excl"]
    print(df_models[cols].to_string(index=False))
    print("\n--- M6 LOGISTIC PROBABILITY CALIBRATION ---")
    print(pd.DataFrame(cal_summaries).to_string(index=False))
    print(pd.concat(cal_bins_frames, ignore_index=True).to_string(index=False))
    print("\n--- BACKTESTS (10 bps, Quarterly, Bottom-3 Exclusion) ---")
    df_bt = pd.DataFrame(bt_rows)
    print(df_bt[(df_bt["freq"] == "Q") & (df_bt["fee_bps"] == 10)][
        ["region", "window_group", "model", "weighting", "cagr_pct", "ew_cagr_pct", "ex_vs_ew_pct", "ex_vs_parent_pct", "sharpe", "max_dd_pct", "ir_vs_ew", "turnover_pct"]
    ].to_string(index=False))
    print("\n--- 11-SECTOR POST-2016 SENSITIVITY ---")
    print(df_s11[["region", "model", "n_obs", "ic_mean", "ic_t_nw", "excl_gain_ew_ann_pct", "lift_at_3", "perm_p_excl"]].to_string(index=False))


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else (LOT8_DIR / "results")
    run_lot8(target)
