"""Lightweight live market data fetcher for cloud EOD execution.

Uses standard library (urllib/json), supports authenticated Finnhub quotes
as primary and Yahoo Finance as fallback, and provides robust error recovery.
"""

from __future__ import annotations

import json
import logging
import os
import urllib.parse
import urllib.request
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class LiveQuote:
    """Point-in-time market quote observation."""

    symbol: str
    price: float
    market_date: str
    provider: str
    previous_close: float | None = None
    open: float | None = None
    high: float | None = None
    low: float | None = None
    volume: float | None = None
    timestamp: datetime = datetime.now(UTC)

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "price": self.price,
            "market_date": self.market_date,
            "provider": self.provider,
            "previous_close": self.previous_close,
            "open": self.open,
            "high": self.high,
            "low": self.low,
            "volume": self.volume,
            "timestamp": self.timestamp.isoformat(),
        }


def _clean_symbol(symbol: str) -> str:
    return symbol.strip().upper()


def fetch_live_quote(
    symbol: str,
    market_date: str | date | None = None,
    api_key: str | None = None,
    timeout: float = 6.0,
) -> LiveQuote | None:
    """Fetch latest official or intraday closing quote for a given instrument.

    Attempts Finnhub REST quote first, then falls back to Yahoo Finance Chart API.
    Cash and base currencies return 1.0 immediately without network calls.
    """
    clean_sym = _clean_symbol(symbol)
    now_utc = datetime.now(UTC)

    if market_date is None:
        target_date_str = now_utc.strftime("%Y-%m-%d")
    elif isinstance(market_date, date):
        target_date_str = market_date.strftime("%Y-%m-%d")
    else:
        target_date_str = str(market_date)[:10]

    # 1. Cash and liquid currency instruments
    if clean_sym in ("CASH", "EUR", "USD", "CURR:EUR", "CURR:USD"):
        return LiveQuote(
            symbol=clean_sym,
            price=1.0,
            market_date=target_date_str,
            provider="cash_convention",
            previous_close=1.0,
            open=1.0,
            high=1.0,
            low=1.0,
            volume=0.0,
            timestamp=now_utc,
        )

    # 2. Primary: Finnhub quote API
    token = api_key or os.getenv("FINNHUB_API_KEY")
    if token:
        try:
            sym_enc = urllib.parse.quote(clean_sym)
            url = f"https://finnhub.io/api/v1/quote?symbol={sym_enc}&token={token}"
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "PortfolioEngine-Cloud/1.0"},
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            curr_px = data.get("c")
            if curr_px is not None and float(curr_px) > 0.0:
                return LiveQuote(
                    symbol=clean_sym,
                    price=float(curr_px),
                    market_date=target_date_str,
                    provider="finnhub",
                    previous_close=float(data["pc"]) if data.get("pc") else None,
                    open=float(data["o"]) if data.get("o") else None,
                    high=float(data["h"]) if data.get("h") else None,
                    low=float(data["l"]) if data.get("l") else None,
                    volume=None,
                    timestamp=now_utc,
                )
        except Exception as exc:
            logger.warning("Finnhub quote fetch failed for '%s': %s", clean_sym, exc)

    # 3. Fallback: Yahoo Finance v8 chart API
    try:
        sym_enc = urllib.parse.quote(clean_sym)
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym_enc}?interval=1d&range=5d"
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)",
                "Accept": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        chart = data.get("chart", {})
        results = chart.get("result", [])
        if results:
            meta = results[0].get("meta", {})
            market_price = meta.get("regularMarketPrice")
            prev_close = meta.get("chartPreviousClose")

            if market_price is not None and float(market_price) > 0.0:
                return LiveQuote(
                    symbol=clean_sym,
                    price=float(market_price),
                    market_date=target_date_str,
                    provider="yahoo",
                    previous_close=float(prev_close) if prev_close else None,
                    timestamp=now_utc,
                )
    except Exception as exc:
        logger.warning("Yahoo Finance quote fetch failed for '%s': %s", clean_sym, exc)

    logger.error("All market data providers failed for '%s'.", clean_sym)
    return None


def fetch_live_quotes_batch(
    symbols: Iterable[str],
    market_date: str | date | None = None,
    api_key: str | None = None,
    timeout: float = 6.0,
) -> dict[str, LiveQuote]:
    """Batch fetch live quotes for an asset universe, skipping redundant queries."""
    quotes: dict[str, LiveQuote] = {}
    unique_symbols = {_clean_symbol(s) for s in symbols}

    for sym in unique_symbols:
        q = fetch_live_quote(
            sym, market_date=market_date, api_key=api_key, timeout=timeout
        )
        if q is not None:
            quotes[sym] = q

    return quotes
