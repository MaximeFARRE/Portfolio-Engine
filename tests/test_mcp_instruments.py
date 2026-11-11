"""Unit tests for InstrumentResolver and Milestone 2 MCP instrument tools."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest
from mcp.types import CallToolResult

from portfolio_engine.data.providers import BaseDataProvider
from portfolio_engine.data.resolver import (
    AmbiguousListingError,
    InstrumentResolver,
    validate_isin,
)
from portfolio_engine.data.store import DataStore
from portfolio_engine.data.types import MarketBar
from portfolio_engine.mcp.audit import AuditTrail
from portfolio_engine.mcp.errors import McpErrorCode
from portfolio_engine.mcp.permissions import McpRole
from portfolio_engine.mcp.server import create_mcp_server


class MockDataProvider(BaseDataProvider):
    """Mock provider for deterministic bar generation."""

    @property
    def name(self) -> str:
        return "mock"

    def fetch_bars(self, symbol: str, start: Any, end: Any) -> list[MarketBar]:
        dt1 = datetime(2023, 1, 3, 21, 0, tzinfo=UTC)
        dt2 = datetime(2023, 1, 4, 21, 0, tzinfo=UTC)
        return [
            MarketBar(
                symbol=symbol,
                timestamp=dt1,
                open=100.0,
                high=102.0,
                low=99.0,
                close=101.0,
                volume=1000.0,
                provider="mock",
            ),
            MarketBar(
                symbol=symbol,
                timestamp=dt2,
                open=101.0,
                high=103.0,
                low=100.0,
                close=102.5,
                volume=1200.0,
                provider="mock",
            ),
        ]


def test_validate_isin_rules() -> None:
    # Valid ISINs
    ok, err = validate_isin("US0378331005")  # Apple
    assert ok and err is None

    ok, err = validate_isin("IE00B4L5Y983")  # iShares Core MSCI World
    assert ok and err is None

    ok, err = validate_isin("FR0000120271")  # TotalEnergies
    assert ok and err is None

    # Invalid lengths
    ok, err = validate_isin("US037833100")
    assert not ok and "12 characters" in (err or "")

    ok, err = validate_isin("US03783310055")
    assert not ok and "12 characters" in (err or "")

    # Invalid country code
    ok, err = validate_isin("120378331005")
    assert not ok and "country code" in (err or "")

    # Invalid check digit
    ok, err = validate_isin("US0378331004")
    assert not ok and "Checksum failure" in (err or "")


def test_instrument_resolver_disambiguation() -> None:
    # Mock search with 2 listings on different exchanges and currencies
    def mock_search(isin: str) -> list[dict[str, Any]]:
        return [
            {
                "symbol": "IWDA.AS",
                "longname": "iShares Core MSCI World UCITS ETF EUR",
                "exchDisp": "Euronext Amsterdam",
                "quoteType": "ETF",
            },
            {
                "symbol": "SWDA.L",
                "longname": "iShares Core MSCI World UCITS ETF GBP",
                "exchDisp": "London Stock Exchange",
                "quoteType": "ETF",
            },
        ]

    def mock_currency(sym: str) -> str:
        return "EUR" if "AS" in sym else "GBP"

    resolver = InstrumentResolver(search_fn=mock_search, currency_fn=mock_currency)

    # 1. Ambiguous resolution raises AmbiguousListingError in data layer
    with pytest.raises(AmbiguousListingError) as exc_info:
        resolver.resolve_isin("IE00B4L5Y983")
    assert len(exc_info.value.candidates) == 2

    # 2. Preferred currency resolves to EUR listing
    res_eur = resolver.resolve_isin("IE00B4L5Y983", preferred_currency="EUR")
    assert res_eur.symbol == "IWDA.AS"
    assert res_eur.currency == "EUR"
    assert res_eur.asset_class == "etf"

    # 3. Preferred exchange resolves to LSE listing
    res_lse = resolver.resolve_isin("IE00B4L5Y983", preferred_exchange="London")
    assert res_lse.symbol == "SWDA.L"
    assert res_lse.currency == "GBP"


@pytest.mark.anyio
async def test_mcp_add_instrument_ambiguity_handling() -> None:
    store = DataStore(":memory:")

    # Mock with 2 listings
    def mock_search(isin: str) -> list[dict[str, Any]]:
        return [
            {
                "symbol": "IWDA.AS",
                "longname": "iShares Core MSCI World EUR",
                "exchDisp": "Euronext Amsterdam",
                "quoteType": "ETF",
            },
            {
                "symbol": "SWDA.L",
                "longname": "iShares Core MSCI World GBP",
                "exchDisp": "LSE",
                "quoteType": "ETF",
            },
        ]

    resolver = InstrumentResolver(
        search_fn=mock_search, currency_fn=lambda s: "EUR" if "AS" in s else "GBP"
    )
    server = create_mcp_server(role=McpRole.WRITE, store=store, resolver=resolver)

    res = await server.call_tool("add_instrument_by_isin", {"isin": "IE00B4L5Y983"})
    assert isinstance(res, CallToolResult)
    data = res.structured_content
    assert data is not None
    assert data["status"] == "error"
    assert data["error_code"] == McpErrorCode.INSTRUMENT_RESOLUTION_AMBIGUOUS.value
    assert len(data["details"]["candidates"]) == 2
    assert "suggestion" in data


@pytest.mark.anyio
async def test_mcp_add_instrument_by_isin_lifecycle() -> None:
    store = DataStore(":memory:")
    audit = AuditTrail()
    provider = MockDataProvider()

    def mock_search(isin: str) -> list[dict[str, Any]]:
        return [
            {
                "symbol": "AAPL",
                "longname": "Apple Inc.",
                "exchDisp": "NASDAQ",
                "quoteType": "EQUITY",
            }
        ]

    resolver = InstrumentResolver(search_fn=mock_search, currency_fn=lambda _: "USD")
    server = create_mcp_server(
        role=McpRole.WRITE,
        store=store,
        audit_trail=audit,
        resolver=resolver,
    )

    original_ensure = store.ensure_market_data

    def patched_ensure(symbols: Any, start: Any, end: Any, **kwargs: Any) -> None:
        kwargs["provider"] = provider
        original_ensure(symbols, start, end, **kwargs)

    store.ensure_market_data = patched_ensure  # type: ignore[method-assign]

    # 1. Add instrument
    res = await server.call_tool(
        "add_instrument_by_isin",
        {"isin": "US0378331005", "history_years": 2},
    )
    assert isinstance(res, CallToolResult)
    assert not res.is_error
    data = res.structured_content
    assert data is not None
    assert data["status"] == "READY"
    assert data["isin"] == "US0378331005"
    assert data["symbol"] == "AAPL"
    assert data["asset_class"] == "equity"
    assert data["history"]["observations"] == 2

    # 2. Get instrument by symbol
    inst_sym_res = await server.call_tool("get_instrument", {"identifier": "AAPL"})
    assert isinstance(inst_sym_res, CallToolResult)
    inst_data = inst_sym_res.structured_content
    assert inst_data is not None
    assert inst_data["symbol"] == "AAPL"
    assert inst_data["isin"] == "US0378331005"
    assert inst_data["observations"] == 2

    # 3. Get instrument by ISIN
    inst_isin_res = await server.call_tool(
        "get_instrument", {"identifier": "US0378331005"}
    )
    assert isinstance(inst_isin_res, CallToolResult)
    inst_isin_data = inst_isin_res.structured_content
    assert inst_isin_data is not None
    assert inst_isin_data["symbol"] == "AAPL"

    # 4. Search instruments
    search_res = await server.call_tool("search_instruments", {"query": "Apple"})
    assert isinstance(search_res, CallToolResult)
    search_data = search_res.structured_content
    assert search_data is not None
    assert search_data["count"] == 1
    assert search_data["results"][0]["symbol"] == "AAPL"

    # 5. Refresh instrument
    ref_res = await server.call_tool(
        "refresh_instrument", {"symbol": "AAPL", "history_years": 1}
    )
    assert isinstance(ref_res, CallToolResult)
    ref_data = ref_res.structured_content
    assert ref_data is not None
    assert ref_data["status"] == "REFRESHED"

    # 6. Admin remove instrument
    admin_server = create_mcp_server(
        role=McpRole.ADMIN, store=store, audit_trail=audit, resolver=resolver
    )
    del_res = await admin_server.call_tool("remove_instrument", {"symbol": "AAPL"})
    assert isinstance(del_res, CallToolResult)
    del_data = del_res.structured_content
    assert del_data is not None
    assert del_data["status"] == "REMOVED"

    # Check that it no longer exists
    assert store.get_instrument("AAPL") is None


@pytest.mark.anyio
async def test_mcp_remove_instrument_permission_denied() -> None:
    store = DataStore(":memory:")
    server = create_mcp_server(role=McpRole.WRITE, store=store)

    res = await server.call_tool("remove_instrument", {"symbol": "SPY"})
    assert isinstance(res, CallToolResult)
    data = res.structured_content
    assert data is not None
    assert data["status"] == "error"
    assert data["error_code"] == McpErrorCode.PERMISSION_DENIED.value


def test_unknown_currency_is_not_assumed_usd(monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace
    from portfolio_engine.data.resolver import InstrumentResolutionError

    monkeypatch.setattr("portfolio_engine.data.resolver.yf.Ticker", lambda _: SimpleNamespace(fast_info={}))
    with pytest.raises(InstrumentResolutionError, match="currency"):
        InstrumentResolver()._default_currency("UNKNOWN")
