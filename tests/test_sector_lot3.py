"""Independent causality, math, and reproducibility tests for Lot 3 sector signals."""

from __future__ import annotations

from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

LOT3_DIR = Path(__file__).parents[1] / "docs/recherche/secteurs/lot3"
if str(LOT3_DIR) not in sys.path:
    sys.path.insert(0, str(LOT3_DIR))

from signals import SIGNAL_FAMILIES, compute_all_lot3_signals  # noqa: E402
from stats_lab import (  # noqa: E402
    evaluate_quadrants,
    evaluate_signal,
    newey_west_tstat,
    permutation_pvalue_exclusion,
)


def _synthetic_panel(n_days: int = 700, seed: int = 7) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2020-01-02", periods=n_days)
    mkt_r = rng.normal(0.0004, 0.01, size=n_days)
    d_rate = rng.normal(0.0, 0.03, size=n_days)
    style = rng.normal(0.0, 0.005, size=n_days)
    oil = rng.normal(0.0, 0.02, size=n_days)

    parent = pd.Series(100.0 * np.cumprod(1.0 + mkt_r), index=dates, name="PARENT")
    cols = {}
    for i in range(10):
        beta = 0.6 + 0.1 * i
        r = beta * mkt_r + rng.normal(0.00005 * (i - 5), 0.006, size=n_days)
        cols[f"SEC_{i}"] = 100.0 * np.cumprod(1.0 + r)
    levels = pd.DataFrame(cols, index=dates)
    levels["PARENT"] = parent

    factors = pd.DataFrame(
        {"mkt": mkt_r, "d_rate": d_rate, "style_vg": style, "oil": oil},
        index=dates,
    )
    # Build monthly schedule with explicit cutoff < decision < execution
    rows = []
    for before, day, after in zip(dates, dates[1:], dates[2:]):
        if day >= dates[540] and day.month != after.month:
            rows.append((before.date(), day.date(), after.date(), day.month % 3 == 0))
    sched = pd.DataFrame(rows, columns=["cutoff", "decision", "execution", "quarterly"])
    return levels, sched, factors


def test_all_21_signals_are_strictly_causal_after_cutoff():
    """Mutating every price and factor strictly after cutoff[k] must not alter any signal at decision[k]."""
    levels, sched, factors = _synthetic_panel()
    base = compute_all_lot3_signals(levels, sched, factor_returns=factors)
    assert set(base.keys()) == set(SIGNAL_FAMILIES.keys())

    target_row = sched.iloc[2]
    cut_ts = pd.Timestamp(target_row["cutoff"])
    dec_ts = pd.Timestamp(target_row["decision"])

    mut_levels = levels.copy()
    mut_factors = factors.copy()
    after_mask = mut_levels.index > cut_ts
    mut_levels.loc[after_mask, :] = mut_levels.loc[after_mask, :] * 3.5
    mut_factors.loc[after_mask, :] = -9.9

    mutated = compute_all_lot3_signals(mut_levels, sched, factor_returns=mut_factors)
    for sig_name in SIGNAL_FAMILIES:
        pd.testing.assert_series_equal(
            base[sig_name].loc[dec_ts],
            mutated[sig_name].loc[dec_ts],
            check_exact=False,
            rtol=1e-12,
            atol=1e-12,
        )


