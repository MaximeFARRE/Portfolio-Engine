"""Convert supplied FactSet Price History exports to isolated research snapshots.

Run with Python and openpyxl installed, supplying a directory of original XLSX
files and an empty output directory. No production market data is overwritten.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from collections.abc import Iterable
from datetime import date, datetime
from pathlib import Path
from typing import Any

FILES = {
    "PriceHistory.xlsx": ("MS139003", "msci_world_x2", "USD"),
    "PriceHistory_nasdaq.xlsx": ("LQQ-FR", "nasdaq_x2_etf", "EUR"),
    "PriceHistory_sp500.xlsx": ("DBPG-DE", "sp500_x2_etf", "EUR"),
}


def normalize_rows(
    rows: Iterable[tuple[Any, ...]], expected_symbol: str
) -> list[dict[str, Any]]:
    """Preserve supplied fields and flag weekends without asserting tradability."""
    iterator = iter(rows)
    title = next(iterator, ())
    if not title or title[0] != f"Price History: {expected_symbol}":
        raise ValueError(f"unexpected FactSet instrument header for {expected_symbol}")
    next(iterator, ())
    headers = next(iterator, ())
    if not headers or headers[0] != "Date":
        raise ValueError("missing Price History column headers")
    columns = {str(name): i for i, name in enumerate(headers) if name}
    total = next(
        (
            name
            for name in ("Total Return (Gross, Unhedged)", "Total Return (Gross)")
            if name in columns
        ),
        None,
    )
    if total is None:
        raise ValueError("missing gross total return column")
    fields = {
        "price": "Price",
        "open": "Open",
        "high": "High",
        "low": "Low",
        "volume": "CVol",
        "nav": "NAV",
        "total_return_gross": total,
    }
    result: list[dict[str, Any]] = []
    seen: set[date] = set()
    for row in iterator:
        if not row or row[0] is None:
            continue
        if not isinstance(row[0], (datetime, date)):
            raise ValueError(f"invalid observation date: {row[0]!r}")
        day = row[0].date() if isinstance(row[0], datetime) else row[0]
        if day in seen:
            raise ValueError(f"duplicate observation date: {day}")
        seen.add(day)
        record: dict[str, Any] = {
            "date": day.isoformat(),
            "weekend": day.weekday() >= 5,
        }
        for key, header in fields.items():
            index = columns.get(header)
            value = row[index] if index is not None and index < len(row) else None
            if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                raise ValueError(f"invalid {header} on {day}: {value!r}")
            if value is not None and key != "volume" and value <= 0:
                raise ValueError(f"nonpositive {header} on {day}")
            if value is not None and key == "volume" and value < 0:
                raise ValueError(f"negative volume on {day}")
            record[key] = value
        result.append(record)
    if not result:
        raise ValueError(f"no observations for {expected_symbol}")
    return sorted(result, key=lambda item: item["date"])


def convert(source: Path, destination: Path) -> None:
    from openpyxl import load_workbook

    if destination.exists() and any(destination.iterdir()):
        raise FileExistsError(f"destination must be empty: {destination}")
    for name in FILES:
        if not (source / name).is_file():
            raise FileNotFoundError(source / name)
    destination.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = {"source": "FactSet supplied exports", "series": []}
    for name, (symbol, label, currency) in FILES.items():
        path = source / name
        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            records = normalize_rows(
                workbook["Price History"].iter_rows(values_only=True), symbol
            )
        finally:
            workbook.close()
        target = destination / f"{label}.csv"
        if target.exists():
            raise FileExistsError(f"refusing to overwrite {target}")
        with target.open("x", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(records)
        manifest["series"].append(
            {
                "file": target.name,
                "source_file": name,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "factset_symbol": symbol,
                "description": label,
                "currency": currency,
                "currency_evidence": "user-provided"
                if symbol == "MS139003"
                else "issuer listing",
                "identity_evidence": "user-provided"
                if symbol == "MS139003"
                else "FactSet ticker",
                "rows": len(records),
                "first_date": records[0]["date"],
                "last_date": records[-1]["date"],
                "weekend_rows": sum(bool(row["weekend"]) for row in records),
                "price_basis": "FactSet Price; split adjustment unverified",
                "return_basis": "FactSet Gross Total Return; unhedged where stated",
                "warning": (
                    "Weekends and possible holidays retained; no exchange calendar or "
                    "intraday availability verified. Not validated execution prices."
                ),
            }
        )
    with (destination / "manifest.json").open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, indent=2, ensure_ascii=False)
        stream.write("\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    convert(args.source, args.destination)


if __name__ == "__main__":
    main()
