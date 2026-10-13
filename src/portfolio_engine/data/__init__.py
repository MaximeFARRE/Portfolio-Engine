"""Data storage, ingestion providers, and total return calculation."""

from portfolio_engine.data.loaders import (
    load_yahoo_adjusted_close,
    load_yahoo_close,
)
from portfolio_engine.data.providers import (
    AlfredProvider,
    BaseDataProvider,
    CFTCProvider,
    FinnhubProvider,
    FredProvider,
    ShillerProvider,
    StooqProvider,
    TradingViewCalendarProvider,
    YahooProvider,
)
from portfolio_engine.data.resolver import (
    InstrumentResolver,
    ResolvedListing,
    validate_isin,
)
from portfolio_engine.data.store import DataStore, get_default_datastore
from portfolio_engine.data.total_return import compute_total_return_series
from portfolio_engine.data.types import (
    AssetClass,
    CorporateAction,
    CorporateActionType,
    COTReportPoint,
    InstrumentRecord,
    MacroPoint,
    MarketBar,
)

__all__ = [
    "AlfredProvider",
    "AssetClass",
    "BaseDataProvider",
    "CFTCProvider",
    "CorporateAction",
    "CorporateActionType",
    "COTReportPoint",
    "DataStore",
    "FinnhubProvider",
    "FredProvider",
    "ShillerProvider",
    "get_default_datastore",
    "InstrumentRecord",
    "InstrumentResolver",
    "load_yahoo_adjusted_close",
    "load_yahoo_close",
    "MacroPoint",
    "MarketBar",
    "ResolvedListing",
    "StooqProvider",
    "TradingViewCalendarProvider",
    "compute_total_return_series",
    "validate_isin",
    "YahooProvider",
]
