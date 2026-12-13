"""Read-only access and lightweight caching over Financial Data Engine series."""

from dataclasses import dataclass
from threading import RLock
import time

import pandas as pd

from portfolio_engine import data

_CACHE_TTL_SECONDS = 300.0
_LOCK = RLock()
_SERIES_CACHE: dict[str, tuple[float, "LoadedSeries"]] = {}
_HEALTH_CACHE: tuple[float, dict[str, list[str]]] | None = None
_CACHE_GENERATION = 0

_FREQ_LABELS = {
    "D": "J",
    "B": "J",
    "W": "H",
    "M": "M",
    "Q": "T",
    "A": "A",
}

_UNIT_FALLBACKS = {
    "percent per annum": "%",
    "PCPA": "%",
    "PCCH": "%",
    "PC": "%",
    "Percent": "%",
    "Percentage of population in the labour force": "%",
    "index points": "pts",
    "index points (0-100)": "pts",
    "Index": "idx",
    "USD per troy ounce": "USD/oz",
    "Dollars per Barrel": "USD/bbl",
    "USD per EUR": "USD/EUR",
}


@dataclass(frozen=True)
class LoadedSeries:
    """One cleaned, strictly ordered Financial Data Engine series with provenance."""

    series_id: str
    values: pd.Series
    name: str
    provider: str
    frequency: str
    currency: str | None
    unit: str | None
    last_date: str
    health_warnings: tuple[str, ...] = ()


def cache_generation() -> int:
    """Return a monotonically increasing counter bumped whenever the cache is cleared."""
    with _LOCK:
        return _CACHE_GENERATION


def clear_cache() -> None:
    """Clear in-memory series and health caches."""
    global _HEALTH_CACHE, _CACHE_GENERATION
    with _LOCK:
        _SERIES_CACHE.clear()
        _HEALTH_CACHE = None
        _CACHE_GENERATION += 1


def _health_map() -> dict[str, list[str]]:
    global _HEALTH_CACHE
    now = time.monotonic()
    with _LOCK:
        if _HEALTH_CACHE is not None and now - _HEALTH_CACHE[0] < _CACHE_TTL_SECONDS:
            return _HEALTH_CACHE[1]
    warnings_by_id: dict[str, list[str]] = {}
    try:
        report = data.health()
        if isinstance(report, pd.DataFrame) and not report.empty and "series_id" in report.columns:
            for row in report.to_dict(orient="records"):
                sid = str(row.get("series_id") or "")
                issues = []
                for col in ("status", "warning", "warnings", "error", "stale"):
                    val = row.get(col)
                    if val and str(val).lower() not in ("ok", "healthy", "false", "none", "nan"):
                        issues.append(f"{col}: {val}")
                if sid and issues:
                    warnings_by_id[sid] = issues
    except Exception:  # noqa: S110
        # Health inspection is advisory; never invent warnings if unavailable.
        pass
    with _LOCK:
        _HEALTH_CACHE = (now, warnings_by_id)
    return warnings_by_id


def _clean_series(raw: pd.Series) -> pd.Series:
    s = pd.to_numeric(raw, errors="coerce").dropna()
    idx = pd.DatetimeIndex(s.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    s = pd.Series(s.to_numpy(dtype=float), index=idx).sort_index()
    s = s[~s.index.duplicated(keep="last")]
    return s[s.notna()]


def load_series(series_id: str, *, currency_hint: str | None = None) -> LoadedSeries | None:
    """Load one series from Financial Data Engine, returning None if absent locally."""
    now = time.monotonic()
    with _LOCK:
        cached = _SERIES_CACHE.get(series_id)
        if cached is not None and now - cached[0] < _CACHE_TTL_SECONDS:
            return cached[1]
    try:
        meta = data.metadata(series_id)
    except Exception:
        return None
    if not isinstance(meta, dict):
        return None

    try:
        if meta.get("kind") == "market":
            frame = data.get_prices(series_id)
            if "adjusted_close" in frame.columns and frame["adjusted_close"].notna().any():
                raw = frame["adjusted_close"]
            elif "close" in frame.columns:
                raw = frame["close"]
            else:
                return None
        else:
            raw = data.get(series_id)
    except Exception:
        return None

    values = _clean_series(raw)
    if values.empty:
        return None

    freq_raw = str(meta.get("frequency") or "D")
    freq = _FREQ_LABELS.get(freq_raw, freq_raw)
    currency = meta.get("currency")
    if isinstance(currency, float) or not currency:
        currency = currency_hint
    else:
        currency = str(currency)
    unit_raw = meta.get("unit")
    unit = _UNIT_FALLBACKS.get(str(unit_raw), str(unit_raw)) if unit_raw and not isinstance(unit_raw, float) else None
    health = tuple(_health_map().get(series_id, ()))

    loaded = LoadedSeries(
        series_id=series_id,
        values=values,
        name=str(meta.get("name") or series_id),
        provider=str(meta.get("provider") or "FDE"),
        frequency=freq,
        currency=currency,
        unit=unit,
        last_date=values.index[-1].date().isoformat(),
        health_warnings=health,
    )
    with _LOCK:
        _SERIES_CACHE[series_id] = (now, loaded)
    return loaded
