"""Canonical instrument representation for portfolio analytics."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Instrument:
    """A tradable instrument identified by a symbol and quotation currency.

    The core portfolio model supports one base currency only. Currency
    conversion and FX exposure will be introduced in a later phase.
    """

    symbol: str
    currency: str = "USD"

    def __post_init__(self) -> None:
        if not isinstance(self.symbol, str):
            raise TypeError("symbol must be a string")
        if not isinstance(self.currency, str):
            raise TypeError("currency must be a string")

        symbol = self.symbol.strip().upper()
        currency = self.currency.strip().upper()
        if not symbol:
            raise ValueError("symbol must not be empty")
        if len(currency) != 3 or not currency.isalpha():
            raise ValueError("currency must be a three-letter code")

        object.__setattr__(self, "symbol", symbol)
        object.__setattr__(self, "currency", currency)
