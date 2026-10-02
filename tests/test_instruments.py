"""Tests for instrument representation."""

from __future__ import annotations

import pytest

from portfolio_engine.instruments import Instrument


def test_instrument_normalizes_symbol_and_currency() -> None:
    instrument = Instrument(" spy ", " usd ")

    assert instrument.symbol == "SPY"
    assert instrument.currency == "USD"


@pytest.mark.parametrize("symbol", ["", "  "])
def test_instrument_rejects_empty_symbol(symbol: str) -> None:
    with pytest.raises(ValueError, match="symbol"):
        Instrument(symbol)


@pytest.mark.parametrize("currency", ["", "US", "USDD", "12D"])
def test_instrument_rejects_invalid_currency(currency: str) -> None:
    with pytest.raises(ValueError, match="currency"):
        Instrument("SPY", currency)
