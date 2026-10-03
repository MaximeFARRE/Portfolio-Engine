"""Audit a 60% SPY / 40% TLT portfolio with annual rebalancing."""

from __future__ import annotations

from typing import cast

import numpy as np
import pandas as pd
from _audit_utils import (
    INITIAL_VALUE,
    load_market_and_total_return_prices,
    performance,
    print_data_assumptions,
    print_performance,
    reference_performance,
    turnover_by_execution,
)

from portfolio_engine import Allocation, Instrument, run_backtest


def annual_signals(prices: pd.DataFrame) -> dict[pd.Timestamp, Allocation]:
    """Signal initially and at each year-end close for next-observation execution."""
    spy = Instrument("SPY")
    tlt = Instrument("TLT")
    allocation = Allocation({spy: 0.6, tlt: 0.4})
    index = cast(pd.DatetimeIndex, prices.index)
    year_ends = cast(pd.DatetimeIndex, prices.groupby(index.year).tail(1).index)
    signal_dates = [
        index[0],
        *(date for date in year_ends if date < index[-1]),
    ]
    return {pd.Timestamp(date): allocation for date in signal_dates}


def validate_execution(
    prices: pd.DataFrame,
    signals: dict[pd.Timestamp, Allocation],
    holdings: pd.DataFrame,
) -> float:
    """Check next-observation timing and post-trade 60/40 weights."""
    index = cast(pd.DatetimeIndex, prices.index)
    price_values = prices.loc[:, ["SPY", "TLT"]].to_numpy(dtype=float)
    holding_values = holdings.loc[:, ["SPY", "TLT"]].to_numpy(dtype=float)
    cash_values = holdings["CASH"].to_numpy(dtype=float)
    maximum_weight_error = 0.0
    for signal_date in signals:
        execution_row = cast(int, index.get_loc(signal_date)) + 1
        values = holding_values[execution_row] * price_values[execution_row]
        nav = float(values.sum() + cash_values[execution_row])
        actual = values / nav
        maximum_weight_error = max(
            maximum_weight_error,
            float(np.max(np.abs(actual - np.array([0.6, 0.4])))),
        )
    return maximum_weight_error


def main() -> None:
    market_prices, total_return_prices = load_market_and_total_return_prices(
        ("SPY", "TLT")
    )
    signals = annual_signals(market_prices)
    result = run_backtest(
        market_prices,
        signals,
        initial_cash=INITIAL_VALUE,
        total_return_prices=total_return_prices,
    )
    turnover = turnover_by_execution(result)
    weight_error = validate_execution(market_prices, signals, result.holdings)
    if weight_error > 1e-10:
        raise AssertionError("post-trade weights do not match the 60/40 target")

    print("60% SPY / 40% TLT — ANNUAL REBALANCING AUDIT")
    print_data_assumptions(market_prices, separate_execution_prices=True)
    print("Signal: each calendar year-end close; execution: next raw close")
    print(f"Rebalances executed: {len(turnover)} (including initial investment)")
    print(f"Initial one-way turnover: {turnover.iloc[0]:.2%}")
    print(f"Cumulative one-way turnover: {turnover.sum():.2%}")
    print(f"Mean later rebalance turnover: {turnover.iloc[1:].mean():.2%}")
    print(f"Maximum post-trade target-weight error: {weight_error:.3g}\n")
    print_performance(
        "Performance results",
        performance(result.nav),
        reference_performance(result.nav),
    )
    print("\nValidation: PASS — all signals execute one observation later at 60/40")


if __name__ == "__main__":
    main()
