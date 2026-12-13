"""Lot 11: Purged Expanding Walk-Forward Validation & Cross-Geography (US <-> EU) Generalization.

Implements the exact 6-block expanding walk-forward protocol from Section 11.1 of the research plan
and the 5 cross-geography experiments from Section 11.2, with strict 3-month forward-return purging
so NO training observation overlaps the evaluation block.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# Exact 6 expanding walk-forward blocks from Section 11.1 of the research plan
# Format: (block_name, train_end_cutoff_inclusive, eval_start, eval_end)
WF_BLOCKS_10SEC: tuple[tuple[str, str, str, str], ...] = (
    ("2010-2012", "2009-12-31", "2010-01-01", "2012-12-31"),
    ("2013-2015", "2012-12-31", "2013-01-01", "2015-12-31"),
    ("2016-2018", "2015-12-31", "2016-01-01", "2018-12-31"),
    ("2019-2021", "2018-12-31", "2019-01-01", "2021-12-31"),
    ("2022-2024", "2021-12-31", "2022-01-01", "2024-12-31"),
    ("2025-2026", "2024-12-31", "2025-01-01", "2026-12-11"),
)

# Separate shorter schedule for the 11-sector post-2016 universe (with Real Estate)
WF_BLOCKS_11SEC: tuple[tuple[str, str, str, str], ...] = (
    ("2020-2022", "2019-12-31", "2020-01-01", "2022-12-31"),
    ("2023-2026", "2022-12-31", "2023-01-01", "2026-12-11"),
)

# Compact candidate family of fixed economic blends over the 4 validated pillars
# (rmom_mkt_12_1m, intl_other_rmom_12_1m, macro_beta_credit_baa, macro_fixed_6m)
# + weighting rule — kept deliberately small & interpretable to test cross-geography selection!
CANDIDATE_CONFIGS: list[tuple[str, tuple[float, float, float, float], tuple]] = [
    ("C1_RmomIntl_Bot3", (0.55, 0.45, 0.00, 0.00), ("A", 3)),
    ("C2_RmomIntl_Cond", (0.55, 0.45, 0.00, 0.00), ("B", -0.5)),
    ("C3_M3_Bot3", (0.35, 0.30, 0.20, 0.15), ("A", 3)),
    ("C4_M3_Cond-0.5", (0.35, 0.30, 0.20, 0.15), ("B", -0.5)),
    ("C5_M3_Dual_lam0.5", (0.35, 0.30, 0.20, 0.15), ("F", "conditional", -0.5, 0, 0.5)),
    ("C6_M3_Lin_lam1.0", (0.35, 0.30, 0.20, 0.15), ("C", 1.0)),
    ("C7_MacroHeavy_Cond", (0.25, 0.25, 0.25, 0.25), ("B", -0.5)),
    ("C8_MacroHeavy_Dual", (0.25, 0.25, 0.25, 0.25), ("F", "conditional", -0.5, 0, 0.5)),
]


def purged_training_dates(
    sched: pd.DataFrame,
    valid_dates: pd.DatetimeIndex,
    train_end: str,
    *,
    horizon_months: int = 3,
) -> pd.DatetimeIndex:
    """Return decision dates `s` whose forward 3M return (`execution[s + h]`) completes strictly <= `train_end`.

    This enforces an exact 3-month purge between training and evaluation windows.
    """
    end_ts = pd.Timestamp(train_end)
    dec_list = [pd.Timestamp(d) for d in sched["decision"]]
    exec_list = [pd.Timestamp(d) for d in sched["execution"]]
    valid_set = set(valid_dates)

    kept = []
    for i in range(len(dec_list) - horizon_months):
        dec_ts = dec_list[i]
        fwd_end = exec_list[i + horizon_months]
        if dec_ts in valid_set and fwd_end <= end_ts:
            kept.append(dec_ts)
    return pd.DatetimeIndex(kept)


def score_candidate_on_dates(
    score_df: pd.DataFrame,
    attract_df: pd.DataFrame,
    fwd_sec_3m: pd.DataFrame,
    dates: pd.DatetimeIndex,
    method_spec: tuple,
    weight_fn_dispatch,
) -> float:
    """Compute annualized information ratio of 3M active return on a purged training date set."""
    common = dates.intersection(score_df.dropna().index).intersection(fwd_sec_3m.dropna().index)
    if len(common) < 6:
        return -1e9
    sectors = list(fwd_sec_3m.columns)
    n_sec = len(sectors)
    base = np.full(n_sec, 1.0 / n_sec, dtype=float)
    acts = []
    for dt in common:
        d_sc = score_df.loc[dt, sectors].to_numpy(dtype=float)
        a_sc = attract_df.loc[dt, sectors].to_numpy(dtype=float)
        w = weight_fn_dispatch(base, d_sc, a_sc, method_spec)
        r = fwd_sec_3m.loc[dt, sectors].to_numpy(dtype=float)
        acts.append(float(np.dot(w - base, r)))
    arr = np.asarray(acts, dtype=float)
    sd = float(arr.std(ddof=1))
    if sd <= 1e-12:
        return 0.0
    return float(arr.mean() / sd)