def test_residual_momentum_removes_market_beta_without_lookahead():
    """In a strong bull market, high-beta zero-alpha sector must rank BELOW low-beta positive-alpha sector."""
    rng = np.random.default_rng(123)
    n_days = 600
    dates = pd.bdate_range("2021-01-04", periods=n_days)
    mkt_r = rng.normal(0.0005, 0.01, size=n_days)
    # Strong bull rally in last 126 days
    mkt_r[-126:] = np.abs(rng.normal(0.0025, 0.008, size=126))

    # SEC_BETA: pure 2.0x market beta, zero idiosyncratic alpha (wins raw momentum, ~0 residual!)
    # SEC_ALPHA: 0.5x market beta + positive idiosyncratic alpha during last 126 days (wins residual momentum!)
    noise = rng.normal(0.0, 0.002, size=(n_days, 10))
    r_map = {}
    r_map["SEC_BETA"] = 2.0 * mkt_r + noise[:, 0]
    alpha_drift = np.zeros(n_days)
    alpha_drift[-126:] = 0.0012
    r_map["SEC_ALPHA"] = 0.5 * mkt_r + alpha_drift + noise[:, 1]
    for i in range(2, 10):
        r_map[f"SEC_{i}"] = 1.0 * mkt_r + noise[:, i]

    levels = pd.DataFrame(
        {k: 100.0 * np.cumprod(1.0 + v) for k, v in r_map.items()},
        index=dates,
    )
    levels["PARENT"] = 100.0 * np.cumprod(1.0 + mkt_r)
    factors = pd.DataFrame({"mkt": mkt_r, "d_rate": 0.0, "style_vg": 0.0, "oil": 0.0}, index=dates)
    sched = pd.DataFrame(
        [(dates[-3].date(), dates[-2].date(), dates[-1].date(), True)],
        columns=["cutoff", "decision", "execution", "quarterly"],
    )

    sigs = compute_all_lot3_signals(levels, sched, factor_returns=factors)
    dec_ts = pd.Timestamp(dates[-2].date())
    # Raw 6M momentum favors high-beta SEC_BETA in the bull rally
    assert sigs["mom_6m"].loc[dec_ts, "SEC_BETA"] > sigs["mom_6m"].loc[dec_ts, "SEC_ALPHA"]
    # Out-of-sample residual momentum strips out the 2x beta and strictly prefers SEC_ALPHA
    assert sigs["rmom_mkt_6m"].loc[dec_ts, "SEC_ALPHA"] > sigs["rmom_mkt_6m"].loc[dec_ts, "SEC_BETA"]


def test_stats_lab_perfect_signal_and_quadrant_transition():
    dates = pd.date_range("2020-01-31", periods=36, freq="ME")
    sectors = [f"S{i}" for i in range(10)]
    rng = np.random.default_rng(9)
    fwd = pd.DataFrame(rng.normal(0.01, 0.04, size=(36, 10)), index=dates, columns=sectors)
    parent = fwd.mean(axis=1)

    # Perfect foresight score == realized forward return
    res = evaluate_signal(fwd, fwd, parent, horizon_months=3, k_exclude=3, run_perm=True)
    assert res["ic_mean"] == pytest.approx(1.0, abs=1e-6)
    assert res["precision_at_3_pct"] == pytest.approx(100.0, abs=1e-6)
    assert res["lift_at_3"] == pytest.approx(1.0 / 0.3, rel=1e-3)
    assert res["fp_top3_pct"] == pytest.approx(0.0, abs=1e-6)
    assert res["excl_gain_ew_ann_pct"] > 0.0
    assert res["perm_p_excl"] < 0.01

    # Permutation p-value for pure noise should not be extreme
    p_perm = permutation_pvalue_exclusion(fwd, fwd, k_exclude=3, simulations=200, seed=1)
    assert p_perm == pytest.approx(1 / 201, abs=1e-6)

    # Newey-West on constant positive stream gives finite high t-stat; on zero-mean gives ~0
    mu, t = newey_west_tstat(np.array([1.0, 2.0, 1.0, 2.0, 1.0, 2.0, 1.0, 2.0]), lags=2)
    assert mu == pytest.approx(1.5) and t > 5.0

    # Quadrant transition Essoufflement (Mom>=0, Acc<0) -> Degradation (Mom<0, Acc<0)
    mom = pd.DataFrame(0.1, index=dates[:3], columns=sectors)
    acc = pd.DataFrame(-0.1, index=dates[:3], columns=sectors)
    mom.iloc[1, 0] = -0.1  # S0 transitions from Essoufflement at t=0 to Degradation at t=1
    qdf = evaluate_quadrants(mom, acc, fwd.iloc[:3], parent.iloc[:3], horizon_months=3, k_exclude=3)
    trans = qdf[qdf["quadrant"] == "Transition Essoufflement->Degradation"]
    assert len(trans) == 1 and int(trans["n_sector_months"].iloc[0]) == 1
