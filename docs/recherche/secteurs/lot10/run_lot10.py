"""Lot 10: Complete Performance Attribution, Factor Regression (FF5+Mom & MSCI/AQR),
7-Crisis Audit, 3 Quarterly Calendar Offsets, and Dependence/Robustness Stress Tests.
"""

from __future__ import annotations

import math
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
LOT1_DIR = ROOT / "docs/recherche/secteurs/lot1"
LOT3_DIR = ROOT / "docs/recherche/secteurs/lot3"
LOT8_PANELS = ROOT / "docs/recherche/secteurs/lot8/results/panels"
LOT9_DIR = ROOT / "docs/recherche/secteurs/lot9"
LOT10_DIR = Path(__file__).resolve().parent
for _p in (ROOT / "src", LOT1_DIR, LOT3_DIR, LOT9_DIR, LOT10_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from analytics_lot10 import (  # noqa: E402
    CRISIS_WINDOWS,
    compute_consistency_and_tail_metrics,
    compute_dependence_stress,
    decompose_active_performance,
    newey_west_ols,
    neutralize_sector_weights,
    random_exclusion_pvalue,
)
from portfolio_engine import data  # noqa: E402
from portfolio_engine.strategy_lab.analytics import analyze  # noqa: E402
from portfolio_engine.strategy_lab.backtest import _simulate  # noqa: E402
from run_lot3 import _build_factor_returns, _estimate_exploratory_cap_weights, _load_lot1_region  # noqa: E402
from run_lot9 import _build_schedule_weights, _read_panel  # noqa: E402
from signals import compute_all_lot3_signals  # noqa: E402

FINALISTS: list[tuple[str, tuple]] = [
    ("B_Cond_th-0.5", ("B", -0.5)),
    ("F_Dual_Cond_lam0.5", ("F", "conditional", -0.5, 0, 0.5)),
    ("A_Bot3", ("A", 3)),
]


def _simulate_nav(
    tradable: pd.DataFrame,
    w_exec: pd.DataFrame,
    *,
    fee_rate: float = 0.001,
    extra_exec_lag: int = 0,
) -> tuple[pd.Series, dict[str, float]]:
    sectors = list(tradable.columns[:-1])
    parent_col = tradable.columns[-1]
    idx = tradable.index

    # Apply optional extra execution lag (+1, +3, +5 trading sessions)
    shifted_rows: dict[pd.Timestamp, np.ndarray] = {}
    for exec_ts in w_exec.index:
        pos = int(idx.searchsorted(exec_ts, side="left")) + extra_exec_lag
        if pos >= len(idx):
            continue
        shifted_rows[idx[pos]] = w_exec.loc[exec_ts, sectors].to_numpy(dtype=float)
    w_eff = pd.DataFrame.from_dict(shifted_rows, orient="index", columns=sectors)

    start_exec = w_eff.index[0]
    px = tradable.loc[start_exec:, sectors]
    par = tradable.loc[start_exec:, parent_col]

    init_w = {s: float(w_eff.iloc[0][s]) for s in sectors}
    decs: dict[str, dict[str, float]] = {}
    for exec_ts in w_eff.index[1:]:
        pos = int(px.index.searchsorted(exec_ts, side="left"))
        if pos <= 0 or pos >= len(px):
            continue
        eng_day = px.index[pos - 1].date().isoformat()
        decs[eng_day] = {s: float(w_eff.loc[exec_ts, s]) for s in sectors}

    bt = _simulate(px, init_w, decisions=decs, fee_rate=fee_rate, benchmark=par)
    m = analyze(bt, risk_free=0.0, annualization=252).metrics
    return bt.nav, m


def _nav_metrics(nav_s: pd.Series, nav_b: pd.Series, nav_p: pd.Series) -> dict[str, float]:
    common = nav_s.index.intersection(nav_b.index).intersection(nav_p.index)
    ns, nb, np_ = nav_s.loc[common], nav_b.loc[common], nav_p.loc[common]
    r_s = ns.pct_change().dropna()
    r_b = nb.pct_change().dropna()
    n_yrs = max(len(r_s) / 252.0, 1e-6)
    cagr_s = float((ns.iloc[-1] / ns.iloc[0]) ** (1.0 / n_yrs) - 1.0) * 100.0
    cagr_b = float((nb.iloc[-1] / nb.iloc[0]) ** (1.0 / n_yrs) - 1.0) * 100.0
    cagr_p = float((np_.iloc[-1] / np_.iloc[0]) ** (1.0 / n_yrs) - 1.0) * 100.0
    vol_s = float(r_s.std(ddof=1) * math.sqrt(252.0)) * 100.0
    sharpe = float((r_s.mean() * 252.0) / (r_s.std(ddof=1) * math.sqrt(252.0))) if float(r_s.std(ddof=1)) > 1e-12 else 0.0
    dd_s = float((ns / ns.cummax() - 1.0).min()) * 100.0
    diff_b = (r_s - r_b).dropna()
    ir_b = float((diff_b.mean() * 252.0) / (diff_b.std(ddof=1) * math.sqrt(252.0))) if float(diff_b.std(ddof=1)) > 1e-12 else 0.0
    return {
        "cagr_pct": round(cagr_s, 2),
        "ex_vs_base_pct": round(cagr_s - cagr_b, 2),
        "ex_vs_parent_pct": round(cagr_s - cagr_p, 2),
        "vol_pct": round(vol_s, 2),
        "sharpe": round(sharpe, 2),
        "max_dd_pct": round(dd_s, 1),
        "ir_vs_base": round(ir_b, 2),
    }


def _load_monthly_ff_and_msci_factors(region: str, start: str = "2003-12-01", end: str = "2026-12-11") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load monthly Fama-French 5F+Mom (in decimal monthly returns) and native MSCI Style + AQR factors."""
    prefix = "FRENCH_US" if region == "US" else "FRENCH_EUROPE"
    mom_sid = "FRENCH_US_MOM" if region == "US" else "FRENCH_EUROPE_WML"
    ff_sids = {
        "MKT_RF": f"{prefix}_MKT_RF",
        "SMB": f"{prefix}_SMB",
        "HML": f"{prefix}_HML",
        "RMW": f"{prefix}_RMW",
        "CMA": f"{prefix}_CMA",
        "MOM": mom_sid,
        "RF": f"{prefix}_RF",
    }
    ff_m = {}
    for col, sid in ff_sids.items():
        # Ken French daily returns in FDE are stored in decimal or %? Detect scale safely!
        s = data.get(sid, start=start, end=end).dropna().astype(float)
        if float(s.abs().quantile(0.99)) > 0.25:
            s = s / 100.0
        ff_m[col] = (1.0 + s).resample("ME").prod() - 1.0
    ff_df = pd.DataFrame(ff_m).dropna()

    # Native MSCI styles + AQR BAB/QMJ
    if region == "US":
        m_sids = {
            "MKT": "MSCI_USA_NET_USD",
            "VAL": "MSCI_USA_VALUE_NET_USD",
            "GRO": "MSCI_USA_GROWTH_NET_USD",
            "QUAL": "MSCI_USA_QUALITY_NET_USD",
            "MINV": "MSCI_USA_MIN_VOL_NET_USD",
            "MOM_MSCI": "MSCI_USA_MOMENTUM_NET_USD",
        }
        aqr_bab = data.get("AQR_BAB_USA", start=start, end=end).dropna().astype(float)
        aqr_qmj = data.get("AQR_QMJ_USA", start=start, end=end).dropna().astype(float)
    else:
        m_sids = {
            "MKT": "MSCI_EUROPE_NET_EUR",
            "VAL": "MSCI_EUROPE_VALUE_NET_EUR",
            "GRO": "MSCI_EUROPE_GROWTH_NET_EUR",
            "QUAL": "MSCI_EUROPE_QUALITY_NET_EUR",
            "MINV": "MSCI_EUROPE_MIN_VOL_NET_EUR",
            "MOM_MSCI": "MSCI_EUROPE_MOMENTUM_NET_EUR",
        }
        aqr_bab = data.get("AQR_BAB_EUROPE", start=start, end=end).dropna().astype(float)
        aqr_qmj = data.get("AQR_QMJ_EUROPE", start=start, end=end).dropna().astype(float)

    m_ret = {}
    for col, sid in m_sids.items():
        lvl = data.get(sid, start=start, end=end).dropna().astype(float)
        m_ret[col] = lvl.resample("ME").last().pct_change().dropna()
    mdf = pd.DataFrame(m_ret).dropna()
    style_df = pd.DataFrame(
        {
            "VAL_MINUS_GRO": mdf["VAL"] - mdf["GRO"],
            "MINV_MINUS_MKT": mdf["MINV"] - mdf["MKT"],
            "QUAL_MINUS_MKT": mdf["QUAL"] - mdf["MKT"],
            "MOM_MINUS_MKT": mdf["MOM_MSCI"] - mdf["MKT"],
        },
        index=mdf.index,
    )
    for cname, s_aqr in (("AQR_BAB", aqr_bab), ("AQR_QMJ", aqr_qmj)):
        if float(s_aqr.abs().quantile(0.99)) > 0.5:
            s_aqr = s_aqr / 100.0
        s_aqr.index = s_aqr.index.to_period("M").to_timestamp("M")
        style_df[cname] = s_aqr.reindex(style_df.index)
    return ff_df, style_df.dropna()


def run_lot10(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    bench_rows = []
    offset_rows = []
    decomp_rows = []
    sec_attr_frames = []
    factor_rows = []
    crisis_rows = []
    gfc_fin_rows = []
    stress_rows = []

    for region in ("US", "EU"):
        _, tradable, sched = _load_lot1_region(region)
        sectors = list(tradable.columns[:-1])
        parent_lvl = tradable.iloc[:, -1]
        cap_w, _, _ = _estimate_exploratory_cap_weights(tradable, sched)

        danger_df = _read_panel(f"{region}_M3_Rmom_Intl_Macro.csv")
        attract_df = _read_panel(f"{region}_Score_Attractiveness.csv")
        valid_dates = danger_df.dropna().index.intersection(attract_df.dropna().index)

        # Simple 12-1M momentum baseline (Section 9.1 indispensable benchmark)
        fac = _build_factor_returns(region, tradable)
        lot3 = compute_all_lot3_signals(tradable, sched, factor_returns=fac)
        mom_12_1 = lot3["mom_12_1m"].reindex(valid_dates)

        # Factor series for attribution
        ff_df, style_df = _load_monthly_ff_and_msci_factors(region)

        # Secondary & MSCI Factor benchmarks on the exact backtest start date
        first_q_dec = sched[sched["quarterly"] & pd.to_datetime(sched["decision"]).isin(valid_dates)].iloc[0]
        start_exec = pd.Timestamp(first_q_dec["execution"])
        end_date = tradable.index[-1]

        sec_bench_sid = "SP500_TOTAL_RETURN" if region == "US" else "STOXX_EUROPE600_NET_EUR"
        msci_factor_sids = (
            {
                "MSCI_Parent": "MSCI_USA_NET_USD",
                "Secondary_SP500": sec_bench_sid,
                "MSCI_MinVol": "MSCI_USA_MIN_VOL_NET_USD",
                "MSCI_Value": "MSCI_USA_VALUE_NET_USD",
                "MSCI_Growth": "MSCI_USA_GROWTH_NET_USD",
                "MSCI_Quality": "MSCI_USA_QUALITY_NET_USD",
                "MSCI_Momentum": "MSCI_USA_MOMENTUM_NET_USD",
            }
            if region == "US"
            else {
                "MSCI_Parent": "MSCI_EUROPE_NET_EUR",
                "Secondary_STOXX600": sec_bench_sid,
                "MSCI_MinVol": "MSCI_EUROPE_MIN_VOL_NET_EUR",
                "MSCI_Value": "MSCI_EUROPE_VALUE_NET_EUR",
                "MSCI_Growth": "MSCI_EUROPE_GROWTH_NET_EUR",
                "MSCI_Quality": "MSCI_EUROPE_QUALITY_NET_EUR",
                "MSCI_Momentum": "MSCI_EUROPE_MOMENTUM_NET_EUR",
            }
        )
        for bname, bsid in msci_factor_sids.items():
            lvl = data.get(bsid, start=str(start_exec.date()), end=str(end_date.date())).dropna().astype(float)
            lvl = lvl.reindex(tradable.loc[start_exec:end_date].index).ffill().dropna()
            bm = _nav_metrics(lvl, parent_lvl.loc[lvl.index], parent_lvl.loc[lvl.index])
            bench_rows.append({"region": region, "base": "Benchmark", "strategy": bname, **bm, "mc_p_val": np.nan, "pct_winning_years": np.nan, "pct_roll3y_winning": np.nan, "pct_roll5y_winning": np.nan, "max_rel_dd_pct": np.nan, "max_underperf_months": np.nan, "cvar5_daily_pct": np.nan})

        # Evaluate finalists + simple mom_12_1 baseline on EW_QualA and CapW_ExplQualC
        for base_lbl, cw in (("EW_QualA", None), ("CapW_ExplQualC", cap_w)):
            # Reference Mom 12-1M Bot3
            w_m12, b_m12, _ = _build_schedule_weights(
                sched, sectors, mom_12_1, mom_12_1, None, cw, method_spec=("A", 3), quarterly=True, valid_dates=valid_dates
            )
            nav_m12, _ = _simulate_nav(tradable, w_m12, fee_rate=0.001)
            nav_base, _ = _simulate_nav(tradable, b_m12, fee_rate=0.001)
            bm_m12 = _nav_metrics(nav_m12, nav_base, parent_lvl)
            cons_m12 = compute_consistency_and_tail_metrics(nav_m12, nav_base)
            bench_rows.append({"region": region, "base": base_lbl, "strategy": "Ref_Simple_Mom12_1_Bot3", **bm_m12, "mc_p_val": np.nan, **cons_m12})

            # Base without signal
            bm_base = _nav_metrics(nav_base, nav_base, parent_lvl)
            bench_rows.append({"region": region, "base": base_lbl, "strategy": f"Base_NoSignal_{base_lbl}", **bm_base, "mc_p_val": np.nan, "pct_winning_years": np.nan, "pct_roll3y_winning": np.nan, "pct_roll5y_winning": np.nan, "max_rel_dd_pct": np.nan, "max_underperf_months": np.nan, "cvar5_daily_pct": np.nan})

            for mname, mspec in FINALISTS:
                w_df, b_df, _ = _build_schedule_weights(
                    sched, sectors, danger_df, attract_df, None, cw, method_spec=mspec, quarterly=True, valid_dates=valid_dates
                )
                nav_s, _ = _simulate_nav(tradable, w_df, fee_rate=0.001)
                nav_b, _ = _simulate_nav(tradable, b_df, fee_rate=0.001)

                # 1. Benchmark & Monte Carlo comparison + consistency metrics
                m_perf = _nav_metrics(nav_s, nav_b, parent_lvl)
                cons = compute_consistency_and_tail_metrics(nav_s, nav_b)
                dec_sum, sec_df = decompose_active_performance(tradable[sectors], w_df, b_df, fee_rate=0.001)
                mc_p, mc_mu, mc_p95 = random_exclusion_pvalue(
                    tradable[sectors],
                    w_df,
                    b_df,
                    observed_active_ann_pct=dec_sum["gross_active_sum_ann_pct"],
                    simulations=500,
                    seed=42,
                )
                bench_rows.append({"region": region, "base": base_lbl, "strategy": mname, **m_perf, "mc_p_val": mc_p, **cons})

                # 2. Active Performance Decomposition & Sector Attribution
                decomp_rows.append(
                    {
                        "region": region,
                        "base": base_lbl,
                        "strategy": mname,
                        "base_minus_parent_ann_pct": round(m_perf["ex_vs_parent_pct"] - m_perf["ex_vs_base_pct"], 2),
                        "total_ex_vs_base_cagr_pct": m_perf["ex_vs_base_pct"],
                        "total_ex_vs_parent_cagr_pct": m_perf["ex_vs_parent_pct"],
                        **dec_sum,
                        "mc_mean_ann_pct": mc_mu,
                        "mc_p95_ann_pct": mc_p95,
                        "mc_p_val": mc_p,
                    }
                )
                sec_df.insert(0, "strategy", mname)
                sec_df.insert(0, "base", base_lbl)
                sec_df.insert(0, "region", region)
                sec_attr_frames.append(sec_df)

                # 3. Factor Attribution (FF5+Mom AND MSCI Styles+AQR on monthly active returns `Strat - Base`)
                ms = nav_s.resample("ME").last().pct_change().dropna()
                mb = nav_b.resample("ME").last().pct_change().reindex(ms.index).dropna()
                act_m = (ms - mb).dropna()

                c_ff = act_m.index.intersection(ff_df.index)
                if len(c_ff) >= 60:
                    y_act = act_m.loc[c_ff].to_numpy(dtype=float)
                    X_ff = np.column_stack([np.ones(len(c_ff)), ff_df.loc[c_ff, ["MKT_RF", "SMB", "HML", "RMW", "CMA", "MOM"]].to_numpy(dtype=float)])
                    b_ff, t_ff, r2_ff = newey_west_ols(y_act, X_ff, lags=3)
                    factor_rows.append(
                        {
                            "region": region,
                            "base": base_lbl,
                            "strategy": mname,
                            "model": "FF5_Plus_Mom_Active",
                            "n_months": len(c_ff),
                            "alpha_ann_pct": round(float(b_ff[0]) * 1200.0, 2),
                            "alpha_t_nw": round(float(t_ff[0]), 2),
                            "r2": round(r2_ff, 3),
                            "b_mkt": round(float(b_ff[1]), 3),
                            "b_smb": round(float(b_ff[2]), 3),
                            "b_hml": round(float(b_ff[3]), 3),
                            "b_rmw": round(float(b_ff[4]), 3),
                            "b_cma": round(float(b_ff[5]), 3),
                            "b_mom": round(float(b_ff[6]), 3),
                        }
                    )

                c_st = act_m.index.intersection(style_df.index)
                if len(c_st) >= 60:
                    y_st = act_m.loc[c_st].to_numpy(dtype=float)
                    X_st = np.column_stack([np.ones(len(c_st)), style_df.loc[c_st, ["VAL_MINUS_GRO", "MINV_MINUS_MKT", "QUAL_MINUS_MKT", "MOM_MINUS_MKT", "AQR_BAB", "AQR_QMJ"]].to_numpy(dtype=float)])
                    b_st, t_st, r2_st = newey_west_ols(y_st, X_st, lags=3)
                    factor_rows.append(
                        {
                            "region": region,
                            "base": base_lbl,
                            "strategy": mname,
                            "model": "MSCI_Styles_AQR_Active",
                            "n_months": len(c_st),
                            "alpha_ann_pct": round(float(b_st[0]) * 1200.0, 2),
                            "alpha_t_nw": round(float(t_st[0]), 2),
                            "r2": round(r2_st, 3),
                            "b_mkt": round(float(b_st[1]), 3),  # VAL_MINUS_GRO
                            "b_smb": round(float(b_st[2]), 3),  # MINV_MINUS_MKT
                            "b_hml": round(float(b_st[3]), 3),  # QUAL_MINUS_MKT
                            "b_rmw": round(float(b_st[4]), 3),  # MOM_MINUS_MKT
                            "b_cma": round(float(b_st[5]), 3),  # AQR_BAB
                            "b_mom": round(float(b_st[6]), 3),  # AQR_QMJ
                        }
                    )

                # 4. 3 Quarterly Calendar Offsets + Staggered 1/3 Blend (Section 9.2)
                offset_navs = []
                offset_bases = []
                for mod_val, off_lbl in ((0, "Jan_Apr_Jul_Oct"), (1, "Feb_May_Aug_Nov"), (2, "Mar_Jun_Sep_Dec")):
                    sched_off = sched.copy()
                    sched_off["quarterly"] = pd.to_datetime(sched_off["decision"]).dt.month % 3 == mod_val
                    w_o, b_o, _ = _build_schedule_weights(
                        sched_off, sectors, danger_df, attract_df, None, cw, method_spec=mspec, quarterly=True, valid_dates=valid_dates
                    )
                    n_o, _ = _simulate_nav(tradable, w_o, fee_rate=0.001)
                    nb_o, _ = _simulate_nav(tradable, b_o, fee_rate=0.001)
                    mo = _nav_metrics(n_o, nb_o, parent_lvl)
                    offset_rows.append({"region": region, "base": base_lbl, "strategy": mname, "calendar_offset": off_lbl, **mo})
                    offset_navs.append(n_o.pct_change().fillna(0.0))
                    offset_bases.append(nb_o.pct_change().fillna(0.0))

                # Staggered 1/3 blend across all 3 quarterly grids
                common_st = offset_navs[0].index.intersection(offset_navs[1].index).intersection(offset_navs[2].index)
                r_stag = (offset_navs[0].loc[common_st] + offset_navs[1].loc[common_st] + offset_navs[2].loc[common_st]) / 3.0
                rb_stag = (offset_bases[0].loc[common_st] + offset_bases[1].loc[common_st] + offset_bases[2].loc[common_st]) / 3.0
                n_stag = (1.0 + r_stag).cumprod()
                nb_stag = (1.0 + rb_stag).cumprod()
                m_stag = _nav_metrics(n_stag, nb_stag, parent_lvl)
                offset_rows.append({"region": region, "base": base_lbl, "strategy": mname, "calendar_offset": "Staggered_3Grid_Blend", **m_stag})

                # 5. 7-Crisis Historical Performance Analysis (Section 10.1)
                for cname, cs, ce in CRISIS_WINDOWS:
                    ns_c = nav_s.loc[cs:ce]
                    nb_c = nav_b.loc[cs:ce]
                    np_c = parent_lvl.loc[cs:ce]
                    if len(ns_c) < 20:
                        continue
                    ret_s = float(ns_c.iloc[-1] / ns_c.iloc[0] - 1.0) * 100.0
                    ret_b = float(nb_c.iloc[-1] / nb_c.iloc[0] - 1.0) * 100.0
                    ret_p = float(np_c.iloc[-1] / np_c.iloc[0] - 1.0) * 100.0
                    dd_c = float((ns_c / ns_c.cummax() - 1.0).min()) * 100.0
                    dd_bc = float((nb_c / nb_c.cummax() - 1.0).min()) * 100.0
                    crisis_rows.append(
                        {
                            "region": region,
                            "base": base_lbl,
                            "strategy": mname,
                            "crisis": cname,
                            "strat_ret_pct": round(ret_s, 1),
                            "base_ret_pct": round(ret_b, 1),
                            "parent_ret_pct": round(ret_p, 1),
                            "active_vs_base_pct": round(ret_s - ret_b, 1),
                            "active_vs_parent_pct": round(ret_s - ret_p, 1),
                            "strat_dd_pct": round(dd_c, 1),
                            "base_dd_pct": round(dd_bc, 1),
                        }
                    )

                # Financials 2007-2010 & Tech/Energy 2022 timeline diagnostic (for B_Cond_th-0.5 CapW)
                if mname == "B_Cond_th-0.5" and base_lbl == "CapW_ExplQualC":
                    fin_col = [c for c in sectors if "FINANCIALS" in c][0]
                    tech_col = [c for c in sectors if "TECHNOLOGY" in c][0]
                    ene_col = [c for c in sectors if "ENERGY" in c][0]
                    for dt in w_df.index:
                        if (pd.Timestamp("2007-01-01") <= dt <= pd.Timestamp("2010-12-31")) or (pd.Timestamp("2021-10-01") <= dt <= pd.Timestamp("2023-12-31")):
                            gfc_fin_rows.append(
                                {
                                    "region": region,
                                    "exec_date": str(dt.date()),
                                    "fin_weight_pct": round(float(w_df.loc[dt, fin_col]) * 100.0, 1),
                                    "fin_base_pct": round(float(b_df.loc[dt, fin_col]) * 100.0, 1),
                                    "tech_weight_pct": round(float(w_df.loc[dt, tech_col]) * 100.0, 1),
                                    "tech_base_pct": round(float(b_df.loc[dt, tech_col]) * 100.0, 1),
                                    "energy_weight_pct": round(float(w_df.loc[dt, ene_col]) * 100.0, 1),
                                    "energy_base_pct": round(float(b_df.loc[dt, ene_col]) * 100.0, 1),
                                }
                            )

                # 6. Dependence & Robustness Stress Tests (Section 10.2)
                dep = compute_dependence_stress(nav_s, nav_b)
                stress_rows.append({"region": region, "base": base_lbl, "strategy": mname, "test": "Full_Baseline", "cagr_pct": m_perf["cagr_pct"], "ex_vs_base_pct": m_perf["ex_vs_base_pct"], "sharpe": m_perf["sharpe"], "ir_vs_base": m_perf["ir_vs_base"], "note": f"best_yr={dep['best_year']}, best_crisis={dep['best_crisis']}"})
                stress_rows.append({"region": region, "base": base_lbl, "strategy": mname, "test": "Drop_Best_Year", "cagr_pct": np.nan, "ex_vs_base_pct": dep["ex_without_best_year_pct"], "sharpe": np.nan, "ir_vs_base": np.nan, "note": f"dropped {dep['best_year']}"})
                stress_rows.append({"region": region, "base": base_lbl, "strategy": mname, "test": "Drop_Top3_Months", "cagr_pct": np.nan, "ex_vs_base_pct": dep["ex_without_top3_months_pct"], "sharpe": np.nan, "ir_vs_base": np.nan, "note": "dropped top 3 active months"})
                stress_rows.append({"region": region, "base": base_lbl, "strategy": mname, "test": "Drop_Best_Crisis", "cagr_pct": np.nan, "ex_vs_base_pct": dep["ex_without_best_crisis_pct"], "sharpe": np.nan, "ir_vs_base": np.nan, "note": f"dropped {dep['best_crisis']}"})

                # Neutralize Tech, Financials, Energy individually
                for key_lbl, key_substr in (("Neutralize_Technology", "TECHNOLOGY"), ("Neutralize_Financials", "FINANCIALS"), ("Neutralize_Energy", "ENERGY")):
                    t_col = [c for c in sectors if key_substr in c][0]
                    w_neut = neutralize_sector_weights(w_df, b_df, t_col)
                    n_neut, _ = _simulate_nav(tradable, w_neut, fee_rate=0.001)
                    mn = _nav_metrics(n_neut, nav_b, parent_lvl)
                    stress_rows.append({"region": region, "base": base_lbl, "strategy": mname, "test": key_lbl, "cagr_pct": mn["cagr_pct"], "ex_vs_base_pct": mn["ex_vs_base_pct"], "sharpe": mn["sharpe"], "ir_vs_base": mn["ir_vs_base"], "note": f"{t_col} locked at base weight"})

                # Execution lag stress (+1, +3, +5 trading days)
                for lag_d in (1, 3, 5):
                    n_lag, _ = _simulate_nav(tradable, w_df, fee_rate=0.001, extra_exec_lag=lag_d)
                    nb_lag, _ = _simulate_nav(tradable, b_df, fee_rate=0.001, extra_exec_lag=lag_d)
                    ml = _nav_metrics(n_lag, nb_lag, parent_lvl)
                    stress_rows.append({"region": region, "base": base_lbl, "strategy": mname, "test": f"Exec_Lag_+{lag_d}d", "cagr_pct": ml["cagr_pct"], "ex_vs_base_pct": ml["ex_vs_base_pct"], "sharpe": ml["sharpe"], "ir_vs_base": ml["ir_vs_base"], "note": f"+{lag_d} sessions execution delay"})

                # Parameter perturbation around B_Cond_th-0.5 (theta in {-0.7, -0.6, -0.4, -0.3})
                if mname == "B_Cond_th-0.5":
                    for th_p in (-0.7, -0.6, -0.4, -0.3):
                        w_p, b_p, _ = _build_schedule_weights(
                            sched, sectors, danger_df, attract_df, None, cw, method_spec=("B", th_p), quarterly=True, valid_dates=valid_dates
                        )
                        n_p, _ = _simulate_nav(tradable, w_p, fee_rate=0.001)
                        mp = _nav_metrics(n_p, nav_b, parent_lvl)
                        stress_rows.append({"region": region, "base": base_lbl, "strategy": mname, "test": f"Perturb_theta_{th_p}", "cagr_pct": mp["cagr_pct"], "ex_vs_base_pct": mp["ex_vs_base_pct"], "sharpe": mp["sharpe"], "ir_vs_base": mp["ir_vs_base"], "note": f"theta={th_p}"})

    df_bench = pd.DataFrame(bench_rows)
    df_off = pd.DataFrame(offset_rows)
    df_dec = pd.DataFrame(decomp_rows)
    df_sec = pd.concat(sec_attr_frames, ignore_index=True)
    df_fac = pd.DataFrame(factor_rows)
    df_cri = pd.DataFrame(crisis_rows)
    df_gfc = pd.DataFrame(gfc_fin_rows)
    df_str = pd.DataFrame(stress_rows)

    df_bench.to_csv(out_dir / "benchmarks_and_mc_comparison.csv", index=False)
    df_off.to_csv(out_dir / "quarterly_calendar_offsets.csv", index=False)
    df_dec.to_csv(out_dir / "active_decomposition.csv", index=False)
    df_sec.to_csv(out_dir / "sector_attribution.csv", index=False)
    df_fac.to_csv(out_dir / "factor_attribution_ff_msci.csv", index=False)
    df_cri.to_csv(out_dir / "crisis_performance.csv", index=False)
    df_gfc.to_csv(out_dir / "gfc_and_2022_weights_timeline.csv", index=False)
    df_str.to_csv(out_dir / "dependence_and_robustness_stress.csv", index=False)

    print("=== LOT 10 COMPLETE ===")
    print("\n--- FINALISTS VS BENCHMARKS & MONTE CARLO ---")
    print(df_bench[df_bench["strategy"].isin(["MSCI_Parent", "MSCI_MinVol", "MSCI_Quality", "MSCI_Momentum", "Ref_Simple_Mom12_1_Bot3", "B_Cond_th-0.5", "F_Dual_Cond_lam0.5", "A_Bot3"])][
        ["region", "base", "strategy", "cagr_pct", "ex_vs_base_pct", "sharpe", "max_dd_pct", "ir_vs_base", "mc_p_val", "pct_winning_years", "pct_roll5y_winning"]
    ].to_string(index=False))
    print("\n--- 3 QUARTERLY CALENDAR OFFSETS + STAGGERED BLEND (EW QUAL A) ---")
    print(df_off[df_off["base"] == "EW_QualA"][["region", "strategy", "calendar_offset", "cagr_pct", "ex_vs_base_pct", "sharpe", "ir_vs_base"]].to_string(index=False))
    print("\n--- FACTOR ATTRIBUTION (FF5+MOM & MSCI STYLES/AQR ALPHA ON ACTIVE RETURN) ---")
    print(df_fac[df_fac["strategy"].isin(["B_Cond_th-0.5", "F_Dual_Cond_lam0.5", "A_Bot3"])][
        ["region", "base", "strategy", "model", "alpha_ann_pct", "alpha_t_nw", "r2", "b_mkt", "b_hml", "b_mom"]
    ].to_string(index=False))
    print("\n--- DEPENDENCE & EXECUTION LAG STRESS (B_Cond_th-0.5 & A_Bot3, EW QUAL A) ---")
    print(df_str[(df_str["base"] == "EW_QualA") & (df_str["strategy"].isin(["B_Cond_th-0.5", "A_Bot3"]))][
        ["region", "strategy", "test", "ex_vs_base_pct", "ir_vs_base", "note"]
    ].to_string(index=False))


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else (LOT10_DIR / "results")
    run_lot10(target)
