"""Audit a SPY buy-and-hold portfolio against direct price normalization."""

from __future__ import annotations

import numpy as np
from _audit_utils import (
    INITIAL_VALUE,
    load_adjusted_prices,
    performance,
    print_data_assumptions,
    print_performance,
    reference_performance,
)

from portfolio_engine import Allocation, Instrument, Portfolio, portfolio_nav_series
from portfolio_engine.portfolio import rebalance


def main() -> None:
    prices = load_adjusted_prices(("SPY",))
    spy = Instrument("SPY")
    portfolio = rebalance(
        Portfolio(cash=INITIAL_VALUE),
        Allocation({spy: 1.0}),
        {"SPY": float(prices["SPY"].iloc[0])},
    )
    nav = portfolio_nav_series(portfolio, prices)

    independent_nav = INITIAL_VALUE * prices["SPY"] / prices["SPY"].iloc[0]
    maximum_nav_error = float(np.max(np.abs(nav - independent_nav)))
    if not np.allclose(nav, independent_nav, rtol=1e-12, atol=1e-9):
        raise AssertionError("portfolio NAV does not reproduce normalized SPY prices")

    print("SPY BUY & HOLD — PRACTICAL AUDIT")
    print_data_assumptions(prices)
    print("Execution: idealized same-price initial purchase; no later rebalancing")
    print("Turnover: 100.00% initial one-way turnover; 0.00% thereafter")
    print(f"NAV cross-check maximum absolute error: ${maximum_nav_error:.10f}\n")
    print_performance(
        "Performance results", performance(nav), reference_performance(nav)
    )
    print("\nValidation: PASS — engine NAV matches direct adjusted-price normalization")


if __name__ == "__main__":
    main()
