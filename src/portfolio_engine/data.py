"""Public access to the separate Financial Data Engine and its local database.

The imported functions retain the source package's parameters, return values,
warnings and errors. Synchronization returns a result for each attempted series.
"""

from dataclasses import dataclass
from datetime import date
from hashlib import sha256

import numpy as np
import pandas as pd

from financial_data import (
    ensure,
    get,
    get_prices,
    health,
    metadata,
    register_catalog,
    search,
    search_catalog,
    status,
    sync as refresh,
    sync_vintage,
)

__all__ = [
    "ensure",
    "get",
    "get_prices",
    "health",
    "metadata",
    "register_catalog",
    "search",
    "search_catalog",
    "status",
    "refresh",
    "sync_vintage",
]


@dataclass
class MarketInputs:
    """One locally frozen panel and the source contract used to read it."""

    levels: pd.DataFrame
    series: dict
    fields: dict[str, str]
    calendar_verified: bool = False

    def window(self, start, end):
        levels = self.levels.loc[start:end]
        if levels.empty:
            raise ValueError(f"No matching sessions in {start} to {end}")
        return levels

    def provenance(self, start, end, *, history_start=None):
        levels = self.window(start, end)
        history = levels if history_start in (None, start) else self.window(history_start, end)
        digest = sha256(repr(list(self.fields.items())).encode())
        digest.update(pd.util.hash_pandas_object(history, index=True).to_numpy().tobytes())
        digest.update(str(levels.index[0].date()).encode())
        return {"series": self.series, "price_fields": self.fields,
                "index_proxy": any(info.get("value_kind") == "index level"
                                   for info in self.series.values()),
                "input_hash_sha256": digest.hexdigest(),
                "coverage": {"first": levels.index[0].date().isoformat(),
                             "last": levels.index[-1].date().isoformat(),
                             "sessions": len(levels),
                             "history_first": history.index[0].date().isoformat(),
                             "calendar": ("matches supplied sessions" if self.calendar_verified
                                          else "common observed sessions; completeness unverified")}}

    def read(self, start, end, expected_sessions=None):
        ids = [name for name, field in self.fields.items() if field == "value"]
        frames = [get(ids, start=start, end=end)] if ids else []
        for name, field in self.fields.items():
            if field == "value":
                continue
            prices = get_prices(name, start=start, end=end)
            if field not in prices:
                raise ValueError(f"Qualified price field {field!r} is missing for {name}")
            frames.append(prices[field].rename(name))
        levels = pd.concat(frames, axis=1).loc[:, list(self.fields)].sort_index()
        validate_levels(levels)
        calendar = session_calendar(expected_sessions, start, end)
        if calendar is not None and not levels.index.equals(calendar):
            raise ValueError(f"Prices do not match the expected sessions in {start} to {end}")
        return MarketInputs(levels, self.series, self.fields, calendar is not None)


def session_calendar(expected_sessions, start, end):
    if expected_sessions is None:
        return None
    calendar = pd.DatetimeIndex(expected_sessions)
    if not _session_index(calendar):
        raise ValueError("Expected sessions must be ordered, distinct dates without time or timezone")
    return calendar[(calendar >= pd.Timestamp(start)) & (calendar <= pd.Timestamp(end))]


def _session_index(index):
    return (isinstance(index, pd.DatetimeIndex) and index.tz is None and not index.hasnans
            and index.is_unique and index.is_monotonic_increasing and index.equals(index.normalize()))


def validate_levels(levels):
    if levels.empty or not levels.columns.is_unique or not _session_index(levels.index):
        raise ValueError("Prices require nonempty data, distinct assets and ordered, distinct session dates")
    if (not all(pd.api.types.is_numeric_dtype(dtype) for dtype in levels.dtypes)
            or not np.isfinite(levels.to_numpy(dtype=float, na_value=np.nan)).all()
            or (levels <= 0).any().any()):
        raise ValueError("Prices must be finite, positive and present on the same sessions")


def load_market_inputs(assets, start, end, currency, benchmark=None, allow_index_proxy=False,
                       expected_sessions=None):
    """Read explicitly qualified fields. Never substitute a raw closing price."""
    if not assets or not currency or date.fromisoformat(start) > date.fromisoformat(end):
        raise ValueError("An asset universe, currency and ordered dates are required")
    ids = list(dict.fromkeys([*assets, *([benchmark] if benchmark else [])]))
    series = {name: metadata(name) for name in ids}
    fields = {}
    total_return = {"total return", "net total return", "gross total return"}
    for name, info in series.items():
        if info.get("currency") != currency:
            raise ValueError(f"Currency missing or different for {name}")
        if info.get("frequency") != "D":
            raise ValueError(f"Daily frequency not verified for {name}")
        details = info.get("metadata") or {}
        if info.get("value_kind") == "index level":
            if (info.get("adjustment") or "").strip().lower() not in total_return:
                raise ValueError(f"Total-return index convention not verified for {name}")
            if not allow_index_proxy:
                raise ValueError(f"{name} is an index; enable index proxy explicitly")
            fields[name] = "close" if info.get("kind") == "market" else "value"
        elif info.get("kind") == "market":
            if details.get("adjusted_close") in total_return | {"split and dividend adjusted"}:
                fields[name] = "adjusted_close"
            elif info.get("provider") != "yahoo" and details.get("close") in total_return:
                fields[name] = "close"
            else:
                raise ValueError(f"Total-return price field not verified for {name}")
        else:
            raise ValueError(f"{name} is not a market price or a documented index level")
    report = health()
    for name, info in series.items():
        rows = report.loc[report["series_id"] == name]
        if len(rows) != 1:
            raise ValueError(f"Data quality status unavailable for {name}")
        row = rows.iloc[0]
        info["data_quality"] = {"issues": row["issues"], "stale": bool(row["stale"]),
                                "last_sync_status": row["last_sync_status"]}
        notes = [note for note in (row["issues"], (info.get("metadata") or {}).get("quality"))
                 if isinstance(note, str) and note.strip()]
        if notes:
            info["data_quality"]["warning"] = f"{name}: {'; '.join(notes)}"
    return MarketInputs(pd.DataFrame(), series, fields).read(start, end, expected_sessions)
