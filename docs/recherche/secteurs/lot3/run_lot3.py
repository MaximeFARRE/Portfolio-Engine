"""Reproducible Lot 3 runner: Relative Momentum, Residual Momentum, and Trend Degradation (USA & Europe).

Builds directly on Lot 1's validated ten-sector panels and calendars. Every signal uses ONLY
observations on or before `cutoff`, and every forward return is measured strictly from `execution[t]`
to `execution[t + h]` with incomplete future horizons excluded.
"""

from __future__ import annotations

import json
from pathlib import Path
from runpy import run_path
import sys

import numpy as np
import pandas as pd
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parents[4]
LOT1_DIR = ROOT / "docs/recherche/secteurs/lot1"
LOT3_DIR = Path(__file__).resolve().parent
if str(LOT3_DIR) not in sys.path:
    sys.path.insert(0, str(LOT3_DIR))

from portfolio_engine import data  # noqa: E402
from portfolio_engine.strategy_lab.analytics import analyze  # noqa: E402
from portfolio_engine.terminal.indicators import resolve_indicator  # noqa: E402
from signals import SIGNAL_FAMILIES, compute_all_lot3_signals  # noqa: E402
from stats_lab import (  # noqa: E402
    block_bootstrap_ci,
    evaluate_by_sector,
    evaluate_quadrants,
    evaluate_signal,
)

HORIZONS = (1, 3, 6, 12)
SUBPERIODS = (
    ("2002-2015_pre_GICS2016", "2001-12-31", "2015-12-31"),
    ("2016-2020_GICS16_18", "2016-01-01", "2020-12-31"),
    ("2021-2026_post_2021", "2021-01-01", "2026-11-30"),
)


def _load_lot1_region(region: str):
    """Load Lot 1 validated panel and calendar, verifying SHA-256 fingerprint."""
    lot1 = run_path(str(LOT1_DIR / "audit.py"))
    start, end = lot1["START"], lot1["END"]
    inputs = lot1["panel"](region)
    expected_panels = json.loads((LOT1_DIR / "results/panels.json").read_text())
    actual_hash = inputs.provenance(start, end)["input_hash_sha256"]
    if actual_hash != expected_panels[region]["hash"]:
        raise ValueError(f"Lot 1 panel hash mismatch for {region}: {actual_hash} != {expected_panels[region]['hash']}")

    proxy = expected_panels[region]["calendar_proxy"]
    reference = data.get(proxy, start=start, end=end).dropna().index
    tradable = inputs.levels.loc[inputs.levels.index.intersection(reference)].sort_index()
    sched = lot1["schedule"](inputs.levels.index, reference)
    return inputs, tradable, sched


def _build_factor_returns(region: str, tradable: pd.DataFrame) -> pd.DataFrame:
    """Build daily factor return panel aligned on tradable sessions for residual momentum."""
    idx = tradable.index
    parent_ret = tradable.iloc[:, -1].pct_change(fill_method=None)

    if region == "US":
        val_sid, gro_sid, rate_id = "MSCI_USA_VALUE_NET_USD", "MSCI_USA_GROWTH_NET_USD", "us_10y"
    else:
        val_sid, gro_sid, rate_id = "MSCI_EUROPE_VALUE_NET_EUR", "MSCI_EUROPE_GROWTH_NET_EUR", "bund_10y"

    val_s = data.get(val_sid).reindex(idx).pct_change(fill_method=None)
    gro_s = data.get(gro_sid).reindex(idx).pct_change(fill_method=None)
    style_vg = val_s - gro_s

    rate_raw = resolve_indicator(rate_id).values.dropna()
    rate_aligned = rate_raw.reindex(idx.union(rate_raw.index)).sort_index().ffill().reindex(idx)
    d_rate = rate_aligned.diff()

    oil_raw = resolve_indicator("brent_usd").values.dropna()
    oil_aligned = oil_raw.reindex(idx.union(oil_raw.index)).sort_index().ffill().reindex(idx)
    oil_ret = oil_aligned.pct_change(fill_method=None)

    return pd.DataFrame(
        {"mkt": parent_ret, "d_rate": d_rate, "style_vg": style_vg, "oil": oil_ret},
        index=idx,
    )


