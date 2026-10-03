"""Portfolio health monitoring, allocation drift detection, and risk alerts."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from math import isfinite

import pandas as pd

from portfolio_engine.analytics.returns import (
    annualized_volatility,
)
from portfolio_engine.portfolio.state import Allocation


class AlertSeverity(StrEnum):
    """Severity level of a portfolio monitoring alert."""

    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


@dataclass(frozen=True, slots=True)
class MonitoringAlert:
    """An alert raised during real-time or periodic portfolio monitoring."""

    severity: AlertSeverity
    category: str
    message: str
    current_value: float
    threshold_value: float


@dataclass(frozen=True, slots=True)
class AllocationDrift:
    """Detailed drift analysis for a single instrument or cash holding."""

    asset: str
    target_weight: float
    current_weight: float
    absolute_drift: float
    relative_drift: float
    rebalance_required: bool


@dataclass(frozen=True, slots=True)
class RiskLimits:
    """Configurable risk and compliance limits for portfolio surveillance."""

    max_drawdown_limit: float = -0.15
    max_volatility_limit: float = 0.25
    max_single_asset_weight: float = 0.40
    max_gross_leverage: float = 1.0
    drift_absolute_tolerance: float = 0.05
    drift_relative_tolerance: float = 0.20


def check_allocation_drift(
    current_weights: pd.Series[float] | Mapping[str, float],
    target_weights: pd.Series[float] | Mapping[str, float] | Allocation,
    *,
    drift_absolute_tolerance: float = 0.05,
    drift_relative_tolerance: float = 0.20,
) -> list[AllocationDrift]:
    """Calculate asset weight drifts against target allocation.

    Args:
        current_weights: Current observed portfolio weights.
        target_weights: Target weights (Series, Mapping, or Allocation).
        drift_absolute_tolerance: Maximum allowed absolute weight discrepancy.
        drift_relative_tolerance: Maximum allowed relative discrepancy.

    Returns:
        List of AllocationDrift records per asset.
    """
    w_curr = _to_weights_dict(current_weights)
    w_tgt = _allocation_to_weights_dict(target_weights)

    all_assets = sorted(set(w_curr.keys()) | set(w_tgt.keys()))
    drifts: list[AllocationDrift] = []

    for asset in all_assets:
        c_val = w_curr.get(asset, 0.0)
        t_val = w_tgt.get(asset, 0.0)
        abs_diff = c_val - t_val
        rel_diff = (
            abs_diff / t_val if t_val > 1e-6 else (0.0 if abs_diff == 0.0 else 1.0)
        )

        needs_rebalance = abs(abs_diff) > drift_absolute_tolerance or (
            t_val > 1e-6 and abs(rel_diff) > drift_relative_tolerance
        )

        drifts.append(
            AllocationDrift(
                asset=asset,
                target_weight=t_val,
                current_weight=c_val,
                absolute_drift=abs_diff,
                relative_drift=rel_diff,
                rebalance_required=needs_rebalance,
            )
        )

    return drifts


def check_portfolio_health(
    *,
    current_weights: pd.Series[float] | Mapping[str, float],
    target_weights: pd.Series[float] | Mapping[str, float] | Allocation | None = None,
    risk_limits: RiskLimits | None = None,
    nav_history: pd.Series[float] | None = None,
    recent_returns: pd.Series[float] | None = None,
) -> list[MonitoringAlert]:
    """Perform health checks on portfolio weights, drawdowns, and volatility.

    Args:
        current_weights: Observed weights per asset.
        target_weights: Optional target allocation to monitor drift.
        risk_limits: Configurable thresholds (defaults to standard limits).
        nav_history: NAV series to evaluate running drawdown against limits.
        recent_returns: Return series (e.g. 30d) to evaluate current volatility.

    Returns:
        List of MonitoringAlert objects for any triggered limit breaches.
    """
    limits = risk_limits or RiskLimits()
    alerts: list[MonitoringAlert] = []

    w_curr = _to_weights_dict(current_weights)

    # 1. Concentration limit check
    for asset, weight in w_curr.items():
        if asset.upper() == "CASH":
            continue
        if weight > limits.max_single_asset_weight:
            msg = (
                f"Asset '{asset}' weight ({weight:.1%}) exceeds limit "
                f"({limits.max_single_asset_weight:.1%})"
            )
            alerts.append(
                MonitoringAlert(
                    severity=AlertSeverity.WARNING,
                    category="CONCENTRATION_LIMIT",
                    message=msg,
                    current_value=weight,
                    threshold_value=limits.max_single_asset_weight,
                )
            )

    # 2. Gross leverage check
    gross_exposure = sum(abs(w) for k, w in w_curr.items() if k.upper() != "CASH")
    if gross_exposure > limits.max_gross_leverage:
        msg = (
            f"Gross exposure ({gross_exposure:.1%}) exceeds maximum limit "
            f"({limits.max_gross_leverage:.1%})"
        )
        alerts.append(
            MonitoringAlert(
                severity=AlertSeverity.CRITICAL,
                category="LEVERAGE_LIMIT",
                message=msg,
                current_value=gross_exposure,
                threshold_value=limits.max_gross_leverage,
            )
        )

    # 3. Allocation drift check
    if target_weights is not None:
        drift_records = check_allocation_drift(
            current_weights,
            target_weights,
            drift_absolute_tolerance=limits.drift_absolute_tolerance,
            drift_relative_tolerance=limits.drift_relative_tolerance,
        )
        for d in drift_records:
            if d.rebalance_required:
                msg = (
                    f"Asset '{d.asset}' drift {d.absolute_drift:+.1%} "
                    f"(target {d.target_weight:.1%}, curr {d.current_weight:.1%})"
                )
                alerts.append(
                    MonitoringAlert(
                        severity=AlertSeverity.INFO,
                        category="ALLOCATION_DRIFT",
                        message=msg,
                        current_value=d.current_weight,
                        threshold_value=d.target_weight,
                    )
                )

    # 4. Drawdown limit check
    if nav_history is not None and len(nav_history) > 1:
        cur_dd = float((nav_history.iloc[-1] / nav_history.cummax().iloc[-1]) - 1.0)
        if cur_dd < limits.max_drawdown_limit:
            msg = (
                f"Current drawdown ({cur_dd:.2%}) breached max limit "
                f"({limits.max_drawdown_limit:.2%})"
            )
            alerts.append(
                MonitoringAlert(
                    severity=AlertSeverity.CRITICAL,
                    category="DRAWDOWN_LIMIT",
                    message=msg,
                    current_value=cur_dd,
                    threshold_value=limits.max_drawdown_limit,
                )
            )

    # 5. Volatility limit check
    if recent_returns is not None and len(recent_returns) > 5:
        vol = float(annualized_volatility(recent_returns, periods_per_year=252.0))
        if vol > limits.max_volatility_limit:
            msg = (
                f"Current volatility ({vol:.2%}) exceeds risk limit "
                f"({limits.max_volatility_limit:.2%})"
            )
            alerts.append(
                MonitoringAlert(
                    severity=AlertSeverity.WARNING,
                    category="VOLATILITY_LIMIT",
                    message=msg,
                    current_value=vol,
                    threshold_value=limits.max_volatility_limit,
                )
            )

    return alerts


def _to_weights_dict(
    weights: pd.Series[float] | Mapping[str, float],
) -> dict[str, float]:
    if isinstance(weights, pd.Series):
        d = {str(k): float(v) for k, v in weights.to_dict().items()}
    elif isinstance(weights, Mapping):
        d = {str(k): float(v) for k, v in weights.items()}
    else:
        raise TypeError("weights must be a pandas Series or Mapping")

    for k, v in d.items():
        if not isfinite(v):
            raise ValueError(f"weight for '{k}' must be finite")
    return d


def _allocation_to_weights_dict(
    target: pd.Series[float] | Mapping[str, float] | Allocation,
) -> dict[str, float]:
    if isinstance(target, Allocation):
        d = {inst.symbol: float(w) for inst, w in target.weights.items()}
        if target.cash_weight != 0.0:
            d["CASH"] = float(target.cash_weight)
        return d
    return _to_weights_dict(target)
