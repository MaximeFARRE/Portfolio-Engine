"""Data provider adapters for external financial and macroeconomic sources."""

from __future__ import annotations

import io
import json
import logging
import math
import os
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pandas as pd
import yfinance as yf  # type: ignore[import-untyped]

from portfolio_engine.data.types import (
    CorporateAction,
    COTReportPoint,
    MacroPoint,
    MarketBar,
)

logger = logging.getLogger(__name__)


class BaseDataProvider(ABC):
    """Abstract base class for all market and macroeconomic data providers."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider identifier name."""

    @abstractmethod
    def fetch_bars(self, symbol: str, start: date, end: date) -> list[MarketBar]:
        """Fetch daily OHLCV market bars for a symbol."""

    def fetch_corporate_actions(
        self, symbol: str, start: date, end: date
    ) -> list[CorporateAction]:
        """Fetch corporate actions (dividends, splits). Default is empty list."""
        return []

    def fetch_macro_series(
        self, series_id: str, start: date, end: date
    ) -> list[MacroPoint]:
        """Fetch macroeconomic series points. Default is empty list."""
        return []


class StooqProvider(BaseDataProvider):
    """Stooq.com provider for free historical price data without API keys."""

    @property
    def name(self) -> str:
        return "stooq"

    def _format_symbol(self, symbol: str) -> str:
        sym = symbol.strip().lower()
        if sym.startswith("^"):
            return sym
        if "." not in sym:
            return f"{sym}.us"
        return sym

    def fetch_bars(self, symbol: str, start: date, end: date) -> list[MarketBar]:
        stooq_sym = self._format_symbol(symbol)
        d1 = start.strftime("%Y%m%d")
        d2 = end.strftime("%Y%m%d")
        url = f"https://stooq.com/q/d/l/?s={urllib.parse.quote(stooq_sym)}&d1={d1}&d2={d2}&i=d"

        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; PortfolioEngine/0.1)"},
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as response:
                content = response.read().decode("utf-8")
        except Exception as err:
            raise RuntimeError(
                f"Failed to fetch data from Stooq for symbol '{symbol}': {err}"
            ) from err

        if not content or "No data" in content or "Date,Open" not in content:
            return []

        df = pd.read_csv(io.StringIO(content))
        if df.empty or "Date" not in df.columns:
            return []

        bars: list[MarketBar] = []
        for _, row in df.iterrows():
            obs_date = pd.to_datetime(row["Date"]).date()
            if obs_date < start or obs_date >= end:
                continue
            ts = datetime(
                obs_date.year,
                obs_date.month,
                obs_date.day,
                21,
                0,
                tzinfo=UTC,
            )
            bars.append(
                MarketBar(
                    symbol=symbol.upper(),
                    timestamp=ts,
                    open=float(row["Open"]),
                    high=float(row["High"]),
                    low=float(row["Low"]),
                    close=float(row["Close"]),
                    volume=float(row["Volume"])
                    if "Volume" in row and pd.notna(row["Volume"])
                    else 0.0,
                    provider="stooq",
                )
            )
        bars.sort(key=lambda b: b.timestamp)
        return bars


