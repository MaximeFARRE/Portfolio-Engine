"""Tests for transaction cost sensitivity and breakeven cost estimation."""

from __future__ import annotations

import pandas as pd
import pytest

from portfolio_engine.core.instruments import Instrument
from portfolio_engine.portfolio.state import Allocation
from portfolio_engine.validation.cost_sensitivity import (
    evaluate_cost_sensitivity,
    find_breakeven_cost,
)


@pytest.fixture
def sample_backtest_data() -> tuple[pd.DataFrame, dict[pd.Timestamp, Allocation]]:
    dates = pd.date_range("2020-01-01", periods=10, freq="B")
    prices = pd.DataFrame(
        {
            "SPY": [
                100.0,
                102.0,
                101.0,
                103.0,
                105.0,
                104.0,
                106.0,
                108.0,
                107.0,
                110.0,
            ],
            "TLT": [50.0, 50.5, 50.2, 50.8, 51.0, 50.9, 51.2, 51.5, 51.3, 51.8],
        },
        index=dates,
    )
    spy = Instrument("SPY")
    tlt = Instrument("TLT")
    # Frequent monthly / periodic rebalance signals to induce turnover
    signals = {
        dates[0]: Allocation({spy: 0.8, tlt: 0.2}),
        dates[3]: Allocation({spy: 0.3, tlt: 0.7}),
        dates[6]: Allocation({spy: 0.7, tlt: 0.3}),
    }
    return prices, signals


def test_evaluate_cost_sensitivity(
    sample_backtest_data: tuple[pd.DataFrame, dict[pd.Timestamp, Allocation]],
) -> None:
    prices, signals = sample_backtest_data
    grid = [0.0, 10.0, 50.0, 100.0]

    df_sens = evaluate_cost_sensitivity(
        prices, signals, initial_cash=10_000.0, cost_bps_grid=grid
    )
    assert isinstance(df_sens, pd.DataFrame)
    assert list(df_sens.index) == grid

    # Higher costs must result in equal or lower final NAV
    final_navs = df_sens["final_nav"].tolist()
    assert all(final_navs[i] >= final_navs[i + 1] for i in range(len(final_navs) - 1))

    # Higher costs must result in increasing fees paid
    fees = df_sens["total_fees_paid"].tolist()
    assert fees[0] == 0.0
    assert all(fees[i] <= fees[i + 1] for i in range(len(fees) - 1))


def test_find_breakeven_cost(
    sample_backtest_data: tuple[pd.DataFrame, dict[pd.Timestamp, Allocation]],
) -> None:
    prices, signals = sample_backtest_data

    # Find cost at which CAGR drops to 0.0
    breakeven = find_breakeven_cost(
        prices,
        signals,
        initial_cash=10_000.0,
        target_metric="cagr",
        target_value=0.0,
    )
    assert breakeven is not None
    assert breakeven > 0.0

    # Test with target_metric="final_nav"
    breakeven_nav = find_breakeven_cost(
        prices,
        signals,
        initial_cash=10_000.0,
        target_metric="final_nav",
        target_value=10_000.0,
    )
    assert breakeven_nav is not None
    assert breakeven_nav > 0.0


def test_cost_sensitivity_invalid_inputs(
    sample_backtest_data: tuple[pd.DataFrame, dict[pd.Timestamp, Allocation]],
) -> None:
    prices, signals = sample_backtest_data
    with pytest.raises(ValueError, match="cost_bps_grid must not be empty"):
        evaluate_cost_sensitivity(
            prices, signals, initial_cash=10_000.0, cost_bps_grid=[]
        )

    with pytest.raises(ValueError, match="cost_bps must be finite and non-negative"):
        evaluate_cost_sensitivity(
            prices, signals, initial_cash=10_000.0, cost_bps_grid=[-5.0]
        )
