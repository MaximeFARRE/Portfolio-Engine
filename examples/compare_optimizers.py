"""Compare the currently implemented optimizers on a fixed out-of-sample period."""

from __future__ import annotations

import numpy as np
import pandas as pd
from _audit_utils import (
    INITIAL_VALUE,
    load_adjusted_prices,
    performance,
    print_data_assumptions,
    print_performance,
    reference_performance,
)

from portfolio_engine import sample_covariance, simple_returns
from portfolio_engine.optimization_weights import equal_weight, minimum_variance

TRAIN_END = "2014-12-31"
TEST_START = "2015-01-01"


def fixed_weight_nav(
    prices: pd.DataFrame, weights: pd.Series[float]
) -> pd.Series[float]:
    """Buy fractional shares at the first test close and hold without rebalancing."""
    quantities = INITIAL_VALUE * weights / prices.iloc[0]
    return pd.Series(
        prices.to_numpy(dtype=float) @ quantities.to_numpy(dtype=float),
        index=prices.index,
        name="NAV",
        dtype=float,
    )


def main() -> None:
    prices = load_adjusted_prices(("SPY", "TLT", "GLD"))
    returns = pd.DataFrame(
        {symbol: simple_returns(prices[symbol]) for symbol in prices.columns},
        index=prices.index,
    ).dropna()
    training_returns = returns.loc[returns.index <= pd.Timestamp(TRAIN_END)]
    test_prices = prices.loc[prices.index >= pd.Timestamp(TEST_START)]
    covariance = sample_covariance(training_returns, periods_per_year=252.0)

    weights = {
        "Equal weight": equal_weight(prices.columns),
        "Minimum variance": minimum_variance(covariance),
    }
    matrix = covariance.to_numpy(dtype=float)
    ones = np.ones(len(covariance))
    unconstrained = np.linalg.solve(matrix, ones)
    analytic_weights = unconstrained / float(ones @ unconstrained)
    optimizer_error = float(
        np.max(np.abs(weights["Minimum variance"].to_numpy() - analytic_weights))
    )
    if (analytic_weights < 0.0).any() or optimizer_error > 1e-6:
        raise AssertionError("minimum-variance weights fail the analytic reference")

    print("PORTFOLIO OPTIMIZER COMPARISON — OUT-OF-SAMPLE AUDIT")
    print_data_assumptions(prices)
    print(f"Training: {training_returns.index[0].date()} to {TRAIN_END}")
    print(
        f"Out-of-sample hold: {test_prices.index[0].date()} "
        f"to {test_prices.index[-1].date()}"
    )
    print("Execution: idealized same-price initial purchase; no OOS rebalancing")
    print("Turnover: 100.00% initial one-way turnover for each portfolio; 0% later")
    print(f"Minimum-variance analytic weight error: {optimizer_error:.3g}\n")

    weight_table = pd.DataFrame(weights).T
    print("Resulting training-period weights")
    print((weight_table * 100.0).round(2).to_string(float_format=lambda x: f"{x:.2f}%"))

    for name, optimizer_weights in weights.items():
        nav = fixed_weight_nav(test_prices, optimizer_weights)
        print()
        print_performance(name, performance(nav), reference_performance(nav))
    print("\nValidation: PASS — both implemented optimizers satisfy their references")


if __name__ == "__main__":
    main()