class YahooProvider(BaseDataProvider):
    """Yahoo Finance provider for market prices and corporate actions."""

    @property
    def name(self) -> str:
        return "yahoo"

    def fetch_bars(self, symbol: str, start: date, end: date) -> list[MarketBar]:
        ticker = yf.Ticker(symbol.strip().upper())
        df = ticker.history(
            start=start.isoformat(),
            end=end.isoformat(),
            interval="1d",
            auto_adjust=False,
        )
        if df.empty or "Close" not in df.columns:
            return []

        bars: list[MarketBar] = []
        for ts_index, row in df.iterrows():
            ts = pd.to_datetime(ts_index, utc=True).to_pydatetime()
            bars.append(
                MarketBar(
                    symbol=symbol.upper(),
                    timestamp=ts,
                    open=float(row["Open"]),
                    high=float(row["High"]),
                    low=float(row["Low"]),
                    close=float(row["Close"]),
                    volume=float(row["Volume"]) if "Volume" in row else 0.0,
                    provider="yahoo",
                )
            )
        return bars

    def fetch_corporate_actions(
        self, symbol: str, start: date, end: date
    ) -> list[CorporateAction]:
        ticker = yf.Ticker(symbol.strip().upper())
        actions_df = ticker.actions
        if actions_df is None or actions_df.empty:
            return []

        actions: list[CorporateAction] = []
        for ts_index, row in actions_df.iterrows():
            ts = pd.to_datetime(ts_index, utc=True).to_pydatetime()
            obs_date = ts.date()
            if obs_date < start or obs_date >= end:
                continue
            div_val = float(row.get("Dividends", 0.0))
            split_val = float(row.get("Stock Splits", 0.0))
            if div_val > 0.0:
                actions.append(
                    CorporateAction(
                        symbol=symbol.upper(),
                        timestamp=ts,
                        action_type="dividend",
                        value=div_val,
                        provider="yahoo",
                    )
                )
            if split_val > 0.0:
                actions.append(
                    CorporateAction(
                        symbol=symbol.upper(),
                        timestamp=ts,
                        action_type="split",
                        value=split_val,
                        provider="yahoo",
                    )
                )
        return actions


