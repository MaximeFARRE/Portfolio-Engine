"""Common market coverage detection and automatic chronological splits."""

from datetime import date, timedelta
from typing import Sequence

import pandas as pd

from portfolio_engine import data


def detect_currency(assets: Sequence[str], currency: str | None = None) -> str:
    """Return explicit currency or infer a single common currency from series metadata."""
    if not assets or len(set(assets)) != len(assets):
        raise ValueError("Distinct assets are required")
    if currency:
        return currency
    currencies = []
    for asset in assets:
        info = data.metadata(asset)
        cur = info.get("currency")
        if not cur:
            raise ValueError(f"Currency missing in metadata for {asset}")
        currencies.append(cur)
    unique = sorted(set(currencies))
    if len(unique) != 1:
        raise ValueError(f"Mixed currencies across selected assets ({', '.join(unique)}); specify currency explicitly")
    return unique[0]


def common_coverage(assets: Sequence[str], *, currency: str | None = None,
                    allow_index_proxy: bool = False) -> dict:
    """Determine the common available date range across selected assets."""
    resolved_currency = detect_currency(assets, currency)
    inspection = data.inspect_market(list(assets), resolved_currency, allow_index_proxy=allow_index_proxy)
    for item in inspection["items"]:
        coverage = item.get("coverage") or {}
        if not item["metadata_compatible"] or not coverage.get("first_data_date") or not coverage.get("last_data_date"):
            raise ValueError(
                f"Données indisponibles pour {item['series_id']}: {item.get('reason') or 'couverture inconnue'}"
            )
    first = max(item["coverage"]["first_data_date"][:10] for item in inspection["items"])
    last = min(item["coverage"]["last_data_date"][:10] for item in inspection["items"])
    if first >= last:
        raise ValueError("Aucune période commune disponible pour les actifs sélectionnés")
    return {"first": first, "last": last, "currency": resolved_currency, "assets": list(assets)}


def auto_train_test_split(first: str, last: str, *, train_ratio: float = 0.70) -> dict:
    """Split a calendar date range into strictly disjoint train and test windows."""
    if not 0.1 <= train_ratio <= 0.9:
        raise ValueError("train_ratio must be between 0.1 and 0.9")
    start_date = date.fromisoformat(first)
    end_date = date.fromisoformat(last)
    total_days = (end_date - start_date).days
    if total_days < 10:
        raise ValueError("Common history is too short to split into train and test periods")
    train_days = max(1, min(total_days - 2, int(round(total_days * train_ratio))))
    train_end = start_date + timedelta(days=train_days)
    test_start = train_end + timedelta(days=1)
    return {
        "train": [start_date.isoformat(), train_end.isoformat()],
        "test": [test_start.isoformat(), end_date.isoformat()],
        "train_ratio": float(train_ratio),
    }


def split_sessions_train_test(sessions: pd.DatetimeIndex, *, train_ratio: float = 0.70) -> dict:
    """Split ordered unique sessions into strictly disjoint train and test periods."""
    if not 0.1 <= train_ratio <= 0.9:
        raise ValueError("train_ratio must be between 0.1 and 0.9")
    dates = pd.DatetimeIndex(sessions)
    if dates.hasnans or not dates.is_unique or not dates.is_monotonic_increasing:
        raise ValueError("Sessions must be unique and increasing")
    if len(dates) < 6:
        raise ValueError("At least 6 common sessions are required to split into train and test")
    split_idx = max(4, min(len(dates) - 2, int(round(len(dates) * train_ratio))))
    train = dates[:split_idx]
    test = dates[split_idx:]
    return {
        "train": [train[0].date().isoformat(), train[-1].date().isoformat()],
        "test": [test[0].date().isoformat(), test[-1].date().isoformat()],
        "train_sessions": len(train),
        "test_sessions": len(test),
    }


def auto_walk_forward_windows(sessions: pd.DatetimeIndex, *, target_windows: int = 6,
                              min_windows: int = 3, max_windows: int = 8) -> list[dict]:
    """Compute non-overlapping chronological forward windows for read-only diagnostics.

    Each window keeps an expanding strictly-prior history prefix (for warmup) and
    evaluates the next disjoint forward segment with fresh cash.
    """
    if min_windows < 2 or max_windows < min_windows or not min_windows <= target_windows <= max_windows:
        raise ValueError("Invalid walk-forward window bounds")
    dates = pd.DatetimeIndex(sessions)
    if dates.hasnans or not dates.is_unique or not dates.is_monotonic_increasing:
        raise ValueError("Sessions must be unique and increasing")
    total = len(dates)
    min_test = 20
    min_prefix = 30
    if total < min_prefix + min_windows * min_test:
        raise ValueError(
            f"At least {min_prefix + min_windows * min_test} common sessions are required for automatic walk-forward"
        )
    initial = min(756, max(min_prefix, int(round(total * 0.40))))
    initial = min(initial, total - min_windows * min_test)
    remaining = total - initial

    if 4 <= remaining // 252 <= max_windows:
        test_size = 252
    elif 4 <= remaining // 126 <= max_windows:
        test_size = 126
    else:
        test_size = max(min_test, remaining // target_windows)
        if remaining // test_size > max_windows:
            test_size = remaining // max_windows

    windows = []
    pos = initial
    while pos + test_size <= total and len(windows) < max_windows:
        windows.append({
            "index": len(windows) + 1,
            "train": [dates[0].date().isoformat(), dates[pos - 1].date().isoformat()],
            "test": [dates[pos].date().isoformat(), dates[pos + test_size - 1].date().isoformat()],
            "sessions": test_size,
        })
        pos += test_size
    return windows
