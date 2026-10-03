"""Demonstration of Phase 9: Portfolio Reporting & Health Monitoring.

Generates a comprehensive tearsheet (Performance, Tail Risk, Crisis Windows,
Monthly Matrix, Benchmark Regression) and demonstrates Allocation Drift & Risk Alerts.
"""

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
    check_allocation_drift,
    check_portfolio_health,
    generate_tearsheet,
    simple_returns,
    tearsheet_to_html,
    tearsheet_to_markdown,
)


def main() -> None:
    symbols = ("SPY", "TLT", "GLD")
    prices = load_adjusted_prices(symbols)
    print_data_assumptions(prices)

    returns = pd.DataFrame(
        {sym: simple_returns(prices[sym]) for sym in symbols},
        index=prices.index,
    ).dropna()

    # Create a 60/30/10 multi-asset portfolio NAV
    weights = {"SPY": 0.60, "TLT": 0.30, "GLD": 0.10}
    p_rets = returns.mul(pd.Series(weights), axis="columns").sum(axis="columns")
    p_nav = 1000.0 * (1.0 + p_rets).cumprod()
    b_nav = prices["SPY"].loc[p_nav.index]

    print("\n" + "=" * 80)
    print("1. GENERATING COMPREHENSIVE PORTFOLIO TEARSHEET")
    print("=" * 80)
    factors_df = pd.DataFrame({"Equity": returns["SPY"], "Bonds": returns["TLT"]})
    sheet = generate_tearsheet(
        p_nav,
        title="Multi-Asset 60/30/10 Strategy",
        benchmark_nav_or_returns=b_nav,
        is_nav=True,
        factor_returns=factors_df,
    )

    print(f"Title:                 {sheet.title}")
    perf = sheet.performance
    print(
        f"Period:                {perf.start_date} to {perf.end_date} "
        f"({perf.total_observations} obs)"
    )
    print(f"CAGR:                  {sheet.performance.cagr:+.2%}")
    print(f"Annualized Volatility: {sheet.performance.annualized_volatility:.2%}")
    print(f"Sharpe Ratio:          {sheet.performance.sharpe_ratio:.2f}")
    print(f"Max Drawdown:          {sheet.performance.maximum_drawdown:.2%}")
    print(f"Calmar Ratio:          {sheet.performance.calmar_ratio:.2f}")
    print(f"Historical 95% VaR:    {sheet.tail_risk.var_95:.2%}")
    print(f"Historical 95% CVaR:   {sheet.tail_risk.cvar_95:.2%}")

    if sheet.benchmark:
        print("\nBenchmark Comparison (SPY):")
        print(f"  Beta:                {sheet.benchmark.beta:.2f}")
        print(f"  Alpha (Ann):         {sheet.benchmark.alpha_annualized:+.2%}")
        print(f"  Information Ratio:   {sheet.benchmark.information_ratio:.2f}")
        print(f"  Tracking Error:      {sheet.benchmark.tracking_error:.2%}")

    if not sheet.crisis_stress_tests.empty:
        print("\nCrisis Stress Windows:")
        for _, row in sheet.crisis_stress_tests.iterrows():
            scen_name = str(row["scenario"])
            c_ret = float(row["cumulative_return"])
            m_dd = float(row["max_drawdown"])
            print(f"  {scen_name:20s}: Return = {c_ret:+.2%}, MaxDD = {m_dd:.2%}")

    print("\n" + "=" * 80)
    print("2. EXPORTING REPORTS (MARKDOWN & STANDALONE HTML WITH SVG CHARTS)")
    print("=" * 80)
    md_output = tearsheet_to_markdown(sheet)
    print("Markdown Summary (first 350 chars):")
    print(md_output[:350] + "...\n")

    html_output = tearsheet_to_html(sheet, nav_series=p_nav)
    output_html_path = Path(__file__).parent / "tearsheet_60_40.html"
    output_html_path.write_text(html_output, encoding="utf-8")
    print(f"Exported HTML Tearsheet with SVG Charts -> {output_html_path}")

    print("\n" + "=" * 80)
    print("3. ALLOCATION DRIFT & REBALANCING BANDS MONITORING")
    print("=" * 80)
    # Simulate a drifted portfolio state
    current_weights = {"SPY": 0.72, "TLT": 0.20, "GLD": 0.08}
    drifts = check_allocation_drift(
        current_weights=current_weights,
        target_weights=weights,
        drift_absolute_tolerance=0.05,
        drift_relative_tolerance=0.15,
    )
    rebalance_needed = any(d.rebalance_required for d in drifts)
    print(f"Rebalance Required: {rebalance_needed}")
    print("Drift Details:")
    for d in drifts:
        status = "BREACH" if d.rebalance_required else "OK"
        print(
            f"  {d.asset:5s}: Tgt={d.target_weight:.1%}, Curr={d.current_weight:.1%}, "
            f"Abs={d.absolute_drift:+.1%}, Rel={d.relative_drift:+.1%} -> [{status}]"
        )

    print("\n" + "=" * 80)
    print("4. PORTFOLIO HEALTH & RISK LIMITS MONITORING")
    print("=" * 80)
    from portfolio_engine import RiskLimits

    custom_limits = RiskLimits(
        max_drawdown_limit=-0.15,
        max_volatility_limit=0.10,
        max_single_asset_weight=0.70,
        max_gross_leverage=1.0,
    )
    alerts = check_portfolio_health(
        current_weights=current_weights,
        target_weights=weights,
        risk_limits=custom_limits,
        nav_history=p_nav,
        recent_returns=returns["SPY"].iloc[-30:],
    )
    if alerts:
        print(f"Detected {len(alerts)} Health Alert(s):")
        for alert in alerts:
            sev = alert.severity.value.upper()
            print(f"  [{sev}] ({alert.category}) -> {alert.message}")
    else:
        print("All portfolio health limits respected. Status: GREEN")


if __name__ == "__main__":
    main()
