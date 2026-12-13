"""Independent causality, purged ML anti-leakage, probability calibration, and degradation-flag tests for Lot 8."""

from __future__ import annotations

from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

LOT8_DIR = Path(__file__).parents[1] / "docs/recherche/secteurs/lot8"
if str(LOT8_DIR) not in sys.path:
    sys.path.insert(0, str(LOT8_DIR))

from composites_lot8 import (  # noqa: E402
    compute_degradation_flag_score,
    compute_purged_panel_models,
    compute_redundancy_matrix,
    evaluate_probability_calibration,
)


def _synthetic_panel(n_days: int = 1800, seed: int = 77) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, pd.DataFrame]]:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2017-01-03", periods=n_days)
    mkt_r = rng.normal(0.0003, 0.01, size=n_days)
    sectors = [f"SEC_{i}" for i in range(10)]
    cols = {s: 100.0 * np.cumprod(1.0 + mkt_r + rng.normal(0.0, 0.006, size=n_days)) for s in sectors}
    levels = pd.DataFrame(cols, index=dates)
    levels["PARENT"] = 100.0 * np.cumprod(1.0 + mkt_r)

    rows = []
    for before, day, after in zip(dates, dates[1:], dates[2:]):
        if day >= dates[120] and day.month != after.month:
            rows.append((before.date(), day.date(), after.date(), day.month % 3 == 0))
    sched = pd.DataFrame(rows, columns=["cutoff", "decision", "execution", "quarterly"])
    dec_idx = pd.DatetimeIndex(sched["decision"])

    bricks = {
        f"feat_{k}": pd.DataFrame(rng.normal(size=(len(dec_idx), 10)), index=dec_idx, columns=sectors)
        for k in range(4)
    }
    return levels, sched, bricks


def test_purged_ridge_and_logistic_strictly_causal_after_cutoff():
    """Mutating prices strictly > cutoff[k] (including overlapping 3M forward returns) must not alter M5/M6 at decision[k]."""
    levels, sched, bricks = _synthetic_panel()
    m5_base, m6_base, p6_base, _ = compute_purged_panel_models(
        bricks, levels, sched, horizon_months=3, k_exclude=3, min_train_months=36, ridge_alpha=100.0, logistic_l2=25.0
    )

    target = sched.iloc[-5]
    cut_ts = pd.Timestamp(target["cutoff"])
    dec_ts = pd.Timestamp(target["decision"])
    assert m5_base.loc[dec_ts].notna().all()
    assert m6_base.loc[dec_ts].notna().all()
    assert ((p6_base.loc[dec_ts] > 0.0) & (p6_base.loc[dec_ts] < 1.0)).all()

    mut_levels = levels.copy()
    mut_levels.loc[mut_levels.index > cut_ts, :] *= 7.5
    mut_bricks = {}
    for k, df in bricks.items():
        d_mut = df.copy()
        d_mut.loc[d_mut.index > dec_ts, :] = 99.0
        mut_bricks[k] = d_mut
    m5_mut, m6_mut, p6_mut, _ = compute_purged_panel_models(
        mut_bricks, mut_levels, sched, horizon_months=3, k_exclude=3, min_train_months=36, ridge_alpha=100.0, logistic_l2=25.0
    )

    for b_df, m_df in ((m5_base, m5_mut), (m6_base, m6_mut), (p6_base, p6_mut)):
        pd.testing.assert_series_equal(
            b_df.loc[dec_ts],
            m_df.loc[dec_ts],
            check_exact=False,
            rtol=1e-10,
            atol=1e-10,
        )


def test_degradation_flag_and_calibration_math():
    """Verify exact Essoufflement->Degradation transition (-2.0) and Brier calibration properties."""
    dates = pd.date_range("2022-01-31", periods=4, freq="ME")
    cols = ["S0", "S1", "S2", "S3", "S4"]
    mom = pd.DataFrame(0.1, index=dates, columns=cols)
    acc = pd.DataFrame(0.1, index=dates, columns=cols)
    # S0: Essoufflement at t=0 (mom>=0, acc<0) -> Degradation at t=1 (mom<0, acc<0) => -2.0!
    acc.iloc[0, 0] = -0.2
    mom.iloc[1, 0] = -0.1
    acc.iloc[1, 0] = -0.2
    # S1: Persistent Degradation at t=1 without prior Essoufflement => -1.0
    mom.iloc[1, 1] = -0.1
    acc.iloc[1, 1] = -0.1

    flag = compute_degradation_flag_score(mom, acc)
    assert flag.loc[dates[1], "S0"] == -2.0
    assert flag.loc[dates[1], "S1"] == -1.0
    assert flag.loc[dates[1], "S2"] == 1.0

    # Perfect probability prediction yields Brier = 0 and Brier Skill Score = 100%
    rng = np.random.default_rng(5)
    d2 = pd.date_range("2020-01-31", periods=20, freq="ME")
    s10 = [f"S{i}" for i in range(10)]
    fwd = pd.DataFrame(rng.normal(size=(20, 10)), index=d2, columns=s10)
    perfect_p = fwd.apply(lambda r: (r.rank(method="first") <= 3).astype(float), axis=1)
    summary, _ = evaluate_probability_calibration(perfect_p, fwd, k_exclude=3, n_bins=2)
    assert summary["brier_score"] == pytest.approx(0.0, abs=1e-10)
    assert summary["brier_skill_pct"] == pytest.approx(100.0, abs=1e-6)

    # Identical bricks have exact rank corr = 1.0 and Bot3 Jaccard = 1.0
    red = compute_redundancy_matrix({"a": fwd, "b": fwd}, fwd, k_exclude=3)
    assert float(red.iloc[0]["mean_rank_corr"]) == pytest.approx(1.0, abs=1e-6)
    assert float(red.iloc[0]["bot3_jaccard"]) == pytest.approx(1.0, abs=1e-6)
