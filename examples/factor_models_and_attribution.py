"""Demonstration of Phase 8: Factor Models and Brinson Attribution."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import pandas as pd
from _audit_utils import (
    load_adjusted_prices,
    print_data_assumptions,
)

from portfolio_engine import (
    brinson_fachler_attribution,
    capm_regression,
    factor_risk_decomposition,
    fit_factor_model,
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

    print("\n" + "=" * 80)
    print("1. SINGLE-FACTOR CAPM REGRESSION (TLT vs. SPY Market Proxy)")
    print("=" * 80)
    capm_res = capm_regression(returns["TLT"], returns["SPY"])
    print(f"Alpha (periodic):   {capm_res.alpha:+.6f}")
    print(f"Alpha (annualized): {capm_res.alpha_annualized:+.2%}")
    print(f"Beta (SPY):         {capm_res.betas['MKT']:.4f}")
    print(f"R-Squared:          {capm_res.r_squared:.4f}")
    p_val = capm_res.p_values["MKT"]
    print(f"t-stat (Beta):      {capm_res.t_stats['MKT']:.2f} (p-val: {p_val:.4e})")

    print("\n" + "=" * 80)
    print("2. MULTI-FACTOR REGRESSION (GLD on Equity [SPY] & Bonds [TLT])")
    print("=" * 80)
    factor_df = returns[["SPY", "TLT"]]
    gld_factors = fit_factor_model(returns["GLD"], factor_df)
    print(f"Alpha (annualized): {gld_factors.alpha_annualized:+.2%}")
    for factor in factor_df.columns:
        b = gld_factors.betas[factor]
        t = gld_factors.t_stats[factor]
        print(f"Beta ({factor}):       {b:+.4f} (t-stat: {t:.2f})")
    print(f"R-Squared:          {gld_factors.r_squared:.4f}")
    print(f"Residual Vol (Ann): {gld_factors.residual_volatility_annualized:.2%}")

    print("\n" + "=" * 80)
    print("3. SYSTEMATIC VS. IDIOSYNCRATIC FACTOR RISK DECOMPOSITION")
    print("=" * 80)
    # 60/30/10 portfolio
    weights = pd.Series({"SPY": 0.60, "TLT": 0.30, "GLD": 0.10})
    loadings = pd.DataFrame(
        {
            "MKT": [1.0, -0.3, 0.1],
            "RATES": [0.0, 1.2, -0.2],
        },
        index=["SPY", "TLT", "GLD"],
    )
    factor_cov = pd.DataFrame(
        {"MKT": [0.0003, -0.00005], "RATES": [-0.00005, 0.0002]},
        index=["MKT", "RATES"],
    )
    idio_var = pd.Series({"SPY": 0.00001, "TLT": 0.00004, "GLD": 0.00010})

    decomp = factor_risk_decomposition(
        weights, loadings, factor_cov, idio_var, periods_per_year=252.0
    )
    sys_pct = decomp.systematic_ratio
    idio_pct = decomp.idiosyncratic_ratio
    print(f"Total Volatility:         {decomp.total_volatility:.2%}")
    print(
        f"Systematic Volatility:    {decomp.systematic_volatility:.2%} ({sys_pct:.1%})"
    )
    print(f"Specific Vol: {decomp.idiosyncratic_volatility:.2%} ({idio_pct:.1%})")
    print("\nFactor Risk Contributions:")
    for f in factor_cov.columns:
        pct = decomp.factor_pct_contributions[f]
        beta_val = decomp.portfolio_betas[f]
        print(f"  {f:<6}: Beta={beta_val:+.3f}, % Var Contribution={pct:.1%}")

    print("\n" + "=" * 80)
    print("4. BRINSON-FACHLER PERFORMANCE ATTRIBUTION")
    print("=" * 80)
    wp = {"Equities": 0.60, "Fixed Income": 0.30, "Commodities": 0.10}
    wb = {"Equities": 0.50, "Fixed Income": 0.40, "Commodities": 0.10}
    rp = {"Equities": 0.12, "Fixed Income": 0.04, "Commodities": 0.18}
    rb = {"Equities": 0.10, "Fixed Income": 0.03, "Commodities": 0.15}

    brinson = brinson_fachler_attribution(wp, wb, rp, rb)
    print(f"Portfolio Return: {brinson.portfolio_return:+.2%}")
    print(f"Benchmark Return: {brinson.benchmark_return:+.2%}")
    print(f"Active Excess:    {brinson.excess_return:+.2%}")
    print("\nAttribution Breakdown (in bps):")
    print(f"  Allocation Effect:  {brinson.total_allocation * 10_000:+.1f} bps")
    print(f"  Selection Effect:   {brinson.total_selection * 10_000:+.1f} bps")
    print(f"  Interaction Effect: {brinson.total_interaction * 10_000:+.1f} bps")
    print("\nDetailed Segment Table:")
    cols = [
        "allocation_effect",
        "selection_effect",
        "interaction_effect",
        "total_active_effect",
    ]
    print(brinson.summary[cols].to_string())


if __name__ == "__main__":
    main()