def _forward_returns(
    tradable: pd.DataFrame,
    sched: pd.DataFrame,
    horizon_months: int,
) -> tuple[pd.DataFrame, pd.Series]:
    """Exact forward total returns from execution[t] to execution[t + h], dropping incomplete horizons."""
    sectors = list(tradable.columns[:-1])
    parent_col = tradable.columns[-1]
    exec_dates = [pd.Timestamp(d) for d in sched["execution"]]
    dec_dates = [pd.Timestamp(d) for d in sched["decision"]]

    sec_rows: dict[pd.Timestamp, pd.Series] = {}
    par_rows: dict[pd.Timestamp, float] = {}
    for i in range(len(exec_dates) - horizon_months):
        e0 = exec_dates[i]
        e1 = exec_dates[i + horizon_months]
        dec_ts = dec_dates[i]
        sec_rows[dec_ts] = tradable.loc[e1, sectors] / tradable.loc[e0, sectors] - 1.0
        par_rows[dec_ts] = float(tradable.loc[e1, parent_col] / tradable.loc[e0, parent_col] - 1.0)
    return pd.DataFrame.from_dict(sec_rows, orient="index")[sectors], pd.Series(par_rows, dtype=float)


def _estimate_exploratory_cap_weights(
    tradable: pd.DataFrame,
    sched: pd.DataFrame,
    *,
    window: int = 126,
) -> tuple[pd.DataFrame, float, float]:
    """Exploratory Quality-C causal Sharpe RBSA cap-weights vs native parent benchmark (strictly <= cutoff)."""
    sectors = list(tradable.columns[:-1])
    sec_rets = tradable[sectors].pct_change(fill_method=None)
    par_rets = tradable.iloc[:, -1].pct_change(fill_method=None)
    idx = tradable.index

    w_prev = np.full(len(sectors), 1.0 / len(sectors))
    bounds = [(0.0, 1.0)] * len(sectors)
    cons = {"type": "eq", "fun": lambda w: np.sum(w) - 1.0}
    w_rows: dict[pd.Timestamp, np.ndarray] = {}

    for cut_d, dec_d in zip(sched["cutoff"], sched["decision"]):
        pos = int(idx.searchsorted(pd.Timestamp(cut_d), side="right")) - 1
        start_i = max(1, pos - window + 1)
        X = sec_rets.iloc[start_i : pos + 1].to_numpy(dtype=float)
        y = par_rets.iloc[start_i : pos + 1].to_numpy(dtype=float)
        mask = np.isfinite(X).all(axis=1) & np.isfinite(y)
        X, y = X[mask], y[mask]
        if len(y) < 40:
            w_rows[pd.Timestamp(dec_d)] = w_prev.copy()
            continue

        def obj(w, _x=X, _y=y, _wp=w_prev):
            diff = _x @ w - _y
            return float(diff @ diff) + 1e-6 * float(np.sum((w - _wp) ** 2))

        def grad(w, _x=X, _y=y, _wp=w_prev):
            diff = _x @ w - _y
            return 2.0 * (_x.T @ diff) + 2e-6 * (w - _wp)

        res = minimize(obj, w_prev, jac=grad, method="SLSQP", bounds=bounds, constraints=cons, options={"ftol": 1e-12})
        w_est = np.clip(res.x, 0.0, 1.0)
        w_est = w_est / w_est.sum()
        w_prev = w_est
        w_rows[pd.Timestamp(dec_d)] = w_est

    w_df = pd.DataFrame.from_dict(w_rows, orient="index", columns=sectors)
    # Strictly out-of-sample verification (apply weights after execution date)
    exec_map = {pd.Timestamp(d): pd.Timestamp(e) for d, e in zip(sched["decision"], sched["execution"])}
    w_exec = w_df.rename(index=exec_map).reindex(idx).ffill().shift(1).dropna()
    common = w_exec.index.intersection(par_rets.dropna().index)
    recon = (sec_rets.loc[common] * w_exec.loc[common]).sum(axis=1)
    actual = par_rets.loc[common]
    r2 = float(np.corrcoef(recon, actual)[0, 1] ** 2)
    te = float((recon - actual).std(ddof=1) * np.sqrt(252.0) * 100.0)
    return w_df, r2, te


