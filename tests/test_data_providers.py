"""Tests for Data Providers with mocked network responses."""

from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock, patch

import pandas as pd

from portfolio_engine.data import FredProvider, StooqProvider, YahooProvider


def test_stooq_provider_parses_csv_correctly() -> None:
    csv_content = """Date,Open,High,Low,Close,Volume
2024-01-02,470.0,475.0,469.0,472.0,1000000
2024-01-03,472.0,476.0,471.0,474.0,1200000
"""
    provider = StooqProvider()
    mock_response = MagicMock()
    mock_response.read.return_value = csv_content.encode("utf-8")
    mock_response.__enter__.return_value = mock_response

    with patch("urllib.request.urlopen", return_value=mock_response):
        bars = provider.fetch_bars("SPY", date(2024, 1, 1), date(2024, 1, 4))

    assert len(bars) == 2
    assert bars[0].symbol == "SPY"
    assert bars[0].close == 472.0
    assert bars[1].close == 474.0
    assert bars[0].provider == "stooq"


def test_fred_provider_parses_csv_correctly() -> None:
    csv_content = """DATE,DGS10
2024-01-02,3.95
2024-01-03,.
2024-01-04,4.00
"""
    provider = FredProvider()
    mock_response = MagicMock()
    mock_response.read.return_value = csv_content.encode("utf-8")
    mock_response.__enter__.return_value = mock_response

    with patch("urllib.request.urlopen", return_value=mock_response):
        points = provider.fetch_macro_series(
            "DGS10", date(2024, 1, 1), date(2024, 1, 5)
        )

    # Dot represents holiday/missing value on 2024-01-03 and should be filtered
    assert len(points) == 2
    assert points[0].series_id == "DGS10"
    assert points[0].value == 3.95
    assert points[1].value == 4.00
    assert points[0].observation_date == date(2024, 1, 2)


def test_yahoo_provider_parses_history_and_actions() -> None:
    mock_ticker = MagicMock()
    history_df = pd.DataFrame(
        {
            "Open": [470.0],
            "High": [475.0],
            "Low": [469.0],
            "Close": [472.0],
            "Volume": [1000.0],
        },
        index=pd.to_datetime(["2024-01-02 16:00:00-05:00"]),
    )
    actions_df = pd.DataFrame(
        {"Dividends": [1.58], "Stock Splits": [0.0]},
        index=pd.to_datetime(["2024-01-02 09:30:00-05:00"]),
    )
    mock_ticker.history.return_value = history_df
    mock_ticker.actions = actions_df

    provider = YahooProvider()
    with patch("yfinance.Ticker", return_value=mock_ticker):
        bars = provider.fetch_bars("SPY", date(2024, 1, 1), date(2024, 1, 3))
        actions = provider.fetch_corporate_actions(
            "SPY", date(2024, 1, 1), date(2024, 1, 3)
        )

    assert len(bars) == 1
    assert bars[0].close == 472.0
    assert len(actions) == 1
    assert actions[0].action_type == "dividend"
    assert actions[0].value == 1.58
