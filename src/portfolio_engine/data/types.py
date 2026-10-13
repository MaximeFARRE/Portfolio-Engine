"""Canonical data types for data ingestion and storage."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

AssetClass = Literal[
    "equity", "etf", "index", "macro", "rate", "fx", "commodity", "crypto"
]
CorporateActionType = Literal["dividend", "split", "spinoff"]


@dataclass(frozen=True)
class InstrumentRecord:
    """Metadata representation of a tradable or observable instrument."""

    symbol: str
    name: str
    asset_class: AssetClass
    currency: str = "USD"
    exchange: str = "UNKNOWN"
    isin: str | None = None


@dataclass(frozen=True)
class MarketBar:
    """Single bar of observable market price data."""

    symbol: str
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0
    provider: str = "unknown"


@dataclass(frozen=True)
class CorporateAction:
    """Distribution, split, or restructuring event affecting an instrument."""

    symbol: str
    timestamp: datetime
    action_type: CorporateActionType
    value: float
    provider: str = "unknown"


@dataclass(frozen=True)
class MacroPoint:
    """Point-in-time macroeconomic observation."""

    series_id: str
    observation_date: date
    publication_date: datetime
    value: float
    provider: str = "fred"


@dataclass(frozen=True)
class COTReportPoint:
    """CFTC Commitments of Traders (COT) weekly speculative positioning."""

    market_name: str
    commodity: str
    report_date: date
    publication_date: datetime
    noncomm_long: float
    noncomm_short: float
    open_interest: float
    net_speculative: float
    net_speculative_pct_oi: float

