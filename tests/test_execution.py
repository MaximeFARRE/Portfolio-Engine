"""Manually calculated tests for execution and financing."""

from __future__ import annotations

import pytest

from portfolio_engine.backtest import (
    ExecutionConfig,
    Order,
    apply_financing,
    execute_orders,
)
from portfolio_engine.core import Instrument
from portfolio_engine.portfolio import Portfolio, Position

SPY = Instrument("SPY")


def test_execute_orders_applies_directional_slippage_and_transaction_cost() -> None:
    portfolio, fills = execute_orders(
        Portfolio(cash=1_000.0),
        (Order(SPY, 2.0),),
        {"SPY": 100.0},
        ExecutionConfig(transaction_cost_rate=0.01, slippage_rate=0.02),
    )

    # Buy price is 102; notional is 204 and the cost is 2.04.
    assert len(fills) == 1
    assert fills[0].execution_price == pytest.approx(102.0)
    assert fills[0].transaction_cost == pytest.approx(2.04)
    assert portfolio.cash == pytest.approx(793.96)
    assert portfolio.positions == (Position(SPY, 2.0),)


def test_execute_sell_receives_lower_slipped_price() -> None:
    portfolio, fills = execute_orders(
        Portfolio(positions=(Position(SPY, 2.0),)),
        (Order(SPY, -2.0),),
        {"SPY": 100.0},
        ExecutionConfig(slippage_rate=0.02),
    )

    assert fills[0].execution_price == pytest.approx(98.0)
    assert portfolio.positions == ()
    assert portfolio.cash == pytest.approx(196.0)


def test_execute_orders_scales_buys_to_cash_after_slippage_and_costs() -> None:
    portfolio, fills = execute_orders(
        Portfolio(cash=1_000.0),
        (Order(SPY, 10.0),),
        {"SPY": 100.0},
        ExecutionConfig(transaction_cost_rate=0.01, slippage_rate=0.02),
    )

    expected_quantity = 1_000.0 / (102.0 * 1.01)
    assert fills[0].order.quantity == pytest.approx(expected_quantity)
    assert portfolio.positions[0].quantity == pytest.approx(expected_quantity)
    assert portfolio.cash == pytest.approx(0.0, abs=1e-12)


def test_financing_charges_cash_and_short_borrowing_from_start_prices() -> None:
    leveraged = Portfolio(positions=(Position(SPY, 2.0),), cash=-100.0)
    short = Portfolio(positions=(Position(SPY, -2.0),), cash=100.0)
    cash_config = ExecutionConfig(annual_cash_borrow_rate=0.25, periods_per_year=1.0)
    short_config = ExecutionConfig(annual_short_borrow_rate=0.10, periods_per_year=1.0)

    assert apply_financing(leveraged, {"SPY": 50.0}, cash_config).cash == pytest.approx(
        -125.0
    )
    assert apply_financing(short, {"SPY": 50.0}, short_config).cash == pytest.approx(
        90.0
    )

    elapsed = apply_financing(
        leveraged,
        {"SPY": 50.0},
        ExecutionConfig(annual_cash_borrow_rate=0.21),
        elapsed_days=182.5,
    )
    assert elapsed.cash == pytest.approx(-110.0)


def test_financing_accrues_positive_cash_once_per_trading_period() -> None:
    portfolio = Portfolio(cash=1_000.0)
    config = ExecutionConfig(annual_cash_rate=0.21, periods_per_year=2.0)

    financed = apply_financing(portfolio, {}, config, elapsed_days=182.5)

    assert financed.cash == pytest.approx(1_100.0)


def test_execution_config_rejects_invalid_rates() -> None:
    with pytest.raises(ValueError, match="rates"):
        ExecutionConfig(transaction_cost_rate=-0.01)
    with pytest.raises(ValueError, match="periods"):
        ExecutionConfig(periods_per_year=0.0)
    with pytest.raises(ValueError, match="transaction_cost_rate"):
        ExecutionConfig(transaction_cost_rate=1.0)
    with pytest.raises(ValueError, match="financing_days_per_year"):
        ExecutionConfig(financing_days_per_year=0.0)
    with pytest.raises(ValueError, match="buy_cost_rate"):
        ExecutionConfig(buy_cost_rate=1.0)
    with pytest.raises(ValueError, match="sell_cost_rate"):
        ExecutionConfig(sell_cost_rate=1.0)
    with pytest.raises(ValueError, match="rates"):
        ExecutionConfig(fixed_buy_cost=-1.0)


def test_execute_orders_with_asymmetric_and_fixed_costs() -> None:
    # Portfolio starts with 1000 cash and 2 SPY
    # Sell 1 SPY at 100 (slippage 0): sell cost is 0.02 (2%) + 5.0 fixed -> notional 100, cost 7.0 -> net proceeds 93.0
    # Cash becomes 1000 + 93 = 1093.0
    # Buy 2 SPY at 100 (slippage 0): buy cost is 0.01 (1%) + 2.0 fixed -> notional 200, cost 4.0 -> net cost 204.0
    # Remaining cash: 1093 - 204 = 889.0
    config = ExecutionConfig(
        buy_cost_rate=0.01,
        sell_cost_rate=0.02,
        fixed_buy_cost=2.0,
        fixed_sell_cost=5.0,
    )
    portfolio, fills = execute_orders(
        Portfolio(positions=(Position(SPY, 2.0),), cash=1_000.0),
        (Order(SPY, -1.0), Order(SPY, 2.0)),
        {"SPY": 100.0},
        config,
    )
    assert len(fills) == 2
    sell_fill = [f for f in fills if f.order.quantity < 0][0]
    buy_fill = [f for f in fills if f.order.quantity > 0][0]
    assert sell_fill.transaction_cost == pytest.approx(7.0)
    assert buy_fill.transaction_cost == pytest.approx(4.0)
    assert portfolio.cash == pytest.approx(889.0)
    assert portfolio.positions == (Position(SPY, 3.0),)