def _backtest_bottom3_exclusion(
    tradable: pd.DataFrame,
    sched: pd.DataFrame,
    scores_df: pd.DataFrame,
    *,
    currency: str,
    quarterly: bool,
    fee_rate: float,
    cap_weights: pd.DataFrame | None = None,
) -> dict[str, float]:
    """Run Portfolio Engine's exact backtest kernel on tradable sessions for Bottom-3 exclusion."""
    from portfolio_engine.strategy_lab.backtest import _simulate

    sectors = list(tradable.columns[:-1])
    prices = tradable[sectors]
    parent = tradable.iloc[:, -1]

    # Map decision dates -> engine decision dates (session immediately preceding execution in `prices.index`)
    # Because `_simulate` executes decision at `day` on `prices.index[searchsorted(day, 'right')]`!
    idx = prices.index
    valid_dec_dates = scores_df.dropna().index
    sub_sched = sched[pd.to_datetime(sched["decision"]).isin(valid_dec_dates)].copy()
    if quarterly:
        sub_sched = sub_sched[sub_sched["quarterly"]].copy()
    if len(sub_sched) < 8:
        return {}

    first_exec = pd.Timestamp(sub_sched["execution"].iloc[0])
    last_date = idx[-1]
    sub_prices = prices.loc[first_exec:last_date]
    sub_parent = parent.loc[first_exec:last_date]

    def _target_weights(dec_ts: pd.Timestamp) -> dict[str, float]:
        sc = scores_df.loc[dec_ts]
        kept = sc.sort_values(kind="mergesort").index[3:]
        if cap_weights is None:
            return {s: (1.0 / len(kept) if s in kept else 0.0) for s in sectors}
        bw = cap_weights.loc[dec_ts]
        raw = bw.where(bw.index.isin(kept), 0.0)
        tot = float(raw.sum())
        return {s: float(raw[s] / tot) if tot > 0 else float(bw[s]) for s in sectors}

    first_dec_ts = pd.Timestamp(sub_sched["decision"].iloc[0])
    init_w = _target_weights(first_dec_ts)
    decisions: dict[str, dict[str, float]] = {}
    for _, row in sub_sched.iloc[1:].iterrows():
        exec_ts = pd.Timestamp(row["execution"])
        pos = int(sub_prices.index.searchsorted(exec_ts, side="left"))
        if pos <= 0 or pos >= len(sub_prices):
            continue
        engine_dec_day = sub_prices.index[pos - 1].date().isoformat()
        decisions[engine_dec_day] = _target_weights(pd.Timestamp(row["decision"]))

    bt = _simulate(
        sub_prices,
        init_w,
        decisions=decisions,
        fee_rate=fee_rate,
        benchmark=sub_parent,
    )
    an = analyze(bt, risk_free=0.0, annualization=252)
    m = an.metrics

    # Equal-weight 10-sector reference on the exact same window & frequency
    ew_init = {s: 1.0 / len(sectors) for s in sectors}
    ew_dec = {day: ew_init for day in decisions}
    bt_ew = _simulate(sub_prices, ew_init, decisions=ew_dec, fee_rate=fee_rate, benchmark=sub_parent)
    m_ew = analyze(bt_ew, risk_free=0.0, annualization=252).metrics

    # Information ratio vs EW and vs Parent
    r_strat = bt.nav.pct_change().dropna()
    r_ew = bt_ew.nav.pct_change().dropna()
    r_par = sub_parent.pct_change().dropna()
    act_ew = (r_strat - r_ew).dropna()
    act_par = (r_strat - r_par).dropna()
    te_ew = float(act_ew.std(ddof=1) * np.sqrt(252.0))
    te_par = float(act_par.std(ddof=1) * np.sqrt(252.0))
    ir_ew = float((act_ew.mean() * 252.0) / te_ew) if te_ew > 1e-8 else 0.0
    ir_par = float((act_par.mean() * 252.0) / te_par) if te_par > 1e-8 else 0.0

    yrs = (sub_parent.index[-1] - sub_parent.index[0]).days / 365.25
    par_cagr = float((sub_parent.iloc[-1] / sub_parent.iloc[0]) ** (1.0 / yrs) - 1.0)
    return {
        "start_exec": first_exec.date().isoformat(),
        "end_date": last_date.date().isoformat(),
        "cagr_pct": round((m["cagr"] or 0.0) * 100.0, 2),
        "ew_cagr_pct": round((m_ew["cagr"] or 0.0) * 100.0, 2),
        "parent_cagr_pct": round(par_cagr * 100.0, 2),
        "ex_vs_ew_pct": round(((m["cagr"] or 0.0) - (m_ew["cagr"] or 0.0)) * 100.0, 2),
        "ex_vs_parent_pct": round(((m["cagr"] or 0.0) - par_cagr) * 100.0, 2),
        "sharpe": round(m["sharpe"] or 0.0, 2),
        "ew_sharpe": round(m_ew["sharpe"] or 0.0, 2),
        "max_dd_pct": round((m["max_drawdown"] or 0.0) * 100.0, 1),
        "ew_max_dd_pct": round((m_ew["max_drawdown"] or 0.0) * 100.0, 1),
        "ir_vs_ew": round(ir_ew, 2),
        "ir_vs_parent": round(ir_par, 2),
        "turnover_pct": round((m["turnover_annualized"] or 0.0) * 100.0, 1),
    }


