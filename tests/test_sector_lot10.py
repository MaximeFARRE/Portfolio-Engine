"""Independent tests for Lot 10 attribution, Newey-West OLS, neutralization, and Monte Carlo math."""

from __future__ import annotations

from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

LOT10_DIR = Path(__file__).parents[1] / "docs/recherche/secteurs/lot10"
if str(LOT10_DIR) not in sys.path:
    sys.path.insert(0, str(LOT10_DIR))

from analytics_lot10 import (  # noqa: E402
    decompose_active_performance,
    newey_west_ols,
    neutralize_sector_weights,
    random_exclusion_pvalue,
)


def test_newey_west_ols_recovers_exact_alpha_and_betas():
    rng = np.random.default_rng(7)
    n = 300
    f1 = rng.normal(0.0, 0.04, size=n)
    f2 = rng.normal(0.0, 0.03, size=n)
    y = 0.005 + 0.8 * f1 - 0.5 * f2 + rng.normal(0.0, 0.002, size=n)
    X = np.column_stack([np.ones(n), f1, f2])

    beta, t_stats, r2 = newey_west_ols(y, X, lags=3)
    assert beta[0] == pytest.approx(0.005, abs=5e-4)
    assert beta[1] == pytest.approx(0.8, abs=2e-2)
    assert beta[2] == pytest.approx(-0.5, abs=2e-2)
    assert t_stats[0] > 10.0
    assert r2 > 0.99


def test_brinson_decomposition_and_neutralization_invariants():
    dates = pd.bdate_range("2023-01-02", periods=253)
    # S0 crashes -20%, S1..S3 gain +10%
    px = pd.DataFrame(
        {
            "S0": np.linspace(100.0, 80.0, len(dates)),
            "S1": np.linspace(100.0, 110.0, len(dates)),
            "S2": np.linspace(100.0, 110.0, len(dates)),
            "S3": np.linspace(100.0, 110.0, len(dates)),
        },
        index=dates,
    )
    exec_idx = pd.DatetimeIndex([dates[0]])
    b_exec = pd.DataFrame([[0.25, 0.25, 0.25, 0.25]], index=exec_idx, columns=px.columns)
    w_exec = pd.DataFrame([[0.0, 1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0]], index=exec_idx, columns=px.columns)

    # Exact math: base return = 0.25*(-20%) + 0.75*(+10%) = +2.5%; strategy = +10%; active = +7.5%
    summary, sec_df = decompose_active_performance(px, w_exec, b_exec, fee_rate=0.0)
    assert summary["gross_active_sum_ann_pct"] == pytest.approx(7.5, abs=0.05)
    assert summary["excl_gain_ann_pct"] > 0.0
    assert float(sec_df["active_contrib_ann_pct"].sum()) == pytest.approx(7.5, abs=0.05)

    # Neutralizing S0 locks S0 back to exact 0.25 and preserves simplex sum=1
    w_neut = neutralize_sector_weights(w_exec, b_exec, "S0")
    assert float(w_neut.iloc[0]["S0"]) == pytest.approx(0.25, abs=1e-12)
    assert float(w_neut.iloc[0].sum()) == pytest.approx(1.0, abs=1e-12)
    assert np.all(w_neut.iloc[0].to_numpy() >= 0.0)

    # Monte Carlo p-value: observing the exact best possible active return (+7.5%) vs random 1-of-4 exclusion
    p_val, _, _ = random_exclusion_pvalue(px, w_exec, b_exec, observed_active_ann_pct=7.5, simulations=200, seed=1)
    assert 0.15 <= p_val <= 0.35
