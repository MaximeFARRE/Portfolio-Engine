"""Causal allocation rules; decision dates are distinct from execution dates."""

import math
from typing import Mapping

import financial_data as fd
import pandas as pd


STRATEGIES = {
    "buy_hold": "Keep the initial allocation without rebalancing.",
    "equal_weight": "Allocate equally to all assets at each decision.",
    "fixed_allocation": "Restore configured weights at each decision.",
    "sma": "Invest in the first asset when its level exceeds its trailing SMA.",
    "ema": "Invest in the first asset when its level exceeds its trailing EMA.",
    "absolute_momentum": "Invest in the first asset when trailing return is positive.",
    "relative_momentum": "Invest in the asset with the highest trailing return.",
    "dual_momentum": "Invest in the best asset only if its trailing return is positive.",
    "volatility_targeting": "Scale the first asset to a target annual volatility.",
    "leveraged_rotation": "Switch between x1 and x2 instruments using x1 momentum.",
}
PASSIVE = {"buy_hold", "equal_weight", "fixed_allocation"}
PARAMETERS = {
    "buy_hold": {}, "equal_weight": {}, "fixed_allocation": {},
    "sma": {"window": 20, "threshold": 0.0, "allocation": 1.0},
    "ema": {"window": 20, "threshold": 0.0, "allocation": 1.0},
    "absolute_momentum": {"window": 20, "threshold": 0.0, "allocation": 1.0},
    "relative_momentum": {"window": 20, "allocation": 1.0},
    "dual_momentum": {"window": 20, "absolute_window": None, "threshold": 0.0, "allocation": 1.0},
    "volatility_targeting": {"window": 20, "annualization": 252, "target_volatility": .1, "max_allocation": 1.0},
    "leveraged_rotation": {"window": 20, "threshold": 0.0, "allocation": 1.0},
}


