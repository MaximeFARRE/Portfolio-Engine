"""Causal allocation rules; decision dates are distinct from execution dates."""

import math
from typing import Mapping

import financial_data as fd
import pandas as pd

from portfolio_engine.data import validate_levels


_TREND = {"window": 20, "threshold": 0.0, "allocation": 1.0}
_FAMILIES = {
    "buy_hold": ("Keep the initial allocation without rebalancing.", {}, True),
    "equal_weight": ("Allocate equally to all assets at each decision.", {}, True),
    "fixed_allocation": ("Restore configured weights at each decision.", {}, True),
    "sma": ("Invest above the trailing SMA.", _TREND, False),
    "ema": ("Invest above the trailing EMA.", _TREND, False),
    "absolute_momentum": ("Invest when trailing return exceeds the threshold.", _TREND, False),
    "relative_momentum": ("Invest in the best trailing performer.", {"window": 20, "allocation": 1.0}, False),
    "dual_momentum": ("Invest in the best performer if it passes an absolute threshold.",
                      {**_TREND, "absolute_window": None}, False),
    "volatility_targeting": ("Scale the first asset to a target annual volatility.",
                             {"window": 20, "annualization": 252, "target_volatility": .1,
                              "max_allocation": 1.0}, False),
    "portfolio_volatility_targeting": ("Scale the initial multi-asset allocation to a target annual volatility.",
                                       {"window": 20, "annualization": 252, "target_volatility": .1,
                                        "max_allocation": 1.0}, False),
    "leveraged_rotation": ("Switch between x1 and x2 instruments using x1 momentum.", _TREND, False),
}
STRATEGIES = {name: spec[0] for name, spec in _FAMILIES.items()}
PARAMETERS = {name: dict(spec[1]) for name, spec in _FAMILIES.items()}
PASSIVE = {name for name, spec in _FAMILIES.items() if spec[2]}
FREQUENCIES = {"daily": None, "weekly": "W", "monthly": "M", "quarterly": "Q"}


def describe_strategy(name):
    return {"name": name, "description": STRATEGIES[name], "parameters": PARAMETERS[name],
            "frequency": list(FREQUENCIES), "availability_lag": 1,
            "constraints": ["max_weights", "min_exposure", "max_exposure"]}


def strategy_parameters(name, params):
    """Validate a family configuration without loading financial series."""
    if name not in PARAMETERS:
        raise ValueError(f"Unknown strategy: {name}")
    given = dict(params or {})
    defaults = PARAMETERS[name]
    if set(given) - set(defaults):
        raise ValueError("Unknown strategy parameter")
    params = {**defaults, **given}
    window = params.get("window", 20)
    if isinstance(window, bool) or not isinstance(window, int) or window < 1:
        raise ValueError("window must be a positive integer")
    if name in {"volatility_targeting", "portfolio_volatility_targeting"} and window < 2:
        raise ValueError("Volatility window must be at least two returns")
    absolute_window = params.get("absolute_window")
    if absolute_window is None:
        absolute_window = window
    if isinstance(absolute_window, bool) or not isinstance(absolute_window, int) or absolute_window < 1:
        raise ValueError("absolute_window must be a positive integer")
    threshold = float(params.get("threshold", 0.0))
    allocation = float(params.get("allocation", 1.0))
    if not math.isfinite(threshold) or not math.isfinite(allocation) or not 0 <= allocation <= 1:
        raise ValueError("Invalid threshold or allocation")
    if name in {"volatility_targeting", "portfolio_volatility_targeting"}:
        ann = params["annualization"]
        if type(ann) is not int or not 1 <= ann <= 366:
            raise ValueError("annualization must be an integer between 1 and 366")
        target = float(params["target_volatility"])
        maximum = float(params["max_allocation"])
        if not math.isfinite(target) or target <= 0:
            raise ValueError("Invalid volatility target")
        if not math.isfinite(maximum) or not 0 <= maximum <= 1:
            raise ValueError("Invalid maximum allocation")
    return params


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
    decision_start: pd.Timestamp | None = None,
) -> dict[str, dict[str, float]]:
    """Return decision-date targets; execution is performed once by the BT engine.

    Input rows are observations, not proof of publication. The lag explicitly
    limits the information used, but cannot reconstruct revisions or prove PIT.
    """
    if name not in STRATEGIES:
        raise ValueError(f"Unknown strategy: {name}")
    if frequency not in FREQUENCIES:
        raise ValueError("Unknown decision frequency")
    if not isinstance(availability_lag, int) or isinstance(availability_lag, bool) or availability_lag < 1:
        raise ValueError("availability_lag must be at least one session")
    validate_levels(levels)
    if set(levels.columns) != set(initial_weights):
        raise ValueError("Initial weights must define exactly the level columns")
    assets = list(levels.columns)
    params = strategy_parameters(name, params)
    window = params.get("window", 20)
    absolute_window = params.get("absolute_window") or window
    threshold = float(params.get("threshold", 0.0))
    allocation = float(params.get("allocation", 1.0))
    if name == "leveraged_rotation" and len(assets) != 2:
        raise ValueError("leveraged_rotation requires exactly two assets: x1 then x2")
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
    elif name == "portfolio_volatility_targeting":
        annualization = params.get("annualization", 252)
        vol_target = float(params.get("target_volatility", 0.10))
        max_allocation = float(params.get("max_allocation", 1.0))
        raw_sleeve = {a: float(initial_weights[a]) for a in assets}
        if any(not math.isfinite(v) or v < 0 for v in raw_sleeve.values()):
            raise ValueError("Initial weights must be finite and non-negative")
        sleeve_sum = sum(raw_sleeve.values())
        if sleeve_sum <= 0:
            raise ValueError("portfolio_volatility_targeting requires positive initial weights")
        sleeve = {a: v / sleeve_sum for a, v in raw_sleeve.items()}
        sleeve_returns = levels.pct_change(fill_method=None).mul(pd.Series(sleeve), axis=1).sum(axis=1, min_count=len(assets))
        indicator = sleeve_returns.rolling(window, min_periods=window).std(ddof=1) * math.sqrt(annualization)
    else:
        indicator = None

    results = {}
    index = levels.index
    periods = None if frequency == "daily" else index.to_period(FREQUENCIES[frequency])
    first = 0 if decision_start is None else index.searchsorted(decision_start)
    for i in range(first, len(index) - 1):
        if periods is not None and i != first and periods[i] == periods[i - 1]:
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
            elif name == "portfolio_volatility_targeting":
                scale = min(vol_target / value, max_allocation) if value > 0 else 0.0
                weights = {a: sleeve[a] * scale for a in assets}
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