def _run_11_sector_sensitivity(region: str, top_signals: list[str]) -> pd.DataFrame:
    """Post-2016 sensitivity including Real Estate (11 GICS sectors; US uses available IMI RE proxy noted in Lot 1)."""
    lot1 = run_path(str(LOT1_DIR / "audit.py"))
    from portfolio_engine.terminal.views.sectors import _SECTOR_KEYS, _UNIVERSES, _sector_sid

    _, currency, parent = _UNIVERSES[region]
    assets_11 = [_sector_sid(region, k) for k, _ in _SECTOR_KEYS]
    start_11 = "2016-09-01"
    end_11 = lot1["END"]
    inputs_11 = data.load_market_inputs(
        assets_11, start_11, end_11, currency,
        benchmark=parent, allow_index_proxy=True, calendar_policy="intersection",
    )
    proxy = "SP500_TOTAL_RETURN" if region == "US" else "STOXX_EUROPE600_NET_EUR"
    ref = data.get(proxy, start=start_11, end=end_11).dropna().index
    tradable = inputs_11.levels.loc[inputs_11.levels.index.intersection(ref)].sort_index()
    # Schedule starting after 12M warmup (2017-09-29 onwards)
    idx = tradable.index
    rows = []
    for before, day, after in zip(idx, idx[1:], idx[2:]):
        if day >= pd.Timestamp("2017-09-28") and day.month != after.month:
            rows.append((before.date(), day.date(), after.date(), day.month % 3 == 0))
    sched_11 = pd.DataFrame(rows, columns=["cutoff", "decision", "execution", "quarterly"])

    fac_11 = _build_factor_returns(region, tradable)
    sigs_11 = compute_all_lot3_signals(tradable, sched_11, factor_returns=fac_11)
    fwd_sec_3m, fwd_par_3m = _forward_returns(tradable, sched_11, 3)

    out_rows = []
    for sig_name in top_signals:
        sc = evaluate_signal(sigs_11[sig_name], fwd_sec_3m, fwd_par_3m, horizon_months=3, k_exclude=3, run_perm=True)
        out_rows.append({"region": region, "signal": sig_name, "universe": "11_sectors_post2016", **sc})
    return pd.DataFrame(out_rows)


