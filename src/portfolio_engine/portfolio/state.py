"""Long-only, single-currency portfolio accounting primitives."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import isclose, isfinite
from types import MappingProxyType

from portfolio_engine.core.instruments import Instrument


@dataclass(frozen=True, slots=True)
class Position:
    """A finite quantity held in one instrument; negative values are short."""

    instrument: Instrument
    quantity: float

    def __post_init__(self) -> None:
        if not isfinite(self.quantity) or self.quantity == 0.0:
            raise ValueError("quantity must be finite and non-zero")


@dataclass(frozen=True, slots=True)
class Allocation:
    """Target instrument and cash weights summing to one.

    Long-only weights are the default. Set ``allow_leverage=True`` to model
    short positions or borrowing explicitly.
    """

    weights: Mapping[Instrument, float]
    cash_weight: float = 0.0
    allow_leverage: bool = False

    def __post_init__(self) -> None:
        copied_weights = dict(self.weights)
        for instrument, weight in copied_weights.items():
            if not isinstance(instrument, Instrument):
                raise TypeError("allocation weights must use Instrument keys")
            if not isfinite(weight):
                raise ValueError("allocation weights must be finite")
            if not self.allow_leverage and weight < 0.0:
                raise ValueError("long-only allocation weights must be non-negative")
        if not isfinite(self.cash_weight):
            raise ValueError("cash_weight must be finite")
        if not self.allow_leverage and self.cash_weight < 0.0:
            raise ValueError("long-only cash_weight must be non-negative")
        if not isclose(
            sum(copied_weights.values()) + self.cash_weight,
            1.0,
            rel_tol=0.0,
            abs_tol=1e-12,
        ):
            raise ValueError("allocation weights plus cash_weight must sum to one")
        object.__setattr__(self, "weights", MappingProxyType(copied_weights))


@dataclass(frozen=True, slots=True)
class Portfolio:
    """A single-currency portfolio, including short positions or borrowing."""

    positions: tuple[Position, ...] = ()
    cash: float = 0.0
    base_currency: str = "USD"

    def __post_init__(self) -> None:
        currency = self.base_currency.strip().upper()
        if len(currency) != 3 or not currency.isalpha():
            raise ValueError("base_currency must be a three-letter code")
        if not isfinite(self.cash):
            raise ValueError("cash must be finite")
        symbols = [position.instrument.symbol for position in self.positions]
        if len(symbols) != len(set(symbols)):
            raise ValueError("portfolio positions must have unique symbols")
        if any(position.instrument.currency != currency for position in self.positions):
            raise ValueError("all instruments must use the portfolio base currency")
        object.__setattr__(self, "base_currency", currency)

    def value(self, prices: Mapping[str, float]) -> float:
        """Return NAV using exact supplied prices and no implicit FX conversion."""
        return self.cash + sum(
            position.quantity * _price_for(position.instrument, prices)
            for position in self.positions
        )

    def weights(self, prices: Mapping[str, float]) -> dict[str, float]:
        """Return asset weights and the ``CASH`` weight at supplied prices."""
        nav = self.value(prices)
        if nav <= 0.0:
            raise ValueError("portfolio NAV must be positive to calculate weights")
        result = {
            position.instrument.symbol: position.quantity
            * _price_for(position.instrument, prices)
            / nav
            for position in self.positions
        }
        result["CASH"] = self.cash / nav
        return result


def rebalance(
    portfolio: Portfolio, allocation: Allocation, prices: Mapping[str, float]
) -> Portfolio:
    """Apply a zero-cost, same-price rebalance to a target allocation.

    This phase intentionally has no orders, execution delay, transaction costs,
    borrowing, or leverage. Those accounting concerns belong to phase 3.
    """
    if any(
        instrument.currency != portfolio.base_currency
        for instrument in allocation.weights
    ):
        raise ValueError("allocation instruments must use the portfolio base currency")
    nav = portfolio.value(prices)
    if nav <= 0.0:
        raise ValueError("portfolio NAV must be positive to rebalance")
    positions = tuple(
        Position(instrument, nav * weight / _price_for(instrument, prices))
        for instrument, weight in allocation.weights.items()
        if weight != 0.0
    )
    return Portfolio(
        positions=positions,
        cash=nav * allocation.cash_weight,
        base_currency=portfolio.base_currency,
    )


def _price_for(instrument: Instrument, prices: Mapping[str, float]) -> float:
    try:
        price = prices[instrument.symbol]
    except KeyError as error:
        raise ValueError(f"missing price for {instrument.symbol}") from error
    if not isfinite(price) or price <= 0.0:
        raise ValueError(f"price for {instrument.symbol} must be finite and positive")
    return price
