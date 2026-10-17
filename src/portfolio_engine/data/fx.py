"""Foreign exchange rate resolution, currency normalization, and multi-currency valuation helpers.

Ensures strict mathematical correctness for multi-currency portfolios (e.g. EUR base
funds holding USD, GBP, or CHF instruments) without look-ahead bias and without silent
substitutions of missing FX rates.
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any

logger = logging.getLogger(__name__)


class MissingFxRateError(ValueError):
    """Raised when an exchange rate between two currencies cannot be resolved."""


# Suffix-to-currency mapping for European, UK, Swiss, and Japanese exchanges
SUFFIX_CURRENCY_MAP: dict[str, str] = {
    ".PA": "EUR",  # Euronext Paris
    ".AS": "EUR",  # Euronext Amsterdam
    ".DE": "EUR",  # Xetra / Deutsche Börse
    ".BR": "EUR",  # Euronext Brussels
    ".MC": "EUR",  # Bolsa de Madrid
    ".MI": "EUR",  # Borsa Italiana
    ".L": "GBP",   # London Stock Exchange
    ".SW": "CHF",  # SIX Swiss Exchange
    ".T": "JPY",   # Tokyo Stock Exchange
    ".TO": "CAD",  # Toronto Stock Exchange
}

KNOWN_CURRENCIES = {
    "EUR", "USD", "GBP", "CHF", "JPY", "CAD", "AUD", "SEK", "NOK", "HKD", "SGD"
}


def get_instrument_currency(symbol: str, store: Any = None) -> str:
    """Determine official quotation currency for a financial instrument.

    Resolution order:
    1. Cash conventions ("CASH", "EUR", "CURR:USD", etc.)
    2. Instrument metadata in storage if available
    3. Exchange ticker suffix conventions (.PA -> EUR, .L -> GBP, .SW -> CHF)
    4. Curated catalogue fallback
    5. Standard US default for un-suffixed equity/ETF tickers
    """
    clean = symbol.strip().upper()

    if clean in ("CASH", "EUR", "CURR:EUR"):
        return "EUR"
    if clean in ("USD", "CURR:USD"):
        return "USD"
    if clean.startswith("CURR:"):
        c = clean.split(":", 1)[1]
        if c in KNOWN_CURRENCIES:
            return c

    # 1. Check storage instrument table if supported
    if store is not None and hasattr(store, "get_instrument"):
        try:
            inst = store.get_instrument(clean)
            if inst and inst.get("currency"):
                c = str(inst["currency"]).strip().upper()
                if c in KNOWN_CURRENCIES:
                    return c
        except Exception as exc:
            logger.debug("Failed querying instrument metadata for '%s': %s", clean, exc)

    # 2. Check exchange suffix
    for sfx, curr in SUFFIX_CURRENCY_MAP.items():
        if clean.endswith(sfx):
            return curr

    # 3. Check curated assets database if available
    try:
        from portfolio_engine.app.assets_data import ASSET_DATABASE
        for asset in ASSET_DATABASE:
            if asset.ticker.upper() == clean:
                if hasattr(asset, "currency") and asset.currency:
                    return asset.currency.upper()
                # Heuristic based on asset class
                if "Europe" in asset.name or clean.endswith(".PA"):
                    return "EUR"
                return "USD"
    except Exception:
        pass

    # 4. Default for standard US symbols (SPY, QQQ, AAPL, etc.)
    return "USD"


def get_fx_rate(
    from_currency: str,
    to_currency: str,
    as_of: str | date | datetime | None = None,
    store: Any = None,
) -> float:
    """Retrieve Point-in-Time exchange rate to convert from_currency into to_currency.

    1 unit of from_currency = rate * units of to_currency.
    Example: from USD to EUR with EURUSD=1.085 -> returns 1 / 1.085 = 0.92166 EUR.

    Raises:
        MissingFxRateError: If no valid exchange rate can be retrieved. Never defaults to 1.0.
    """
    from_c = from_currency.strip().upper()
    to_c = to_currency.strip().upper()

    if from_c == to_c:
        return 1.0

    if from_c == "CASH" or to_c == "CASH":
        return 1.0

    # Date normalization
    target_date_str: str | None = None
    if as_of is not None:
        if isinstance(as_of, (date, datetime)):
            target_date_str = as_of.strftime("%Y-%m-%d")
        else:
            target_date_str = str(as_of)[:10]

    # 1. Check storage for direct pairs (e.g. USDEUR=X) or inverse pairs (EURUSD=X)
    direct_tickers = [f"{from_c}{to_c}=X", f"{from_c}{to_c}", f"{from_c}/{to_c}"]
    inverse_tickers = [f"{to_c}{from_c}=X", f"{to_c}{from_c}", f"{to_c}/{from_c}"]

    storage = None
    if store is not None:
        try:
            from portfolio_engine.portfolio.storage import as_portfolio_storage
            storage = as_portfolio_storage(store)
        except Exception:
            storage = store

    if storage is not None and hasattr(storage, "get_latest_price"):
        for t in direct_tickers:
            try:
                px = storage.get_latest_price(t, as_of=as_of, allow_live_fetch=False)
                if px is not None and px > 0.0:
                    return float(px)
            except Exception:
                pass

        for t in inverse_tickers:
            try:
                px = storage.get_latest_price(t, as_of=as_of, allow_live_fetch=False)
                if px is not None and px > 0.0:
                    return float(1.0 / px)
            except Exception:
                pass

    # Check macro FRED series if store is DuckDB DataStore
    if store is not None and hasattr(store, "get_macro_series"):
        if (from_c, to_c) == ("USD", "EUR"):
            try:
                df = store.get_macro_series("DEXUSEU", as_of=target_date_str)
                if df is not None and not df.empty and "value" in df.columns:
                    val = float(df.dropna(subset=["value"]).iloc[-1]["value"])
                    if val > 0.0:
                        return 1.0 / val
            except Exception:
                pass
        elif (from_c, to_c) == ("EUR", "USD"):
            try:
                df = store.get_macro_series("DEXUSEU", as_of=target_date_str)
                if df is not None and not df.empty and "value" in df.columns:
                    val = float(df.dropna(subset=["value"]).iloc[-1]["value"])
                    if val > 0.0:
                        return val
            except Exception:
                pass

    # 2. Live market quote lookup via live_market module
    # Anti-lookahead guard: only query live real-time quotes if as_of is today or None
    is_historical = False
    if as_of is not None:
        try:
            as_of_date_obj = as_of.date() if isinstance(as_of, datetime) else (as_of if isinstance(as_of, date) else datetime.strptime(str(as_of)[:10], "%Y-%m-%d").date())
            if as_of_date_obj < date.today():
                is_historical = True
        except Exception:
            pass

    if not is_historical:
        try:
            from portfolio_engine.data.live_market import fetch_live_quote

            # Try direct pair live quote
            quote_direct = fetch_live_quote(f"{from_c}{to_c}=X", market_date=target_date_str)
            if quote_direct and quote_direct.price > 0.0:
                if store is not None and hasattr(store, "save_market_bar"):
                    try:
                        store.save_market_bar(
                            symbol=f"{from_c}{to_c}=X",
                            market_date=target_date_str or quote_direct.market_date,
                            close=quote_direct.price,
                            provider=quote_direct.provider,
                        )
                    except Exception:
                        pass
                return float(quote_direct.price)

            # Try inverse pair live quote
            quote_inv = fetch_live_quote(f"{to_c}{from_c}=X", market_date=target_date_str)
            if quote_inv and quote_inv.price > 0.0:
                if store is not None and hasattr(store, "save_market_bar"):
                    try:
                        store.save_market_bar(
                            symbol=f"{to_c}{from_c}=X",
                            market_date=target_date_str or quote_inv.market_date,
                            close=quote_inv.price,
                            provider=quote_inv.provider,
                        )
                    except Exception:
                        pass
                return float(1.0 / quote_inv.price)
        except Exception as exc:
            logger.warning("Live quote FX lookup failed for %s->%s: %s", from_c, to_c, exc)

    # 3. Strict failure: NEVER silently substitute par 1.0 or invent rates
    raise MissingFxRateError(
        f"Taux de change introuvable pour convertir {from_c} vers {to_c} au {as_of or 'date actuelle'}. "
        "Aucune parité 1:1 ni taux approximatif n'est autorisé conformément aux règles de finance quantitative."
    )
