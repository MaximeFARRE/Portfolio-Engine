"""Tests for portfolio health monitoring, drift checks, and risk limits."""

from __future__ import annotations

import pandas as pd
import pytest

from portfolio_engine.core.instruments import Instrument
from portfolio_engine.portfolio.state import Allocation
from portfolio_engine.reporting.monitoring import (
    AlertSeverity,
    RiskLimits,
    check_allocation_drift,
    check_portfolio_health,
)


def test_check_allocation_drift() -> None:
    current = {"SPY": 0.70, "TLT": 0.20, "GLD": 0.10}
    target = {"SPY": 0.60, "TLT": 0.30, "GLD": 0.10}

    drifts = check_allocation_drift(
        current,
        target,
        drift_absolute_tolerance=0.05,
        drift_relative_tolerance=0.20,
    )
    assert len(drifts) == 3

    drift_map = {d.asset: d for d in drifts}
    # SPY: +0.10 absolute drift -> exceeds 0.05 tolerance -> rebalance required
    assert drift_map["SPY"].rebalance_required is True
    assert drift_map["SPY"].absolute_drift == pytest.approx(0.10)

    # TLT: -0.10 absolute drift -> exceeds 0.05 tolerance -> rebalance required
    assert drift_map["TLT"].rebalance_required is True

    # GLD: 0.0 drift -> no rebalance needed
    assert drift_map["GLD"].rebalance_required is False


def test_check_allocation_drift_with_allocation_object() -> None:
    spy, tlt = Instrument("SPY"), Instrument("TLT")
    target_alloc = Allocation({spy: 0.60, tlt: 0.40})
    current = {"SPY": 0.62, "TLT": 0.38}

    drifts = check_allocation_drift(
        current,
        target_alloc,
        drift_absolute_tolerance=0.05,
        drift_relative_tolerance=0.20,
    )
    assert len(drifts) == 2
    assert all(d.rebalance_required is False for d in drifts)


def test_check_portfolio_health_alerts() -> None:
    current = {"SPY": 0.60, "TLT": 0.40}
    target = {"SPY": 0.40, "TLT": 0.60}
    dates = pd.date_range("2020-01-01", periods=10, freq="B")
    nav_hist = pd.Series(
        [100.0, 95.0, 90.0, 85.0, 80.0, 80.0, 80.0, 80.0, 80.0, 80.0],
        index=dates,
    )
    recent_rets = pd.Series(
        [0.05, -0.05, 0.04, -0.04, 0.06, -0.05, 0.03, -0.04, 0.05],
        index=dates[1:],
    )

    limits = RiskLimits(
        max_drawdown_limit=-0.15,
        max_single_asset_weight=0.50,
        max_volatility_limit=0.20,
    )

    alerts = check_portfolio_health(
        current_weights=current,
        target_weights=target,
        risk_limits=limits,
        nav_history=nav_hist,
        recent_returns=recent_rets,
    )

    categories = {a.category for a in alerts}
    assert "CONCENTRATION_LIMIT" in categories
    assert "DRAWDOWN_LIMIT" in categories
    assert "ALLOCATION_DRIFT" in categories
    assert "VOLATILITY_LIMIT" in categories

    severities = {a.severity for a in alerts}
    assert AlertSeverity.CRITICAL in severities
    assert AlertSeverity.WARNING in severities
    assert AlertSeverity.INFO in severities
