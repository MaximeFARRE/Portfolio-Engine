"""Tests for CapitalFlowSchedule, SavingsPlanConfig, and StagedEntryConfig."""

import pandas as pd
import pytest

from portfolio_engine.capital.schedule import (
    CapitalFlowSchedule,
    SavingsPlanConfig,
    StagedEntryConfig,
)


def test_savings_plan_validation() -> None:
    with pytest.raises(ValueError, match="monthly_contribution must be finite and strictly positive"):
        SavingsPlanConfig(monthly_contribution=0.0)

    with pytest.raises(ValueError, match="annual_growth_rate"):
        SavingsPlanConfig(monthly_contribution=100.0, annual_growth_rate=-1.5)

    with pytest.raises(ValueError, match="day_of_month"):
        SavingsPlanConfig(monthly_contribution=100.0, day_of_month=31)


def test_staged_entry_validation() -> None:
    with pytest.raises(ValueError, match="total_capital"):
        StagedEntryConfig(total_capital=-1000.0, duration_months=6)

    with pytest.raises(ValueError, match="duration_months"):
        StagedEntryConfig(total_capital=10000.0, duration_months=0)


def test_capital_flow_monthly_and_annual_indexation() -> None:
    # 3 years of daily business days
    calendar = pd.date_range("2020-01-01", "2022-12-31", freq="B")

    # Monthly 1000€ with +10% per year indexation
    plan = SavingsPlanConfig(
        monthly_contribution=1000.0,
        annual_growth_rate=0.10,
        day_of_month=1,
    )
    schedule = CapitalFlowSchedule(savings_plan=plan)
    flows = schedule.generate_cash_flows(calendar)

    # Check non-zero flows
    non_zero = flows[flows > 0.0]
    # There should be ~12 contributions per year for 3 years
    assert len(non_zero) == 36

    # Year 1 (2020) should have monthly contributions = 1000.0
    flows_2020 = non_zero["2020"]
    assert len(flows_2020) == 12
    for val in flows_2020:
        assert pytest.approx(val) == 1000.0

    # Year 2 (2021) should have monthly contributions = 1100.0 (+10%)
    flows_2021 = non_zero["2021"]
    assert len(flows_2021) == 12
    for val in flows_2021:
        assert pytest.approx(val) == 1100.0

    # Year 3 (2022) should have monthly contributions = 1210.0 (+10% on 1100)
    flows_2022 = non_zero["2022"]
    assert len(flows_2022) == 12
    for val in flows_2022:
        assert pytest.approx(val) == 1210.0


def test_staged_entry_weights_transition() -> None:
    calendar = pd.date_range("2021-01-01", "2021-12-31", freq="B")

    # 30,000€ over 6 months, staging in "CASH", target 50% SPY / 50% TLT
    staged = StagedEntryConfig(
        total_capital=30000.0,
        duration_months=6,
        staging_asset="CASH",
        deployment_profile="linear",
    )
    schedule = CapitalFlowSchedule(
        initial_lump_sum=30000.0,
        staged_entry=staged,
    )

    weights = schedule.calculate_staged_weights(
        calendar,
        target_weights={"SPY": 0.5, "TLT": 0.5},
    )

    # At day 0 (2021-01-01), staging asset CASH is 100% and targets are ~0%
    assert pytest.approx(weights.iloc[0]["CASH"], abs=1e-2) == 1.0
    assert pytest.approx(weights.iloc[0]["SPY"], abs=1e-2) == 0.0

    # At month 3 (halfway), CASH should be around 50%, SPY ~25%, TLT ~25%
    mid_date = weights.index[len(weights) // 4]  # roughly 3 months
    assert pytest.approx(weights.loc[mid_date, "CASH"], abs=0.1) == 0.5
    assert pytest.approx(weights.loc[mid_date, "SPY"], abs=0.05) == 0.25

    # After 6 months (e.g. July 2021 onward), transition is 100% complete
    jul_date = "2021-07-15"
    assert pytest.approx(weights.loc[jul_date, "CASH"]) == 0.0
    assert pytest.approx(weights.loc[jul_date, "SPY"]) == 0.5
    assert pytest.approx(weights.loc[jul_date, "TLT"]) == 0.5

    # Sum of weights is always 1.0
    assert (weights.sum(axis=1) - 1.0).abs().max() < 1e-6
