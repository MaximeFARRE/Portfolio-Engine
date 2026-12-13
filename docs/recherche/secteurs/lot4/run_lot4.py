"""Reproducible Lot 4 runner: Asymmetric Risk, International Confirmation & Loser-Detection Model.

Reuses Lot 1 validated panels/calendars and Lot 3 stats_lab & residual momentum helpers.
Includes:
1. Full 17-signal individual scorecard (1M / 3M / 6M / 12M) on USA & Europe.
2. Incremental value test: cross-sectional orthogonalization of every asymmetric risk signal
   against `rmom_mkt_12_1m` (Lot 3) and `neg_vol_126d` (low-volatility factor).
3. Extra-lag timezone safety check (`extra_lag_sessions=1`) for cross-region signals.
4. Candidate Loser-Detection Models (`D0` Lot 3 baseline vs `D1` Cross-Region vs `D2` Full Danger)
   evaluated on 10 sectors (25Y, subperiods, 0/10/25 bps backtests EW QualA & CapW ExplQualC)
   and 11 sectors post-2016 (with Real Estate).
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
LOT3_DIR = ROOT / "docs/recherche/secteurs/lot3"
LOT4_DIR = Path(__file__).resolve().parent
for p in (LOT3_DIR, LOT4_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from run_lot3 import (  # noqa: E402
    HORIZONS,
    SUBPERIODS,
    _backtest_bottom3_exclusion,
    _build_factor_returns,
    _estimate_exploratory_cap_weights,
    _forward_returns,
    _load_lot1_region,
)
from signals import compute_all_lot3_signals  # noqa: E402
from signals_lot4 import (  # noqa: E402
    LOT4_FAMILIES,
    _cross_z,
    compute_asymmetric_risk_signals,
    compute_international_signals,
    orthogonalize_signal,
)
from stats_lab import (  # noqa: E402
    block_bootstrap_ci,
    evaluate_by_sector,
    evaluate_signal,
)


def _z_df(df: pd.DataFrame) -> pd.DataFrame:
    return df.apply(_cross_z, axis=1)


def _load_11_sector_region(region: str):
    """Load post-2016 11-sector panel (including Real Estate) aligned on Lot 1 calendar proxy."""
    from runpy import run_path  # noqa: PLC0415

    from portfolio_engine import data  # noqa: PLC0415
    from portfolio_engine.terminal.views.sectors import _SECTOR_KEYS, _UNIVERSES, _sector_sid  # noqa: PLC0415

    lot1 = run_path(str(ROOT / "docs/recherche/secteurs/lot1/audit.py"))
    _, currency, parent = _UNIVERSES[region]
    assets_11 = [_sector_sid(region, k) for k, _ in _SECTOR_KEYS]
    start_11, end_11 = "2016-09-01", lot1["END"]
    inputs = data.load_market_inputs(
        assets_11, start_11, end_11, currency,
        benchmark=parent, allow_index_proxy=True, calendar_policy="intersection",
    )
    proxy = "SP500_TOTAL_RETURN" if region == "US" else "STOXX_EUROPE600_NET_EUR"
    ref = data.get(proxy, start=start_11, end=end_11).dropna().index
    tradable = inputs.levels.loc[inputs.levels.index.intersection(ref)].sort_index()
    idx = tradable.index
    rows = []
    for before, day, after in zip(idx, idx[1:], idx[2:]):
        if day >= pd.Timestamp("2017-09-28") and day.month != after.month:
            rows.append((before.date(), day.date(), after.date(), day.month % 3 == 0))
    sched = pd.DataFrame(rows, columns=["cutoff", "decision", "execution", "quarterly"])
    return tradable, sched


def run_lot4(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    # Step 1: Load both Lot 1 regions + Lot 3 signals + factor panels
    reg: dict[str, dict] = {}
    for region in ("US", "EU"):
        inputs, tradable, sched = _load_lot1_region(region)
        fac = _build_factor_returns(region, tradable)
        lot3_sigs = compute_all_lot3_signals(tradable, sched, factor_returns=fac)
        risk_sigs = compute_asymmetric_risk_signals(tradable, sched)
        cap_w, r2, te = _estimate_exploratory_cap_weights(tradable, sched, window=126)
        fwd_by_h = {h: _forward_returns(tradable, sched, h) for h in HORIZONS}
        reg[region] = {
            "tradable": tradable,
            "sched": sched,
            "fac": fac,
            "lot3": lot3_sigs,
            "risk": risk_sigs,
            "cap_w": cap_w,
            "capw_meta": {"r2_oos": round(r2, 5), "te_ann_pct": round(te, 2)},
            "fwd_by_h": fwd_by_h,
        }

    # Step 2: Cross-region international confirmation signals (strictly <= cutoff!)
    for local_r, other_r in (("US", "EU"), ("EU", "US")):
        sectors = list(reg[local_r]["tradable"].columns[:-1])
        reg[local_r]["intl"] = compute_international_signals(
            reg[local_r]["lot3"],
            reg[other_r]["tradable"],
            reg[other_r]["fac"],
            reg[local_r]["sched"],
            sectors,
            extra_lag_sessions=0,
        )
        # Extra 1-session conservative lag check for timezone safety verification
        reg[local_r]["intl_lag1"] = compute_international_signals(
            reg[local_r]["lot3"],
            reg[other_r]["tradable"],
            reg[other_r]["fac"],
            reg[local_r]["sched"],
            sectors,
            extra_lag_sessions=1,
        )
        reg[local_r]["all_lot4"] = {
            **{k: v for k, v in reg[local_r]["risk"].items() if k in LOT4_FAMILIES},
            **reg[local_r]["intl"],
        }

    # Step 3: Individual scorecards (17 signals x 4 horizons x 2 regions)
    for region in ("US", "EU"):
        rows = []
        for sig_name, sdf in reg[region]["all_lot4"].items():
            for h in HORIZONS:
                fwd_sec, fwd_par = reg[region]["fwd_by_h"][h]
                m = evaluate_signal(
                    sdf, fwd_sec, fwd_par,
                    horizon_months=h, k_exclude=3,
                    run_perm=(h == 3),
                    cap_weights=reg[region]["cap_w"] if h == 3 else None,
                )
                rows.append({"region": region, "signal": sig_name, "family": LOT4_FAMILIES[sig_name], "horizon_m": h, **m})
        df_sc = pd.DataFrame(rows)
        df_sc.to_csv(out_dir / f"{region}_scorecard.csv", index=False)
        reg[region]["df_sc"] = df_sc

    # Step 4: Unified 3M Cross-Region Ranking + Joint US/EU Block Bootstrap
    us_3m = reg["US"]["df_sc"].query("horizon_m == 3").set_index("signal")
    eu_3m = reg["EU"]["df_sc"].query("horizon_m == 3").set_index("signal")
    rank_rows = []
    for sig_name in LOT4_FAMILIES:
        ur, er = us_3m.loc[sig_name], eu_3m.loc[sig_name]
        joint_excl = []
        for dt in reg["US"]["all_lot4"][sig_name].index:
            vals = []
            for r_code in ("US", "EU"):
                sdf = reg[r_code]["all_lot4"][sig_name]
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
                "family": LOT4_FAMILIES[sig_name],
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

    # Step 5: Incremental Information Audit (Orthogonalize asymmetric risk signals vs rmom_mkt_12_1m & neg_vol_126d)
    ortho_rows = []
    for region in ("US", "EU"):
        fwd_sec, fwd_par = reg[region]["fwd_by_h"][3]
        ctrl_rmom = reg[region]["lot3"]["rmom_mkt_12_1m"]
        ctrl_lv = reg[region]["risk"]["neg_vol_126d"]
        for sig_name, fam in LOT4_FAMILIES.items():
            if fam != "Risque asymétrique":
                continue
            raw_df = reg[region]["risk"][sig_name]
            orth_df = orthogonalize_signal(raw_df, [ctrl_rmom, ctrl_lv])
            m_raw = evaluate_signal(raw_df, fwd_sec, fwd_par, horizon_months=3, k_exclude=3, run_perm=False)
            m_orth = evaluate_signal(orth_df, fwd_sec, fwd_par, horizon_months=3, k_exclude=3, run_perm=True)
            ortho_rows.append(
                {
                    "region": region,
                    "signal": sig_name,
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
    df_ortho.to_csv(out_dir / "incremental_risk_control_3m.csv", index=False)

    # Step 6: Timezone safety check (intl_confirm_rmom_12_1m lag=0 vs extra_lag=1)
    tz_rows = []
    for region in ("US", "EU"):
        fwd_sec, fwd_par = reg[region]["fwd_by_h"][3]
        for sig_name in ("intl_other_rmom_12_1m", "intl_confirm_rmom_12_1m", "intl_double_weak_rmom"):
            m0 = evaluate_signal(reg[region]["intl"][sig_name], fwd_sec, fwd_par, horizon_months=3, k_exclude=3, run_perm=False)
            m1 = evaluate_signal(reg[region]["intl_lag1"][sig_name], fwd_sec, fwd_par, horizon_months=3, k_exclude=3, run_perm=False)
            tz_rows.append(
                {
                    "region": region,
                    "signal": sig_name,
                    "lag0_ic_3m": m0["ic_mean"],
                    "lag1_ic_3m": m1["ic_mean"],
                    "lag0_excl_ew_ann": m0["excl_gain_ew_ann_pct"],
                    "lag1_excl_ew_ann": m1["excl_gain_ew_ann_pct"],
                }
            )
    pd.DataFrame(tz_rows).to_csv(out_dir / "timezone_lag_sensitivity_3m.csv", index=False)

    # Step 7: Candidate Loser-Detection Models (Synthesis of Lots 3 + 4 — simple, fixed economic weights)
    # Align all 4 models to the exact same common valid decision dates per region for apples-to-apples comparison.
    best_orth_risk = (
        df_ortho.groupby("signal")["orth_excl_ew_ann"].mean().sort_values(ascending=False).index[0]
    )
    danger_models: dict[str, dict[str, pd.DataFrame]] = {"US": {}, "EU": {}}
    for region in ("US", "EU"):
        z_rmom = _z_df(reg[region]["lot3"]["rmom_mkt_12_1m"])
        z_intl = _z_df(reg[region]["intl"]["intl_other_rmom_12_1m"])
        z_frag = _z_df(reg[region]["risk"]["fragility_combo"])
        z_volsp = _z_df(reg[region]["risk"]["neg_vol_ratio_21_126"])

        valid_mask = z_rmom.notna().all(axis=1) & z_intl.notna().all(axis=1) & z_frag.notna().all(axis=1) & z_volsp.notna().all(axis=1)
        z_rmom_c = z_rmom.loc[valid_mask]
        z_intl_c = z_intl.loc[valid_mask]
        z_frag_c = z_frag.loc[valid_mask]
        z_volsp_c = z_volsp.loc[valid_mask]

        danger_models[region]["D0_Lot3_Rmom12_1"] = z_rmom_c
        danger_models[region]["D1_Rmom_IntlConfirm"] = 0.55 * z_rmom_c + 0.45 * z_intl_c
        danger_models[region]["D2_Rmom_Intl_Fragility"] = 0.45 * z_rmom_c + 0.30 * z_intl_c + 0.25 * z_frag_c
        danger_models[region]["D3_Rmom_Intl_VolSpike"] = 0.45 * z_rmom_c + 0.35 * z_intl_c + 0.20 * z_volsp_c

    model_score_rows = []
    sub_rows = []
    bt_rows = []
    sec_frames = []

    for region, ccy in (("US", "USD"), ("EU", "EUR")):
        tradable = reg[region]["tradable"]
        sched = reg[region]["sched"]
        cap_w = reg[region]["cap_w"]
        fwd_sec, fwd_par = reg[region]["fwd_by_h"][3]

        for mname, mdf in danger_models[region].items():
            sc = evaluate_signal(mdf, fwd_sec, fwd_par, horizon_months=3, k_exclude=3, run_perm=True, cap_weights=cap_w)
            model_score_rows.append({"region": region, "model": mname, **sc})

            for sp_lbl, sp_s, sp_e in SUBPERIODS:
                msp = evaluate_signal(mdf.loc[sp_s:sp_e], fwd_sec, fwd_par, horizon_months=3, k_exclude=3, run_perm=False)
                sub_rows.append({"region": region, "model": mname, "subperiod": sp_lbl, **msp})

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

    df_models = pd.DataFrame(model_score_rows)
    df_models.to_csv(out_dir / "danger_models_3m.csv", index=False)
    pd.DataFrame(sub_rows).to_csv(out_dir / "danger_models_subperiods_3m.csv", index=False)
    pd.DataFrame(bt_rows).to_csv(out_dir / "danger_models_backtests.csv", index=False)
    pd.concat(sec_frames, ignore_index=True).to_csv(out_dir / "danger_models_sector_breakdown.csv", index=False)

    # Step 8: 11-sector post-2016 sensitivity on the danger models!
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
        zr = _z_df(l3_11[region]["rmom_mkt_12_1m"])
        zi = _z_df(intl11[region]["intl_other_rmom_12_1m"])
        zf = _z_df(r11[region]["fragility_combo"])
        zv = _z_df(r11[region]["neg_vol_ratio_21_126"])
        vm = zr.notna().all(axis=1) & zi.notna().all(axis=1) & zf.notna().all(axis=1) & zv.notna().all(axis=1)
        zr, zi, zf, zv = zr.loc[vm], zi.loc[vm], zf.loc[vm], zv.loc[vm]
        for mname, mdf in [
            ("D0_Lot3_Rmom12_1", zr),
            ("D1_Rmom_IntlConfirm", 0.55 * zr + 0.45 * zi),
            ("D2_Rmom_Intl_Fragility", 0.45 * zr + 0.30 * zi + 0.25 * zf),
            ("D3_Rmom_Intl_VolSpike", 0.45 * zr + 0.35 * zi + 0.20 * zv),
        ]:
            sc = evaluate_signal(mdf, fsec11, fpar11, horizon_months=3, k_exclude=3, run_perm=True)
            sens11_rows.append({"region": region, "model": mname, **sc})
    df_s11 = pd.DataFrame(sens11_rows)
    df_s11.to_csv(out_dir / "universe_11_sensitivity_3m.csv", index=False)
    (out_dir / "meta.json").write_text(
        json.dumps({"best_orthogonal_risk_signal": best_orth_risk, "capw": {k: reg[k]["capw_meta"] for k in ("US", "EU")}}, indent=2) + "\n"
    )

    print("=== LOT 4 COMPLETE ===")
    print(f"Best orthogonal asymmetric risk signal (after controlling rmom_mkt_12_1m & low-vol): {best_orth_risk}")
    print("\n--- TOP 12 LOT 4 INDIVIDUAL SIGNALS (3M, USA & EUROPE) ---")
    cols = ["signal", "family", "us_ic_3m", "us_t_nw", "us_excl_ew_ann", "us_lift3", "us_perm_p", "eu_ic_3m", "eu_t_nw", "eu_excl_ew_ann", "eu_lift3", "eu_perm_p", "avg_excl_ew_ann"]
    print(df_rank[cols].head(12).to_string(index=False))
    print("\n--- INCREMENTAL VALUE OF ASYMMETRIC RISK (ORTHOGONALIZED VS RMOM + LOW-VOL) ---")
    print(df_ortho.to_string(index=False))
    print("\n--- DANGER MODELS SYNTHESIS (10 SECTORS, 3M) ---")
    print(df_models[["region", "model", "n_obs", "ic_mean", "ic_t_nw", "excl_gain_ew_ann_pct", "excl_gain_cap_ann_pct", "lift_at_3", "fp_top3_pct", "sev_under5_pct", "perm_p_excl"]].to_string(index=False))
    print("\n--- DANGER MODELS BACKTESTS (10 bps, Quarterly, Bottom-3 Exclusion) ---")
    df_bt = pd.DataFrame(bt_rows)
    print(df_bt[(df_bt["freq"] == "Q") & (df_bt["fee_bps"] == 10)][
        ["region", "model", "weighting", "cagr_pct", "ew_cagr_pct", "parent_cagr_pct", "ex_vs_ew_pct", "ex_vs_parent_pct", "sharpe", "max_dd_pct", "ir_vs_ew", "turnover_pct"]
    ].to_string(index=False))
    print("\n--- DANGER MODELS 11-SECTOR POST-2016 SENSITIVITY ---")
    print(df_s11[["region", "model", "n_obs", "ic_mean", "ic_t_nw", "excl_gain_ew_ann_pct", "lift_at_3", "perm_p_excl"]].to_string(index=False))


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else (LOT4_DIR / "results")
    run_lot4(target)
