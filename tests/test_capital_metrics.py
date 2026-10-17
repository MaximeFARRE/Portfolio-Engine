"""Tests for capital performance metrics (TWR, XIRR, MoIC)."""

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.capital.metrics import (
    calculate_twr_series,
    calculate_xirr,
    evaluate_capital_performance,
)


def test_twr_invariance_to_cash_flow() -> None:
    """TWR should isolate asset performance and be strictly invariant to external deposits."""
    # 100 trading days
    dates = pd.date_range("2021-01-01", periods=100, freq="B")

    # Asset grows by +0.1% every day: (1.001)^99 cumulative growth
    daily_growth = 1.001
    asset_multiplier = np.cumprod([1.0] + [daily_growth] * 99)

    # Portfolio A: 10,000 initially, NO external cash flow
    nav_a = pd.Series(10_000.0 * asset_multiplier, index=dates)
    flows_a = pd.Series(0.0, index=dates)
    flows_a.iloc[0] = 10_000.0
    _, twr_a = calculate_twr_series(nav_a, flows_a)

    # Portfolio B: 10,000 initially, + MASSIVE deposit of 500,000 at day 50
    nav_b_vals = []
    current_cash = 10_000.0
    shares = 10_000.0 / asset_multiplier[0]
    flows_b = pd.Series(0.0, index=dates)
    flows_b.iloc[0] = 10_000.0

    for i in range(len(dates)):
        price = asset_multiplier[i]
        if i == 50:
            # Inject 500,000€ and immediately buy shares at current price
            flows_b.iloc[i] = 500_000.0
            shares += 500_000.0 / price
        nav_b_vals.append(shares * price)

    nav_b = pd.Series(nav_b_vals, index=dates)
    _, twr_b = calculate_twr_series(nav_b, flows_b)

    # Both portfolios must have the exact same TWR cumulative series!
    expected_cum = asset_multiplier[-1] - 1.0
    assert pytest.approx(twr_a.iloc[-1], abs=1e-5) == expected_cum
    assert pytest.approx(twr_b.iloc[-1], abs=1e-5) == expected_cum
    assert np.allclose(twr_a.values, twr_b.values, atol=1e-5)


def test_xirr_single_investment() -> None:
    # 10,000 invested on 2020-01-01, 12,100 on 2022-01-01 (exactly 2 years later)
    # Expected annualized rate = sqrt(1.21) - 1 = 10.0%
    dates = [pd.Timestamp("2020-01-01"), pd.Timestamp("2022-01-01")]
    flows = [10_000.0, 0.0]
    terminal_nav = 12_100.0

    xirr = calculate_xirr(dates, flows, terminal_nav)
    assert pytest.approx(xirr, abs=1e-3) == 0.10


def test_xirr_zero_return_regular_savings() -> None:
    # 12 monthly payments of 1,000€, terminal value = 12,000€ (0 profit)
    dates = pd.date_range("2021-01-01", periods=12, freq="MS")
    flows = [1_000.0] * 12
    # End date is 2021-12-31
    all_dates = list(dates) + [pd.Timestamp("2021-12-31")]
    all_flows = flows + [0.0]
    terminal_nav = 12_000.0

    xirr = calculate_xirr(all_dates, all_flows, terminal_nav)
    assert pytest.approx(xirr, abs=1e-3) == 0.0


def test_evaluate_capital_performance_summary() -> None:
    dates = pd.date_range("2021-01-01", periods=252, freq="B")
    flows = pd.Series(0.0, index=dates)
    flows.iloc[0] = 10_000.0
    flows.iloc[100] = 5_000.0

    # Total contributed = 15,000, final NAV = 18,000
    nav = pd.Series(np.linspace(10_000.0, 18_000.0, len(dates)), index=dates)
    # Account for the deposit on day 100 in NAV
    nav.iloc[100:] += 5_000.0

    metrics = evaluate_capital_performance(nav, flows)
    assert metrics.total_contributed == 15_000.0
    assert metrics.terminal_nav == 23_000.0
    assert metrics.net_profit == 8_000.0
    assert pytest.approx(metrics.moic, abs=1e-3) == 23_000.0 / 15_000.0
    assert metrics.num_contributions == 2
    assert metrics.mwr_xirr > 0.0
