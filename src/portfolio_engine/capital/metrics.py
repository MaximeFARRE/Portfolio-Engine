"""Performance and capital metrics under external cash flows (TWR, MWR/XIRR, MoIC)."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Sequence

import numpy as np
import pandas as pd
from scipy.optimize import brentq


@dataclass(frozen=True, slots=True)
class CapitalPerformanceMetrics:
    """Summary of financial performance and capital accumulation under cash flows."""

    twr_cumulative: float
    twr_annualized: float
    mwr_xirr: float
    total_contributed: float
    terminal_nav: float
    net_profit: float
    moic: float
    num_contributions: int


def calculate_twr_series(
    nav_series: pd.Series,
    cash_flows: pd.Series,
) -> tuple[pd.Series, pd.Series]:
    """Calculate sub-period returns and cumulative Time-Weighted Return (TWR) series.

    The TWR isolates managerial investment skill by neutralizing the effect
    of external cash contributions and withdrawals (GIPS standard compliant).

    Parameters
    ----------
    nav_series : pd.Series
        Closing portfolio Net Asset Value (NAV) on each trading day (includes any deposit that occurred that day).
    cash_flows : pd.Series
        External cash contributions injected on each day (0.0 on days without deposit).

    Returns
    -------
    tuple[pd.Series, pd.Series]
        (sub_period_returns, cumulative_twr_series)
    """
    if nav_series.empty:
        empty = pd.Series(dtype=float, index=nav_series.index)
        return empty, empty

    aligned_flows = cash_flows.reindex(nav_series.index, fill_value=0.0).fillna(0.0)

    sub_returns = pd.Series(0.0, index=nav_series.index, dtype=float, name="twr_sub_period_return")
    nav_vals = nav_series.values
    flow_vals = aligned_flows.values

    # At t=0, sub-return is 0.0 (baseline)
    for i in range(1, len(nav_series)):
        prev_nav = nav_vals[i - 1]
        curr_nav = nav_vals[i]
        curr_flow = flow_vals[i]

        if prev_nav <= 0.0:
            sub_returns.iloc[i] = 0.0
            continue

        # Sub-period return: (V_t - C_t) / V_{t-1} - 1
        gain = (curr_nav - curr_flow) - prev_nav
        r_t = gain / prev_nav
        if not isfinite(r_t):
            r_t = 0.0
        sub_returns.iloc[i] = r_t

    cum_twr = (1.0 + sub_returns).cumprod() - 1.0
    cum_twr.name = "twr_cumulative"
    return sub_returns, cum_twr


def calculate_xirr(
    dates: Sequence[pd.Timestamp] | pd.DatetimeIndex,
    cash_flows: Sequence[float] | pd.Series | np.ndarray,
    terminal_nav: float,
) -> float:
    """Calculate the Money-Weighted Return (MWR) via exact day-count XIRR (annualized IRR).

    Solves for rate r such that:
        sum_i [ -C_i / (1 + r)^((t_i - t_0)/365.25) ] + [ terminal_nav / (1 + r)^((t_N - t_0)/365.25) ] = 0

    Parameters
    ----------
    dates : Sequence[pd.Timestamp]
        Dates corresponding to non-zero cash flows and the terminal date.
    cash_flows : Sequence[float]
        Amounts contributed at each date (positive means cash injected into portfolio).
    terminal_nav : float
        Final market value of the portfolio at the last date.

    Returns
    -------
    float
        Annualized XIRR as a decimal (e.g. 0.085 for 8.5%/year).
    """
    ts_dates = [pd.Timestamp(d) for d in dates]
    flows = [float(f) for f in cash_flows]

    # Filter only positive contributions or non-zero flows
    valid_entries = [(d, f) for d, f in zip(ts_dates, flows) if abs(f) > 1e-6]
    if not valid_entries:
        return 0.0

    t0 = valid_entries[0][0]
    t_end = ts_dates[-1]
    total_days = max((t_end - t0).days, 1)

    # If only 1 contribution at t0 and terminal_nav at t_end
    if len(valid_entries) == 1:
        c0 = valid_entries[0][1]
        if c0 > 0.0 and terminal_nav > 0.0:
            years = total_days / 365.25
            if years <= 0.0:
                return 0.0
            return float((terminal_nav / c0) ** (1.0 / years) - 1.0)
        return 0.0

    # Build NPV function
    time_fractions = np.array([(d - t0).days / 365.25 for d, _ in valid_entries])
    contributions = np.array([f for _, f in valid_entries])
    terminal_fraction = total_days / 365.25

    def npv(r: float) -> float:
        if r <= -1.0:
            return 1e12
        # Investor outflows are -C_i, final liquidation is +terminal_nav
        discount = (1.0 + r) ** time_fractions
        terminal_discount = (1.0 + r) ** terminal_fraction
        return float(np.sum(-contributions / discount) + terminal_nav / terminal_discount)

    # Root finding bracket
    # If total contributed == terminal_nav, rate is 0.0
    total_in = float(np.sum(contributions))
    if abs(total_in - terminal_nav) < 1e-4:
        return 0.0

    lower_bound = -0.999
    upper_bound = 10.0  # 1000% annual return

    val_low = npv(lower_bound)
    val_high = npv(upper_bound)

    # Expand upper bound if needed
    for _ in range(5):
        if val_low * val_high <= 0:
            break
        upper_bound *= 2.0
        val_high = npv(upper_bound)

    if val_low * val_high > 0:
        # Fallback to simple rate of return annualized
        years = max(total_days / 365.25, 0.1)
        simple_ret = (terminal_nav - total_in) / total_in if total_in > 0 else 0.0
        return float(simple_ret / years)

    try:
        sol = brentq(npv, lower_bound, upper_bound, xtol=1e-6, maxiter=200)
        return float(sol)
    except Exception:
        years = max(total_days / 365.25, 0.1)
        simple_ret = (terminal_nav - total_in) / total_in if total_in > 0 else 0.0
        return float(simple_ret / years)


def evaluate_capital_performance(
    nav_series: pd.Series,
    cash_flows: pd.Series,
    trading_days_per_year: float = 252.0,
) -> CapitalPerformanceMetrics:
    """Compute comprehensive performance metrics accounting for external capital contributions.

    Parameters
    ----------
    nav_series : pd.Series
        Daily closing NAV.
    cash_flows : pd.Series
        Daily external cash deposits.
    trading_days_per_year : float
        Annualization trading days factor (default: 252.0).

    Returns
    -------
    CapitalPerformanceMetrics
        Dataclass containing TWR, MWR/XIRR, MoIC, and profit figures.
    """
    if nav_series.empty:
        return CapitalPerformanceMetrics(
            twr_cumulative=0.0,
            twr_annualized=0.0,
            mwr_xirr=0.0,
            total_contributed=0.0,
            terminal_nav=0.0,
            net_profit=0.0,
            moic=1.0,
            num_contributions=0,
        )

    _, cum_twr = calculate_twr_series(nav_series, cash_flows)
    total_twr = float(cum_twr.iloc[-1]) if not cum_twr.empty else 0.0

    n_bars = len(nav_series)
    if n_bars > 1:
        years = n_bars / trading_days_per_year
        if total_twr > -1.0 and years > 0:
            ann_twr = float((1.0 + total_twr) ** (1.0 / years) - 1.0)
        else:
            ann_twr = -1.0
    else:
        ann_twr = 0.0

    # Cash flows and terminal NAV
    aligned_flows = cash_flows.reindex(nav_series.index, fill_value=0.0).fillna(0.0)
    total_contributed = float(aligned_flows.sum())
    terminal_nav = float(nav_series.iloc[-1])
    net_profit = terminal_nav - total_contributed
    moic = terminal_nav / total_contributed if total_contributed > 0 else 1.0

    # Non-zero contribution dates + terminal date for XIRR
    contributions = aligned_flows[aligned_flows > 0.0]
    num_contribs = len(contributions)

    if num_contribs > 0:
        xirr_dates = list(contributions.index)
        xirr_amounts = list(contributions.values)
        if nav_series.index[-1] not in xirr_dates:
            xirr_dates.append(nav_series.index[-1])
            xirr_amounts.append(0.0)
        mwr = calculate_xirr(xirr_dates, xirr_amounts, terminal_nav)
    else:
        mwr = ann_twr

    return CapitalPerformanceMetrics(
        twr_cumulative=total_twr,
        twr_annualized=ann_twr,
        mwr_xirr=mwr,
        total_contributed=total_contributed,
        terminal_nav=terminal_nav,
        net_profit=net_profit,
        moic=moic,
        num_contributions=num_contribs,
    )
