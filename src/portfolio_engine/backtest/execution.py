"""Market-order execution, transaction costs, slippage, and financing."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from math import isfinite

from portfolio_engine.backtest.orders import Order
from portfolio_engine.core.instruments import Instrument
from portfolio_engine.portfolio.state import Portfolio, Position


@dataclass(frozen=True, slots=True)
class ExecutionConfig:
    """Explicit proportional execution and one-period financing assumptions."""

    transaction_cost_rate: float = 0.0
    buy_cost_rate: float | None = None
    sell_cost_rate: float | None = None
    fixed_buy_cost: float = 0.0
    fixed_sell_cost: float = 0.0
    slippage_rate: float = 0.0
    annual_cash_rate: float = 0.0
    annual_cash_borrow_rate: float = 0.0
    annual_short_borrow_rate: float = 0.0
    periods_per_year: float = 252.0
    financing_days_per_year: float = 365.0

    def __post_init__(self) -> None:
        rates = [
            self.transaction_cost_rate,
            self.slippage_rate,
            self.annual_cash_rate,
            self.annual_cash_borrow_rate,
            self.annual_short_borrow_rate,
            self.fixed_buy_cost,
            self.fixed_sell_cost,
        ]
        if self.buy_cost_rate is not None:
            rates.append(self.buy_cost_rate)
            if self.buy_cost_rate >= 1.0:
                raise ValueError("buy_cost_rate must be less than one")
        if self.sell_cost_rate is not None:
            rates.append(self.sell_cost_rate)
            if self.sell_cost_rate >= 1.0:
                raise ValueError("sell_cost_rate must be less than one")
        if any(not isfinite(rate) or rate < 0.0 for rate in rates):
            raise ValueError("execution rates must be finite and non-negative")
        if self.transaction_cost_rate >= 1.0:
            raise ValueError("transaction_cost_rate must be less than one")
        if self.slippage_rate >= 1.0:
            raise ValueError("slippage_rate must be less than one")
        if not isfinite(self.periods_per_year) or self.periods_per_year <= 0.0:
            raise ValueError("periods_per_year must be positive and finite")
        if (
            not isfinite(self.financing_days_per_year)
            or self.financing_days_per_year <= 0.0
        ):
            raise ValueError("financing_days_per_year must be positive and finite")

    def periodic_rate(self, annual_rate: float) -> float:
        """Convert an effective annual rate to one periodic effective rate."""
        return float((1.0 + annual_rate) ** (1.0 / self.periods_per_year) - 1.0)

    def elapsed_days_rate(self, annual_rate: float, elapsed_days: float) -> float:
        """Convert an effective annual rate over an explicit calendar-day gap."""
        if not isfinite(elapsed_days) or elapsed_days < 0.0:
            raise ValueError("elapsed_days must be finite and non-negative")
        return float(
            (1.0 + annual_rate) ** (elapsed_days / self.financing_days_per_year) - 1.0
        )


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
    *,
    allow_borrowing: bool = False,
) -> tuple[Portfolio, tuple[Fill, ...]]:
    """Execute sells before buys with explicit borrowing and proportional costs.

    When borrowing is disabled, positive orders are scaled proportionally so
    their slipped notionals and transaction costs do not exceed available cash.
    """
    quantities = {
        position.instrument: position.quantity for position in portfolio.positions
    }
    cash = portfolio.cash
    fills: list[Fill] = []
    ordered = tuple(orders)
    if not isinstance(allow_borrowing, bool):
        raise TypeError("allow_borrowing must be a bool")
    if any(order.instrument.currency != portfolio.base_currency for order in ordered):
        raise ValueError("orders must use the portfolio base currency")

    sells = tuple(order for order in ordered if order.quantity < 0.0)
    buys = tuple(order for order in ordered if order.quantity > 0.0)
    for order in sells:
        cash = _apply_order(order, prices, config, quantities, cash, fills)

    buy_scale = 1.0
    if not allow_borrowing and buys:
        required_cash = sum(
            order.quantity * _execution_price(order, prices, config)
            + _cost_for_order(order, _execution_price(order, prices, config), config)
            for order in buys
        )
        if required_cash > cash and required_cash > 0.0:
            total_fixed = sum(config.fixed_buy_cost for _ in buys)
            available_for_notional = max(cash - total_fixed, 0.0)
            required_variable = sum(
                order.quantity
                * _execution_price(order, prices, config)
                * (
                    1.0
                    + (
                        config.buy_cost_rate
                        if config.buy_cost_rate is not None
                        else config.transaction_cost_rate
                    )
                )
                for order in buys
            )
            buy_scale = (
                min(available_for_notional / required_variable, 1.0)
                if required_variable > 0.0
                else 0.0
            )
        else:
            buy_scale = 1.0

    for order in buys:
        executed_quantity = order.quantity * buy_scale
        if executed_quantity == 0.0:
            continue
        executed_order = Order(order.instrument, executed_quantity)
        cash = _apply_order(executed_order, prices, config, quantities, cash, fills)

    cash_tolerance = max(1e-6, 1e-8 * max(abs(cash), abs(portfolio.cash)))
    if not allow_borrowing and cash < -cash_tolerance:
        raise RuntimeError("cash-feasible execution unexpectedly created borrowing")

    positions = tuple(
        Position(instrument, quantity)
        for instrument, quantity in sorted(
            quantities.items(), key=lambda item: item[0].symbol
        )
    )
    final_cash = cash if allow_borrowing else max(cash, 0.0)
    return Portfolio(positions, final_cash, portfolio.base_currency), tuple(fills)


def _cost_for_order(
    order: Order, execution_price: float, config: ExecutionConfig
) -> float:
    """Compute directional variable and fixed transaction cost for one order."""
    rate = (
        config.buy_cost_rate
        if order.quantity > 0.0 and config.buy_cost_rate is not None
        else (
            config.sell_cost_rate
            if order.quantity < 0.0 and config.sell_cost_rate is not None
            else config.transaction_cost_rate
        )
    )
    fixed = config.fixed_buy_cost if order.quantity > 0.0 else config.fixed_sell_cost
    return abs(order.quantity * execution_price) * rate + fixed


def _apply_order(
    order: Order,
    prices: Mapping[str, float],
    config: ExecutionConfig,
    quantities: dict[Instrument, float],
    cash: float,
    fills: list[Fill],
) -> float:
    """Apply one already-sized order to mutable execution accumulators."""
    execution_price = _execution_price(order, prices, config)
    transaction_cost = _cost_for_order(order, execution_price, config)
    cash -= order.quantity * execution_price + transaction_cost
    quantities[order.instrument] = (
        quantities.get(order.instrument, 0.0) + order.quantity
    )
    if quantities[order.instrument] == 0.0:
        del quantities[order.instrument]
    fills.append(Fill(order, execution_price, transaction_cost))
    return cash


def _execution_price(
    order: Order, prices: Mapping[str, float], config: ExecutionConfig
) -> float:
    """Return the adverse slipped price for one market order."""
    mark_price = _price_for(order.instrument, prices)
    return mark_price * (
        1.0 + config.slippage_rate
        if order.quantity > 0.0
        else 1.0 - config.slippage_rate
    )


def apply_financing(
    portfolio: Portfolio,
    prices: Mapping[str, float],
    config: ExecutionConfig,
    *,
    elapsed_days: float | None = None,
) -> Portfolio:
    """Accrue cash interest and deduct borrowing costs for one period.

    The supplied prices must be prices available at the start of the financed
    period.
    """
    positive_cash = max(portfolio.cash, 0.0)
    cash_borrowing = max(-portfolio.cash, 0.0)
    short_market_value = sum(
        -position.quantity * _price_for(position.instrument, prices)
        for position in portfolio.positions
        if position.quantity < 0.0
    )
    cash_income_rate = config.periodic_rate(config.annual_cash_rate)
    cash_borrow_rate = (
        config.periodic_rate(config.annual_cash_borrow_rate)
        if elapsed_days is None
        else config.elapsed_days_rate(config.annual_cash_borrow_rate, elapsed_days)
    )
    short_rate = (
        config.periodic_rate(config.annual_short_borrow_rate)
        if elapsed_days is None
        else config.elapsed_days_rate(config.annual_short_borrow_rate, elapsed_days)
    )
    cash_income = positive_cash * cash_income_rate
    financing_cost = cash_borrowing * cash_borrow_rate + short_market_value * short_rate
    return Portfolio(
        portfolio.positions,
        portfolio.cash + cash_income - financing_cost,
        portfolio.base_currency,
    )


def _price_for(instrument: Instrument, prices: Mapping[str, float]) -> float:
    try:
        price = prices[instrument.symbol]
    except KeyError as error:
        raise ValueError(f"missing price for {instrument.symbol}") from error
    if not isfinite(price) or price <= 0.0:
        raise ValueError(f"price for {instrument.symbol} must be finite and positive")
    return price
