"""Reference tests for next-observation backtest execution."""

from __future__ import annotations

import pandas as pd
import pytest

from portfolio_engine.backtest import (
    ExecutionConfig,
    annualized_turnover,
    run_backtest,
    total_transaction_cost,
)
from portfolio_engine.core import Instrument
from portfolio_engine.portfolio import Allocation


def _prices(values: list[float]) -> pd.DataFrame:
    return pd.DataFrame(
        {"SPY": values},
        index=pd.date_range("2024-01-02", periods=len(values), freq="B"),
    )


def test_signal_executes_at_next_observation_without_look_ahead() -> None:
    prices = _prices([100.0, 110.0, 121.0])
    result = run_backtest(
        prices,
        {prices.index[0]: Allocation({Instrument("SPY"): 1.0})},
        initial_cash=1_000.0,
    )

    assert result.nav.tolist() == pytest.approx([1_000.0, 1_000.0, 1_100.0])
    assert result.holdings["SPY"].tolist() == pytest.approx(
        [0.0, 1_000.0 / 110.0, 1_000.0 / 110.0]
    )
    assert result.fills[0].timestamp == prices.index[1]


def test_market_execution_is_separate_from_total_return_adjustment() -> None:
    market_prices = _prices([100.0, 100.0, 100.0])
    total_return_prices = _prices([100.0, 101.0, 102.01])
    result = run_backtest(
        market_prices,
        {market_prices.index[0]: Allocation({Instrument("SPY"): 1.0})},
        initial_cash=1_000.0,
        total_return_prices=total_return_prices,
    )

    assert result.fills[0].fill.execution_price == pytest.approx(100.0)
    assert result.nav.tolist() == pytest.approx([1_000.0, 1_000.0, 1_010.0])
    assert result.holdings["SPY"].tolist() == pytest.approx([0.0, 10.0, 10.1])


def test_total_return_prices_must_match_market_price_labels() -> None:
    market_prices = _prices([100.0, 101.0])
    total_return_prices = market_prices.rename(columns={"SPY": "TLT"})

    with pytest.raises(ValueError, match="same index and columns"):
        run_backtest(
            market_prices,
            {},
            initial_cash=1_000.0,
            total_return_prices=total_return_prices,
        )


def test_transaction_cost_scales_purchase_instead_of_borrowing() -> None:
    prices = _prices([100.0, 100.0])
    result = run_backtest(
        prices,
        {prices.index[0]: Allocation({Instrument("SPY"): 1.0})},
        initial_cash=1_000.0,
        execution_config=ExecutionConfig(transaction_cost_rate=0.01),
    )

    affordable_quantity = 1_000.0 / (100.0 * 1.01)
    assert result.nav.tolist() == pytest.approx([1_000.0, affordable_quantity * 100.0])
    assert result.holdings["SPY"].iloc[-1] == pytest.approx(affordable_quantity)
    assert result.holdings["CASH"].iloc[-1] == pytest.approx(0.0, abs=1e-12)


def test_execution_summary_matches_manual_turnover_and_costs() -> None:
    prices = _prices([100.0, 100.0])
    result = run_backtest(
        prices,
        {prices.index[0]: Allocation({Instrument("SPY"): 1.0})},
        initial_cash=1_000.0,
        execution_config=ExecutionConfig(transaction_cost_rate=0.01),
    )

    traded_notional = abs(
        result.fills[0].fill.order.quantity
        * result.fills[0].fill.execution_price
    )
    expected = (traded_notional / 2.0) / (float(result.nav.mean()) * 0.1)
    assert annualized_turnover(result) == pytest.approx(expected)
    assert total_transaction_cost(result) == pytest.approx(
        result.fills[0].fill.transaction_cost
    )


def test_execution_summary_handles_no_fills() -> None:
    result = run_backtest(_prices([100.0, 101.0]), {}, initial_cash=1_000.0)

    assert annualized_turnover(result) == 0.0
    assert total_transaction_cost(result) == 0.0


def test_financing_accrues_over_elapsed_calendar_days() -> None:
    prices = _prices([100.0, 100.0, 100.0])
    prices.index = pd.to_datetime(["2024-01-01", "2024-01-02", "2024-07-02"])
    result = run_backtest(
        prices,
        {
            prices.index[0]: Allocation(
                {Instrument("SPY"): 2.0}, cash_weight=-1.0, allow_leverage=True
            )
        },
        initial_cash=1_000.0,
        execution_config=ExecutionConfig(
            annual_cash_borrow_rate=0.21, financing_days_per_year=365.0
        ),
    )

    expected_cost = 1_000.0 * (1.21 ** (182.0 / 365.0) - 1.0)
    assert result.nav.tolist() == pytest.approx(
        [1_000.0, 1_000.0, 1_000.0 - expected_cost]
    )
    assert result.holdings["CASH"].iloc[1] == pytest.approx(-1_000.0)


def test_final_date_signal_is_rejected_to_prevent_look_ahead() -> None:
    prices = _prices([100.0, 101.0])

    with pytest.raises(ValueError, match="final"):
        run_backtest(
            prices,
            {prices.index[-1]: Allocation({Instrument("SPY"): 1.0})},
            initial_cash=1_000.0,
        )


def test_backtest_rejects_missing_prices_and_non_trading_signal_dates() -> None:
    prices = _prices([100.0, 101.0])
    prices.loc[prices.index[1], "SPY"] = float("nan")

    with pytest.raises(ValueError, match="finite"):
        run_backtest(prices, {}, initial_cash=1_000.0)

    valid_prices = _prices([100.0, 101.0])
    with pytest.raises(ValueError, match="price index"):
        run_backtest(
            valid_prices,
            {pd.Timestamp("2024-01-06"): Allocation({Instrument("SPY"): 1.0})},
            initial_cash=1_000.0,
        )
