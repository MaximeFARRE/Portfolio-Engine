"""Fixture loader for offline, hermetic testing."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from portfolio_engine.data import (
    DataStore,
    InstrumentRecord,
    MacroPoint,
    MarketBar,
)

FIXTURES_DIR = Path(__file__).parent


def create_fixture_datastore() -> DataStore:
    """Create in-memory DataStore with deterministic fixture data."""
    store = DataStore()

    # Instruments
    instruments = [
        InstrumentRecord("SPY", "SPDR S&P 500 ETF Trust", "etf", "USD", "XNYS"),
        InstrumentRecord(
            "TLT", "iShares 20+ Year Treasury Bond ETF", "etf", "USD", "XNAS"
        ),
        InstrumentRecord("GLD", "SPDR Gold Shares", "etf", "USD", "XNYS"),
        InstrumentRecord(
            "DGS10", "10-Year Treasury Constant Maturity Rate", "rate", "USD", "FRED"
        ),
    ]
    store.insert_instruments(instruments)

    # Deterministic price series across 5 trading days
    dates = [
        datetime(2024, 1, 2, 21, 0, tzinfo=UTC),
        datetime(2024, 1, 3, 21, 0, tzinfo=UTC),
        datetime(2024, 1, 4, 21, 0, tzinfo=UTC),
        datetime(2024, 1, 5, 21, 0, tzinfo=UTC),
        datetime(2024, 1, 8, 21, 0, tzinfo=UTC),
    ]

    bars = [
        # SPY
        MarketBar("SPY", dates[0], 470.0, 475.0, 469.0, 472.0, 1000000.0, "fixture"),
        MarketBar("SPY", dates[1], 472.0, 476.0, 471.0, 474.0, 1200000.0, "fixture"),
        MarketBar("SPY", dates[2], 474.0, 478.0, 473.0, 477.0, 1100000.0, "fixture"),
        MarketBar("SPY", dates[3], 477.0, 480.0, 476.0, 479.0, 1300000.0, "fixture"),
        MarketBar("SPY", dates[4], 479.0, 482.0, 478.0, 481.0, 1050000.0, "fixture"),
        # TLT
        MarketBar("TLT", dates[0], 98.0, 99.0, 97.5, 98.5, 500000.0, "fixture"),
        MarketBar("TLT", dates[1], 98.5, 99.5, 98.0, 99.0, 600000.0, "fixture"),
        MarketBar("TLT", dates[2], 99.0, 100.0, 98.5, 99.5, 550000.0, "fixture"),
        MarketBar("TLT", dates[3], 99.5, 100.5, 99.0, 100.0, 580000.0, "fixture"),
        MarketBar("TLT", dates[4], 100.0, 101.0, 99.5, 100.5, 520000.0, "fixture"),
        # GLD
        MarketBar("GLD", dates[0], 190.0, 192.0, 189.5, 191.0, 400000.0, "fixture"),
        MarketBar("GLD", dates[1], 191.0, 193.0, 190.5, 192.0, 420000.0, "fixture"),
        MarketBar("GLD", dates[2], 192.0, 194.0, 191.5, 193.0, 410000.0, "fixture"),
        MarketBar("GLD", dates[3], 193.0, 195.0, 192.5, 194.0, 430000.0, "fixture"),
        MarketBar("GLD", dates[4], 194.0, 196.0, 193.5, 195.0, 390000.0, "fixture"),
    ]
    store.insert_market_bars(bars)

    # Macro series (DGS10)
    macro_points = [
        MacroPoint("DGS10", dates[0].date(), dates[0], 3.95, "fixture"),
        MacroPoint("DGS10", dates[1].date(), dates[1], 3.98, "fixture"),
        MacroPoint("DGS10", dates[2].date(), dates[2], 4.00, "fixture"),
        MacroPoint("DGS10", dates[3].date(), dates[3], 4.02, "fixture"),
        MacroPoint("DGS10", dates[4].date(), dates[4], 4.05, "fixture"),
    ]
    store.insert_macro_series(macro_points)

    return store
