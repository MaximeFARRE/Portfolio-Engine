"""Lot 9: Systematic Comparison of Unbounded Sector Weighting Methods (Methods A–F).

Uses the exact frozen monthly composite score panels exported by Lot 8:
  - Danger / primary ranking score: `M3_Rmom_Intl_Macro`
  - Attractiveness score (Method F Stage 2): `Score_Attractiveness`
  - Calibrated Bottom-3 probability (Method E, 2008–2026): `M6_Prob_Bot3`

Strictly enforces ONLY `w_i >= 0` and `sum(w_i) = 1` (zero caps, zero floors, zero active limits).
All portfolio simulations run through Portfolio Engine's native `run_backtest`.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
LOT1_DIR = ROOT / "docs/recherche/secteurs/lot1"
LOT3_DIR = ROOT / "docs/recherche/secteurs/lot3"
LOT4_DIR = ROOT / "docs/recherche/secteurs/lot4"
LOT8_PANELS = ROOT / "docs/recherche/secteurs/lot8/results/panels"
LOT9_DIR = Path(__file__).resolve().parent
for _p in (ROOT / "src", LOT1_DIR, LOT3_DIR, LOT4_DIR, LOT9_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from portfolio_engine.strategy_lab.analytics import analyze  # noqa: E402
from portfolio_engine.strategy_lab.backtest import _simulate  # noqa: E402
from run_lot3 import _estimate_exploratory_cap_weights, _load_lot1_region  # noqa: E402
from run_lot4 import _load_11_sector_region  # noqa: E402
from weighting_lot9 import (  # noqa: E402
    compute_portfolio_behavior_metrics,
    weight_method_a_bottom_k,
    weight_method_b_conditional,
    weight_method_c_linear,
    weight_method_d_exp_conditional,
    weight_method_e_probabilistic,
    weight_method_f_dual_decision,
)


def _read_panel(filename: str) -> pd.DataFrame:
    df = pd.read_csv(LOT8_PANELS / filename, index_col=0, parse_dates=True)
    df.index = pd.DatetimeIndex(df.index)
    return df.astype(float)


def _run_weighted_backtest(
    tradable: pd.DataFrame,
    sched: pd.DataFrame,
    weights_by_exec: pd.DataFrame,
    base_weights_by_exec: pd.DataFrame,
    *,
    currency: str,
    fee_rate: float,
    fallbacks: int,
) -> dict[str, float | int | str]:
    del sched, currency
    sectors = list(tradable.columns[:-1])
    parent_col = tradable.columns[-1]
    start_exec = weights_by_exec.index[0]
    px = tradable.loc[start_exec:, sectors]
    par = tradable.loc[start_exec:, parent_col]

    def _to_engine_decisions(wdf: pd.DataFrame) -> tuple[dict[str, float], dict[str, dict[str, float]]]:
        init_w = {s: float(wdf.iloc[0][s]) for s in sectors}
        decs: dict[str, dict[str, float]] = {}
        for exec_ts in wdf.index[1:]:
            pos = int(px.index.searchsorted(exec_ts, side="left"))
            if pos <= 0 or pos >= len(px):
                continue
            eng_day = px.index[pos - 1].date().isoformat()
            decs[eng_day] = {s: float(wdf.loc[exec_ts, s]) for s in sectors}
        return init_w, decs

    init_s, dec_s = _to_engine_decisions(weights_by_exec)
    init_b, dec_b = _to_engine_decisions(base_weights_by_exec)

    bt_s = _simulate(px, init_s, decisions=dec_s, fee_rate=fee_rate, benchmark=par)
    bt_b = _simulate(px, init_b, decisions=dec_b, fee_rate=fee_rate, benchmark=par)
    m_s = analyze(bt_s, risk_free=0.0, annualization=252).metrics
    m_b = analyze(bt_b, risk_free=0.0, annualization=252).metrics

    r_s = bt_s.nav.pct_change().dropna()
    r_b = bt_b.nav.pct_change().reindex(r_s.index).dropna()
    r_p = par.pct_change().reindex(r_s.index).dropna()

    cagr_s = float(m_s["cagr"]) * 100.0
    cagr_b = float(m_b["cagr"]) * 100.0
    n_yrs = max(len(r_p) / 252.0, 1e-6)
    cagr_p = float((par.iloc[-1] / par.iloc[0]) ** (1.0 / n_yrs) - 1.0) * 100.0

    vol_s = float(m_s["volatility"]) * 100.0
    sortino_s = float(m_s["sortino"])
    max_dd_s = float(m_s["max_drawdown"]) * 100.0
    calmar_s = float(cagr_s / abs(max_dd_s)) if abs(max_dd_s) > 1e-6 else float("nan")

    diff_b = (r_s - r_b).dropna()
    diff_p = (r_s - r_p).dropna()
    te_b = float(diff_b.std(ddof=1) * math.sqrt(252.0)) * 100.0
    te_p = float(diff_p.std(ddof=1) * math.sqrt(252.0)) * 100.0
    ir_b = float((diff_b.mean() * 252.0) / (diff_b.std(ddof=1) * math.sqrt(252.0))) if float(diff_b.std(ddof=1)) > 1e-12 else 0.0
    ir_p = float((diff_p.mean() * 252.0) / (diff_p.std(ddof=1) * math.sqrt(252.0))) if float(diff_p.std(ddof=1)) > 1e-12 else 0.0

    beh = compute_portfolio_behavior_metrics(weights_by_exec, base_weights_by_exec, fallbacks)
    return {
        "start_exec": str(start_exec.date()),
        "end_date": str(px.index[-1].date()),
        "cagr_pct": round(cagr_s, 2),
        "base_cagr_pct": round(cagr_b, 2),
        "parent_cagr_pct": round(cagr_p, 2),
        "ex_vs_base_pct": round(cagr_s - cagr_b, 2),
        "ex_vs_parent_pct": round(cagr_s - cagr_p, 2),
        "vol_pct": round(vol_s, 2),
        "sharpe": round(float(m_s["sharpe"]), 2),
        "base_sharpe": round(float(m_b["sharpe"]), 2),
        "sortino": round(sortino_s, 2),
        "max_dd_pct": round(max_dd_s, 1),
        "base_max_dd_pct": round(float(m_b["max_drawdown"]) * 100.0, 1),
        "calmar": round(calmar_s, 2),
        "te_vs_base_pct": round(te_b, 2),
        "te_vs_parent_pct": round(te_p, 2),
        "ir_vs_base": round(ir_b, 2),
        "ir_vs_parent": round(ir_p, 2),
        "turnover_pct": round(float(m_s["turnover"]) / n_yrs * 100.0, 1),
        **beh,
    }


def _build_schedule_weights(
    sched: pd.DataFrame,
    sectors: list[str],
    danger_df: pd.DataFrame,
    attract_df: pd.DataFrame,
    prob_df: pd.DataFrame | None,
    cap_w: pd.DataFrame | None,
    *,
    method_spec: tuple,
    quarterly: bool,
    valid_dates: pd.DatetimeIndex,
) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """Generate execution-date weight DataFrames for strategy and base benchmark."""
    kind = method_spec[0]
    w_rows: dict[pd.Timestamp, np.ndarray] = {}
    b_rows: dict[pd.Timestamp, np.ndarray] = {}
    fallbacks = 0
    n_sec = len(sectors)

    for _, row in sched.iterrows():
        dec_ts = pd.Timestamp(row["decision"])
        exec_ts = pd.Timestamp(row["execution"])
        if quarterly and not bool(row["quarterly"]):
            continue
        if dec_ts not in valid_dates:
            continue

        if cap_w is not None and dec_ts in cap_w.index:
            b = cap_w.loc[dec_ts, sectors].to_numpy(dtype=float)
            b = np.where(np.isfinite(b) & (b > 0.0), b, 0.0)
            b = b / float(b.sum()) if float(b.sum()) > 1e-12 else np.full(n_sec, 1.0 / n_sec)
        else:
            b = np.full(n_sec, 1.0 / n_sec, dtype=float)

        d_sc = danger_df.loc[dec_ts, sectors].to_numpy(dtype=float)
        a_sc = attract_df.loc[dec_ts, sectors].to_numpy(dtype=float)

        if kind == "A":
            w, fb = weight_method_a_bottom_k(b, d_sc, k_exclude=int(method_spec[1]))
        elif kind == "B":
            w, fb = weight_method_b_conditional(b, d_sc, theta=float(method_spec[1]))
        elif kind == "C":
            w, fb = weight_method_c_linear(b, d_sc, lam=float(method_spec[1]))
        elif kind == "D":
            w, fb = weight_method_d_exp_conditional(b, d_sc, theta=float(method_spec[1]), lam=float(method_spec[2]))
        elif kind == "E":
            if prob_df is None:
                raise ValueError("Method E requires probability DataFrame")
            p_sc = prob_df.loc[dec_ts, sectors].to_numpy(dtype=float)
            w, fb = weight_method_e_probabilistic(b, p_sc, gamma=float(method_spec[1]), p_max=float(method_spec[2]))
        elif kind == "F":
            w, fb = weight_method_f_dual_decision(
                b,
                d_sc,
                a_sc,
                mode=str(method_spec[1]),
                theta=float(method_spec[2]),
                k_exclude=int(method_spec[3]),
                lam=float(method_spec[4]),
            )
        else:
            raise ValueError(f"Unknown method kind: {kind}")

        if fb:
            fallbacks += 1
        w_rows[exec_ts] = w
        b_rows[exec_ts] = b

    w_df = pd.DataFrame.from_dict(w_rows, orient="index", columns=sectors)
    b_df = pd.DataFrame.from_dict(b_rows, orient="index", columns=sectors)
    return w_df, b_df, fallbacks


MAIN_METHODS: list[tuple[str, str, tuple]] = [
    ("A_Bot1", "A — Exclusion Bottom K", ("A", 1)),
    ("A_Bot2", "A — Exclusion Bottom K", ("A", 2)),
    ("A_Bot3", "A — Exclusion Bottom K", ("A", 3)),
    ("A_Bot4", "A — Exclusion Bottom K", ("A", 4)),
    ("B_Cond_th-1.0", "B — Exclusion conditionnelle", ("B", -1.0)),
    ("B_Cond_th-0.5", "B — Exclusion conditionnelle", ("B", -0.5)),
    ("B_Cond_th0.0", "B — Exclusion conditionnelle", ("B", 0.0)),
    ("C_Lin_lam0.5", "C — Linéaire continue", ("C", 0.5)),
    ("C_Lin_lam1.0", "C — Linéaire continue", ("C", 1.0)),
    ("C_Lin_lam1.5", "C — Linéaire continue", ("C", 1.5)),
    ("D_Exp_th-0.5_lam0.5", "D — Exponentielle + excl.", ("D", -0.5, 0.5)),
    ("D_Exp_th-0.5_lam1.0", "D — Exponentielle + excl.", ("D", -0.5, 1.0)),
    ("D_Exp_th-0.5_lam1.5", "D — Exponentielle + excl.", ("D", -0.5, 1.5)),
    ("F_Dual_Cond_lam0.5", "F — Double décision (D+A)", ("F", "conditional", -0.5, 0, 0.5)),
    ("F_Dual_Cond_lam1.0", "F — Double décision (D+A)", ("F", "conditional", -0.5, 0, 1.0)),
    ("F_Dual_Bot3_lam0.5", "F — Double décision (D+A)", ("F", "bottom_k", 0.0, 3, 0.5)),
    ("F_Dual_Bot3_lam1.0", "F — Double décision (D+A)", ("F", "bottom_k", 0.0, 3, 1.0)),
]

PROB_WINDOW_METHODS: list[tuple[str, str, tuple]] = [
    ("A_Bot3_2008", "A — Réf. 2008–2026", ("A", 3)),
    ("B_Cond_th-0.5_2008", "B — Réf. 2008–2026", ("B", -0.5)),
    ("F_Dual_Cond_lam0.5_2008", "F — Réf. 2008–2026", ("F", "conditional", -0.5, 0, 0.5)),
    ("E_Prob_g2_p35", "E — Probabiliste (M6)", ("E", 2.0, 0.35)),
    ("E_Prob_g4_p35", "E — Probabiliste (M6)", ("E", 4.0, 0.35)),
    ("E_Prob_g2_p40", "E — Probabiliste (M6)", ("E", 2.0, 0.40)),
]


def run_lot9(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    weights_dir = out_dir / "weights"
    weights_dir.mkdir(parents=True, exist_ok=True)

    main_rows = []
    prob_rows = []
    ablation_rows = []
    freq_fee_rows = []
    capw_meta_all = {}

    # Step 1: 10-sector full comparison (US & EU, EW Qual A + CapW Qual C, Q 10 bps primary)
    for region, ccy in (("US", "USD"), ("EU", "EUR")):
        _, tradable, sched = _load_lot1_region(region)
        sectors = list(tradable.columns[:-1])
        cap_w, r2_oos, te_oos = _estimate_exploratory_cap_weights(tradable, sched)
        capw_meta_all[region] = {"r2_oos": round(r2_oos, 5), "te_oos_pct": round(te_oos, 2)}

        danger_df = _read_panel(f"{region}_M3_Rmom_Intl_Macro.csv")
        attract_df = _read_panel(f"{region}_Score_Attractiveness.csv")
        prob_df = _read_panel(f"{region}_M6_Prob_Bot3.csv")

        valid_main = danger_df.dropna().index.intersection(attract_df.dropna().index)
        valid_prob = valid_main.intersection(prob_df.dropna().index)

        # 1A. All 17 main unbounded methods (Methods A, B, C, D, F) — Quarterly 10 bps, EW & CapW
        for base_lbl, cw in (("EW_QualA", None), ("CapW_ExplQualC", cap_w)):
            for mname, mfam, mspec in MAIN_METHODS:
                w_df, b_df, fb = _build_schedule_weights(
                    sched, sectors, danger_df, attract_df, None, cw, method_spec=mspec, quarterly=True, valid_dates=valid_main
                )
                res = _run_weighted_backtest(tradable, sched, w_df, b_df, currency=ccy, fee_rate=0.001, fallbacks=fb)
                main_rows.append({"region": region, "base": base_lbl, "method": mname, "family": mfam, "freq": "Q", "fee_bps": 10, **res})

                # Export monthly/quarterly weights of top representative methods for Lot 10 attribution & crisis audit!
                if mname in ("A_Bot3", "B_Cond_th-0.5", "C_Lin_lam1.0", "D_Exp_th-0.5_lam1.0", "F_Dual_Cond_lam0.5", "F_Dual_Bot3_lam0.5", "F_Dual_Bot3_lam1.0"):
                    w_df.to_csv(weights_dir / f"{region}_{base_lbl}_{mname}_Q.csv")

            # 1B. Method E (Probabilistic, 2008–2026) vs A/B/F on exact same window
            for mname, mfam, mspec in PROB_WINDOW_METHODS:
                w_df, b_df, fb = _build_schedule_weights(
                    sched, sectors, danger_df, attract_df, prob_df, cw, method_spec=mspec, quarterly=True, valid_dates=valid_prob
                )
                res = _run_weighted_backtest(tradable, sched, w_df, b_df, currency=ccy, fee_rate=0.001, fallbacks=fb)
                prob_rows.append({"region": region, "base": base_lbl, "method": mname, "family": mfam, "freq": "Q", "fee_bps": 10, **res})

            # 1C. Stage 2 Ablation of Method F: holding Stage 1 fixed (Conditional -0.5 or Bot3), vary lambda in {0, 0.25, 0.5, 1.0, 1.5}
            for mode_lbl, mode_arg, th_arg, k_arg in (("Cond_th-0.5", "conditional", -0.5, 0), ("Bot3", "bottom_k", 0.0, 3)):
                for lam in (0.0, 0.25, 0.5, 1.0, 1.5):
                    w_df, b_df, fb = _build_schedule_weights(
                        sched,
                        sectors,
                        danger_df,
                        attract_df,
                        None,
                        cw,
                        method_spec=("F", mode_arg, th_arg, k_arg, lam),
                        quarterly=True,
                        valid_dates=valid_main,
                    )
                    res = _run_weighted_backtest(tradable, sched, w_df, b_df, currency=ccy, fee_rate=0.001, fallbacks=fb)
                    ablation_rows.append({"region": region, "base": base_lbl, "stage1": mode_lbl, "lambda_stage2": lam, **res})

        # 1D. Frequency (M vs Q) and Fee Stress (0, 10, 25, 50 bps) on 5 flagship methods (EW Qual A + CapW Qual C)
        flagships = [
            ("A_Bot3", ("A", 3)),
            ("B_Cond_th-0.5", ("B", -0.5)),
            ("C_Lin_lam1.0", ("C", 1.0)),
            ("F_Dual_Cond_lam0.5", ("F", "conditional", -0.5, 0, 0.5)),
            ("F_Dual_Bot3_lam0.5", ("F", "bottom_k", 0.0, 3, 0.5)),
        ]
        for base_lbl, cw in (("EW_QualA", None), ("CapW_ExplQualC", cap_w)):
            for mname, mspec in flagships:
                for qtr, flbl in ((False, "M"), (True, "Q")):
                    w_df, b_df, fb = _build_schedule_weights(
                        sched, sectors, danger_df, attract_df, None, cw, method_spec=mspec, quarterly=qtr, valid_dates=valid_main
                    )
                    for bps in (0, 10, 25, 50):
                        res = _run_weighted_backtest(tradable, sched, w_df, b_df, currency=ccy, fee_rate=bps / 10_000.0, fallbacks=fb)
                        freq_fee_rows.append({"region": region, "base": base_lbl, "method": mname, "freq": flbl, "fee_bps": bps, **res})

    df_main = pd.DataFrame(main_rows)
    df_prob = pd.DataFrame(prob_rows)
    df_abl = pd.DataFrame(ablation_rows)
    df_ff = pd.DataFrame(freq_fee_rows)

    df_main.to_csv(out_dir / "methods_A_to_F_10sec_Q10bps.csv", index=False)
    df_prob.to_csv(out_dir / "method_E_probabilistic_2008_2026.csv", index=False)
    df_abl.to_csv(out_dir / "method_F_stage2_ablation.csv", index=False)
    df_ff.to_csv(out_dir / "flagships_freq_and_fee_stress.csv", index=False)

    # Step 2: 11-sector post-2016 sensitivity (with Real Estate, EW Qual A, Q 10 bps)
    s11_rows = []
    for region, ccy in (("US", "USD"), ("EU", "EUR")):
        trad11, sched11 = _load_11_sector_region(region)
        secs11 = list(trad11.columns[:-1])
        d11 = _read_panel(f"{region}11_M3_Rmom_Intl_Macro.csv")
        a11 = _read_panel(f"{region}11_Score_Attractiveness.csv")
        v11 = d11.dropna().index.intersection(a11.dropna().index)
        for mname, mfam, mspec in [
            ("A_Bot3", "A", ("A", 3)),
            ("B_Cond_th-0.5", "B", ("B", -0.5)),
            ("C_Lin_lam1.0", "C", ("C", 1.0)),
            ("D_Exp_th-0.5_lam0.5", "D", ("D", -0.5, 0.5)),
            ("F_Dual_Cond_lam0.5", "F", ("F", "conditional", -0.5, 0, 0.5)),
            ("F_Dual_Cond_lam1.0", "F", ("F", "conditional", -0.5, 0, 1.0)),
            ("F_Dual_Bot3_lam0.5", "F", ("F", "bottom_k", 0.0, 3, 0.5)),
            ("F_Dual_Bot3_lam1.0", "F", ("F", "bottom_k", 0.0, 3, 1.0)),
        ]:
            w_df, b_df, fb = _build_schedule_weights(
                sched11, secs11, d11, a11, None, None, method_spec=mspec, quarterly=True, valid_dates=v11
            )
            res = _run_weighted_backtest(trad11, sched11, w_df, b_df, currency=ccy, fee_rate=0.001, fallbacks=fb)
            s11_rows.append({"region": region, "base": "EW11_QualA", "method": mname, "family": mfam, **res})
    df_s11 = pd.DataFrame(s11_rows)
    df_s11.to_csv(out_dir / "universe_11_backtests_Q10bps.csv", index=False)

    (out_dir / "meta.json").write_text(json.dumps({"capw": capw_meta_all}, indent=2) + "\n")

    print("=== LOT 9 COMPLETE ===")
    cols = [
        "region", "base", "method", "cagr_pct", "ex_vs_base_pct", "ex_vs_parent_pct",
        "sharpe", "max_dd_pct", "ir_vs_base", "turnover_pct", "avg_held", "max_weight_pct", "avg_eff_n",
    ]
    print("\n--- METHODS A TO F (EW QUAL A, QUARTERLY 10 BPS, 2004-2026) ---")
    print(df_main[df_main["base"] == "EW_QualA"][cols].to_string(index=False))
    print("\n--- METHODS A TO F (CAPW EXPLORATORY QUAL C, QUARTERLY 10 BPS, 2004-2026) ---")
    print(df_main[df_main["base"] == "CapW_ExplQualC"][cols].to_string(index=False))
    print("\n--- METHOD F STAGE 2 ABLATION (LAMBDA = 0 PROPORTIONAL VS ACTIVE TILTING) ---")
    print(df_abl[["region", "base", "stage1", "lambda_stage2", "cagr_pct", "ex_vs_base_pct", "sharpe", "max_dd_pct", "ir_vs_base", "max_weight_pct", "avg_eff_n", "turnover_pct"]].to_string(index=False))
    print("\n--- METHOD E PROBABILISTIC VS REFS (2008-2026, EW QUAL A, Q 10 BPS) ---")
    print(df_prob[df_prob["base"] == "EW_QualA"][cols].to_string(index=False))
    print("\n--- 11-SECTOR POST-2016 BACKTESTS (EW11 QUAL A, Q 10 BPS) ---")
    print(df_s11[["region", "method", "cagr_pct", "ex_vs_base_pct", "ex_vs_parent_pct", "sharpe", "max_dd_pct", "ir_vs_base", "max_weight_pct", "avg_eff_n"]].to_string(index=False))


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else (LOT9_DIR / "results")
    run_lot9(target)
