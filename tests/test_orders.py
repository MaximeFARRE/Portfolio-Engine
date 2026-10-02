"""Reference tests for target-allocation order generation."""

from __future__ import annotations

import pytest

from portfolio_engine.instruments import Instrument
from portfolio_engine.orders import Order, orders_for_target
from portfolio_engine.portfolio import Allocation, Portfolio, Position

SPY = Instrument("SPY")
AGG = Instrument("AGG")


def test_orders_for_target_match_manual_quantity_reference() -> None:
    portfolio = Portfolio(positions=(Position(SPY, 2.0),), cash=100.0)

    orders = orders_for_target(
        portfolio,
        Allocation({SPY: 0.5, AGG: 0.5}),
        {"SPY": 100.0, "AGG": 50.0},
    )

    # NAV is 300: retain 1.5 SPY and buy 3 AGG.
    assert orders == (Order(AGG, 3.0), Order(SPY, -0.5))


def test_orders_for_target_liquidates_assets_absent_from_allocation() -> None:
    portfolio = Portfolio(positions=(Position(SPY, 2.0),), cash=100.0)

    orders = orders_for_target(
        portfolio, Allocation({}, cash_weight=1.0), {"SPY": 100.0}
    )

    assert orders == (Order(SPY, -2.0),)


def test_orders_for_target_requires_positive_nav_and_prices() -> None:
    with pytest.raises(ValueError, match="positive"):
        orders_for_target(Portfolio(cash=0.0), Allocation({SPY: 1.0}), {"SPY": 100.0})
    with pytest.raises(ValueError, match="missing"):
        orders_for_target(Portfolio(cash=100.0), Allocation({SPY: 1.0}), {})
