"""Order generation from target allocations."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite

from portfolio_engine.core.instruments import Instrument
from portfolio_engine.portfolio.state import Allocation, Portfolio


@dataclass(frozen=True, slots=True)
class Order:
    """A signed market order quantity; positive buys and negative sells."""

    instrument: Instrument
    quantity: float

    def __post_init__(self) -> None:
        if not isfinite(self.quantity) or self.quantity == 0.0:
            raise ValueError("order quantity must be finite and non-zero")


def orders_for_target(
    portfolio: Portfolio, allocation: Allocation, prices: Mapping[str, float]
) -> tuple[Order, ...]:
    """Create market orders that target supplied weights at mark prices.

    Target quantities are calculated from pre-trade NAV. Execution costs and
    slippage are deliberately applied later, so realised post-trade weights may
    differ from targets.
    """
    if any(
        instrument.currency != portfolio.base_currency
        for instrument in allocation.weights
    ):
        raise ValueError("allocation instruments must use the portfolio base currency")

    nav = portfolio.value(prices)
    if nav <= 0.0:
        raise ValueError("portfolio NAV must be positive to generate orders")
    current_positions = {
        position.instrument: position.quantity for position in portfolio.positions
    }
    instruments = sorted(
        set(current_positions).union(allocation.weights), key=lambda item: item.symbol
    )
    orders: list[Order] = []
    for instrument in instruments:
        price = _price_for(instrument, prices)
        target_quantity = nav * allocation.weights.get(instrument, 0.0) / price
        quantity = target_quantity - current_positions.get(instrument, 0.0)
        if quantity != 0.0:
            orders.append(Order(instrument, quantity))
    return tuple(orders)


def _price_for(instrument: Instrument, prices: Mapping[str, float]) -> float:
    try:
        price = prices[instrument.symbol]
    except KeyError as error:
        raise ValueError(f"missing price for {instrument.symbol}") from error
    if not isfinite(price) or price <= 0.0:
        raise ValueError(f"price for {instrument.symbol} must be finite and positive")
    return price
