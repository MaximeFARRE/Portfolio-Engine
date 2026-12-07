"""Public access to the separate Financial Data Engine and its local database.

The imported functions retain the source package's parameters, return values,
warnings and errors. Synchronization returns a result for each attempted series.
"""

from dataclasses import dataclass
from datetime import date
from hashlib import sha256
import re
import unicodedata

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
    "is_selectable_asset",
    "metadata",
    "register_catalog",
    "search",
    "search_catalog",
    "search_series",
    "status",
    "refresh",
    "refresh_all",
    "sync_vintage",
    "inspect_market",
]


_FX_RATES: dict[tuple[str, str], tuple[str, str, float]] = {
    ("USD", "EUR"): ("FRANKFURTER_ECB_EURUSD_D", "div", 1.0),
    ("EUR", "USD"): ("FRANKFURTER_ECB_EURUSD_D", "mul", 1.0),
    ("GBP", "EUR"): ("FRANKFURTER_ECB_EURGBP_D", "div", 1.0),
    ("GBp", "EUR"): ("FRANKFURTER_ECB_EURGBP_D", "div", 100.0),
    ("EUR", "GBP"): ("FRANKFURTER_ECB_EURGBP_D", "mul", 1.0),
}
_PROXY_VALUE_KINDS = {
    "index level",
    "compounded overnight index",
    "reconstructed euro fund index level",
    "gold reference price",
}
_FUND_NAV_VALUE_KINDS = {"adjusted fund NAV level"}


def _fx_spec(source_currency, target_currency):
    """Return (fx_series_id, op, divisor) when a documented daily ECB FX rate exists."""
    if not source_currency or source_currency == target_currency:
        return None
    spec = _FX_RATES.get((source_currency, target_currency))
    if spec is None:
        return None
    try:
        fx_info = metadata(spec[0])
    except KeyError:
        return None
    if fx_info.get("frequency") != "D":
        return None
    return spec


@dataclass
class MarketInputs:
    """One locally frozen panel and the source contract used to read it."""

    levels: pd.DataFrame
    series: dict
    fields: dict[str, str]
    calendar_verified: bool = False
    calendar_policy: str = "strict"
    calendar_exclusions: dict | None = None
    fx: dict[str, tuple[str, str, float]] | None = None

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
        info = {"series": self.series, "price_fields": self.fields,
                "index_proxy": any(item.get("value_kind") in _PROXY_VALUE_KINDS
                                   for item in self.series.values()),
                "input_hash_sha256": digest.hexdigest(),
                "coverage": {"first": levels.index[0].date().isoformat(),
                             "last": levels.index[-1].date().isoformat(),
                             "sessions": len(levels),
                             "history_first": history.index[0].date().isoformat(),
                             "calendar": ("matches supplied sessions" if self.calendar_verified
                                          else "common observed sessions; completeness unverified"),
                             "calendar_policy": self.calendar_policy,
                             "calendar_exclusions": self.calendar_exclusions}}
        if self.fx:
            info["fx_conversions"] = {
                name: {"series_id": fx_id, "op": op, "divisor": divisor}
                for name, (fx_id, op, divisor) in self.fx.items()
            }
        return info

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
        if self.fx:
            fx_cache = {}
            for fx_id, _, _ in self.fx.values():
                if fx_id not in fx_cache:
                    rate = get(fx_id, start=start, end=end).rename(fx_id)
                    if rate.isna().any() or (rate <= 0).any():
                        raise ValueError(f"FX rate {fx_id} must be finite and positive")
                    fx_cache[fx_id] = rate
            converted = []
            for frame in frames:
                name = frame.name
                if name in self.fx:
                    fx_id, op, divisor = self.fx[name]
                    if self.calendar_policy == "intersection":
                        if frame.isna().any():
                            raise ValueError("Observed price values must not be missing")
                        common = frame.index.intersection(fx_cache[fx_id].index)
                        raw, fx_val = frame.loc[common], fx_cache[fx_id].loc[common]
                    else:
                        raw, fx_val = frame, fx_cache[fx_id].reindex(frame.index)
                    series = ((raw / divisor) / fx_val) if op == "div" else ((raw / divisor) * fx_val)
                    converted.append(series.rename(name))
                else:
                    converted.append(frame)
            frames = converted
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
                            self.calendar_policy, exclusions, self.fx)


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
    source_currency = info.get("currency")
    if source_currency != currency and _fx_spec(source_currency, currency) is None:
        raise ValueError(f"Currency missing or different for {name}")
    if info.get("frequency") != "D":
        raise ValueError(f"Daily frequency not verified for {name}")
    details = info.get("metadata") or {}
    value_kind = info.get("value_kind")
    if value_kind in _FUND_NAV_VALUE_KINDS:
        return "value"
    if value_kind == "index level":
        adj = (info.get("adjustment") or "").strip().lower()
        if adj not in total_return and not any(adj.startswith(f"{prefix},") for prefix in total_return):
            raise ValueError(f"Total-return index convention not verified for {name}")
        if not allow_index_proxy:
            raise ValueError(f"{name} is an index; enable index proxy explicitly")
        return "close" if info.get("kind") == "market" else "value"
    if value_kind in _PROXY_VALUE_KINDS:
        if not allow_index_proxy:
            raise ValueError(f"{name} is a reference proxy; enable index proxy explicitly")
        return "value"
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


