"""Data storage, ingestion providers, and total return calculation."""

from portfolio_engine.data.loaders import (
    load_yahoo_adjusted_close,
    load_yahoo_close,
)
from portfolio_engine.data.providers import (
    BaseDataProvider,
    FredProvider,
    StooqProvider,
    YahooProvider,
)
from portfolio_engine.data.store import DataStore, get_default_datastore
from portfolio_engine.data.total_return import compute_total_return_series
from portfolio_engine.data.types import (
    AssetClass,
    CorporateAction,
    CorporateActionType,
    InstrumentRecord,
    MacroPoint,
    MarketBar,
)

__all__ = [
    "AssetClass",
    "BaseDataProvider",
    "CorporateAction",
    "CorporateActionType",
    "DataStore",
    "FredProvider",
    "get_default_datastore",
    "InstrumentRecord",
    "load_yahoo_adjusted_close",
    "load_yahoo_close",
    "MacroPoint",
    "MarketBar",
    "StooqProvider",
    "compute_total_return_series",
    "YahooProvider",
]
