"""Lightweight FRED-backed macro helpers for the Vercel runtime."""

from __future__ import annotations

import csv
import time
from datetime import date, timedelta
from io import StringIO
from typing import Any

import httpx

FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
_CACHE_TTL_SECONDS = 300.0
_series_cache: dict[str, tuple[float, list[tuple[date, float]]]] = {}


def fetch_fred_series(series_id: str) -> list[tuple[date, float]]:
    """Fetch one public FRED CSV series, caching successful responses briefly."""
    key = series_id.strip().upper()
    cached = _series_cache.get(key)
    if cached and time.monotonic() - cached[0] < _CACHE_TTL_SECONDS:
        return cached[1]

    response = httpx.get(FRED_URL.format(series_id=key), timeout=10.0)
    response.raise_for_status()
    rows = csv.reader(StringIO(response.text))
    next(rows, None)
    points: list[tuple[date, float]] = []
    for row in rows:
        if len(row) < 2 or not row[1] or row[1] == ".":
            continue
        try:
            points.append((date.fromisoformat(row[0]), float(row[1])))
        except ValueError:
            continue
    if not points:
        raise RuntimeError(f"FRED returned no usable points for {key}.")
    _series_cache[key] = (time.monotonic(), points)
    return points


def latest(points: list[tuple[date, float]]) -> tuple[date, float]:
    """Return the most recent real observation in an ordered FRED series."""
    return points[-1]


def period_points(
    points: list[tuple[date, float]], period: str
) -> list[tuple[date, float]]:
    """Select a supported trailing period, retaining data when it is sparse."""
    years = {"1M": 0, "6M": 0, "1Y": 1, "3Y": 3, "5Y": 5, "10Y": 10}
    normalized = period.strip().upper()
    if normalized == "MAX":
        return points
    end = latest(points)[0]
    if normalized == "1M":
        start = end - timedelta(days=31)
    elif normalized == "6M":
        start = end - timedelta(days=184)
    else:
        start = date(end.year - years.get(normalized, 1), end.month, end.day)
    selected = [point for point in points if point[0] >= start]
    return selected or points[-30:]


def calendar_change(points: list[tuple[date, float]], months: int) -> float | None:
    """Compare the last value with the last observation before a calendar cutoff."""
    current_date, current_value = latest(points)
    days = 31 * months
    candidates = [
        value
        for observed, value in points
        if observed <= current_date - timedelta(days=days)
    ]
    return None if not candidates else current_value - candidates[-1]


def as_timeseries(points: list[tuple[date, float]]) -> list[dict[str, Any]]:
    """Serialize points while bounding response size for serverless clients."""
    step = max(1, len(points) // 1000)
    sampled = points[::step]
    if sampled[-1] != points[-1]:
        sampled.append(points[-1])
    return [
        {"date": observed.isoformat(), "value": round(value, 4)}
        for observed, value in sampled
    ]


def simple_indicator(
    series_id: str, name: str, category: str, unit: str, frequency: str = "Journalier"
) -> dict[str, Any]:
    """Build the indicator payload consumed by the Macro dashboard."""
    try:
        points = fetch_fred_series(series_id)
        observed, value = latest(points)
        return {
            "series_id": series_id,
            "name": name,
            "category": category,
            "unit": unit,
            "latest_value": round(value, 4),
            "latest_date": observed.isoformat(),
            "change_1m": _rounded(calendar_change(points, 1)),
            "change_1y": _rounded(calendar_change(points, 12)),
            "status_label": "Donnée disponible",
            "status_color": "#059669",
            "frequency": frequency,
            "source": "St. Louis Fed (FRED)",
            "data_freshness_days": max(0, (date.today() - observed).days),
            "data_status": "available",
            "timeseries": as_timeseries(points),
        }
    except (httpx.HTTPError, RuntimeError, ValueError) as exc:
        return {
            "series_id": series_id,
            "name": name,
            "category": category,
            "unit": unit,
            "status_label": "Donnée indisponible",
            "status_color": "#94A3B8",
            "frequency": frequency,
            "source": "St. Louis Fed (FRED)",
            "data_status": "unavailable",
            "unavailability_reason": str(exc),
            "timeseries": [],
        }


def _rounded(value: float | None) -> float | None:
    return round(value, 4) if value is not None else None
