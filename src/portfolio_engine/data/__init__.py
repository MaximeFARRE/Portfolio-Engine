"""Data storage, ingestion providers, and total return calculation."""

try:
    from portfolio_engine.data.loaders import (
        load_yahoo_adjusted_close,
        load_yahoo_close,
    )
except (ImportError, ModuleNotFoundError):
    load_yahoo_adjusted_close = None  # type: ignore[assignment]
    load_yahoo_close = None  # type: ignore[assignment]

try:
    from portfolio_engine.data.providers import (
        AlfredProvider,
        BaseDataProvider,
        CboeProvider,
        CFTCProvider,
        EcbProvider,
        FinnhubProvider,
        FredProvider,
        MsciProvider,
        ShillerProvider,
        StooqProvider,
        TradingViewCalendarProvider,
        YahooProvider,
    )
except (ImportError, ModuleNotFoundError):
    AlfredProvider = None  # type: ignore[assignment]
    BaseDataProvider = None  # type: ignore[assignment]
    CboeProvider = None  # type: ignore[assignment]
    CFTCProvider = None  # type: ignore[assignment]
    EcbProvider = None  # type: ignore[assignment]
    FinnhubProvider = None  # type: ignore[assignment]
    FredProvider = None  # type: ignore[assignment]
    MsciProvider = None  # type: ignore[assignment]
    ShillerProvider = None  # type: ignore[assignment]
    StooqProvider = None  # type: ignore[assignment]
    TradingViewCalendarProvider = None  # type: ignore[assignment]
    YahooProvider = None  # type: ignore[assignment]

try:
    from portfolio_engine.data.resolver import (
        InstrumentResolver,
        ResolvedListing,
        validate_isin,
    )
except (ImportError, ModuleNotFoundError):
    InstrumentResolver = None  # type: ignore[assignment]
    ResolvedListing = None  # type: ignore[assignment]
    validate_isin = None  # type: ignore[assignment]
try:
    from portfolio_engine.data.store import DataStore, get_default_datastore
except (ImportError, ModuleNotFoundError):
    DataStore = None  # type: ignore[assignment]
    get_default_datastore = None  # type: ignore[assignment]

try:
    from portfolio_engine.data.total_return import (
        adjust_ohlc_to_total_return,
        compute_total_return_series,
    )
except (ImportError, ModuleNotFoundError):
    compute_total_return_series = None  # type: ignore[assignment]
    adjust_ohlc_to_total_return = None  # type: ignore[assignment]
from portfolio_engine.data.fx import (
    MissingFxRateError,
    get_fx_rate,
    get_instrument_currency,
)
from portfolio_engine.data.live_market import (
    LiveQuote,
    fetch_live_quote,
    fetch_live_quotes_batch,
)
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
    "CboeProvider",
    "CFTCProvider",
    "CorporateAction",
    "CorporateActionType",
    "COTReportPoint",
    "DataStore",
    "EcbProvider",
    "FinnhubProvider",
    "FredProvider",
    "LiveQuote",
    "ShillerProvider",
    "fetch_live_quote",
    "fetch_live_quotes_batch",
    "get_default_datastore",
    "InstrumentRecord",
    "InstrumentResolver",
    "load_yahoo_adjusted_close",
    "load_yahoo_close",
    "MacroPoint",
    "MarketBar",
    "MissingFxRateError",
    "MsciProvider",
    "ResolvedListing",
    "get_fx_rate",
    "get_instrument_currency",
    "StooqProvider",
    "TradingViewCalendarProvider",
    "adjust_ohlc_to_total_return",
    "compute_total_return_series",
    "validate_isin",
    "YahooProvider",
]
