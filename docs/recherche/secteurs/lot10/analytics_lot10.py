"""Lot 10: Deep Performance Attribution, Factor Regression (FF5+Mom & MSCI/AQR),
Crisis Diagnostics, Calendar-Staggered Rebalancing, and Dependence/Robustness Stress Tests.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

CRISIS_WINDOWS: tuple[tuple[str, str, str], ...] = (
    ("2007-2009_GFC", "2007-07-01", "2009-06-30"),
    ("2010-2012_EuroDebt", "2010-01-01", "2012-12-31"),
    ("2014-2016_OilCrash", "2014-07-01", "2016-06-30"),
    ("2018_RateHike", "2018-01-01", "2018-12-31"),
    ("2020_Covid", "2020-01-01", "2020-12-31"),
    ("2022_InflationRates", "2022-01-01", "2022-12-31"),
    ("2023-2026_TechConc", "2023-01-01", "2026-12-11"),
)


def newey_west_ols(y: np.ndarray, X: np.ndarray, lags: int = 3) -> tuple[np.ndarray, np.ndarray, float]:
    """OLS with Newey-West HAC standard errors. X must include intercept column 0.

    Returns (beta, t_stats, r2).
    """
    n, k = X.shape
    if n <= k + 2:
        return np.full(k, np.nan), np.full(k, np.nan), float("nan")
    xtx_inv = np.linalg.pinv(X.T @ X)
    beta = xtx_inv @ (X.T @ y)
    resid = y - X @ beta
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2 = float(1.0 - np.sum(resid ** 2) / ss_tot) if ss_tot > 1e-16 else 0.0

    # Newey-West meat matrix S
    uX = X * resid[:, None]
    S = uX.T @ uX
    for lag in range(1, min(lags, n - 1) + 1):
        w = 1.0 - lag / (lags + 1.0)
        G = uX[lag:].T @ uX[:-lag]
        S = S + w * (G + G.T)
    cov = xtx_inv @ S @ xtx_inv
    se = np.sqrt(np.maximum(np.diag(cov), 1e-24))
    t_stats = beta / se
    return beta, t_stats, r2


def decompose_active_performance(
    prices_sectors: pd.DataFrame,
    w_exec: pd.DataFrame,
    b_exec: pd.DataFrame,
    *,
    fee_rate: float = 0.001,
) -> tuple[dict[str, float], pd.DataFrame]:
    """Exact quarterly Brinson-style active return decomposition:
      - Exclusion contribution (sectors with w_i == 0)
      - Overweight / Underweight contribution (sectors with w_i > 0)
      - Estimated transaction cost drag
      - Per-sector annualized active contribution
    """
    sectors = list(prices_sectors.columns)
    exec_dates = list(w_exec.index)
    excl_contrib = 0.0
    ow_contrib = 0.0
    uw_part_contrib = 0.0
    sec_contrib = np.zeros(len(sectors), dtype=float)
    total_turnover = 0.0
    prev_w_end: np.ndarray | None = None

    total_days = 0
    for i in range(len(exec_dates)):
        t0 = exec_dates[i]
        t1 = exec_dates[i + 1] if i + 1 < len(exec_dates) else prices_sectors.index[-1]
        if t0 not in prices_sectors.index or t1 not in prices_sectors.index or t1 <= t0:
            continue
        sub = prices_sectors.loc[t0:t1]
        total_days += max(len(sub) - 1, 0)
        r_sec = (sub.iloc[-1] / sub.iloc[0] - 1.0).to_numpy(dtype=float)
        w = w_exec.loc[t0, sectors].to_numpy(dtype=float)
        b = b_exec.loc[t0, sectors].to_numpy(dtype=float)
        r_b = float(np.dot(b, r_sec))
        rel = r_sec - r_b

        if prev_w_end is not None:
            total_turnover += float(np.abs(w - prev_w_end).sum())

        dw = w - b
        c_vec = dw * rel
        sec_contrib += c_vec

        is_excl = w <= 1e-8
        is_ow = (~is_excl) & (dw > 1e-8)
        is_uw = (~is_excl) & (dw < -1e-8)
        excl_contrib += float(c_vec[is_excl].sum())
        ow_contrib += float(c_vec[is_ow].sum())
        uw_part_contrib += float(c_vec[is_uw].sum())

        # Drifted weights at end of period for realistic turnover accounting
        grown = w * (1.0 + r_sec)
        gsum = float(grown.sum())
        prev_w_end = grown / gsum if gsum > 1e-12 else w

    n_yrs = max(total_days / 252.0, 1e-6)
    fee_drag_ann = (total_turnover * fee_rate / n_yrs) * 100.0
    summary = {
        "n_years": round(n_yrs, 2),
        "excl_gain_ann_pct": round(excl_contrib / n_yrs * 100.0, 2),
        "ow_gain_ann_pct": round(ow_contrib / n_yrs * 100.0, 2),
        "uw_part_gain_ann_pct": round(uw_part_contrib / n_yrs * 100.0, 2),
        "gross_active_sum_ann_pct": round((excl_contrib + ow_contrib + uw_part_contrib) / n_yrs * 100.0, 2),
        "fee_drag_ann_pct": round(-fee_drag_ann, 2),
        "net_active_est_ann_pct": round(((excl_contrib + ow_contrib + uw_part_contrib) / n_yrs) * 100.0 - fee_drag_ann, 2),
    }
    sec_df = pd.DataFrame(
        {
            "sector": sectors,
            "active_contrib_ann_pct": np.round(sec_contrib / n_yrs * 100.0, 3),
            "avg_weight_pct": np.round(w_exec[sectors].mean().to_numpy() * 100.0, 2),
            "avg_base_pct": np.round(b_exec[sectors].mean().to_numpy() * 100.0, 2),
            "excl_freq_pct": np.round((w_exec[sectors] <= 1e-8).mean().to_numpy() * 100.0, 1),
        }
    ).sort_values("active_contrib_ann_pct", ascending=False)
    return summary, sec_df


def compute_consistency_and_tail_metrics(nav_strat: pd.Series, nav_base: pd.Series) -> dict[str, float]:
    """Rolling 3Y/5Y win rates, % winning calendar years, relative max drawdown, max underperf duration, daily CVaR 5%."""
    r_s = nav_strat.pct_change().dropna()
    r_b = nav_base.pct_change().reindex(r_s.index).dropna()
    common = r_s.index.intersection(r_b.index)
    r_s = r_s.loc[common]
    r_b = r_b.loc[common]

    # Daily CVaR 5%
    k5 = max(5, int(math.floor(len(r_s) * 0.05)))
    cvar5 = float(np.sort(r_s.to_numpy(dtype=float))[:k5].mean()) * 100.0

    # Relative wealth curve & relative drawdown
    rel_wealth = (1.0 + r_s).cumprod() / (1.0 + r_b).cumprod()
    rel_peak = rel_wealth.cummax()
    rel_dd = rel_wealth / rel_peak - 1.0
    max_rel_dd = float(rel_dd.min()) * 100.0

    # Max underperformance duration in months (longest stretch below relative wealth high-water mark)
    rel_m = rel_wealth.resample("ME").last().dropna()
    pk_m = rel_m.cummax()
    under = rel_m < pk_m - 1e-12
    max_streak = 0
    cur = 0
    for u in under:
        if u:
            cur += 1
            max_streak = max(max_streak, cur)
        else:
            cur = 0

    # Calendar-year win rate
    yr_s = (1.0 + r_s).resample("YE").prod() - 1.0
    yr_b = (1.0 + r_b).resample("YE").prod() - 1.0
    yr_ex = (yr_s - yr_b).dropna()
    pct_win_years = float((yr_ex > 0.0).mean()) * 100.0 if len(yr_ex) > 0 else float("nan")

    # Rolling 3Y (36M) and 5Y (60M) win rates on monthly returns
    ms = nav_strat.resample("ME").last().dropna()
    mb = nav_base.resample("ME").last().dropna()
    cm = ms.index.intersection(mb.index)
    ms, mb = ms.loc[cm], mb.loc[cm]
    roll3_ex = (ms / ms.shift(36) - mb / mb.shift(36)).dropna()
    roll5_ex = (ms / ms.shift(60) - mb / mb.shift(60)).dropna()

    return {
        "cvar5_daily_pct": round(cvar5, 2),
        "max_rel_dd_pct": round(max_rel_dd, 1),
        "max_underperf_months": int(max_streak),
        "pct_winning_years": round(pct_win_years, 1),
        "pct_roll3y_winning": round(float((roll3_ex > 0.0).mean()) * 100.0, 1) if len(roll3_ex) > 0 else float("nan"),
        "pct_roll5y_winning": round(float((roll5_ex > 0.0).mean()) * 100.0, 1) if len(roll5_ex) > 0 else float("nan"),
    }


def compute_dependence_stress(nav_strat: pd.Series, nav_base: pd.Series) -> dict[str, float]:
    """Test how much active excess return remains after removing best year, top 3 months, or best crisis."""
    ms = nav_strat.resample("ME").last().pct_change().dropna()
    mb = nav_base.resample("ME").last().pct_change().reindex(ms.index).dropna()
    ex_m = (ms - mb).dropna()

    full_ann = float(ex_m.mean() * 12.0) * 100.0

    # Remove best 3 active months
    top3_idx = ex_m.nlargest(3).index
    ex_no_top3m = float(ex_m.drop(index=top3_idx).mean() * 12.0) * 100.0

    # Remove best calendar year
    yr_ex = ex_m.groupby(ex_m.index.year).sum()
    best_yr = int(yr_ex.idxmax())
    ex_no_best_yr = float(ex_m[ex_m.index.year != best_yr].mean() * 12.0) * 100.0

    # Remove best crisis window (among GFC 2007-2009 and Inflation 2022)
    best_crisis = ""
    best_crisis_sum = -1e9
    for cname, cs, ce in CRISIS_WINDOWS:
        cval = float(ex_m.loc[cs:ce].sum())
        if cval > best_crisis_sum:
            best_crisis_sum = cval
            best_crisis = cname
    cs_best, ce_best = [(cs, ce) for cn, cs, ce in CRISIS_WINDOWS if cn == best_crisis][0]
    mask_keep = ~((ex_m.index >= pd.Timestamp(cs_best)) & (ex_m.index <= pd.Timestamp(ce_best)))
    ex_no_best_crisis = float(ex_m.loc[mask_keep].mean() * 12.0) * 100.0

    return {
        "full_active_ann_pct": round(full_ann, 2),
        "best_year": best_yr,
        "ex_without_best_year_pct": round(ex_no_best_yr, 2),
        "ex_without_top3_months_pct": round(ex_no_top3m, 2),
        "best_crisis": best_crisis,
        "ex_without_best_crisis_pct": round(ex_no_best_crisis, 2),
    }


def neutralize_sector_weights(w_exec: pd.DataFrame, b_exec: pd.DataFrame, target_sector: str) -> pd.DataFrame:
    """Lock `target_sector` to its exact benchmark weight `b_i` on every rebalance date and rescale other sectors."""
    out = w_exec.copy()
    other_cols = [c for c in w_exec.columns if c != target_sector]
    for dt in out.index:
        b_t = float(b_exec.loc[dt, target_sector])
        rem_target = max(0.0, 1.0 - b_t)
        w_other = out.loc[dt, other_cols].to_numpy(dtype=float)
        s_other = float(w_other.sum())
        if s_other > 1e-12:
            out.loc[dt, other_cols] = w_other * (rem_target / s_other)
        else:
            b_other = b_exec.loc[dt, other_cols].to_numpy(dtype=float)
            sb = float(b_other.sum())
            out.loc[dt, other_cols] = b_other * (rem_target / sb) if sb > 1e-12 else 0.0
        out.loc[dt, target_sector] = b_t
    return out


def random_exclusion_pvalue(
    prices_sectors: pd.DataFrame,
    w_exec: pd.DataFrame,
    b_exec: pd.DataFrame,
    *,
    observed_active_ann_pct: float,
    simulations: int = 500,
    seed: int = 42,
) -> tuple[float, float, float]:
    """Monte Carlo benchmark: random sector exclusions matching the exact per-date exclusion count of `w_exec`.

    Returns (p_value, mc_mean_ann_pct, mc_p95_ann_pct).
    """
    rng = np.random.default_rng(seed)
    sectors = list(prices_sectors.columns)
    n_sec = len(sectors)
    exec_dates = list(w_exec.index)

    # Precompute quarterly sector returns and per-date exclusion counts + base weights
    q_rets = []
    q_bases = []
    q_k = []
    total_days = 0
    for i in range(len(exec_dates)):
        t0 = exec_dates[i]
        t1 = exec_dates[i + 1] if i + 1 < len(exec_dates) else prices_sectors.index[-1]
        if t0 not in prices_sectors.index or t1 not in prices_sectors.index or t1 <= t0:
            continue
        sub = prices_sectors.loc[t0:t1]
        total_days += max(len(sub) - 1, 0)
        q_rets.append((sub.iloc[-1] / sub.iloc[0] - 1.0).to_numpy(dtype=float))
        q_bases.append(b_exec.loc[t0, sectors].to_numpy(dtype=float))
        q_k.append(int((w_exec.loc[t0, sectors].to_numpy(dtype=float) <= 1e-8).sum()))

    n_yrs = max(total_days / 252.0, 1e-6)
    sim_actives = np.zeros(simulations, dtype=float)
    for sim in range(simulations):
        tot_act = 0.0
        for r, b, k in zip(q_rets, q_bases, q_k):
            if k <= 0 or k >= n_sec:
                continue
            excl = rng.choice(n_sec, size=k, replace=False)
            mask = np.ones(n_sec, dtype=float)
            mask[excl] = 0.0
            w = b * mask
            ws = float(w.sum())
            w = w / ws if ws > 1e-12 else b
            tot_act += float(np.dot(w - b, r))
        sim_actives[sim] = (tot_act / n_yrs) * 100.0

    p_val = float((np.sum(sim_actives >= observed_active_ann_pct) + 1) / (simulations + 1))
    return round(p_val, 4), round(float(np.mean(sim_actives)), 2), round(float(np.percentile(sim_actives, 95)), 2)
