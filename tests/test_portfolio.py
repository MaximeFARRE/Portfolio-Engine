"""Reference tests for core long-only portfolio accounting."""

from __future__ import annotations

import math

import pytest

from portfolio_engine.instruments import Instrument
from portfolio_engine.portfolio import Allocation, Portfolio, Position, rebalance

SPY = Instrument("SPY")
AGG = Instrument("AGG")


def test_portfolio_value_and_weights_match_manual_reference() -> None:
    portfolio = Portfolio(positions=(Position(SPY, 2.0),), cash=50.0)

    assert portfolio.value({"SPY": 100.0}) == pytest.approx(250.0)
    assert portfolio.weights({"SPY": 100.0}) == {
        "SPY": pytest.approx(0.8),
        "CASH": pytest.approx(0.2),
    }


def test_rebalance_preserves_nav_and_sets_target_weights() -> None:
    portfolio = Portfolio(positions=(Position(SPY, 2.0),), cash=50.0)
    allocation = Allocation({SPY: 0.6, AGG: 0.3}, cash_weight=0.1)
    prices = {"SPY": 100.0, "AGG": 50.0}

    rebalanced = rebalance(portfolio, allocation, prices)

    assert rebalanced.value(prices) == pytest.approx(250.0)
    assert rebalanced.weights(prices) == {
        "SPY": pytest.approx(0.6),
        "AGG": pytest.approx(0.3),
        "CASH": pytest.approx(0.1),
    }


def test_rebalance_can_liquidate_to_cash() -> None:
    portfolio = Portfolio(positions=(Position(SPY, 2.0),), cash=50.0)

    rebalanced = rebalance(portfolio, Allocation({}, cash_weight=1.0), {"SPY": 100.0})

    assert rebalanced.positions == ()
    assert rebalanced.cash == pytest.approx(250.0)


def test_rebalance_rejects_nonpositive_nav_for_long_only_target() -> None:
    with pytest.raises(ValueError, match="NAV must be positive"):
        rebalance(Portfolio(cash=-100.0), Allocation({SPY: 1.0}), {"SPY": 100.0})


@pytest.mark.parametrize("quantity", [0.0, math.inf, math.nan])
def test_position_rejects_zero_or_non_finite_quantity(quantity: float) -> None:
    with pytest.raises(ValueError, match="quantity"):
        Position(SPY, quantity)


@pytest.mark.parametrize(
    "allocation",
    [
        ({SPY: 0.7}, 0.2),
        ({SPY: -0.1}, 1.1),
        ({SPY: 1.1}, 0.0),
        ({SPY: 0.5}, -0.5),
    ],
)
def test_allocation_rejects_invalid_weights(
    allocation: tuple[dict[Instrument, float], float],
) -> None:
    weights, cash_weight = allocation

    with pytest.raises(ValueError):
        Allocation(weights, cash_weight)


def test_leveraged_allocation_and_short_position_are_explicitly_allowed() -> None:
    allocation = Allocation({SPY: 1.5, AGG: -0.5}, allow_leverage=True)
    portfolio = Portfolio(positions=(Position(SPY, -1.0),), cash=-10.0)

    assert allocation.weights[SPY] == pytest.approx(1.5)
    assert portfolio.value({"SPY": 100.0}) == pytest.approx(-110.0)


def test_portfolio_rejects_duplicate_symbols_and_foreign_currency() -> None:
    with pytest.raises(ValueError, match="unique"):
        Portfolio(positions=(Position(SPY, 1.0), Position(SPY, 2.0)))
    with pytest.raises(ValueError, match="base currency"):
        Portfolio(positions=(Position(Instrument("EWJ", "JPY"), 1.0),))


@pytest.mark.parametrize("price", [0.0, -1.0, math.inf, math.nan])
def test_portfolio_rejects_invalid_or_missing_prices(price: float) -> None:
    portfolio = Portfolio(positions=(Position(SPY, 1.0),))

    with pytest.raises(ValueError, match="price"):
        portfolio.value({"SPY": price})
    with pytest.raises(ValueError, match="missing"):
        portfolio.value({})
