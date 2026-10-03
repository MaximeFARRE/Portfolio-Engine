"""Minimal external market-data loading utilities."""

from __future__ import annotations

from datetime import date, datetime
from typing import cast

import numpy as np
import pandas as pd
import yfinance as yf  # type: ignore[import-untyped]


def load_yahoo_adjusted_close(
    ticker: str, start: str | date | datetime, end: str | date | datetime
) -> pd.Series[float]:
    """Download daily Yahoo Finance adjusted closing prices for one ticker.

    Yahoo Finance's ``auto_adjust=True`` convention is used. The returned
    values are adjusted price levels as supplied by Yahoo Finance, not a
    separately validated total-return index. The requested start date is
    inclusive and the end date is exclusive.

    Args:
        ticker: Non-empty Yahoo Finance ticker symbol.
        start: Inclusive start date.
        end: Exclusive end date, later than ``start``.

    Returns:
        Positive, finite daily adjusted closing prices with a strictly
        increasing, unique DatetimeIndex.

    Raises:
        TypeError: If ``ticker`` is not a string.
        ValueError: If inputs are invalid or Yahoo Finance returns missing,
            empty, non-finite, non-positive, or malformed closing prices.
    """
    return _load_yahoo_close(ticker, start, end, auto_adjust=True)


def load_yahoo_close(
    ticker: str, start: str | date | datetime, end: str | date | datetime
) -> pd.Series[float]:
    """Download observable daily Yahoo Finance closing prices for one ticker.

    ``auto_adjust=False`` preserves the Close column separately from Yahoo's
    adjusted/total-return proxy. The series is intended for execution and
    mark-to-market prices; distributions are not included in its returns.
    """
    return _load_yahoo_close(ticker, start, end, auto_adjust=False)


def _load_yahoo_close(
    ticker: str,
    start: str | date | datetime,
    end: str | date | datetime,
    *,
    auto_adjust: bool,
) -> pd.Series[float]:
    if not isinstance(ticker, str):
        raise TypeError("ticker must be a string")

    symbol = ticker.strip().upper()
    if not symbol:
        raise ValueError("ticker must not be empty")

    start_date = _parse_date(start, "start")
    end_date = _parse_date(end, "end")
    if start_date >= end_date:
        raise ValueError("start must be earlier than end")

    downloaded: object = yf.download(
        symbol,
        start=start_date.isoformat(),
        end=end_date.isoformat(),
        interval="1d",
        auto_adjust=auto_adjust,
        progress=False,
        threads=False,
        multi_level_index=False,
    )
    if not isinstance(downloaded, pd.DataFrame) or downloaded.empty:
        raise ValueError("Yahoo Finance returned no price data")
    if "Close" not in downloaded:
        raise ValueError("Yahoo Finance response does not contain Close prices")

    close = downloaded["Close"]
    if not isinstance(close, pd.Series):
        raise ValueError("Yahoo Finance returned ambiguous Close prices")
    if not isinstance(close.index, pd.DatetimeIndex):
        raise ValueError("Yahoo Finance prices must have a DatetimeIndex")

    prices = cast("pd.Series[float]", pd.Series(close, dtype=float, name=symbol))
    _validate_prices(prices)
    return prices


def _parse_date(value: str | date | datetime, name: str) -> date:
    try:
        parsed = pd.Timestamp(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{name} must be a valid date") from error
    if pd.isna(parsed):
        raise ValueError(f"{name} must be a valid date")
    return parsed.date()


def _validate_prices(prices: pd.Series[float]) -> None:
    if prices.index.hasnans:
        raise ValueError("Yahoo Finance prices must not contain NaT")
    if prices.index.has_duplicates or not prices.index.is_monotonic_increasing:
        raise ValueError("Yahoo Finance prices must be strictly increasing and unique")
    if prices.isna().any():
        raise ValueError("Yahoo Finance prices must not contain missing values")
    if not np.isfinite(prices.to_numpy(dtype=float)).all():
        raise ValueError("Yahoo Finance prices must be finite")
    if (prices <= 0.0).any():
        raise ValueError("Yahoo Finance prices must be strictly positive")
