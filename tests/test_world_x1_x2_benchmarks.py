"""Reference tests for the USD World x1/x2 benchmark universe."""

from __future__ import annotations

import pandas as pd
import pytest

from portfolio_engine.backtest import ExecutionConfig
from portfolio_engine.research.world_x1_x2_benchmarks import (
    STATE_WEIGHTS,
    build_world_x1_x2_benchmarks,
    rolling_three_month_treasury_bill_levels,
)


def test_static_state_weights_match_the_research_protocol() -> None:
    assert STATE_WEIGHTS["D"] == {
        "WORLD_X1": 0.70,
        "WORLD_X2": 0.00,
        "USD_TBILL_3M": 0.30,
    }
    assert STATE_WEIGHTS["M"] == {
        "WORLD_X1": 0.30,
        "WORLD_X2": 0.40,
        "USD_TBILL_3M": 0.30,
    }
    assert STATE_WEIGHTS["O"] == {
        "WORLD_X1": 0.00,
        "WORLD_X2": 0.70,
        "USD_TBILL_3M": 0.30,
    }
    assert STATE_WEIGHTS["A"] == {
        "WORLD_X1": 0.00,
        "WORLD_X2": 1.00,
        "USD_TBILL_3M": 0.00,
    }
    assert {
        state: weights["WORLD_X1"] + 2.0 * weights["WORLD_X2"]
        for state, weights in STATE_WEIGHTS.items()
    } == {"D": 0.70, "M": 1.10, "O": 1.40, "A": 2.00}


def test_three_month_bill_proxy_marks_yield_changes_and_rolls() -> None:
    dates = pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-05"])
    rates = pd.Series([4.0, 4.0, 4.0], index=dates)

    levels = rolling_three_month_treasury_bill_levels(dates, rates)

    day_one_return = (1.0 - 0.04 * 90.0 / 360.0) / (
        1.0 - 0.04 * 91.0 / 360.0
    ) - 1.0
    day_two_return = (1.0 - 0.04 * 89.0 / 360.0) / (
        1.0 - 0.04 * 91.0 / 360.0
    ) - 1.0
    assert levels.tolist() == pytest.approx(
        [
            100.0,
            100.0 * (1.0 + day_one_return),
            100.0 * (1.0 + day_one_return) * (1.0 + day_two_return),
        ]
    )


def test_three_month_bill_proxy_accepts_negative_discount_rates() -> None:
    dates = pd.to_datetime(["2020-03-19", "2020-03-20"])
    levels = rolling_three_month_treasury_bill_levels(
        dates, pd.Series([-0.02, -0.01], index=dates)
    )

    assert (levels > 0.0).all()


def test_benchmarks_use_next_observation_execution_and_same_costs() -> None:
    dates = pd.date_range("2024-01-01", periods=12, freq="B")
    world_x1 = pd.Series(
        [100.0, 110.0, 121.0] + [121.0] * 9,
        index=dates,
    )
    world_x2 = pd.Series(
        [100.0, 120.0, 144.0] + [144.0] * 9,
        index=dates,
    )
    reserve = pd.Series(100.0, index=dates)

    benchmarks = build_world_x1_x2_benchmarks(
        world_x1,
        world_x2,
        reserve,
        execution_config=ExecutionConfig(transaction_cost_rate=0.01),
    )

    b1 = benchmarks.results["B1_WORLD_X1"]
    b2 = benchmarks.results["B2_WORLD_X2"]
    static_a = benchmarks.results["B3_STATIC_A"]
    assert b1.nav.iloc[:2].tolist() == pytest.approx([100.0, 99.0099009901])
    assert b1.fills[0].timestamp == dates[1]
    assert b2.fills[0].timestamp == dates[1]
    assert static_a.nav.tolist() == pytest.approx(b2.nav.tolist())
    assert set(benchmarks.results) == {
        "B1_WORLD_X1",
        "B2_WORLD_X2",
        "B3_STATIC_D",
        "B3_STATIC_M",
        "B3_STATIC_O",
        "B3_STATIC_A",
    }


def test_benchmarks_fail_closed_on_misaligned_levels() -> None:
    dates = pd.date_range("2024-01-01", periods=3, freq="B")
    world = pd.Series([100.0, 101.0, 102.0], index=dates)

    with pytest.raises(ValueError, match="common calendar"):
        build_world_x1_x2_benchmarks(world, world, world.iloc[1:])