_SEARCH_ALIASES: dict[str, tuple[str, ...]] = {
    "sp500": ("sp 500", "sp500", "spy"),
    "nasdaq": ("nasdaq", "qqq"),
    "or": ("gold", "gld", "iau", "sgld"),
    "gold": ("gold", "gld", "iau", "sgld"),
    "obligation": ("bond", "treasury", "govt"),
    "obligations": ("bond", "treasury", "govt"),
    "monde": ("world", "acwi", "global"),
    "emergent": ("emerging",),
    "emergents": ("emerging",),
    "immobilier": ("real estate",),
    "cash": ("overnight", "0 3 month", "0 1 year", "xeon", "sgov"),
    "tresorerie": ("overnight", "0 3 month", "0 1 year", "xeon", "sgov"),
    "tech": ("technology", "qqq"),
    "technologie": ("technology", "qqq"),
}


def _normalize_text(value: object) -> str:
    if not isinstance(value, str):
        return ""
    text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii").lower()
    text = text.replace("&", "")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def is_selectable_asset(row, *, allow_index_proxy: bool = False) -> bool:
    """Return True only when a catalog series passes the engine's market qualification rules."""
    currency = row.get("currency")
    if not isinstance(currency, str) or not currency.strip():
        return False
    try:
        _market_field(str(row.get("series_id") or ""), row, currency, allow_index_proxy)
    except ValueError:
        return False
    return True


def _match_rank(norm_query: str, compact_query: str, tokens: list[str], name: str, series_id: str) -> int | None:
    norm_name = _normalize_text(name)
    norm_id = _normalize_text(series_id)
    compact_name = norm_name.replace(" ", "")
    compact_id = norm_id.replace(" ", "")
    haystack = f"{norm_name} {norm_id}"
    compact_haystack = f"{compact_name} {compact_id}"

    for token in tokens:
        variants = _SEARCH_ALIASES.get(token)
        if variants is not None:
            if not any(v in haystack or v.replace(" ", "") in compact_haystack for v in variants):
                return None
        elif token not in haystack and (len(token) < 3 or token not in compact_haystack):
            return None

    if norm_query in (norm_name, norm_id) or (len(compact_query) >= 3 and compact_query in (compact_name, compact_id)):
        return 0
    if norm_name.startswith(norm_query) or (len(compact_query) >= 3 and compact_name.startswith(compact_query)):
        return 1
    if norm_query in norm_name or (len(compact_query) >= 3 and compact_query in compact_name):
        return 2
    name_words = set(norm_name.split())
    if all(
        any(v in norm_name or v.replace(" ", "") in compact_name for v in _SEARCH_ALIASES[t])
        if t in _SEARCH_ALIASES
        else (t in name_words or t in norm_name or (len(t) >= 3 and t in compact_name))
        for t in tokens
    ):
        return 3
    return 4


def search_series(query: str = "", *, assets_only: bool = False,
                  allow_index_proxy: bool = False) -> pd.DataFrame:
    """Search catalog series by human name, identifier, or common aliases, ranked by relevance."""
    catalog = search("")
    if assets_only and not catalog.empty:
        mask = catalog.apply(lambda row: is_selectable_asset(row, allow_index_proxy=allow_index_proxy), axis=1)
        catalog = catalog.loc[mask]

    norm_query = _normalize_text(query)
    if not norm_query or catalog.empty:
        if assets_only and not catalog.empty:
            return catalog.assign(_sort=catalog["name"].fillna("").str.lower()).sort_values(
                ["_sort", "series_id"]
            ).drop(columns=["_sort"])
        return catalog

    compact_query = norm_query.replace(" ", "")
    tokens = norm_query.split()
    if compact_query in _SEARCH_ALIASES:
        tokens = [compact_query]

    scored: list[tuple[int, str, str, int]] = []
    for pos, (_, row) in enumerate(catalog.iterrows()):
        rank = _match_rank(norm_query, compact_query, tokens, row.get("name", ""), row.get("series_id", ""))
        if rank is not None:
            scored.append((rank, str(row.get("name") or "").lower(), str(row.get("series_id") or ""), pos))

    scored.sort(key=lambda item: (item[0], item[1], item[2]))
    return catalog.iloc[[item[3] for item in scored]]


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
    fx = {}
    for name, info in series.items():
        spec = _fx_spec(info.get("currency"), currency)
        if spec is not None:
            fx[name] = spec
    report = health()
    for name, info in series.items():
        rows = report.loc[report["series_id"] == name]
        if len(rows) != 1:
            raise ValueError(f"Data quality status unavailable for {name}")
        row = rows.iloc[0]
        issues = None if pd.isna(row["issues"]) else row["issues"]
        sync_status = None if pd.isna(row["last_sync_status"]) else row["last_sync_status"]
        info["data_quality"] = {"issues": issues, "stale": bool(row["stale"]),
                                "last_sync_status": sync_status}
        notes = [note for note in (row["issues"], (info.get("metadata") or {}).get("quality"))
                 if isinstance(note, str) and note.strip()]
        if notes:
            info["data_quality"]["warning"] = f"{name}: {'; '.join(notes)}"
    return MarketInputs(pd.DataFrame(), series, fields, calendar_policy=calendar_policy,
                        fx=fx or None).read(start, end, expected_sessions)


def refresh_all(*, due_only: bool = False) -> dict:
    """Delegate a full or due-only synchronization to Financial Data Engine and summarize results."""
    results = refresh(due_only=due_only)
    succeeded = 0
    failed = 0
    rows_new = 0
    errors: list[dict[str, str]] = []
    for item in results:
        if item.get("status") == "success":
            succeeded += 1
            rows_new += int(item.get("rows_new") or 0)
        else:
            failed += 1
            errors.append({
                "series_id": str(item.get("series_id") or ""),
                "error": str(item.get("error") or "Unknown sync error"),
            })
    return {
        "due_only": due_only,
        "total": len(results),
        "succeeded": succeeded,
        "failed": failed,
        "rows_new": rows_new,
        "errors": errors,
    }
