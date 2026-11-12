"""Tests for Data Providers with mocked network responses."""

from __future__ import annotations

import json
from datetime import date
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from portfolio_engine.data import (
    AlfredProvider,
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


def test_msci_provider_parses_daily_net_total_return_levels() -> None:
    payload = {
        "ISO_currency_symbol": "USD",
        "indexes": {
            "INDEX_LEVELS": [
                {"calc_date": "20260102", "level_eod": 14001.25},
                {"calc_date": "20260103", "level_eod": None},
            ]
        },
    }
    mock_response = MagicMock()
    mock_response.read.return_value = json.dumps(payload).encode("utf-8")
    mock_response.__enter__.return_value = mock_response

    with patch("urllib.request.urlopen", return_value=mock_response) as mock_open:
        bars = MsciProvider().fetch_bars(
            "MSCI:990100:NETR", date(2026, 1, 1), date(2026, 1, 4)
        )

    assert len(bars) == 1
    assert bars[0].symbol == "MSCI:990100:NETR"
    assert bars[0].close == 14001.25
    assert bars[0].provider == "msci"
    assert "index_variant=NETR" in mock_open.call_args.args[0].full_url


def test_cboe_provider_parses_vix_and_sets_close_availability() -> None:
    csv_content = """DATE,OPEN,HIGH,LOW,CLOSE
01/02/2026,17.24,18.01,16.96,17.50
07/02/2026,18.00,19.00,17.00,18.25
"""
    mock_response = MagicMock()
    mock_response.read.return_value = csv_content.encode("utf-8")
    mock_response.__enter__.return_value = mock_response

    with patch("urllib.request.urlopen", return_value=mock_response) as mock_open:
        points = CboeProvider().fetch_macro_series(
            "VIX", date(2026, 1, 1), date(2026, 7, 3)
        )

    assert len(points) == 2
    assert points[0].series_id == "VIX"
    assert points[0].provider == "cboe"
    assert points[0].value == 17.5
    assert points[0].publication_date.isoformat() == "2026-01-02T16:15:00-05:00"
    assert points[1].publication_date.isoformat() == "2026-07-02T16:15:00-04:00"
    assert "VIX_History.csv" in mock_open.call_args.args[0].full_url


def test_cboe_provider_rejects_unknown_series() -> None:
    with pytest.raises(ValueError, match="Unsupported Cboe series"):
        CboeProvider().fetch_macro_series("VXEEM", date(2026, 1, 1), date(2026, 2, 1))


@pytest.mark.parametrize(
    ("series_id", "csv_content", "expected_value", "url_suffix"),
    [
        (
            "VIX3M",
            "DATE,OPEN,HIGH,LOW,CLOSE\n01/02/2026,20,21,19,20.5\n",
            20.5,
            "VIX3M_History.csv",
        ),
        (
            "VIX9D",
            "DATE,OPEN,HIGH,LOW,CLOSE\n01/02/2026,25,26,24,25.5\n",
            25.5,
            "VIX9D_History.csv",
        ),
        (
            "VVIX",
            "DATE,VVIX\n01/02/2026,95.5\n",
            95.5,
            "VVIX_History.csv",
        ),
    ],
)
def test_cboe_provider_parses_p1_series(
    series_id: str,
    csv_content: str,
    expected_value: float,
    url_suffix: str,
) -> None:
    mock_response = MagicMock()
    mock_response.read.return_value = csv_content.encode("utf-8")
    mock_response.__enter__.return_value = mock_response

    with patch("urllib.request.urlopen", return_value=mock_response) as mock_open:
        points = CboeProvider().fetch_macro_series(
            series_id, date(2026, 1, 1), date(2026, 1, 3)
        )

    assert points[0].series_id == series_id
    assert points[0].value == expected_value
    assert points[0].publication_date.isoformat() == "2026-01-02T16:15:00-05:00"
    assert url_suffix in mock_open.call_args.args[0].full_url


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


def test_fred_provider_parses_real_observation_date_header() -> None:
    csv_content = """observation_date,T10Y2Y
2026-10-08,0.42
2026-10-09,0.44
"""
    provider = FredProvider()
    mock_response = MagicMock()
    mock_response.read.return_value = csv_content.encode("utf-8")
    mock_response.__enter__.return_value = mock_response

    with patch("urllib.request.urlopen", return_value=mock_response):
        points = provider.fetch_macro_series(
            "T10Y2Y", date(2026, 10, 1), date(2026, 10, 10)
        )

    assert len(points) == 2
    assert points[0].series_id == "T10Y2Y"
    assert points[0].value == 0.42
    assert points[1].value == 0.44
    assert points[1].observation_date == date(2026, 10, 9)


def test_fred_provider_applies_conservative_publication_lag_to_monthly_series() -> None:
    # Monthly CPI released around mid-next month
    csv_content = """observation_date,CPIAUCSL
2026-08-01,334.13
"""
    provider = FredProvider()
    mock_response = MagicMock()
    mock_response.read.return_value = csv_content.encode("utf-8")
    mock_response.__enter__.return_value = mock_response

    with patch("urllib.request.urlopen", return_value=mock_response):
        points = provider.fetch_macro_series(
            "CPIAUCSL", date(2026, 8, 1), date(2026, 9, 1)
        )

    assert len(points) == 1
    assert points[0].observation_date == date(2026, 8, 1)
    # Publication timestamp is estimated at 15th of month M+1 (September 15, 2026)
    assert points[0].publication_date.year == 2026
    assert points[0].publication_date.month == 9
    assert points[0].publication_date.day == 15


def test_alfred_provider_requires_an_explicit_vintage_date() -> None:
    provider = AlfredProvider()

    with pytest.raises(ValueError, match="explicit vintage_date"):
        provider.fetch_macro_series("CPIAUCSL", date(2024, 1, 1), date(2024, 2, 1))


def test_alfred_provider_stores_the_requested_vintage_as_availability_date() -> None:
    csv_content = """observation_date,CPIAUCSL
2024-01-01,308.417
"""
    provider = AlfredProvider()
    mock_response = MagicMock()
    mock_response.text = csv_content

    with patch("httpx.get", return_value=mock_response):
        points = provider.fetch_macro_series(
            "CPIAUCSL",
            date(2024, 1, 1),
            date(2024, 2, 1),
            vintage_date=date(2024, 2, 15),
        )

    assert points[0].publication_date.isoformat() == "2024-02-16T00:00:00+00:00"
    assert points[0].provider == "alfred_next_day"


def test_ecb_provider_parses_estr_and_uses_final_target_publication() -> None:
    csv_content = """KEY,FREQ,TIME_PERIOD,OBS_VALUE
EST.B.EU000A2X2A25.WT,B,2026-10-02,2.440
EST.B.EU000A2X2A25.WT,B,2026-10-05,
"""
    provider = EcbProvider()
    mock_response = MagicMock()
    mock_response.read.return_value = csv_content.encode("utf-8")
    mock_response.__enter__.return_value = mock_response

    with patch("urllib.request.urlopen", return_value=mock_response) as mock_open:
        points = provider.fetch_macro_series(
            "ESTR", date(2026, 10, 1), date(2026, 10, 6)
        )

    assert len(points) == 1
    assert points[0].series_id == "ESTR"
    assert points[0].provider == "ecb"
    assert points[0].observation_date == date(2026, 10, 2)
    assert points[0].publication_date.isoformat() == "2026-10-05T09:00:00+01:00"
    assert "EST/B.EU000A2X2A25.WT" in mock_open.call_args.args[0].full_url


def test_ecb_provider_estr_skips_target_holidays() -> None:
    csv_content = """KEY,FREQ,TIME_PERIOD,OBS_VALUE
EST.B.EU000A2X2A25.WT,B,2026-04-02,2.440
EST.B.EU000A2X2A25.WT,B,2026-12-24,2.445
"""
    provider = EcbProvider()
    mock_response = MagicMock()
    mock_response.read.return_value = csv_content.encode("utf-8")
    mock_response.__enter__.return_value = mock_response

    with patch("urllib.request.urlopen", return_value=mock_response):
        points = provider.fetch_macro_series(
            "ESTR", date(2026, 4, 1), date(2026, 12, 29)
        )

    assert [point.publication_date.isoformat() for point in points] == [
        "2026-04-07T09:00:00+01:00",
        "2026-12-28T09:00:00+01:00",
    ]


def test_ecb_provider_parses_usd_per_eur_reference_rate_with_safe_availability() -> None:
    csv_content = """KEY,FREQ,TIME_PERIOD,OBS_VALUE
EXR.D.USD.EUR.SP00.A,D,2026-10-01,1.1298
"""
    provider = EcbProvider()
    mock_response = MagicMock()
    mock_response.read.return_value = csv_content.encode("utf-8")
    mock_response.__enter__.return_value = mock_response

    with patch("urllib.request.urlopen", return_value=mock_response) as mock_open:
        points = provider.fetch_macro_series(
            "EURUSD", date(2026, 10, 1), date(2026, 10, 2)
        )

    assert len(points) == 1
    assert points[0].value == 1.1298
    assert points[0].publication_date.isoformat() == "2026-10-02T00:00:00+01:00"
    assert "EXR/D.USD.EUR.SP00.A" in mock_open.call_args.args[0].full_url


def test_ecb_provider_eurusd_skips_target_holidays_for_safe_availability() -> None:
    csv_content = """KEY,FREQ,TIME_PERIOD,OBS_VALUE
EXR.D.USD.EUR.SP00.A,D,2026-04-02,1.1298
"""
    provider = EcbProvider()
    mock_response = MagicMock()
    mock_response.read.return_value = csv_content.encode("utf-8")
    mock_response.__enter__.return_value = mock_response

    with patch("urllib.request.urlopen", return_value=mock_response):
        points = provider.fetch_macro_series(
            "EURUSD", date(2026, 4, 1), date(2026, 4, 8)
        )

    assert points[0].publication_date.isoformat() == "2026-04-07T00:00:00+01:00"


def test_ecb_provider_parses_euro_yield_curve_spot_rate() -> None:
    csv_content = """KEY,FREQ,TIME_PERIOD,OBS_VALUE
YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y,B,2026-10-01,3.125000
"""
    provider = EcbProvider()
    mock_response = MagicMock()
    mock_response.read.return_value = csv_content.encode("utf-8")
    mock_response.__enter__.return_value = mock_response

    with patch("urllib.request.urlopen", return_value=mock_response) as mock_open:
        points = provider.fetch_macro_series(
            "ECB_EUR_YC_10Y", date(2026, 10, 1), date(2026, 10, 2)
        )

    assert len(points) == 1
    assert points[0].series_id == "ECB_EUR_YC_10Y"
    assert points[0].value == 3.125
    assert points[0].publication_date.isoformat() == "2026-10-01T12:00:00+01:00"
    assert "YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y" in mock_open.call_args.args[0].full_url


def test_ecb_provider_rejects_unknown_series() -> None:
    with pytest.raises(ValueError, match="Unsupported ECB series"):
        EcbProvider().fetch_macro_series(
            "EURGBP", date(2026, 10, 1), date(2026, 10, 2)
        )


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


def test_finnhub_provider_fetch_stock_metrics() -> None:
    provider = FinnhubProvider(api_key="test_key")
    fake_payload = b'{"metric": {"peNormalizedAnnual": 25.1, "pbAnnual": 1.8}}'

    mock_resp = MagicMock()
    mock_resp.read.return_value = fake_payload
    mock_resp.__enter__.return_value = mock_resp

    with patch("urllib.request.urlopen", return_value=mock_resp):
        metrics = provider.fetch_stock_metrics("SPY")

    assert metrics.get("peNormalizedAnnual") == 25.1
    assert metrics.get("pbAnnual") == 1.8


def test_finnhub_provider_handles_calendar_premium_limitation() -> None:
    import urllib.error

    provider = FinnhubProvider(api_key="test_key")
    http_error = urllib.error.HTTPError(
        url="https://finnhub.io/api/v1/calendar/economic",
        code=403,
        msg="Forbidden",
        hdrs={},  # type: ignore
        fp=None,
    )
    with patch("urllib.request.urlopen", side_effect=http_error):
        events = provider.fetch_economic_calendar(date(2026, 10, 1), date(2026, 10, 7))

    assert events == []


def test_shiller_provider_parses_html_correctly() -> None:
    fake_html = """
    <html>
      <body>
        <table>
          <tr><th>Date</th><th>Value</th></tr>
          <tr><td>Oct 1, 2026</td><td>41.87</td></tr>
          <tr><td>Sep 1, 2026</td><td>40.90</td></tr>
          <tr><td>Aug 1, 2026</td><td>&dagger; 38.50%</td></tr>
        </table>
      </body>
    </html>
    """
    provider = ShillerProvider()
    mock_resp = MagicMock()
    mock_resp.read.return_value = fake_html.encode("utf-8")
    mock_resp.__enter__.return_value = mock_resp

    with patch("urllib.request.urlopen", return_value=mock_resp):
        points = provider.fetch_macro_series(
            "SHILLER_CAPE_US",
            date(2026, 8, 1),
            date(2026, 11, 1),
        )

    assert len(points) == 3
    # Ordered oldest to newest
    assert points[0].observation_date == date(2026, 8, 1)
    assert points[0].value == 38.50
    assert points[1].observation_date == date(2026, 9, 1)
    assert points[1].value == 40.90
    assert points[2].observation_date == date(2026, 10, 1)
    assert points[2].value == 41.87
    assert points[0].provider == "shiller"


def test_tradingview_calendar_provider_parses_json_correctly() -> None:
    import json

    mock_data = {
        "result": [
            {
                "id": "event_1",
                "title": "Inflation Rate YoY",
                "country": "US",
                "date": "2026-10-14T12:30:00.000Z",
                "actual": 3.6,
                "forecast": 3.6,
                "previous": 3.4,
                "importance": 1,
                "unit": "%",
            },
            {
                "id": "event_2",
                "title": "Retail Sales MoM",
                "country": "US",
                "date": "2026-10-15T12:30:00.000Z",
                "actual": None,
                "forecast": 0.3,
                "previous": 1.2,
                "importance": 1,
                "unit": "%",
            },
        ]
    }
    mock_resp = MagicMock()
    mock_resp.read.return_value = json.dumps(mock_data).encode("utf-8")
    mock_resp.__enter__.return_value = mock_resp

    provider = TradingViewCalendarProvider()
    assert provider.name == "tradingview_calendar"
    assert provider.fetch_bars("SPY", date(2026, 1, 1), date(2026, 1, 2)) == []

    with patch("urllib.request.urlopen", return_value=mock_resp):
        events = provider.fetch_economic_calendar(date(2026, 10, 10), date(2026, 10, 20))

    assert len(events) == 2
    assert events[0]["title"] == "Inflation Rate YoY"
    assert events[0]["actual"] == 3.6
    assert events[0]["forecast"] == 3.6
    assert events[0]["previous"] == 3.4
    assert events[0]["importance"] == 1
    assert events[1]["actual"] is None
    assert events[1]["forecast"] == 0.3


def test_tradingview_calendar_provider_handles_network_error_gracefully() -> None:
    provider = TradingViewCalendarProvider()
    with patch("urllib.request.urlopen", side_effect=OSError("Network unreachable")):
        events = provider.fetch_economic_calendar(date(2026, 10, 10), date(2026, 10, 20))

    assert events == []


def test_cftc_provider_parses_socrata_json_correctly() -> None:
    import json

    mock_data = [
        {
            "report_date_as_yyyy_mm_dd": "2026-10-06T00:00:00.000",
            "market_and_exchange_names": "GOLD - COMMODITY EXCHANGE INC.",
            "open_interest_all": "400000",
            "noncomm_positions_long_all": "250000",
            "noncomm_positions_short_all": "50000",
        },
        {
            "report_date_as_yyyy_mm_dd": "2026-09-29T00:00:00.000",
            "market_and_exchange_names": "GOLD - COMMODITY EXCHANGE INC.",
            "open_interest_all": "380000",
            "noncomm_positions_long_all": "240000",
            "noncomm_positions_short_all": "60000",
        },
    ]
    mock_resp = MagicMock()
    mock_resp.read.return_value = json.dumps(mock_data).encode("utf-8")
    mock_resp.__enter__.return_value = mock_resp

    provider = CFTCProvider()
    assert provider.name == "cftc"
    assert provider.fetch_bars("GLD", date(2026, 1, 1), date(2026, 1, 2)) == []

    with patch("urllib.request.urlopen", return_value=mock_resp):
        reports = provider.fetch_cot_reports("GOLD", limit=10)

    assert len(reports) == 2
    # Sorted chronologically (Sept then Oct)
    assert reports[0].report_date == date(2026, 9, 29)
    assert reports[0].net_speculative == 180000.0
    assert reports[0].net_speculative_pct_oi == 47.37
    # Publication date is Friday following Tuesday
    assert reports[0].publication_date.weekday() == 4  # Friday

    assert reports[1].report_date == date(2026, 10, 6)
    assert reports[1].net_speculative == 200000.0
    assert reports[1].net_speculative_pct_oi == 50.0
    assert reports[1].publication_date.weekday() == 4  # Friday


def test_cftc_provider_handles_network_error_gracefully() -> None:
    provider = CFTCProvider()
    with patch("urllib.request.urlopen", side_effect=OSError("Network unreachable")):
        reports = provider.fetch_cot_reports("CRUDE_OIL")

    assert reports == []






def test_alfred_provider_reports_http_failure() -> None:
    import httpx

    response = httpx.Response(404, request=httpx.Request("GET", "https://example.org"))
    with patch("httpx.get", return_value=response):
        with pytest.raises(RuntimeError, match="Failed to fetch ALFRED vintage"):
            AlfredProvider().fetch_macro_series(
                "MISSING", date(2020, 1, 1), date(2021, 1, 1), vintage_date=date(2020, 2, 1)
            )