def generate_targets(
    levels: pd.DataFrame,
    name: str,
    initial_weights: Mapping[str, float],
    *,
    params: Mapping | None = None,
    frequency: str = "monthly",
    availability_lag: int = 1,
    max_weights: Mapping[str, float] | None = None,
    exposure_factors: Mapping[str, float] | None = None,
    min_exposure: float | None = None,
    max_exposure: float | None = None,
) -> dict[str, dict[str, float]]:
    """Return decision-date targets; execution is performed once by the BT engine.

    Input rows are observations, not proof of publication. The lag explicitly
    limits the information used, but cannot reconstruct revisions or prove PIT.
    """
    if name not in STRATEGIES:
        raise ValueError(f"Unknown strategy: {name}")
    if frequency not in {"daily", "weekly", "monthly", "quarterly"}:
        raise ValueError("Unknown decision frequency")
    if not isinstance(availability_lag, int) or isinstance(availability_lag, bool) or availability_lag < 1:
        raise ValueError("availability_lag must be at least one session")
    if levels.empty or not levels.index.is_unique or not levels.index.is_monotonic_increasing:
        raise ValueError("Levels must be non-empty, sorted and unique")
    if levels.columns.has_duplicates or set(levels.columns) != set(initial_weights):
        raise ValueError("Initial weights must define exactly the level columns")
    assets = list(levels.columns)
    if not pd.api.types.is_datetime64_any_dtype(levels.index) or levels.index.tz is not None:
        raise ValueError("Levels need timezone-naive session dates")
    if not all(pd.api.types.is_numeric_dtype(levels[x]) for x in assets):
        raise ValueError("Levels must be numeric")
    if levels.isna().any().any() or not all(math.isfinite(float(v)) and v > 0 for v in levels.to_numpy().flat):
        raise ValueError("Levels must be finite and positive")
    params = dict(params or {})
    allowed = set(PARAMETERS[name])
    if set(params) - allowed:
        raise ValueError("Unknown strategy parameter")
    window = params.get("window", 20)
    if isinstance(window, bool) or not isinstance(window, int) or window < 1:
        raise ValueError("window must be a positive integer")
    if name == "volatility_targeting" and window < 2:
        raise ValueError("Volatility window must be at least two returns")
    absolute_window = params.get("absolute_window")
    if absolute_window is None:
        absolute_window = window
    if isinstance(absolute_window, bool) or not isinstance(absolute_window, int) or absolute_window < 1:
        raise ValueError("absolute_window must be a positive integer")
    if name == "leveraged_rotation" and len(assets) != 2:
        raise ValueError("leveraged_rotation requires exactly two assets: x1 then x2")
    threshold = float(params.get("threshold", 0.0))
    allocation = float(params.get("allocation", 1.0))
    if not math.isfinite(threshold) or not math.isfinite(allocation) or not 0 <= allocation <= 1:
        raise ValueError("Invalid threshold or allocation")
    if max_weights is not None and (set(max_weights) - set(assets) or any(not math.isfinite(float(v)) or not 0 <= float(v) <= 1 for v in max_weights.values())):
        raise ValueError("Invalid maximum weight")
    if min_exposure is not None or max_exposure is not None:
        if (any(not math.isfinite(v) or v < 0 for v in (min_exposure, max_exposure) if v is not None)
                or exposure_factors is None or set(exposure_factors) != set(assets)
                or (min_exposure is not None and max_exposure is not None and min_exposure > max_exposure)):
            raise ValueError("Exposure limits require finite non-negative factors for every asset")
    if exposure_factors is not None and (set(exposure_factors) != set(assets) or any(not math.isfinite(float(v)) or float(v) < 0 for v in exposure_factors.values())):
        raise ValueError("Invalid exposure factors")
    initial = ({asset: 1 / len(assets) for asset in assets} if name == "equal_weight"
               else {asset: float(initial_weights[asset]) for asset in assets})
    if name in PASSIVE:
        if any(not math.isfinite(v) or v < 0 for v in initial.values()) or sum(initial.values()) > 1 + 1e-10:
            raise ValueError("Initial weights are infeasible")
        if max_weights and any(initial[a] > float(max_weights.get(a, 1)) + 1e-10 for a in assets):
            raise ValueError("Initial maximum weight violated")
        if max_exposure is not None and sum(initial[a] * float(exposure_factors[a]) for a in assets) > max_exposure + 1e-10:
            raise ValueError("Initial maximum exposure violated")
        if min_exposure is not None and sum(initial[a] * float(exposure_factors[a]) for a in assets) < min_exposure - 1e-10:
            raise ValueError("Initial minimum exposure violated")

    if name in {"sma", "ema"}:
        indicator = (fd.sma if name == "sma" else fd.ema)(levels[assets[0]], window)
    elif name in {"absolute_momentum", "relative_momentum", "dual_momentum", "leveraged_rotation"}:
        indicator = pd.DataFrame({asset: fd.momentum(levels[asset], window) for asset in assets})
        absolute = (pd.DataFrame({asset: fd.momentum(levels[asset], absolute_window) for asset in assets})
                    if name == "dual_momentum" else None)
    elif name == "volatility_targeting":
        annualization = params.get("annualization", 252)
        indicator = fd.volatility(levels[assets[0]], window, annualization=annualization)
        vol_target = float(params.get("target_volatility", 0.10))
        max_allocation = float(params.get("max_allocation", 1.0))
        if not math.isfinite(vol_target) or vol_target <= 0 or not math.isfinite(max_allocation) or not 0 <= max_allocation <= 1:
            raise ValueError("Invalid volatility target or maximum allocation")
    else:
        indicator = None

    results = {}
    index = levels.index
    periods = None if frequency == "daily" else index.to_period({"weekly": "W", "monthly": "M", "quarterly": "Q"}[frequency])
    for i in range(len(index) - 1):
        if periods is not None and i and periods[i] == periods[i - 1]:
            continue
        if name == "buy_hold":
            continue
        weights = {asset: 0.0 for asset in assets}
        if name == "equal_weight":
            weights = {asset: 1 / len(assets) for asset in assets}
        elif name == "fixed_allocation":
            weights = {asset: float(initial_weights[asset]) for asset in assets}
        else:
            observed = i - availability_lag
            if observed < 0:
                continue
            value = indicator.iloc[observed]
            if isinstance(value, pd.Series):
                if value.isna().any():
                    continue
            elif pd.isna(value):
                continue
            if name in {"sma", "ema"}:
                weights[assets[0]] = allocation * float(levels.iloc[observed, 0] > value * (1 + threshold))
            elif name == "absolute_momentum":
                weights[assets[0]] = allocation * float(value.iloc[0] > threshold)
            elif name in {"relative_momentum", "dual_momentum"}:
                best = value.idxmax()
                absolute_return = None if absolute is None else absolute.iloc[observed][best]
                if absolute is not None and pd.isna(absolute_return):
                    continue
                if name == "relative_momentum" or absolute_return > threshold:
                    weights[best] = allocation
            elif name == "volatility_targeting":
                weights[assets[0]] = min(vol_target / value, max_allocation) if value > 0 else 0.0
            elif name == "leveraged_rotation":
                weights[assets[1] if value.iloc[0] > threshold else assets[0]] = allocation
        if any(not math.isfinite(v) or v < 0 for v in weights.values()) or sum(weights.values()) > 1 + 1e-10:
            raise ValueError("Strategy weights are infeasible")
        if max_weights and any(weights[a] > float(max_weights.get(a, 1)) + 1e-10 for a in assets):
            raise ValueError(f"Maximum weight violated at {index[i].date()}")
        if max_exposure is not None and sum(weights[a] * float(exposure_factors[a]) for a in assets) > max_exposure + 1e-10:
            raise ValueError(f"Maximum exposure violated at {index[i].date()}")
        if min_exposure is not None and sum(weights[a] * float(exposure_factors[a]) for a in assets) < min_exposure - 1e-10:
            raise ValueError(f"Minimum exposure violated at {index[i].date()}")
        results[index[i].date().isoformat()] = weights
    return results
