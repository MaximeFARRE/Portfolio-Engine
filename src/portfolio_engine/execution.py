"""Market-order execution, transaction costs, slippage, and financing."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from math import isfinite

from portfolio_engine.instruments import Instrument
from portfolio_engine.orders import Order
from portfolio_engine.portfolio import Portfolio, Position


@dataclass(frozen=True, slots=True)
class ExecutionConfig:
    """Explicit proportional execution and one-period financing assumptions."""

    transaction_cost_rate: float = 0.0
    slippage_rate: float = 0.0
    annual_cash_borrow_rate: float = 0.0
    annual_short_borrow_rate: float = 0.0
    periods_per_year: float = 252.0

    def __post_init__(self) -> None:
        rates = (
            self.transaction_cost_rate,
            self.slippage_rate,
            self.annual_cash_borrow_rate,
            self.annual_short_borrow_rate,
        )
        if any(not isfinite(rate) or rate < 0.0 for rate in rates):
            raise ValueError("execution rates must be finite and non-negative")
        if self.slippage_rate >= 1.0:
            raise ValueError("slippage_rate must be less than one")
        if not isfinite(self.periods_per_year) or self.periods_per_year <= 0.0:
            raise ValueError("periods_per_year must be positive and finite")

    def periodic_rate(self, annual_rate: float) -> float:
        """Convert an effective annual rate to one periodic effective rate."""
        return float((1.0 + annual_rate) ** (1.0 / self.periods_per_year) - 1.0)


@dataclass(frozen=True, slots=True)
class Fill:
    """The completed execution of one order at an explicit price and cost."""

    order: Order
    execution_price: float
    transaction_cost: float


def execute_orders(
    portfolio: Portfolio,
    orders: Iterable[Order],
    prices: Mapping[str, float],
    config: ExecutionConfig,
) -> tuple[Portfolio, tuple[Fill, ...]]:
    """Execute market orders with directional slippage and proportional costs."""
    quantities = {
        position.instrument: position.quantity for position in portfolio.positions
    }
    cash = portfolio.cash
    fills: list[Fill] = []
    for order in orders:
        if order.instrument.currency != portfolio.base_currency:
            raise ValueError("orders must use the portfolio base currency")
        mark_price = _price_for(order.instrument, prices)
        execution_price = mark_price * (
            1.0 + config.slippage_rate
            if order.quantity > 0.0
            else 1.0 - config.slippage_rate
        )
        transaction_cost = (
            abs(order.quantity * execution_price) * config.transaction_cost_rate
        )
        cash -= order.quantity * execution_price + transaction_cost
        quantities[order.instrument] = (
            quantities.get(order.instrument, 0.0) + order.quantity
        )
        if quantities[order.instrument] == 0.0:
            del quantities[order.instrument]
        fills.append(Fill(order, execution_price, transaction_cost))

    positions = tuple(
        Position(instrument, quantity)
        for instrument, quantity in sorted(
            quantities.items(), key=lambda item: item[0].symbol
        )
    )
    return Portfolio(positions, cash, portfolio.base_currency), tuple(fills)


def apply_financing(
    portfolio: Portfolio, prices: Mapping[str, float], config: ExecutionConfig
) -> Portfolio:
    """Deduct one period of cash-borrow and short-borrow financing costs.

    The supplied prices must be prices available at the start of the financed
    period. Positive cash receives no interest in this initial model.
    """
    cash_borrowing = max(-portfolio.cash, 0.0)
    short_market_value = sum(
        -position.quantity * _price_for(position.instrument, prices)
        for position in portfolio.positions
        if position.quantity < 0.0
    )
    financing_cost = cash_borrowing * config.periodic_rate(
        config.annual_cash_borrow_rate
    ) + short_market_value * config.periodic_rate(config.annual_short_borrow_rate)
    return Portfolio(
        portfolio.positions, portfolio.cash - financing_cost, portfolio.base_currency
    )


def _price_for(instrument: Instrument, prices: Mapping[str, float]) -> float:
    try:
        price = prices[instrument.symbol]
    except KeyError as error:
        raise ValueError(f"missing price for {instrument.symbol}") from error
    if not isfinite(price) or price <= 0.0:
        raise ValueError(f"price for {instrument.symbol} must be finite and positive")
    return price
