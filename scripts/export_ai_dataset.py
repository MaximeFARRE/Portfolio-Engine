#!/usr/bin/env python3
"""Export public research data from Portfolio Engine as one AI-friendly JSONL.gz."""
from __future__ import annotations

import argparse
import gzip
import io
import json
import shutil
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import TextIO

import duckdb

TABLES: dict[str, tuple[str, tuple[str, ...]]] = {
    "instruments": (
        "symbol",
        ("symbol", "name", "asset_class", "currency", "exchange", "isin"),
    ),
    "market_bars": (
        "symbol, timestamp",
        ("symbol", "timestamp", "open", "high", "low", "close", "volume", "provider"),
    ),
    "corporate_actions": (
        "symbol, timestamp, action_type",
        ("symbol", "timestamp", "action_type", "value", "provider"),
    ),
    "corporate_actions_sync": (
        "symbol",
        ("symbol", "history_start", "last_synced_date"),
    ),
    "macro_series": (
        "series_id, observation_date",
        ("series_id", "observation_date", "publication_date", "value", "provider"),
    ),
    "market_feature_values": (
        "feature_key, observation_date, calculation_version",
        (
            "feature_key", "observation_date", "available_at", "value", "unit",
            "source_series", "calculation_version", "computed_at",
        ),
    ),
}
def _table_exists(
    connection: duckdb.DuckDBPyConnection, source: str, table: str
) -> bool:
    return bool(
        connection.execute(
            "SELECT COUNT(*) FROM information_schema.tables "
            "WHERE table_catalog = ? AND table_name = ?",
            [source, table],
        ).fetchone()[0]
    )
def _json_query(table: str, columns: tuple[str, ...], source_label: str) -> str:
    fields = ", ".join(f'"{column}" := "{column}"' for column in columns)
    return (
        "SELECT to_json(struct_pack("
        f"record_type := '{table}', source_database := '{source_label}', {fields}"
        f")) AS record_json FROM {source_label}.{table}"
    )
def _write_query(
    output: TextIO, connection: duckdb.DuckDBPyConnection, query: str
) -> int:
    cursor = connection.execute(query)
    count = 0
    while rows := cursor.fetchmany(10_000):
        output.writelines(f"{row[0]}\n" for row in rows)
        count += len(rows)
    return count
def _secondary_query(table: str, key: str, columns: tuple[str, ...]) -> str:
    primary_keys = " AND ".join(
        f'p."{part.strip()}" = s."{part.strip()}"' for part in key.split(",")
    )
    fields = ", ".join(f'"{column}" := s."{column}"' for column in columns)
    return (
        "SELECT to_json(struct_pack("
        f"record_type := '{table}', source_database := 'historical_snapshot', {fields}"
        ")) AS record_json FROM historical."
        f"{table} s WHERE NOT EXISTS (SELECT 1 FROM live.{table} p "
        f"WHERE {primary_keys})"
    )
def _snapshot_live_database(source: Path, target: Path) -> Path:
    snapshot = target / "live.duckdb"
    shutil.copy2(source, snapshot)
    wal = source.with_suffix(source.suffix + ".wal")
    if wal.exists():
        shutil.copy2(wal, snapshot.with_suffix(snapshot.suffix + ".wal"))
    return snapshot
def export_ai_dataset(
    live_db: Path, historical_db: Path, output: Path
) -> dict[str, int]:
    """Merge live and historical public research tables into one JSONL gzip file."""
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="portfolio_engine_export_") as temp_dir:
        snapshot = _snapshot_live_database(live_db, Path(temp_dir))
        connection = duckdb.connect(str(snapshot), read_only=False)
        connection.execute(
            f"ATTACH '{historical_db.as_posix()}' AS historical (READ_ONLY)"
        )
        counts: dict[str, int] = {}
        with output.open("wb") as raw, gzip.GzipFile(
            fileobj=raw, mode="wb", mtime=0
        ) as zipped:
            with io.TextIOWrapper(zipped, encoding="utf-8") as text:
                manifest = {
                    "record_type": "manifest",
                    "format": "portfolio-engine-ai-jsonl-v1",
                    "generated_at": datetime.now(UTC).isoformat(),
                    "primary_source": "live_snapshot",
                    "secondary_source": "historical_snapshot",
                    "deduplication": "primary source wins on each table primary key",
                    "tables": list(TABLES),
                    "schemas": {
                        table: columns for table, (_, columns) in TABLES.items()
                    },
                }
                text.write(json.dumps(manifest, separators=(",", ":")) + "\n")
                for table, (key, columns) in TABLES.items():
                    live_exists = _table_exists(connection, "live", table)
                    historical_exists = _table_exists(connection, "historical", table)
                    total = 0
                    if live_exists:
                        total += _write_query(
                            text, connection, _json_query(table, columns, "live")
                        )
                    if historical_exists:
                        query = (
                            _secondary_query(table, key, columns)
                            if live_exists
                            else _json_query(table, columns, "historical")
                        )
                        total += _write_query(text, connection, query)
                    counts[table] = total
        connection.close()
    return counts
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    live_default = Path("data/portfolio_engine.duckdb")
    historical_default = Path("data/portfolio_engine-8001.duckdb")
    output_default = Path("data/exports/portfolio_engine_ai_export.jsonl.gz")
    parser.add_argument("--live-db", type=Path, default=live_default)
    parser.add_argument("--historical-db", type=Path, default=historical_default)
    parser.add_argument("--output", type=Path, default=output_default)
    args = parser.parse_args()
    counts = export_ai_dataset(args.live_db, args.historical_db, args.output)
    print(json.dumps({"output": str(args.output), "rows": counts}))
if __name__ == "__main__":
    main()
