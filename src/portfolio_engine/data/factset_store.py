"""Isolated FactSet snapshot storage and explicitly qualified research inputs."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd


def import_snapshot(conn: duckdb.DuckDBPyConnection, directory: Path) -> dict[str, int]:
    """Import a normalized snapshot transactionally without replacing existing data."""
    manifest_path = directory / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    items = manifest["series"]
    if len(items) != 3 or len({item["factset_symbol"] for item in items}) != 3:
        raise ValueError("expected three distinct FactSet series")
    frames = []
    digest = hashlib.sha256(manifest_path.read_bytes())
    for item in items:
        name = Path(item["file"])
        if name.name != str(name):
            raise ValueError("invalid snapshot file name")
        source = directory.parent / "raw" / item["source_file"]
        if hashlib.sha256(source.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError(f"source checksum mismatch: {source.name}")
        digest.update((directory / name).read_bytes())
        frame = pd.read_csv(directory / name, parse_dates=["date"])
        if len(frame) != item["rows"] or frame["date"].duplicated().any():
            raise ValueError(f"invalid row count or duplicate dates: {name}")
        if (
            frame["date"].isna().any()
            or frame["total_return_gross"].isna().any()
            or not frame["weekend"].isin([True, False]).all()
            or not frame["weekend"].eq(frame["date"].dt.dayofweek >= 5).all()
        ):
            raise ValueError(f"missing date or gross total-return level: {name}")
        for column in (
            "price",
            "open",
            "high",
            "low",
            "nav",
            "total_return_gross",
            "volume",
        ):
            values = frame[column].dropna()
            if not np.isfinite(values).all() or (values < 0).any():
                raise ValueError(f"invalid {column}: {name}")
            if column != "volume" and (values == 0).any():
                raise ValueError(f"nonpositive {column}: {name}")
        frame.insert(0, "symbol", item["factset_symbol"])
        frames.append(frame)
    combined = pd.concat(frames, ignore_index=True)
    checksum = digest.hexdigest()
    counts = {item["factset_symbol"]: item["rows"] for item in items}
    conn.execute("BEGIN TRANSACTION")
    try:
        conn.execute("""CREATE TABLE IF NOT EXISTS factset_snapshots (
            snapshot_id VARCHAR PRIMARY KEY, manifest_json VARCHAR NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS factset_history (
            snapshot_id VARCHAR NOT NULL, symbol VARCHAR NOT NULL,
            observation_date DATE NOT NULL,
            weekend BOOLEAN NOT NULL, price DOUBLE, open DOUBLE,
            high DOUBLE, low DOUBLE,
            volume DOUBLE, nav DOUBLE, total_return_gross DOUBLE NOT NULL,
            PRIMARY KEY(snapshot_id, symbol, observation_date)
        )""")
        existing = conn.execute(
            "SELECT 1 FROM factset_snapshots WHERE snapshot_id = ?", [checksum]
        ).fetchone()
        if existing:
            conn.execute("ROLLBACK")
            return counts
        conn.register("factset_import_frame", combined)
        conn.execute(
            "INSERT INTO factset_snapshots VALUES (?, ?)",
            [checksum, json.dumps(manifest)],
        )
        conn.execute(
            """INSERT INTO factset_history
            SELECT ?, symbol, date, weekend, price, open, high, low, volume, nav,
                   total_return_gross FROM factset_import_frame""",
            [checksum],
        )
        conn.unregister("factset_import_frame")
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return counts


def research_prices(
    conn: duckdb.DuckDBPyConnection,
    symbols: list[str],
    start: str,
    end: str,
    *,
    snapshot_id: str,
    allow_index_proxy: bool = False,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return same-currency price proxies and gross-return levels, without filling.

    ETF rows require positive volume and exclude weekends. This is a conservative
    proxy for trading sessions, not a verified exchange calendar. The World index
    is not tradable and requires explicit opt-in to use its level as a price proxy.
    """
    if not symbols or len(set(symbols)) != len(symbols):
        raise ValueError("symbols must be nonempty and unique")
    row = conn.execute(
        "SELECT manifest_json FROM factset_snapshots WHERE snapshot_id = ?",
        [snapshot_id],
    ).fetchone()
    if not row:
        raise ValueError("unknown FactSet snapshot")
    manifest: dict[str, Any] = json.loads(row[0])
    metadata = {item["factset_symbol"]: item for item in manifest["series"]}
    if any(symbol not in metadata for symbol in symbols):
        raise ValueError("unknown FactSet symbol")
    if len({metadata[symbol]["currency"] for symbol in symbols}) != 1:
        raise ValueError("mixed currencies require explicit FX conversion")
    prices, returns = {}, {}
    for symbol in symbols:
        index_proxy = symbol == "MS139003"
        if index_proxy and not allow_index_proxy:
            raise ValueError("World index is not tradable; allow_index_proxy required")
        rows = conn.execute(
            """SELECT observation_date, weekend, price, volume,
            total_return_gross FROM factset_history WHERE snapshot_id = ? AND symbol = ?
            AND observation_date >= ? AND observation_date < ?
            ORDER BY observation_date""",
            [snapshot_id, symbol, start, end],
        ).df()
        if index_proxy:
            rows = rows.loc[~rows["weekend"]].copy()
            rows["price"] = rows["total_return_gross"]
        else:
            rows = rows.loc[
                (~rows["weekend"]) & (rows["volume"] > 0) & rows["price"].notna()
            ].copy()
        if len(rows) < 2:
            raise ValueError(f"insufficient qualified observations: {symbol}")
        rows = rows.set_index("observation_date")
        prices[symbol], returns[symbol] = rows["price"], rows["total_return_gross"]
    market = pd.DataFrame(prices).dropna()
    total_return = pd.DataFrame(returns).reindex(market.index).dropna()
    market = market.reindex(total_return.index)
    if len(market) < 2:
        raise ValueError("insufficient common observations")
    return market, total_return


FACTSET_SYMBOLS = frozenset({"LQQ-FR", "DBPG-DE", "MS139003"})


def load_factset_universe(
    conn: duckdb.DuckDBPyConnection, symbols: list[str], start: str, end: str
) -> tuple[pd.DataFrame, pd.DataFrame, str, str]:
    """Load the only available frozen snapshot with explicit proxy conventions."""
    selected = set(symbols) & FACTSET_SYMBOLS
    if not selected:
        raise ValueError("no FactSet symbols requested")
    if selected != set(symbols):
        raise ValueError(
            "FactSet and other providers cannot be mixed without currency verification"
        )
    try:
        snapshots = conn.execute("SELECT snapshot_id FROM factset_snapshots").fetchall()
    except duckdb.CatalogException as exc:
        raise ValueError("FactSet snapshot is not imported in this database") from exc
    if len(snapshots) != 1:
        raise ValueError(
            "FactSet requires exactly one snapshot; select a snapshot first"
        )
    snapshot = snapshots[0][0]
    prices, total = research_prices(
        conn, symbols, start, end, snapshot_id=snapshot, allow_index_proxy=True
    )
    currency = "USD" if "MS139003" in selected else "EUR"
    return prices, total, currency, snapshot
