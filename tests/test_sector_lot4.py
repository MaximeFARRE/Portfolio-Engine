"""Independent causality, timezone safety, orthogonalization, and orientation tests for Lot 4."""

from __future__ import annotations

from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

LOT3_DIR = Path(__file__).parents[1] / "docs/recherche/secteurs/lot3"
LOT4_DIR = Path(__file__).parents[1] / "docs/recherche/secteurs/lot4"
for _d in (LOT3_DIR, LOT4_DIR):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

from signals import compute_all_lot3_signals  # noqa: E402
from signals_lot4 import (  # noqa: E402
    LOT4_FAMILIES,
    compute_asymmetric_risk_signals,
    compute_international_signals,
    orthogonalize_signal,
)


def _synthetic_region(n_days: int = 700, seed: int = 11, prefix: str = "US") -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2020-01-02", periods=n_days)
    mkt_r = rng.normal(0.0004, 0.01, size=n_days)
    d_rate = rng.normal(0.0, 0.03, size=n_days)
    style = rng.normal(0.0, 0.005, size=n_days)
    oil = rng.normal(0.0, 0.02, size=n_days)

    parent = pd.Series(100.0 * np.cumprod(1.0 + mkt_r), index=dates, name=f"{prefix}_PARENT")
    cols = {}
    for i in range(10):
        beta = 0.65 + 0.09 * i
        r = beta * mkt_r + rng.normal(0.00004 * (i - 5), 0.006, size=n_days)
        cols[f"{prefix}_SEC_{i}"] = 100.0 * np.cumprod(1.0 + r)
    levels = pd.DataFrame(cols, index=dates)
    levels[f"{prefix}_PARENT"] = parent

    factors = pd.DataFrame(
        {"mkt": mkt_r, "d_rate": d_rate, "style_vg": style, "oil": oil},
        index=dates,
    )
    rows = []
    for before, day, after in zip(dates, dates[1:], dates[2:]):
        if day >= dates[540] and day.month != after.month:
            rows.append((before.date(), day.date(), after.date(), day.month % 3 == 0))
    sched = pd.DataFrame(rows, columns=["cutoff", "decision", "execution", "quarterly"])
    return levels, sched, factors


def test_asymmetric_risk_signals_strictly_causal_after_cutoff():
    """Mutating prices strictly after cutoff[k] must not alter any asymmetric risk signal at decision[k]."""
    levels, sched, _ = _synthetic_region(seed=17, prefix="US")
    base = compute_asymmetric_risk_signals(levels, sched)

    risk_names = [k for k, fam in LOT4_FAMILIES.items() if fam == "Risque asymétrique"] + ["neg_vol_126d"]
    assert set(risk_names).issubset(base.keys())

    target = sched.iloc[2]
    cut_ts = pd.Timestamp(target["cutoff"])
    dec_ts = pd.Timestamp(target["decision"])

    mut_levels = levels.copy()
    mut_levels.loc[mut_levels.index > cut_ts, :] *= 4.0
    mutated = compute_asymmetric_risk_signals(mut_levels, sched)

    for sig_name in risk_names:
        pd.testing.assert_series_equal(
            base[sig_name].loc[dec_ts],
            mutated[sig_name].loc[dec_ts],
            check_exact=False,
            rtol=1e-12,
            atol=1e-12,
        )


