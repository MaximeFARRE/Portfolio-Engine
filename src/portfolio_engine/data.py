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
    "inspect_market",
]


@dataclass
class MarketInputs:
    """One locally frozen panel and the source contract used to read it."""

    levels: pd.DataFrame
    series: dict
    fields: dict[str, str]
    calendar_verified: bool = False
    calendar_policy: str = "strict"
    calendar_exclusions: dict | None = None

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
                                          else "common observed sessions; completeness unverified"),
                             "calendar_policy": self.calendar_policy,
                             "calendar_exclusions": self.calendar_exclusions}}

    def read(self, start, end, expected_sessions=None):
        ids = [name for name, field in self.fields.items() if field == "value"]
        frames = [get(name, start=start, end=end).rename(name) for name in ids]
        for name, field in self.fields.items():
            if field == "value":
                continue
            prices = get_prices(name, start=start, end=end)
            if field not in prices:
                raise ValueError(f"Qualified price field {field!r} is missing for {name}")
            frames.append(prices[field].rename(name))
        levels = pd.concat(frames, axis=1).loc[:, list(self.fields)].sort_index()
        exclusions = None
        if self.calendar_policy == "intersection":
            # Missing source observations and invalid observed values are distinct:
            # only the former may be removed by the explicit calendar policy.
            for frame in frames:
                if frame.isna().any():
                    raise ValueError("Observed price values must not be missing")
            missing = levels.isna()
            exclusions = {name: [day.date().isoformat() for day in levels.index[missing[name]]]
                          for name in levels.columns}
            levels = levels.loc[~missing.any(axis=1)]
        validate_levels(levels)
        calendar = session_calendar(expected_sessions, start, end)
        if calendar is not None and not levels.index.equals(calendar):
            raise ValueError(f"Prices do not match the expected sessions in {start} to {end}")
        return MarketInputs(levels, self.series, self.fields, calendar is not None,
                            self.calendar_policy, exclusions)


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


def _market_field(name, info, currency, allow_index_proxy):
    """Qualify the exact field used by both inspection and simulation."""
    total_return = {"total return", "net total return", "gross total return"}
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
        return "close" if info.get("kind") == "market" else "value"
    if info.get("kind") == "market":
        if details.get("adjusted_close") in total_return | {"split and dividend adjusted"}:
            return "adjusted_close"
        if info.get("provider") != "yahoo" and details.get("close") in total_return:
            return "close"
        raise ValueError(f"Total-return price field not verified for {name}")
    raise ValueError(f"{name} is not a market price or a documented index level")


def inspect_market(assets, currency, *, allow_index_proxy=False):
    """Inspect metadata and recorded coverage, without reading market values."""
    if not assets or len(set(assets)) != len(assets) or not currency:
        raise ValueError("Distinct assets and a currency are required")
    report = health().set_index("series_id")
    output = []
    for name in assets:
        try:
            info = metadata(name)
        except KeyError as exc:
            output.append({"series_id": name, "metadata_compatible": False, "reason": str(exc)})
            continue
        field, reason = None, None
        try:
            field = _market_field(name, info, currency, allow_index_proxy)
        except ValueError as exc:
            reason = str(exc)
        rows = report.loc[[name]] if name in report.index else report.iloc[0:0]
        if len(rows) != 1:
            reason = reason or f"Data quality status unavailable for {name}"
            status = None
        else:
            row = rows.iloc[0]
            def clean(key, row=row):
                value = row.get(key)
                if value is None or pd.isna(value):
                    return None
                if hasattr(value, "isoformat"):
                    return value.isoformat()
                return value.item() if isinstance(value, np.generic) else value
            status = {key: clean(key) for key in ("first_data_date", "last_data_date", "observations",
                                                   "last_sync_status", "stale", "issues")}
        output.append({"series_id": name, "metadata_compatible": reason is None, "reason": reason,
                       "provider": info.get("provider"), "currency": info.get("currency"),
                       "frequency": info.get("frequency"), "value_kind": info.get("value_kind"),
                       "adjustment": info.get("adjustment"), "field": field,
                       "quality_note": (info.get("metadata") or {}).get("quality"), "coverage": status})
    return {"items": output, "note": "Metadata qualification only; observed coverage and calendars are not verified. Quality and coverage describe the full stored history."}


def load_market_inputs(assets, start, end, currency, benchmark=None, allow_index_proxy=False,
                       expected_sessions=None, calendar_policy="strict"):
    """Read explicitly qualified fields. Never substitute a raw closing price."""
    if calendar_policy not in {"strict", "intersection"}:
        raise ValueError("Unknown calendar policy")
    if not assets or not currency or date.fromisoformat(start) > date.fromisoformat(end):
        raise ValueError("An asset universe, currency and ordered dates are required")
    ids = list(dict.fromkeys([*assets, *([benchmark] if benchmark else [])]))
    series = {name: metadata(name) for name in ids}
    fields = {name: _market_field(name, info, currency, allow_index_proxy) for name, info in series.items()}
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
    return MarketInputs(pd.DataFrame(), series, fields, calendar_policy=calendar_policy).read(start, end, expected_sessions)
