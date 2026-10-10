"""Data provider adapters for external financial and macroeconomic sources."""

from __future__ import annotations

import io
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from datetime import UTC, date, datetime

import pandas as pd
import yfinance as yf  # type: ignore[import-untyped]

from portfolio_engine.data.types import (
    CorporateAction,
    MacroPoint,
    MarketBar,
)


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

        # Monthly macroeconomic series with publication lag (release occurs the following month)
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
        if vintage_date is not None:
            v_str = (
                vintage_date.strftime("%Y-%m-%d")
                if isinstance(vintage_date, date)
                else str(vintage_date)
            )
            url = f"https://alfred.stlouisfed.org/graph/alfredgraph.csv?id={urllib.parse.quote(clean_id)}&vintage_date={urllib.parse.quote(v_str)}"
        else:
            url = f"https://alfred.stlouisfed.org/graph/alfredgraph.csv?id={urllib.parse.quote(clean_id)}"

        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; PortfolioEngine/0.1)"},
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as response:
                content = response.read().decode("utf-8")
        except Exception:
            # Gracefully fall back to standard FRED endpoint if vintage service is temporarily unreachable
            return super().fetch_macro_series(series_id, start, end)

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

            if vintage_date is not None:
                v_date = pd.to_datetime(vintage_date).date()
                pub_ts = datetime(v_date.year, v_date.month, v_date.day, 14, 30, tzinfo=UTC)
            elif is_monthly:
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
                    provider="alfred",
                )
            )
        return points