def run_lot3(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    region_data: dict[str, dict] = {}
    capw_meta: dict[str, dict] = {}

    for region in ("US", "EU"):
        inputs, tradable, sched = _load_lot1_region(region)
        fac = _build_factor_returns(region, tradable)
        signals = compute_all_lot3_signals(tradable, sched, factor_returns=fac)
        cap_w, r2, te = _estimate_exploratory_cap_weights(tradable, sched, window=126)
        capw_meta[region] = {"r2_oos": round(r2, 5), "te_ann_pct": round(te, 2)}

        fwd_by_h = {h: _forward_returns(tradable, sched, h) for h in HORIZONS}

        scorecard_rows = []
        for sig_name, sdf in signals.items():
            for h in HORIZONS:
                fwd_sec, fwd_par = fwd_by_h[h]
                metrics = evaluate_signal(
                    sdf, fwd_sec, fwd_par,
                    horizon_months=h, k_exclude=3,
                    run_perm=(h == 3),
                    cap_weights=cap_w if h == 3 else None,
                )
                scorecard_rows.append(
                    {
                        "region": region,
                        "signal": sig_name,
                        "family": SIGNAL_FAMILIES[sig_name],
                        "horizon_m": h,
                        **metrics,
                    }
                )
        df_sc = pd.DataFrame(scorecard_rows)
        df_sc.to_csv(out_dir / f"{region}_scorecard.csv", index=False)

        region_data[region] = {
            "inputs": inputs,
            "tradable": tradable,
            "sched": sched,
            "signals": signals,
            "fwd_by_h": fwd_by_h,
            "cap_w": cap_w,
            "df_sc": df_sc,
        }

    # 1. Unified 3M Cross-Region Ranking (Primary Horizon = 3M)
    us_3m = region_data["US"]["df_sc"].query("horizon_m == 3").set_index("signal")
    eu_3m = region_data["EU"]["df_sc"].query("horizon_m == 3").set_index("signal")

    # Joint US+EU block bootstrap on average monthly 3M IC (accounting for shared crises!)
    rank_rows = []
    for sig_name in SIGNAL_FAMILIES:
        us_r = us_3m.loc[sig_name]
        eu_r = eu_3m.loc[sig_name]
        avg_ic = round((float(us_r["ic_mean"]) + float(eu_r["ic_mean"])) / 2.0, 4)
        avg_excl = round((float(us_r["excl_gain_ew_ann_pct"]) + float(eu_r["excl_gain_ew_ann_pct"])) / 2.0, 2)
        avg_lift = round((float(us_r["lift_at_3"]) + float(eu_r["lift_at_3"])) / 2.0, 3)

        # Compute joint monthly EW exclusion series (US + EU averaged on same decision dates) for joint bootstrap CI
        joint_excl = []
        for dt in region_data["US"]["signals"][sig_name].index:
            vals = []
            for reg in ("US", "EU"):
                s_df = region_data[reg]["signals"][sig_name]
                f_sec, _ = region_data[reg]["fwd_by_h"][3]
                if dt in s_df.index and dt in f_sec.index and s_df.loc[dt].notna().all():
                    kept = s_df.loc[dt].sort_values(kind="mergesort").index[3:]
                    vals.append(float(f_sec.loc[dt, kept].mean() - f_sec.loc[dt].mean()) * 400.0)
            if len(vals) == 2:
                joint_excl.append(float(np.mean(vals)))
        j_lo, j_hi = block_bootstrap_ci(np.asarray(joint_excl, dtype=float), block_size=12, simulations=500, seed=42)

        rank_rows.append(
            {
                "signal": sig_name,
                "family": SIGNAL_FAMILIES[sig_name],
                "us_n": int(us_r["n_obs"]),
                "us_ic_3m": us_r["ic_mean"],
                "us_t_nw": us_r["ic_t_nw"],
                "us_excl_ew_ann": us_r["excl_gain_ew_ann_pct"],
                "us_excl_cap_ann": us_r["excl_gain_cap_ann_pct"],
                "us_lift3": us_r["lift_at_3"],
                "us_perm_p": us_r["perm_p_excl"],
                "eu_n": int(eu_r["n_obs"]),
                "eu_ic_3m": eu_r["ic_mean"],
                "eu_t_nw": eu_r["ic_t_nw"],
                "eu_excl_ew_ann": eu_r["excl_gain_ew_ann_pct"],
                "eu_excl_cap_ann": eu_r["excl_gain_cap_ann_pct"],
                "eu_lift3": eu_r["lift_at_3"],
                "eu_perm_p": eu_r["perm_p_excl"],
                "avg_ic_3m": avg_ic,
                "avg_excl_ew_ann": avg_excl,
                "avg_lift3": avg_lift,
                "joint_excl_ci95_lo": round(j_lo, 2),
                "joint_excl_ci95_hi": round(j_hi, 2),
            }
        )
    df_rank = pd.DataFrame(rank_rows).sort_values("avg_excl_ew_ann", ascending=False)
    df_rank.to_csv(out_dir / "ranking_3m.csv", index=False)

    # 2. Four-Quadrant & Essoufflement->Degradation Transition Analysis (US & EU, 3M horizon)
    quad_frames = []
    for region in ("US", "EU"):
        sigs = region_data[region]["signals"]
        fwd_sec, fwd_par = region_data[region]["fwd_by_h"][3]
        qdf = evaluate_quadrants(sigs["mom_6m"], sigs["slope_accel"], fwd_sec, fwd_par, horizon_months=3, k_exclude=3)
        qdf.insert(0, "region", region)
        quad_frames.append(qdf)
    pd.concat(quad_frames, ignore_index=True).to_csv(out_dir / "quadrants_3m.csv", index=False)

    # 3. Signal Redundancy Matrix (Average cross-sectional Spearman rank correlation across US & EU)
    sig_list = list(SIGNAL_FAMILIES.keys())
    corr_mats = []
    for region in ("US", "EU"):
        sigs = region_data[region]["signals"]
        # Rank within each date then stack
        ranked = {k: sigs[k].rank(axis=1).stack() for k in sig_list}
        corr_mats.append(pd.DataFrame(ranked).corr())
    avg_corr = ((corr_mats[0] + corr_mats[1]) / 2.0).round(3)
    avg_corr.to_csv(out_dir / "redundancy_corr.csv")

    # 4. Top 6 Signals: Subperiods (GICS breaks), Sector Breakdown, Backtests (0/10/25 bps), and 11-sector post-2016 sensitivity
    top_signals = df_rank["signal"].head(6).tolist()
    # Also ensure best signal per family is included if not already in top 6
    for fam in ("Momentum relatif", "Momentum résiduel", "Tendance & dégradation"):
        best_fam = df_rank[df_rank["family"] == fam]["signal"].iloc[0]
        if best_fam not in top_signals:
            top_signals.append(best_fam)

    sub_rows = []
    sec_frames = []
    bt_rows = []
    sens11_frames = []

    for region, ccy in (("US", "USD"), ("EU", "EUR")):
        tradable = region_data[region]["tradable"]
        sched = region_data[region]["sched"]
        sigs = region_data[region]["signals"]
        fwd_sec, fwd_par = region_data[region]["fwd_by_h"][3]
        cap_w = region_data[region]["cap_w"]

        for sig_name in top_signals:
            sdf = sigs[sig_name]
            # Subperiods
            for sp_label, sp_s, sp_e in SUBPERIODS:
                sub_s = sdf.loc[sp_s:sp_e]
                m_sp = evaluate_signal(sub_s, fwd_sec, fwd_par, horizon_months=3, k_exclude=3, run_perm=False)
                sub_rows.append({"region": region, "signal": sig_name, "subperiod": sp_label, **m_sp})

            # Sector breakdown
            sb = evaluate_by_sector(sdf, fwd_sec, fwd_par, horizon_months=3, k_exclude=3)
            sb.insert(0, "signal", sig_name)
            sb.insert(0, "region", region)
            sec_frames.append(sb)

            # Portfolio Engine exact backtests (Bottom-3 exclusion: EW Quality-A Monthly & Quarterly at 0/10/25 bps + CapW Quality-C Quarterly 10 bps)
            for qtr, freq_lbl in ((False, "M"), (True, "Q")):
                for bps in (0, 10, 25):
                    bt_m = _backtest_bottom3_exclusion(
                        tradable, sched, sdf, currency=ccy, quarterly=qtr, fee_rate=bps / 10_000.0, cap_weights=None
                    )
                    bt_rows.append(
                        {"region": region, "signal": sig_name, "weighting": "EW_Bot3_QualA", "freq": freq_lbl, "fee_bps": bps, **bt_m}
                    )
            bt_cap = _backtest_bottom3_exclusion(
                tradable, sched, sdf, currency=ccy, quarterly=True, fee_rate=0.001, cap_weights=cap_w
            )
            bt_rows.append(
                {"region": region, "signal": sig_name, "weighting": "CapW_Bot3_ExplQualC", "freq": "Q", "fee_bps": 10, **bt_cap}
            )

        sens11_frames.append(_run_11_sector_sensitivity(region, top_signals))

    pd.DataFrame(sub_rows).to_csv(out_dir / "subperiods_3m.csv", index=False)
    pd.concat(sec_frames, ignore_index=True).to_csv(out_dir / "sector_breakdown_3m.csv", index=False)
    pd.DataFrame(bt_rows).to_csv(out_dir / "backtests_bot3.csv", index=False)
    pd.concat(sens11_frames, ignore_index=True).to_csv(out_dir / "universe_11_sensitivity_3m.csv", index=False)
    (out_dir / "capw_meta.json").write_text(json.dumps(capw_meta, indent=2) + "\n")

    print("=== LOT 3 COMPLETE ===")
    print("Cap-weight exploratory Quality-C verification:", capw_meta)
    print("\n--- TOP 12 SIGNALS BY AVERAGE 3M EW EXCLUSION GAIN (USA & EUROPE) ---")
    cols = ["signal", "family", "us_ic_3m", "us_t_nw", "us_excl_ew_ann", "us_lift3", "eu_ic_3m", "eu_t_nw", "eu_excl_ew_ann", "eu_lift3", "avg_excl_ew_ann", "joint_excl_ci95_lo", "joint_excl_ci95_hi"]
    print(df_rank[cols].head(12).to_string(index=False))
    print("\n--- 4 QUADRANTS & TRANSITION (3M) ---")
    print(pd.concat(quad_frames, ignore_index=True).to_string(index=False))
    print("\n--- PORTFOLIO BACKTESTS (10 bps, Quarterly, Bottom-3 Exclusion) ---")
    df_bt = pd.DataFrame(bt_rows)
    print(df_bt[(df_bt["freq"] == "Q") & (df_bt["fee_bps"] == 10)][
        ["region", "signal", "weighting", "cagr_pct", "ew_cagr_pct", "parent_cagr_pct", "ex_vs_ew_pct", "ex_vs_parent_pct", "sharpe", "max_dd_pct", "ir_vs_ew", "turnover_pct"]
    ].to_string(index=False))


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else (LOT3_DIR / "results")
    run_lot3(target)
