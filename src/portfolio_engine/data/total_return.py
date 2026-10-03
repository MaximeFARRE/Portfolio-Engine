"""Deterministic Total Return reconstruction from raw prices and corporate actions."""

from __future__ import annotations

import numpy as np
import pandas as pd


def compute_total_return_series(
    raw_prices: pd.Series[float],
    corporate_actions: pd.DataFrame | None = None,
    *,
    initial_value: float = 100.0,
) -> pd.Series[float]:
    """Reconstruct an exact, point-in-time Total Return index.

    Compounds daily returns accounting for observable closing prices,
    cash dividends, and stock splits:
        R_t = (Close_t * Split_t + Dividend_t) / Close_{t-1} - 1
        TR_t = TR_{t-1} * (1 + R_t)

    Args:
        raw_prices: Daily observable closing prices with DatetimeIndex.
        corporate_actions: DataFrame containing 'timestamp', 'action_type', 'value'.
        initial_value: Starting index value on the first observation date.

    Returns:
        pd.Series[float] of total return index values aligned with raw_prices.
    """
    if not isinstance(raw_prices, pd.Series):
        raise TypeError("raw_prices must be a pandas Series")
    if raw_prices.empty or len(raw_prices) < 1:
        raise ValueError("raw_prices must be non-empty")
    if not isinstance(raw_prices.index, pd.DatetimeIndex):
        raise ValueError("raw_prices must have a DatetimeIndex")
    if raw_prices.index.has_duplicates or not raw_prices.index.is_monotonic_increasing:
        raise ValueError("raw_prices index must be strictly increasing and unique")
    if (raw_prices <= 0.0).any() or not np.isfinite(raw_prices.to_numpy()).all():
        raise ValueError("raw_prices must be finite and positive")

    dividends = pd.Series(0.0, index=raw_prices.index, dtype=float)
    splits = pd.Series(1.0, index=raw_prices.index, dtype=float)

    if corporate_actions is not None and not corporate_actions.empty:
        actions_df = corporate_actions.copy()
        actions_df["timestamp"] = pd.to_datetime(actions_df["timestamp"], utc=True)
        # Match actions by date or timestamp
        for _, row in actions_df.iterrows():
            act_ts = row["timestamp"]
            # Find closest date matching raw_prices index
            matched_idx = raw_prices.index[raw_prices.index.date == act_ts.date()]
            if len(matched_idx) > 0:
                idx = matched_idx[0]
                act_type = str(row["action_type"]).lower()
                val = float(row["value"])
                if act_type == "dividend":
                    dividends.loc[idx] += val
                elif act_type == "split" and val > 0.0:
                    splits.loc[idx] *= val

    # Calculate daily total returns
    n = len(raw_prices)
    tr_values = np.zeros(n, dtype=float)
    tr_values[0] = initial_value

    prices_arr = raw_prices.to_numpy(dtype=float)
    div_arr = dividends.to_numpy(dtype=float)
    split_arr = splits.to_numpy(dtype=float)

    for t in range(1, n):
        # Return on holding from t-1 to t
        daily_return = (prices_arr[t] * split_arr[t] + div_arr[t]) / prices_arr[
            t - 1
        ] - 1.0
        tr_values[t] = tr_values[t - 1] * (1.0 + daily_return)

    return pd.Series(
        tr_values,
        index=raw_prices.index,
        name=f"{raw_prices.name or 'Asset'}_TR",
        dtype=float,
    )
