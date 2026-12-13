"""Independent tests for Lot 11 purged walk-forward boundaries and candidate scoring."""

from __future__ import annotations

from pathlib import Path
import sys

import numpy as np
import pandas as pd

LOT11_DIR = Path(__file__).parents[1] / "docs/recherche/secteurs/lot11"
if str(LOT11_DIR) not in sys.path:
    sys.path.insert(0, str(LOT11_DIR))

from walkforward_lot11 import purged_training_dates, score_candidate_on_dates  # noqa: E402


def test_purged_training_dates_drops_overlapping_3m_horizons():
    """Decisions in Oct/Nov/Dec 2015 whose 3M forward return finishes in 2016 must be purged for train_end=2015-12-31."""
    dec_dates = pd.date_range("2015-01-30", periods=15, freq="ME")
    exec_dates = dec_dates + pd.Timedelta(days=2)
    sched = pd.DataFrame({"decision": dec_dates.date, "execution": exec_dates.date})
    valid = pd.DatetimeIndex(dec_dates)

    kept = purged_training_dates(sched, valid, train_end="2015-12-31", horizon_months=3)
    # Only decisions whose execution[i+3] <= 2015-12-31 survive -> Jan..Aug 2015 (8 dates; Sep 30 + 3M -> Jan 2, 2016!)
    assert pd.Timestamp("2015-08-31") in kept
    assert pd.Timestamp("2015-09-30") not in kept
    assert pd.Timestamp("2015-10-31") not in kept
    assert pd.Timestamp("2015-11-30") not in kept
    assert pd.Timestamp("2015-12-31") not in kept
    assert len(kept) == 8


def test_score_candidate_prefers_predictive_signal_over_anti_signal():
    rng = np.random.default_rng(19)
    dates = pd.date_range("2018-01-31", periods=24, freq="ME")
    sectors = [f"S{i}" for i in range(10)]
    fwd = pd.DataFrame(rng.normal(0.01, 0.04, size=(24, 10)), index=dates, columns=sectors)

    def _bot3(base, d_sc, _a_sc, _spec):
        order = np.argsort(d_sc, kind="mergesort")
        w = base.copy()
        w[order[:3]] = 0.0
        return w / w.sum()

    ir_good = score_candidate_on_dates(fwd, fwd, fwd, dates, ("A", 3), _bot3)
    ir_bad = score_candidate_on_dates(-fwd, -fwd, fwd, dates, ("A", 3), _bot3)
    assert ir_good > 0.5
    assert ir_bad < -0.5