class MsciProvider(BaseDataProvider):
    """MSCI public end-of-day index-level provider.

    Symbols use ``MSCI:<index code>:<variant>``, for example
    ``MSCI:990100:NETR`` for the MSCI World USD Net Total Return index.
    The public endpoint supplies end-of-day levels only, not intraday OHLC.
    """

    _LEVELS_URL = (
        "https://app2.msci.com/products/service/index/"
        "indexmaster/getLevelDataForGraph"
    )
    _VALID_VARIANTS = {"STRD", "NETR", "GRTR"}

    @property
    def name(self) -> str:
        return "msci"

    @classmethod
    def _parse_symbol(cls, symbol: str) -> tuple[str, str]:
        parts = symbol.strip().upper().split(":")
        if len(parts) != 3 or parts[0] != "MSCI" or not parts[1].isdigit():
            raise ValueError(
                "MSCI symbols must use the format MSCI:<index code>:<STRD|NETR|GRTR>."
            )
        if parts[2] not in cls._VALID_VARIANTS:
            raise ValueError(f"Unsupported MSCI index variant: {parts[2]}")
        return parts[1], parts[2]

    def fetch_bars(self, symbol: str, start: date, end: date) -> list[MarketBar]:
        index_code, variant = self._parse_symbol(symbol)
        params = urllib.parse.urlencode(
            {
                "index_codes": index_code,
                "currency_symbol": "USD",
                "index_variant": variant,
                "data_frequency": "DAILY",
                "start_date": max(start, date(2000, 1, 1)).strftime("%Y%m%d"),
                "end_date": end.strftime("%Y%m%d"),
            }
        )
        request = urllib.request.Request(
            f"{self._LEVELS_URL}?{params}",
            headers={
                "Accept": "application/json",
                "Referer": "https://www.msci.com/",
                "User-Agent": "PortfolioEngine/0.1",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except Exception as err:
            raise RuntimeError(
                f"Failed to fetch MSCI index '{symbol}': {err}"
            ) from err

        levels = payload.get("indexes", {}).get("INDEX_LEVELS", [])
        bars: list[MarketBar] = []
        for item in levels:
            try:
                observation_date = datetime.strptime(
                    str(item["calc_date"]), "%Y%m%d"
                ).date()
                level = float(item["level_eod"])
            except (KeyError, TypeError, ValueError):
                continue
            if not math.isfinite(level) or not start <= observation_date < end:
                continue
            timestamp = datetime.combine(observation_date, datetime.min.time(), UTC)
            bars.append(
                MarketBar(
                    symbol=symbol.upper(),
                    timestamp=timestamp,
                    open=level,
                    high=level,
                    low=level,
                    close=level,
                    volume=0.0,
                    provider=self.name,
                )
            )
        return bars


class CboeProvider(BaseDataProvider):
    """Direct Cboe provider for daily implied-volatility index closes."""

    _HISTORY_SPECS = {
        "VIX": (
            "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv",
            "CLOSE",
        ),
        "VIX3M": (
            "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX3M_History.csv",
            "CLOSE",
        ),
        "VIX9D": (
            "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX9D_History.csv",
            "CLOSE",
        ),
        "VVIX": (
            "https://cdn.cboe.com/api/global/us_indices/daily_prices/VVIX_History.csv",
            "VVIX",
        ),
    }
    _EASTERN = ZoneInfo("America/New_York")

    @property
    def name(self) -> str:
        return "cboe"

    def fetch_bars(self, symbol: str, start: date, end: date) -> list[MarketBar]:
        return []

    def fetch_macro_series(
        self, series_id: str, start: date, end: date
    ) -> list[MacroPoint]:
        """Fetch daily Cboe implied-volatility closes at 16:15 New York time.

        The source CSVs carry daily closes only, so the provider uses 16:15 ET
        as one conservative availability timestamp across VIX, VIX3M, VIX9D
        and VVIX. It must not be read as an intraday vintage archive.
        """
        clean_id = series_id.strip().upper()
        spec = self._HISTORY_SPECS.get(clean_id)
        if spec is None:
            raise ValueError(f"Unsupported Cboe series: {series_id}")
        history_url, value_column = spec

        request = urllib.request.Request(
            history_url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; PortfolioEngine/0.1)"},
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                content = response.read().decode("utf-8")
        except Exception as err:
            raise RuntimeError(f"Failed to fetch Cboe {clean_id} history: {err}") from err

        frame = pd.read_csv(io.StringIO(content))
        expected_columns = {"DATE", value_column}
        if frame.empty or not expected_columns.issubset(frame.columns):
            return []

        points: list[MacroPoint] = []
        for _, row in frame.iterrows():
            observation_date = pd.to_datetime(
                row["DATE"], format="%m/%d/%Y", errors="coerce"
            )
            close = pd.to_numeric(row[value_column], errors="coerce")
            if pd.isna(observation_date) or pd.isna(close):
                continue
            obs_date = observation_date.date()
            value = float(close)
            if obs_date < start or obs_date >= end or not math.isfinite(value):
                continue
            publication_date = datetime(
                obs_date.year,
                obs_date.month,
                obs_date.day,
                16,
                15,
                tzinfo=self._EASTERN,
            )
            points.append(
                MacroPoint(
                    series_id=clean_id,
                    observation_date=obs_date,
                    publication_date=publication_date,
                    value=value,
                    provider=self.name,
                )
            )
        return points


class FredProvider(BaseDataProvider):
    """FRED (Federal Reserve Economic Data) macroeconomic series provider."""

    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = api_key

    @property
    def name(self) -> str:
        return "fred"

    def fetch_bars(self, symbol: str, start: date, end: date) -> list[MarketBar]:
        return []

    def fetch_macro_series(
        self, series_id: str, start: date, end: date
    ) -> list[MacroPoint]:
        # Free public CSV endpoint from St. Louis Fed FRED
        clean_id = series_id.strip().upper()
        url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={urllib.parse.quote(clean_id)}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; PortfolioEngine/0.1)"},
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as response:
                content = response.read().decode("utf-8")
        except Exception as err:
            raise RuntimeError(
                f"Failed to fetch series '{series_id}' from FRED: {err}"
            ) from err

        if not content or not content.strip():
            return []

        df = pd.read_csv(io.StringIO(content))
        if df.empty or len(df.columns) < 2:
            return []

        date_col = df.columns[0]
        val_col = df.columns[1]

        monthly_series = {
            "CPIAUCSL",
            "CPILFESL",
            "PCEPILFE",
            "INDPRO",
            "UNRATE",
            "SAHMREALTIME",
            "RSXFS",
            "WM2NS",
        }
        is_monthly = clean_id in monthly_series

        # Monthly macroeconomic series with publication lag (release occurs the following month)
        points: list[MacroPoint] = []
        for _, row in df.iterrows():
            val_str = str(row[val_col]).strip()
            if val_str == "." or not val_str:
                continue
            try:
                obs_date = pd.to_datetime(row[date_col]).date()
            except Exception:
                continue

            if obs_date < start or obs_date >= end:
                continue

            try:
                val = float(val_str)
            except ValueError:
                continue

            # Point-in-time publication timestamp:
            # Monthly economic releases (CPI, PCE, Unemployment, Production) are available
            # around mid-next month. Daily market rates/spreads are published same day at 14:30 UTC.
            if is_monthly:
                # Conservative estimate: 15th of month M+1
                pub_month = obs_date.month + 1
                pub_year = obs_date.year
                if pub_month > 12:
                    pub_month = 1
                    pub_year += 1
                pub_ts = datetime(pub_year, pub_month, 15, 14, 30, tzinfo=UTC)
            else:
                pub_ts = datetime(
                    obs_date.year,
                    obs_date.month,
                    obs_date.day,
                    14,
                    30,
                    tzinfo=UTC,
                )

            points.append(
                MacroPoint(
                    series_id=clean_id,
                    observation_date=obs_date,
                    publication_date=pub_ts,
                    value=val,
                    provider="fred",
                )
            )
        return points


class AlfredProvider(FredProvider):
    """ALFRED (ArchivaL Federal Reserve Economic Data) point-in-time vintage provider.

    Queries St. Louis Fed ALFRED archives to return observations as they were
    actually published on specific historical vintage dates, strictly preventing
    data revision look-ahead bias in macroeconomic research.
    """

    @property
    def name(self) -> str:
        return "alfred"

    def fetch_macro_series(
        self,
        series_id: str,
        start: date,
        end: date,
        *,
        vintage_date: date | str | None = None,
    ) -> list[MacroPoint]:
        clean_id = series_id.strip().upper()
        if vintage_date is None:
            raise ValueError(
                "ALFRED ingestion requires an explicit vintage_date; use FredProvider "
                "for a current, non-point-in-time series."
            )
        v_date = pd.to_datetime(vintage_date).date()
        v_str = v_date.isoformat()
        url = (
            "https://alfred.stlouisfed.org/graph/alfredgraph.csv?"
            f"id={urllib.parse.quote(clean_id)}&vintage_date={urllib.parse.quote(v_str)}"
        )

        try:
            response = httpx.get(
                url,
                headers={"User-Agent": "Mozilla/5.0 (compatible; PortfolioEngine/0.1)"},
                timeout=15.0,
                follow_redirects=True,
            )
            response.raise_for_status()
            content = response.text
        except httpx.HTTPError as err:
            raise RuntimeError(
                f"Failed to fetch ALFRED vintage '{v_str}' for series '{clean_id}': {err}"
            ) from err

        if not content or not content.strip():
            return []

        df = pd.read_csv(io.StringIO(content))
        if df.empty or len(df.columns) < 2:
            return []

        date_col = df.columns[0]
        val_col = df.columns[1]

        points: list[MacroPoint] = []
        for _, row in df.iterrows():
            val_str = str(row[val_col]).strip()
            if val_str == "." or not val_str:
                continue
            try:
                obs_date = pd.to_datetime(row[date_col]).date()
            except Exception:
                continue

            if obs_date < start or obs_date >= end:
                continue

            try:
                val = float(val_str)
            except ValueError:
                continue

            # A vintage snapshot establishes only that the value was available
            # no later than that day.  Keep the timestamp conservative rather
            # than inventing an intraday release time.
            pub_ts = datetime(v_date.year, v_date.month, v_date.day, tzinfo=UTC) + timedelta(days=1)

            points.append(
                MacroPoint(
                    series_id=clean_id,
                    observation_date=obs_date,
                    publication_date=pub_ts,
                    value=val,
                    provider="alfred_next_day",
                )
            )
        return points


class EcbProvider(BaseDataProvider):
    """European Central Bank SDMX provider for selected EUR macro series."""

    _SERIES = {
        "ESTR": ("EST", "B.EU000A2X2A25.WT"),
        "EURUSD": ("EXR", "D.USD.EUR.SP00.A"),
        "ECB_EUR_YC_2Y": ("YC", "B.U2.EUR.4F.G_N_A.SV_C_YM.SR_2Y"),
        "ECB_EUR_YC_10Y": ("YC", "B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y"),
    }
    _CET = timezone(timedelta(hours=1))

    @property
    def name(self) -> str:
        return "ecb"

    def fetch_bars(self, symbol: str, start: date, end: date) -> list[MarketBar]:
        return []

    def fetch_macro_series(
        self, series_id: str, start: date, end: date
    ) -> list[MacroPoint]:
        """Fetch selected ECB short-rate, FX, or euro yield-curve series.

        €STR is available after the ECB's final 09:00 CET publication on the
        following TARGET business day. As the EUR/USD reference rate is only
        published *around* 16:00 CET, it becomes available on the following
        TARGET business day for daily point-in-time research.
        Yield-curve observations are released at 12:00 CET on the observation
        day. The fixed CET timestamp is conservative for PIT filtering and the
        source contains no observations on closed market days.
        """
        clean_id = series_id.strip().upper()
        try:
            dataflow, key = self._SERIES[clean_id]
        except KeyError as err:
            supported = ", ".join(sorted(self._SERIES))
            raise ValueError(
                f"Unsupported ECB series '{series_id}'. Supported: {supported}."
            ) from err

        query = urllib.parse.urlencode(
            {
                "format": "csvdata",
                "startPeriod": start.isoformat(),
                "endPeriod": (end - timedelta(days=1)).isoformat(),
            }
        )
        url = f"https://data-api.ecb.europa.eu/service/data/{dataflow}/{key}?{query}"
        req = urllib.request.Request(
            url,
            headers={
                "Accept": "text/csv",
                "User-Agent": "PortfolioEngine/0.1",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as response:
                content = response.read().decode("utf-8")
        except Exception as err:
            raise RuntimeError(
                f"Failed to fetch ECB series '{series_id}': {err}"
            ) from err

        if not content or not content.strip():
            return []

        df = pd.read_csv(io.StringIO(content))
        if df.empty or not {"TIME_PERIOD", "OBS_VALUE"}.issubset(df.columns):
            return []

        points: list[MacroPoint] = []
        for _, row in df.iterrows():
            try:
                obs_date = pd.to_datetime(row["TIME_PERIOD"]).date()
                if pd.isna(row["OBS_VALUE"]):
                    continue
                value = float(row["OBS_VALUE"])
            except (TypeError, ValueError):
                continue
            if obs_date < start or obs_date >= end:
                continue

            if clean_id == "ESTR":
                publication_date = self._estr_publication_date(obs_date)
            elif clean_id.startswith("ECB_EUR_YC_"):
                publication_date = self._yield_curve_publication_date(obs_date)
            else:
                publication_date = self._eurusd_publication_date(obs_date)
            points.append(
                MacroPoint(
                    series_id=clean_id,
                    observation_date=obs_date,
                    publication_date=publication_date,
                    value=value,
                    provider=self.name,
                )
            )
        return points

    @classmethod
    def _estr_publication_date(cls, observation_date: date) -> datetime:
        """Return the final €STR publication time on the next TARGET business day."""
        publication_date = cls._next_target_business_day(observation_date)
        return datetime(
            publication_date.year,
            publication_date.month,
            publication_date.day,
            9,
            tzinfo=cls._CET,
        )

    @classmethod
    def _eurusd_publication_date(cls, observation_date: date) -> datetime:
        """Return a conservative daily PIT availability time for ECB EUR/USD.

        The ECB specifies publication around 16:00 CET/CEST, rather than an
        exact timestamp. The following TARGET business day is therefore the
        first safe daily availability date.
        """
        publication_date = cls._next_target_business_day(observation_date)
        return datetime(
            publication_date.year,
            publication_date.month,
            publication_date.day,
            tzinfo=cls._CET,
        )

    @classmethod
    def _yield_curve_publication_date(cls, observation_date: date) -> datetime:
        """Return the ECB euro yield-curve release time for an observation."""
        return datetime(
            observation_date.year,
            observation_date.month,
            observation_date.day,
            12,
            tzinfo=cls._CET,
        )

    @classmethod
    def _next_target_business_day(cls, observation_date: date) -> date:
        """Return the first TARGET business day strictly after ``observation_date``."""
        candidate = observation_date + timedelta(days=1)
        while cls._is_target_closing_day(candidate):
            candidate += timedelta(days=1)
        return candidate

    @classmethod
    def _is_target_closing_day(cls, candidate: date) -> bool:
        """Return whether a date is a standard TARGET euro closing day."""
        if candidate.weekday() >= 5 or (candidate.month, candidate.day) in {
            (1, 1),
            (5, 1),
            (12, 25),
            (12, 26),
        }:
            return True
        easter_sunday = cls._easter_sunday(candidate.year)
        return candidate in {
            easter_sunday - timedelta(days=2),
            easter_sunday + timedelta(days=1),
        }

    @staticmethod
    def _easter_sunday(year: int) -> date:
        """Calculate Gregorian Easter Sunday using the Meeus/Jones/Butcher algorithm."""
        a = year % 19
        b, c = divmod(year, 100)
        d, e = divmod(b, 4)
        f = (b + 8) // 25
        g = (b - f + 1) // 3
        h = (19 * a + b - d - g + 15) % 30
        i, k = divmod(c, 4)
        l = (32 + 2 * e + 2 * i - h - k) % 7
        m = (a + 11 * h + 22 * l) // 451
        month, day = divmod(h + l - 7 * m + 114, 31)
        return date(year, month, day + 1)


class FinnhubProvider(BaseDataProvider):
    """Finnhub provider for market metrics, company fundamentals, and economic releases."""

    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = api_key or os.getenv("FINNHUB_API_KEY")

    @property
    def name(self) -> str:
        return "finnhub"

    def fetch_bars(self, symbol: str, start: date, end: date) -> list[MarketBar]:
        return []

    def fetch_stock_metrics(self, symbol: str) -> dict[str, Any]:
        """Fetch real company/ETF financial metrics from Finnhub."""
        if not self._api_key:
            return {}
        clean_sym = symbol.strip().upper()
        url = (
            f"https://finnhub.io/api/v1/stock/metric?"
            f"symbol={urllib.parse.quote(clean_sym)}&metric=all&token={self._api_key}"
        )
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; PortfolioEngine/0.1)"},
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                data = json.loads(response.read().decode("utf-8"))
            return data.get("metric", {}) if isinstance(data, dict) else {}
        except Exception as err:
            logger.warning("Finnhub metric query failed for '%s': %s", symbol, err)
            return {}

    def fetch_economic_calendar(
        self, start: date, end: date
    ) -> list[dict[str, Any]]:
        """Fetch economic calendar events with actual, estimate, and previous values."""
        if not self._api_key:
            return []
        d_from = start.strftime("%Y-%m-%d")
        d_to = end.strftime("%Y-%m-%d")
        url = (
            f"https://finnhub.io/api/v1/calendar/economic?"
            f"from={d_from}&to={d_to}&token={self._api_key}"
        )
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; PortfolioEngine/0.1)"},
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                data = json.loads(response.read().decode("utf-8"))
            return data.get("economicCalendar", []) if isinstance(data, dict) else []
        except urllib.error.HTTPError as err:
            if err.code in (401, 403):
                logger.info(
                    "Finnhub economic calendar endpoint requires Premium tier (%s).",
                    err,
                )
            else:
                logger.warning("Finnhub economic calendar failed: %s", err)
            return []
        except Exception as err:
            logger.warning("Finnhub economic calendar error: %s", err)
            return []


class ShillerProvider(BaseDataProvider):
    """Provider for Robert Shiller secular equity valuation and S&P 500 historical metrics.

    Retrieves long-term secular series back to 1871 (S&P 500 Shiller CAPE, Trailing P/E,
    Dividend Yield, Price to Book, and secular Earnings Yield) from Multpl and Yale datasets.
    """

    SERIES_URL_MAP: dict[str, str] = {
        "SHILLER_CAPE_US": "shiller-pe",
        "CAPE": "shiller-pe",
        "SP500_PE_TRAILING": "s-p-500-pe-ratio",
        "SP500_DIVIDEND_YIELD": "s-p-500-dividend-yield",
        "SP500_PRICE_TO_BOOK": "s-p-500-price-to-book",
        "SP500_EARNINGS_YIELD": "s-p-500-earnings-yield",
    }

    @property
    def name(self) -> str:
        return "shiller"

    def fetch_bars(self, symbol: str, start: date, end: date) -> list[MarketBar]:
        return []

    def fetch_macro_series(
        self,
        series_id: str,
        start: date,
        end: date,
    ) -> list[MacroPoint]:
        clean_id = series_id.strip().upper()
        slug = self.SERIES_URL_MAP.get(clean_id)
        if not slug:
            slug = clean_id.lower().replace("_", "-")

        url = f"https://www.multpl.com/{slug}/table/by-month?f=m"
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) PortfolioEngine/0.1"
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                html = resp.read().decode("utf-8")
        except Exception as exc:
            logger.warning("ShillerProvider fetch failed for '%s': %s", series_id, exc)
            return []

        try:
            dfs = pd.read_html(io.StringIO(html))
        except Exception as exc:
            logger.warning(
                "ShillerProvider failed parsing HTML for '%s': %s", series_id, exc
            )
            return []

        if not dfs:
            return []

        df = dfs[0]
        points: list[MacroPoint] = []
        for _, row in df.iterrows():
            raw_val = (
                str(row["Value"])
                .replace("†", "")
                .replace("%", "")
                .replace(",", "")
                .strip()
            )
            try:
                val = float(raw_val)
            except ValueError:
                continue

            try:
                obs_date = pd.to_datetime(row["Date"]).date()
            except Exception:
                continue

            if obs_date < start or obs_date >= end:
                continue

            pub_ts = datetime(obs_date.year, obs_date.month, 1, tzinfo=UTC)
            points.append(
                MacroPoint(
                    series_id=clean_id,
                    observation_date=obs_date,
                    publication_date=pub_ts,
                    value=val,
                    provider="shiller",
                )
            )

        points.sort(key=lambda p: p.observation_date)
        return points


