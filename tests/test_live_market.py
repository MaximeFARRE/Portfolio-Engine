"""Tests for lightweight live market quote fetching (Finnhub and Yahoo fallback)."""

from __future__ import annotations

import io
import json
from unittest.mock import MagicMock, patch

import pytest

from portfolio_engine.data.live_market import (
    LiveQuote,
    fetch_live_quote,
    fetch_live_quotes_batch,
)


def test_cash_instruments_return_unit_price() -> None:
    """Cash conventions return 1.0 without network requests."""
    for sym in ("CASH", "EUR", "USD", "CURR:EUR"):
        q = fetch_live_quote(sym)
        assert q is not None
        assert q.price == 1.0
        assert q.provider == "cash_convention"
        assert q.symbol == sym


@patch("urllib.request.urlopen")
def test_finnhub_quote_parsing(mock_urlopen: MagicMock) -> None:
    """Finnhub response is properly parsed into LiveQuote."""
    finnhub_payload = {
        "c": 763.25,
        "d": -8.54,
        "dp": -1.1065,
        "h": 773.25,
        "l": 760.64,
        "o": 773.24,
        "pc": 771.79,
        "t": 1792180800,
    }
    mock_resp = MagicMock()
    mock_resp.read.return_value = json.dumps(finnhub_payload).encode("utf-8")
    mock_resp.__enter__.return_value = mock_resp
    mock_urlopen.return_value = mock_resp

    q = fetch_live_quote("SPY", api_key="dummy_test_key_123")
    assert q is not None
    assert q.symbol == "SPY"
    assert q.price == 763.25
    assert q.previous_close == 771.79
    assert q.open == 773.24
    assert q.high == 773.25
    assert q.low == 760.64
    assert q.provider == "finnhub"


@patch("urllib.request.urlopen")
def test_yahoo_fallback_when_finnhub_unavailable(mock_urlopen: MagicMock) -> None:
    """When Finnhub fails, the fetcher seamlessly falls back to Yahoo Finance."""
    yahoo_payload = {
        "chart": {
            "result": [
                {
                    "meta": {
                        "regularMarketPrice": 709.80,
                        "chartPreviousClose": 728.00,
                    }
                }
            ]
        }
    }
    mock_resp = MagicMock()
    mock_resp.read.return_value = json.dumps(yahoo_payload).encode("utf-8")
    mock_resp.__enter__.return_value = mock_resp
    mock_urlopen.return_value = mock_resp

    # No Finnhub API key provided -> falls back directly to Yahoo
    q = fetch_live_quote("QQQ", api_key=None)
    assert q is not None
    assert q.symbol == "QQQ"
    assert q.price == 709.80
    assert q.previous_close == 728.00
    assert q.provider == "yahoo"


@patch("portfolio_engine.data.live_market.fetch_live_quote")
def test_batch_quotes_fetching(mock_fetch: MagicMock) -> None:
    """Batch fetch iterates over symbols and consolidates quotes dictionary."""
    mock_fetch.side_effect = lambda s, **kwargs: LiveQuote(
        symbol=s.upper(),
        price=150.0 if s.upper() == "AAPL" else 1.0,
        market_date="2026-10-16",
        provider="test",
    )

    batch = fetch_live_quotes_batch(["aapl", "CASH"])
    assert "AAPL" in batch
    assert "CASH" in batch
    assert batch["AAPL"].price == 150.0
    assert batch["CASH"].price == 1.0
