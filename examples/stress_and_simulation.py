"""Demonstration of Phase 7: Stress Testing, Simulation, and Cost Sensitivity."""

from __future__ import annotations

import sys
from pathlib import Path

# Add examples directory to sys.path for _audit_utils
sys.path.insert(0, str(Path(__file__).parent))

import pandas as pd
from _audit_utils import (
    load_adjusted_prices,
    print_data_assumptions,
)

from portfolio_engine import (
    Allocation,
    Instrument,
    bootstrap_portfolio_metrics,
    evaluate_cost_sensitivity,
    factor_stress_test,
    find_breakeven_cost,
    historical_stress_test,
    hypothetical_stress_test,
    monte_carlo_portfolio_trajectories,
    sample_covariance,
    simple_returns,
)


def main() -> None:
    symbols = ("SPY", "TLT", "GLD")
    prices = load_adjusted_prices(symbols)
    print_data_assumptions(prices)

    returns = pd.DataFrame(
        {sym: simple_returns(prices[sym]) for sym in symbols},
        index=prices.index,
    ).dropna()

    # 60/30/10 Asset allocation
    weights = pd.Series({"SPY": 0.60, "TLT": 0.30, "GLD": 0.10})
    portfolio_ret = returns @ weights

    print("\n" + "=" * 80)
    print("1. HISTORICAL STRESS TESTING (CANONICAL CRISIS SCENARIOS)")
    print("=" * 80)
    stress_df = historical_stress_test(portfolio_ret)
    print(
        stress_df[
            [
                "scenario",
                "start",
                "end",
                "cumulative_return",
                "max_drawdown",
                "worst_day",
            ]
        ].to_string(index=False)
    )

    print("\n" + "=" * 80)
    print("2. HYPOTHETICAL & FACTOR STRESS TESTS")
    print("=" * 80)
    hypo_shock = hypothetical_stress_test(
        weights, {"SPY": -0.25, "TLT": 0.08, "GLD": 0.05}
    )
    print(f"Hypothetical Stagflation Shock Instantaneous Return: {hypo_shock:+.2%}")

    # Factor exposure test (Market & Rates factors)
    loadings = pd.DataFrame(
        {
            "EQUITY_MKT": [1.0, 0.0, 0.1],
            "RATES_10Y": [0.2, -1.5, 0.0],
        },
        index=["SPY", "TLT", "GLD"],
    )
    factor_shock = factor_stress_test(
        weights, loadings, {"EQUITY_MKT": -0.20, "RATES_10Y": 0.02}
    )
    print(f"Factor Shock (-20% Equities, +200 bps 10Y Yield): {factor_shock:+.2%}")

    print("\n" + "=" * 80)
    print("3. STATIONARY BLOCK BOOTSTRAP CONFIDENCE DISTRIBUTIONS")
    print("=" * 80)
    boot_df = bootstrap_portfolio_metrics(
        portfolio_ret, num_simulations=500, block_size=21, seed=42
    )
    print(boot_df[["p5", "p25", "p50", "p75", "p95"]].to_string())

    print("\n" + "=" * 80)
    print("4. MONTE CARLO TRAJECTORIES (STUDENT-t FAT TAILS, nu=4)")
    print("=" * 80)
    mu = returns.mean()
    cov = sample_covariance(returns)
    traj = monte_carlo_portfolio_trajectories(
        weights,
        mu,
        cov,
        num_periods=252,
        num_simulations=500,
        initial_value=10_000.0,
        degrees_of_freedom=4.0,
        seed=42,
    )
    print("1-Year Horizon Projected Wealth Percentiles ($10,000 initial):")
    final_row = traj.iloc[-1]
    for p in ["p1", "p5", "p25", "p50", "p75", "p95", "p99"]:
        print(f"  {p:>3}: ${final_row[p]:,.2f}")

    print("\n" + "=" * 80)
    print("5. TRANSACTION COST SENSITIVITY & BREAKEVEN ESTIMATION")
    print("=" * 80)
    # Rebalancing quarterly signal
    spy, tlt, gld = Instrument("SPY"), Instrument("TLT"), Instrument("GLD")
    signals = {
        ts: Allocation({spy: 0.60, tlt: 0.30, gld: 0.10}) for ts in prices.index[::63]
    }
    cost_grid = [0.0, 5.0, 10.0, 20.0, 50.0, 100.0]
    sens_df = evaluate_cost_sensitivity(
        prices, signals, initial_cash=10_000.0, cost_bps_grid=cost_grid
    )
    print(
        sens_df[["cagr", "sharpe_ratio", "max_drawdown", "total_fees_paid"]].to_string()
    )

    breakeven = find_breakeven_cost(
        prices,
        signals,
        initial_cash=10_000.0,
        target_metric="cagr",
        target_value=0.05,
    )
    print(f"\nBreakeven Transaction Cost for 5.0% CAGR: {breakeven} bps")


if __name__ == "__main__":
    main()
