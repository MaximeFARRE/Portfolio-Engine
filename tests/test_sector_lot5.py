"""Independent causality, purged-Ridge anti-leakage, and orientation tests for Lot 5 macro signals."""

from __future__ import annotations

from pathlib import Path
import sys

import numpy as np
import pandas as pd

LOT5_DIR = Path(__file__).parents[1] / "docs/recherche/secteurs/lot5"
if str(LOT5_DIR) not in sys.path:
    sys.path.insert(0, str(LOT5_DIR))

from signals_lot5 import (  # noqa: E402
    MACRO_BETA_COLS,
    compute_dynamic_macro_signals,
    compute_fixed_macro_signals,
    compute_predictive_macro_signals,
)

GICS_10 = [
    "MSCI_USA_TECHNOLOGY_NET_USD",
    "MSCI_USA_FINANCIALS_NET_USD",
    "MSCI_USA_INDUSTRIALS_NET_USD",
    "MSCI_USA_COMMUNICATION_NET_USD",
    "MSCI_USA_CONSUMER_DISCRETIONARY_NET_USD",
    "MSCI_USA_HEALTH_CARE_NET_USD",
    "MSCI_USA_CONSUMER_STAPLES_NET_USD",
    "MSCI_USA_ENERGY_NET_USD",
    "MSCI_USA_MATERIALS_NET_USD",
    "MSCI_USA_UTILITIES_NET_USD",
]


def _synthetic_macro_and_sectors(n_days: int = 2100, seed: int = 31) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2016-01-04", periods=n_days)

    rate_10y = 2.5 + np.cumsum(rng.normal(0.0, 0.04, size=n_days))
    rate_2y = 2.0 + np.cumsum(rng.normal(0.0, 0.035, size=n_days))
    macro = pd.DataFrame(
        {
            "rate_10y": rate_10y,
            "rate_2y": rate_2y,
            "curve_10y2y": rate_10y - rate_2y,
            "credit_baa": 2.2 + np.cumsum(rng.normal(0.0, 0.02, size=n_days)),
            "vol_stress": np.log(18.0) + np.cumsum(rng.normal(0.0, 0.025, size=n_days)),
            "log_brent": np.log(70.0) + np.cumsum(rng.normal(0.0, 0.018, size=n_days)),
            "log_cu_au": np.log(0.002) + np.cumsum(rng.normal(0.0, 0.012, size=n_days)),
            "log_eurusd": np.log(1.1) + np.cumsum(rng.normal(0.0, 0.005, size=n_days)),
        },
        index=dates,
    )

    mkt_r = rng.normal(0.0003, 0.01, size=n_days)
    d_brent = macro["log_brent"].diff().fillna(0.0).to_numpy()
    cols = {}
    for i, name in enumerate(GICS_10):
        oil_beta = 0.5 if "ENERGY" in name else (-0.4 if "TECHNOLOGY" in name else 0.0)
        r = (0.85 + 0.03 * i) * mkt_r + oil_beta * d_brent + rng.normal(0.0, 0.005, size=n_days)
        cols[name] = 100.0 * np.cumprod(1.0 + r)
    levels = pd.DataFrame(cols, index=dates)
    levels["MSCI_USA_NET_USD"] = 100.0 * np.cumprod(1.0 + mkt_r)

    rows = []
    for before, day, after in zip(dates, dates[1:], dates[2:]):
        if day >= dates[260] and day.month != after.month:
            rows.append((before.date(), day.date(), after.date(), day.month % 3 == 0))
    sched = pd.DataFrame(rows, columns=["cutoff", "decision", "execution", "quarterly"])
    return levels, macro, sched


def test_approaches_a_b_c_strictly_causal_and_purged():
    """Mutating prices and macro strictly > cutoff[k] must not change any A, B, or purged C signal at decision[k]."""
    levels, macro, sched = _synthetic_macro_and_sectors(n_days=2100, seed=31)
    sectors = list(levels.columns[:-1])

    base_a = compute_fixed_macro_signals(macro, sectors, sched)
    base_b, _ = compute_dynamic_macro_signals(levels, macro, sched)
    base_c = compute_predictive_macro_signals(levels, macro, sched, horizon_months=3, min_train_obs=48, ridge_alpha=50.0)

    # Pick a decision well after 5Y beta warmup AND 48M purged Ridge warmup
    target = sched.iloc[-6]
    cut_ts = pd.Timestamp(target["cutoff"])
    dec_ts = pd.Timestamp(target["decision"])

    # Corrupt EVERYTHING strictly after cutoff[k] (including decision[k], execution[k], and future 3M returns of k-1, k-2)
    mut_levels = levels.copy()
    mut_macro = macro.copy()
    mut_levels.loc[mut_levels.index > cut_ts, :] *= 6.0
    mut_macro.loc[mut_macro.index > cut_ts, :] = -15.0

    mut_a = compute_fixed_macro_signals(mut_macro, sectors, sched)
    mut_b, _ = compute_dynamic_macro_signals(mut_levels, mut_macro, sched)
    mut_c = compute_predictive_macro_signals(mut_levels, mut_macro, sched, horizon_months=3, min_train_obs=48, ridge_alpha=50.0)

    for base_dict, mut_dict in ((base_a, mut_a), (base_b, mut_b), (base_c, mut_c)):
        for sig_name, bdf in base_dict.items():
            assert bdf.loc[dec_ts].notna().all(), f"Expected valid values at {dec_ts} for {sig_name}"
            pd.testing.assert_series_equal(
                bdf.loc[dec_ts],
                mut_dict[sig_name].loc[dec_ts],
                check_exact=False,
                rtol=1e-11,
                atol=1e-11,
            )


def test_fixed_matrix_and_dynamic_beta_economic_orientation():
    """An oil + rate + stress shock must rank Energy > Tech on fixed matrix and on dynamic oil beta."""
    levels, macro, sched = _synthetic_macro_and_sectors(n_days=1400, seed=55)
    sectors = list(levels.columns[:-1])

    # Inject a strong 3-month oil + rate + credit stress shock right before the last cutoff
    macro_shock = macro.copy()
    macro_shock.iloc[-70:, macro_shock.columns.get_loc("log_brent")] += np.linspace(0.0, 0.60, 70)
    macro_shock.iloc[-70:, macro_shock.columns.get_loc("rate_10y")] += np.linspace(0.0, 2.0, 70)
    macro_shock.iloc[-70:, macro_shock.columns.get_loc("credit_baa")] += np.linspace(0.0, 1.5, 70)

    sig_a = compute_fixed_macro_signals(macro_shock, sectors, sched)
    dec_last = pd.Timestamp(sched.iloc[-1]["decision"])
    s3m = sig_a["macro_fixed_3m"].loc[dec_last]
    assert s3m["MSCI_USA_ENERGY_NET_USD"] > s3m["MSCI_USA_TECHNOLOGY_NET_USD"]
    assert s3m["MSCI_USA_ENERGY_NET_USD"] > s3m["MSCI_USA_CONSUMER_DISCRETIONARY_NET_USD"]

    # Dynamic beta recovery on synthetic data where Energy has +0.5 oil beta and Tech has -0.4 oil beta
    sig_b, beta_df = compute_dynamic_macro_signals(levels, macro_shock, sched)
    assert set(MACRO_BETA_COLS).issubset(beta_df.columns)
    oil_proj = sig_b["macro_beta_log_brent"].loc[dec_last]
    assert oil_proj["MSCI_USA_ENERGY_NET_USD"] > oil_proj["MSCI_USA_TECHNOLOGY_NET_USD"]
