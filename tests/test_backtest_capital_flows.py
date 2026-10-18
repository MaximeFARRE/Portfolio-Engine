"""Integration tests for backtesting with capital schedules and tactical deployment."""

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.backtest.engine import run_backtest
from portfolio_engine.capital.schedule import (
    CapitalFlowSchedule,
    SavingsPlanConfig,
    StagedEntryConfig,
)
from portfolio_engine.capital.tactical import (
    DrawdownDipIndicator,
    TacticalDeploymentPolicy,
    TrendExtensionIndicator,
)
from portfolio_engine.core.instruments import Instrument
from portfolio_engine.portfolio.state import Allocation


def _make_prices(dates: pd.DatetimeIndex, spy_vals: np.ndarray, tlt_vals: np.ndarray | None = None) -> pd.DataFrame:
    df = pd.DataFrame({"SPY": spy_vals}, index=dates)
    if tlt_vals is not None:
        df["TLT"] = tlt_vals
    return df


def test_backtest_monthly_dca_savings_plan() -> None:
    dates = pd.date_range("2021-01-01", "2021-12-31", freq="B")
    spy_prices = np.full(len(dates), 100.0)
    prices = _make_prices(dates, spy_prices)

    spy = Instrument("SPY")
    # Constant 100% SPY signal
    signals = {d: Allocation({spy: 1.0}) for d in dates[:-1]}

    # Start with 1,000€ and add 1,000€ every month
    plan = SavingsPlanConfig(monthly_contribution=1000.0, annual_growth_rate=0.0, day_of_month=1)
    schedule = CapitalFlowSchedule(initial_lump_sum=1000.0, savings_plan=plan)

    result = run_backtest(
        prices=prices,
        signals=signals,
        initial_cash=1000.0,
        capital_schedule=schedule,
    )

    # Cash flows must be populated
    assert result.cash_flows is not None
    non_zero = result.cash_flows[result.cash_flows > 0.0]
    # Initial 1,000 + 11 monthly contributions (first month matches initial)
    assert len(non_zero) >= 11

    # Final NAV should be approximately total contributed because price was constant at 100.0
    total_in = float(result.cash_flows.sum())
    assert pytest.approx(result.nav.iloc[-1], abs=1.0) == total_in

    # Capital performance metrics
    metrics = result.capital_performance()
    assert metrics is not None
    assert pytest.approx(metrics.total_contributed) == total_in
    assert pytest.approx(metrics.terminal_nav, abs=1.0) == total_in
    assert pytest.approx(metrics.twr_cumulative, abs=1e-5) == 0.0
    assert pytest.approx(metrics.mwr_xirr, abs=1e-4) == 0.0
    assert pytest.approx(metrics.moic, abs=1e-5) == 1.0


def test_backtest_records_initial_cash_when_schedule_only_defines_savings() -> None:
    dates = pd.date_range("2021-01-01", periods=5, freq="B")
    prices = _make_prices(dates, np.full(len(dates), 100.0))
    schedule = CapitalFlowSchedule(
        savings_plan=SavingsPlanConfig(
            monthly_contribution=100.0, start_date="2021-02-01"
        )
    )

    result = run_backtest(
        prices=prices,
        signals={},
        initial_cash=1_000.0,
        capital_schedule=schedule,
    )

    assert result.cash_flows is not None
    assert result.cash_flows.iloc[0] == pytest.approx(1_000.0)
    assert result.capital_performance().total_contributed == pytest.approx(1_000.0)


def test_backtest_rejects_conflicting_initial_capital_sources() -> None:
    dates = pd.date_range("2021-01-01", periods=3, freq="B")
    prices = _make_prices(dates, np.full(len(dates), 100.0))

    with pytest.raises(ValueError, match="initial capital must match"):
        run_backtest(
            prices=prices,
            signals={},
            initial_cash=1_000.0,
            capital_schedule=CapitalFlowSchedule(initial_lump_sum=2_000.0),
        )


def test_backtest_staged_market_entry() -> None:
    dates = pd.date_range("2021-01-01", "2021-12-31", freq="B")
    prices = _make_prices(dates, np.full(len(dates), 100.0), np.full(len(dates), 100.0))

    spy = Instrument("SPY")
    tlt = Instrument("TLT")
    # Target 50% SPY / 50% TLT
    signals = {d: Allocation({spy: 0.50, tlt: 0.50}) for d in dates[:-1]}

    # 30,000€ staged over 6 months in CASH
    staged = StagedEntryConfig(
        total_capital=30000.0,
        duration_months=6,
        staging_asset="CASH",
        deployment_profile="linear",
    )
    schedule = CapitalFlowSchedule(initial_lump_sum=30000.0, staged_entry=staged)

    result = run_backtest(
        prices=prices,
        signals=signals,
        initial_cash=30000.0,
        capital_schedule=schedule,
    )

    # First month: CASH holding is dominant
    first_month_holdings = result.holdings.iloc[5]
    assert first_month_holdings["CASH"] > 20000.0

    # After 6 months: CASH holding is ~0 and SPY / TLT are ~15,000€ each
    jul_date = "2021-07-15"
    jul_holdings = result.holdings.loc[jul_date]
    assert pytest.approx(jul_holdings["CASH"], abs=10.0) == 0.0
    assert pytest.approx(jul_holdings["SPY"] * 100.0, abs=100.0) == 15000.0
    assert pytest.approx(jul_holdings["TLT"] * 100.0, abs=100.0) == 15000.0


def test_backtest_tactical_opportunistic_deployment() -> None:
    dates = pd.date_range("2021-01-01", periods=100, freq="B")
    # First 30 days: flat 100. Then crash to 80 (-20% dip)
    spy_vals = np.full(100, 100.0)
    spy_vals[30:] = 80.0
    prices = _make_prices(dates, spy_vals)

    spy = Instrument("SPY")
    signals = {d: Allocation({spy: 0.50}, cash_weight=0.50) for d in dates[:-1]}

    indicator = DrawdownDipIndicator(lookback_window=30, mild_dip_threshold=-0.05, deep_dip_threshold=-0.15)
    policy = TacticalDeploymentPolicy(
        indicator=indicator,
        reference_asset="SPY",
        min_deployment_rate=0.25,
        max_deployment_rate=1.8,
        staging_asset="CASH",
    )

    result = run_backtest(
        prices=prices,
        signals=signals,
        initial_cash=10000.0,
        tactical_policy=policy,
    )

    # Before dip (day 10): market is near peak -> cautious allocation, SPY is reduced or around 50%
    shares_before = result.holdings.iloc[10]["SPY"]

    # During dip (day 40): crash of -20% triggers dip indicator (-1.0) -> SPY boosted up to 1.8x
    # Holdings must reflect the aggressive buy-the-dip rebalancing!
    shares_after = result.holdings.iloc[40]["SPY"]
    assert shares_after > shares_before