def test_international_signals_respect_cutoff_timezone_and_extra_lag():
    """Mutating foreign prices/factors on decision[k] (strictly > cutoff[k]) must never leak into local decision[k]."""
    eu_levels, eu_sched, eu_fac = _synthetic_region(seed=21, prefix="EU")
    us_levels, _, us_fac = _synthetic_region(seed=29, prefix="US")
    eu_sectors = list(eu_levels.columns[:-1])

    eu_lot3 = compute_all_lot3_signals(eu_levels, eu_sched, factor_returns=eu_fac)
    base_intl = compute_international_signals(eu_lot3, us_levels, us_fac, eu_sched, eu_sectors, extra_lag_sessions=0)

    target = eu_sched.iloc[2]
    cut_ts = pd.Timestamp(target["cutoff"])
    dec_ts = pd.Timestamp(target["decision"])

    # Corrupt US data on decision[k] itself (simulating later NY close on the same calendar day) and beyond
    mut_us_levels = us_levels.copy()
    mut_us_fac = us_fac.copy()
    mut_us_levels.loc[mut_us_levels.index > cut_ts, :] *= 5.0
    mut_us_fac.loc[mut_us_fac.index > cut_ts, :] = -7.5

    mut_intl = compute_international_signals(
        eu_lot3, mut_us_levels, mut_us_fac, eu_sched, eu_sectors, extra_lag_sessions=0
    )

    intl_names = [k for k, fam in LOT4_FAMILIES.items() if fam == "Confirmation internationale"]
    assert set(intl_names) == set(base_intl.keys())
    for sig_name in intl_names:
        pd.testing.assert_series_equal(
            base_intl[sig_name].loc[dec_ts],
            mut_intl[sig_name].loc[dec_ts],
            check_exact=False,
            rtol=1e-12,
            atol=1e-12,
        )

    # With extra_lag_sessions=1, even mutating cutoff[k] itself must not alter the foreign signal at decision[k]
    base_lag1 = compute_international_signals(eu_lot3, us_levels, us_fac, eu_sched, eu_sectors, extra_lag_sessions=1)
    mut_at_cut = us_levels.copy()
    mut_fac_cut = us_fac.copy()
    mut_at_cut.loc[mut_at_cut.index >= cut_ts, :] *= 0.2
    mut_fac_cut.loc[mut_fac_cut.index >= cut_ts, :] = 3.3
    mut_lag1 = compute_international_signals(eu_lot3, mut_at_cut, mut_fac_cut, eu_sched, eu_sectors, extra_lag_sessions=1)

    for sig_name in intl_names:
        pd.testing.assert_series_equal(
            base_lag1[sig_name].loc[dec_ts],
            mut_lag1[sig_name].loc[dec_ts],
            check_exact=False,
            rtol=1e-12,
            atol=1e-12,
        )


def test_orthogonalize_signal_removes_control_correlation():
    """Cross-sectional residuals must have zero mean and zero correlation with each control column."""
    rng = np.random.default_rng(42)
    dates = pd.date_range("2022-01-31", periods=12, freq="ME")
    cols = [f"S{i}" for i in range(10)]
    c1 = pd.DataFrame(rng.normal(size=(12, 10)), index=dates, columns=cols)
    c2 = pd.DataFrame(rng.normal(size=(12, 10)), index=dates, columns=cols)
    pure = pd.DataFrame(rng.normal(size=(12, 10)), index=dates, columns=cols)
    target = 2.0 * c1 - 1.5 * c2 + pure

    resid = orthogonalize_signal(target, [c1, c2])
    for dt in dates:
        r = resid.loc[dt].to_numpy()
        assert np.mean(r) == pytest.approx(0.0, abs=1e-10)
        assert np.corrcoef(r, c1.loc[dt].to_numpy())[0, 1] == pytest.approx(0.0, abs=1e-10)
        assert np.corrcoef(r, c2.loc[dt].to_numpy())[0, 1] == pytest.approx(0.0, abs=1e-10)


def test_fragility_and_double_weak_orientation():
    """A distressed sector (drawdown + vol spike + high down-beta) must rank lowest on fragility_combo."""
    rng = np.random.default_rng(99)
    n_days = 400
    dates = pd.bdate_range("2021-01-04", periods=n_days)
    mkt_r = rng.normal(0.0002, 0.01, size=n_days)
    cols = {}
    for i in range(10):
        r = 1.0 * mkt_r + rng.normal(0.0, 0.004, size=n_days)
        if i == 0:
            # Make sector 0 distressed: extra negative sensitivity on down days + recent relative drawdown & vol spike
            down_extra = np.where(mkt_r < 0, 1.5 * mkt_r, 0.0)
            r = r + down_extra
            r[-30:] += rng.normal(-0.006, 0.025, size=30)
        cols[f"S{i}"] = 100.0 * np.cumprod(1.0 + r)
    levels = pd.DataFrame(cols, index=dates)
    levels["PARENT"] = 100.0 * np.cumprod(1.0 + mkt_r)
    sched = pd.DataFrame(
        [(dates[-3].date(), dates[-2].date(), dates[-1].date(), True)],
        columns=["cutoff", "decision", "execution", "quarterly"],
    )

    risk = compute_asymmetric_risk_signals(levels, sched)
    dec_ts = pd.Timestamp(dates[-2].date())
    frag = risk["fragility_combo"].loc[dec_ts]
    assert frag.idxmin() == "S0"
    assert risk["rel_drawdown_252d"].loc[dec_ts].idxmin() == "S0"
    assert risk["neg_downside_beta_126d"].loc[dec_ts].idxmin() == "S0"
    assert risk["neg_vol_ratio_21_126"].loc[dec_ts].idxmin() == "S0"
