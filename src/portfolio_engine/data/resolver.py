"""Financial instrument resolver from ISIN and search queries to provider listings."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import yfinance as yf  # type: ignore[import-untyped]

from portfolio_engine.data.types import AssetClass


class InstrumentResolutionError(Exception):
    """Raised when an instrument or ISIN cannot be resolved."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class AmbiguousListingError(InstrumentResolutionError):
    """Raised when an ISIN maps to multiple listings across exchanges or currencies."""

    def __init__(self, message: str, candidates: list[dict[str, Any]]) -> None:
        super().__init__(message, details={"candidates": candidates})
        self.candidates = candidates


def validate_isin(isin: str) -> tuple[bool, str | None]:
    """Validate an International Securities Identification Number (ISO 6166).

    Rules:
    - Exactly 12 characters.
    - Two-letter country code (ISO 3166-1 alpha-2, or XS, EU, etc.).
    - Nine alphanumeric characters (NSIN).
    - One check digit computed with Luhn mod-10 on doubled alternating digits.
    """
    if not isinstance(isin, str):
        return False, "ISIN must be a string."
    clean = isin.strip().upper()
    if len(clean) != 12:
        return False, f"ISIN must have exactly 12 characters, got {len(clean)}."
    if not clean[:2].isalpha():
        return (
            False,
            f"First two characters must be country code, got '{clean[:2]}'.",
        )
    if not clean[2:11].isalnum():
        return False, "Characters 3 to 11 must be alphanumeric (NSIN)."
    if not clean[11].isdigit():
        return (
            False,
            f"Final character must be a numeric check digit, got '{clean[11]}'.",
        )

    digits = ""
    for char in clean:
        if char.isdigit():
            digits += char
        else:
            digits += str(ord(char) - ord("A") + 10)

    total = 0
    reverse_digits = digits[::-1]
    for i, d in enumerate(reverse_digits):
        n = int(d)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n

    if total % 10 != 0:
        return (
            False,
            "Checksum failure: check digit does not match ISO 6166 Luhn algorithm.",
        )
    return True, None


@dataclass(frozen=True, slots=True)
class ResolvedListing:
    """Canonical resolved market listing for an instrument."""

    symbol: str
    name: str
    isin: str
    exchange: str
    currency: str
    asset_class: AssetClass
    provider: str = "yahoo"


class InstrumentResolver:
    """Resolves ISINs and financial identifiers into canonical market listings."""

    def __init__(
        self,
        search_fn: Callable[[str], list[dict[str, Any]]] | None = None,
        currency_fn: Callable[[str], str] | None = None,
    ) -> None:
        self._search_fn = search_fn
        self._currency_fn = currency_fn

    def _default_search(self, query: str) -> list[dict[str, Any]]:
        try:
            s = yf.Search(query)
            quotes = getattr(s, "quotes", [])
            return list(quotes) if isinstance(quotes, list) else []
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(
                f"Failed to query reference data provider for '{query}': {exc}"
            ) from exc

    def _default_currency(self, symbol: str) -> str:
        try:
            t = yf.Ticker(symbol)
            fast_info = getattr(t, "fast_info", None)
            curr = getattr(fast_info, "currency", None) if fast_info else None
            if curr and isinstance(curr, str):
                return str(curr).strip().upper()
        except Exception as exc:  # noqa: BLE001
            raise InstrumentResolutionError(
                f"Could not determine currency for {symbol}."
            ) from exc
        raise InstrumentResolutionError(f"Could not determine currency for {symbol}.")

    def _map_asset_class(self, quote_type: str | None) -> AssetClass:
        if not quote_type:
            return "equity"
        qt = quote_type.upper()
        if "ETF" in qt or "MUTUALFUND" in qt:
            return "etf"
        if "INDEX" in qt:
            return "index"
        if "CURRENCY" in qt:
            return "fx"
        if "COMMODITY" in qt:
            return "commodity"
        return "equity"

    def resolve_isin(
        self,
        isin: str,
        preferred_currency: str | None = None,
        preferred_exchange: str | None = None,
    ) -> ResolvedListing:
        """Resolve an ISIN into a concrete listing with disambiguation logic."""
        clean_isin = isin.strip().upper()
        valid, err_msg = validate_isin(clean_isin)
        if not valid:
            raise ValueError(f"Invalid ISIN '{clean_isin}': {err_msg}")

        search_runner = self._search_fn or self._default_search
        quotes = search_runner(clean_isin)
        if not quotes:
            raise InstrumentResolutionError(
                f"No financial instruments found for ISIN '{clean_isin}'.",
                details={"isin": clean_isin},
            )

        currency_lookup = self._currency_fn or self._default_currency

        candidates: list[ResolvedListing] = []
        for q in quotes:
            symbol = q.get("symbol")
            if not symbol or not isinstance(symbol, str):
                continue
            name = q.get("longname") or q.get("shortname") or symbol
            exchange = q.get("exchDisp") or q.get("exchange") or "UNKNOWN"
            asset_class = self._map_asset_class(q.get("quoteType"))
            curr = currency_lookup(symbol)
            candidates.append(
                ResolvedListing(
                    symbol=symbol.strip().upper(),
                    name=str(name).strip(),
                    isin=clean_isin,
                    exchange=str(exchange).strip(),
                    currency=curr,
                    asset_class=asset_class,
                    provider="yahoo",
                )
            )

        if not candidates:
            raise InstrumentResolutionError(
                f"No valid tradable tickers found for ISIN '{clean_isin}'.",
                details={"isin": clean_isin},
            )

        filtered = list(candidates)
        if preferred_currency:
            p_curr = preferred_currency.strip().upper()
            filtered = [c for c in filtered if c.currency == p_curr]

        if preferred_exchange:
            p_exch = preferred_exchange.strip().upper()
            filtered = [
                c
                for c in filtered
                if p_exch in c.exchange.upper() or p_exch in c.symbol.upper()
            ]

        if not filtered:
            all_options = [
                {
                    "symbol": c.symbol,
                    "exchange": c.exchange,
                    "currency": c.currency,
                }
                for c in candidates
            ]
            raise InstrumentResolutionError(
                f"No listings for ISIN '{clean_isin}' matched preferred criteria.",
                details={"available_listings": all_options},
            )

        unique_symbols = {c.symbol for c in filtered}
        if len(unique_symbols) > 1:
            candidate_list = [
                {
                    "symbol": c.symbol,
                    "name": c.name,
                    "exchange": c.exchange,
                    "currency": c.currency,
                    "asset_class": c.asset_class,
                }
                for c in filtered
            ]
            raise AmbiguousListingError(
                f"Multiple listings found for ISIN '{clean_isin}'.",
                candidates=candidate_list,
            )

        return filtered[0]

    def search(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        """Search for instruments matching ticker, ISIN, or description."""
        search_runner = self._search_fn or self._default_search
        quotes = search_runner(query.strip())
        results: list[dict[str, Any]] = []
        for q in quotes[:limit]:
            sym = q.get("symbol")
            if not sym:
                continue
            results.append(
                {
                    "symbol": str(sym).upper(),
                    "name": str(q.get("longname") or q.get("shortname") or sym),
                    "exchange": str(
                        q.get("exchDisp") or q.get("exchange") or "UNKNOWN"
                    ),
                    "quote_type": str(q.get("quoteType") or "EQUITY"),
                }
            )
        return results