class TradingViewCalendarProvider(BaseDataProvider):
    """TradingView provider for global economic calendar events with actual, consensus, and prior metrics.

    Retrieves economic releases (Fed, ECB, Inflation, Employment, PMIs, Retail Sales)
    including actual prints, consensus forecasts, previous revisions, and importance levels
    without requiring API keys.
    """

    DEFAULT_COUNTRIES: tuple[str, ...] = ("US", "EU", "DE", "FR", "GB", "JP")

    @property
    def name(self) -> str:
        return "tradingview_calendar"

    def fetch_bars(self, symbol: str, start: date, end: date) -> list[MarketBar]:
        return []

    def fetch_economic_calendar(
        self,
        start: date,
        end: date,
        countries: tuple[str, ...] | list[str] | None = None,
        timeout: float = 10.0,
    ) -> list[dict[str, Any]]:
        """Fetch economic calendar events with actual, forecast, and previous values."""
        countries_param = ",".join(countries or self.DEFAULT_COUNTRIES)
        d_from = f"{start.strftime('%Y-%m-%d')}T00:00:00.000Z"
        d_to = f"{end.strftime('%Y-%m-%d')}T23:59:59.000Z"
        url = (
            f"https://economic-calendar.tradingview.com/events?"
            f"from={d_from}&to={d_to}&countries={countries_param}"
        )
        req = urllib.request.Request(
            url,
            headers={
                "Origin": "https://www.tradingview.com",
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
            return data.get("result", []) if isinstance(data, dict) else []
        except Exception as err:
            logger.warning("TradingView economic calendar query failed: %s", err)
            return []


class CFTCProvider(BaseDataProvider):
    """CFTC provider for Commitments of Traders (COT) speculative positioning.

    Retrieves weekly non-commercial (speculative) long and short positioning and open interest
    directly from the official CFTC Socrata Public Reporting API (publicreporting.cftc.gov)
    with strict Point-in-Time publication timestamping (Friday 15:30 EST following Tuesday observation).
    """

    MARKET_MAP: dict[str, str] = {
        "GOLD": "GOLD - COMMODITY EXCHANGE INC.",
        "CRUDE_OIL": "CRUDE OIL, LIGHT SWEET-WTI - ICE FUTURES EUROPE",
        "BRENT": "BRENT LAST DAY - NEW YORK MERCANTILE EXCHANGE",
        "COPPER": "COPPER- #1 - COMMODITY EXCHANGE INC.",
        "SILVER": "SILVER - COMMODITY EXCHANGE INC.",
    }

    @property
    def name(self) -> str:
        return "cftc"

    def fetch_bars(self, symbol: str, start: date, end: date) -> list[MarketBar]:
        return []

    def fetch_cot_reports(
        self,
        commodity: str,
        start: date | None = None,
        end: date | None = None,
        limit: int = 156,
        timeout: float = 10.0,
    ) -> list[COTReportPoint]:
        """Fetch weekly Commitments of Traders reports for a commodity."""
        clean_key = commodity.strip().upper()
        market_name = self.MARKET_MAP.get(clean_key, clean_key)

        where_clause = f"market_and_exchange_names = '{market_name}'"
        params: dict[str, str] = {
            "$where": where_clause,
            "$order": "report_date_as_yyyy_mm_dd DESC",
            "$limit": str(limit),
        }
        url = f"https://publicreporting.cftc.gov/resource/6dca-aqww.json?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; PortfolioEngine/0.1)",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                rows = json.loads(response.read().decode("utf-8"))
        except Exception as err:
            logger.warning("CFTC COT query failed for %s: %s", clean_key, err)
            return []

        if not isinstance(rows, list):
            return []

        points: list[COTReportPoint] = []
        for r in rows:
            dt_str = str(r.get("report_date_as_yyyy_mm_dd", ""))[:10]
            if not dt_str:
                continue
            try:
                obs_date = date.fromisoformat(dt_str)
            except Exception:
                continue

            if start and obs_date < start:
                continue
            if end and obs_date > end:
                continue

            # Publication occurs on Friday following the Tuesday report date (Tuesday + 3 days) at 20:30 UTC
            pub_date = obs_date + timedelta(days=3)
            pub_ts = datetime(pub_date.year, pub_date.month, pub_date.day, 20, 30, tzinfo=UTC)

            try:
                n_long = float(r.get("noncomm_positions_long_all", 0.0))
                n_short = float(r.get("noncomm_positions_short_all", 0.0))
                oi = float(r.get("open_interest_all", 0.0))
            except (ValueError, TypeError):
                continue

            net_spec = n_long - n_short
            net_pct_oi = (net_spec / oi * 100.0) if oi > 0 else 0.0

            points.append(
                COTReportPoint(
                    market_name=market_name,
                    commodity=clean_key,
                    report_date=obs_date,
                    publication_date=pub_ts,
                    noncomm_long=n_long,
                    noncomm_short=n_short,
                    open_interest=oi,
                    net_speculative=net_spec,
                    net_speculative_pct_oi=round(net_pct_oi, 2),
                )
            )

        # Sort chronologically (oldest to newest)
        points.sort(key=lambda p: p.report_date)
        return points




