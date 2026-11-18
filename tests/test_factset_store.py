from __future__ import annotations

import hashlib
import json
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from portfolio_engine.backtest import run_backtest
from portfolio_engine.core import Instrument
from portfolio_engine.data.factset_store import import_snapshot, research_prices
from portfolio_engine.portfolio import Allocation


@pytest.fixture
def snapshot(tmp_path: Path) -> Path:
    raw, normalized = tmp_path / "raw", tmp_path / "normalized"
    raw.mkdir()
    normalized.mkdir()
    items = []
    for symbol, currency in [
        ("LQQ-FR", "EUR"),
        ("DBPG-DE", "EUR"),
        ("MS139003", "USD"),
    ]:
        source = raw / f"{symbol}.xlsx"
        source.write_bytes(symbol.encode())
        csv_name = f"{symbol}.csv"
        world = symbol == "MS139003"
        pd.DataFrame(
            {
                "date": ["2024-01-05", "2024-01-06", "2024-01-08", "2024-01-09"],
                "weekend": [False, True, False, False],
                "price": [None, None, None, None]
                if world
                else [100.0, 100.0, 110.0, 121.0],
                "open": [None] * 4,
                "high": [None] * 4,
                "low": [None] * 4,
                "volume": [None] * 4 if world else [10.0, None, 11.0, 12.0],
                "nav": [None] * 4,
                "total_return_gross": [200.0, 200.0, 220.0, 242.0],
            }
        ).to_csv(normalized / csv_name, index=False)
        items.append(
            {
                "factset_symbol": symbol,
                "currency": currency,
                "file": csv_name,
                "source_file": source.name,
                "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                "rows": 4,
            }
        )
    (normalized / "manifest.json").write_text(json.dumps({"series": items}))
    return normalized


def test_snapshot_import_and_backtest(snapshot: Path) -> None:
    conn = duckdb.connect(":memory:")
    assert import_snapshot(conn, snapshot)["LQQ-FR"] == 4
    assert import_snapshot(conn, snapshot)["LQQ-FR"] == 4
    assert conn.execute("SELECT count(*) FROM factset_history").fetchone()[0] == 12
    snapshot_id = conn.execute("SELECT snapshot_id FROM factset_snapshots").fetchone()[
        0
    ]
    prices, total = research_prices(
        conn, ["LQQ-FR"], "2024-01-01", "2024-02-01", snapshot_id=snapshot_id
    )
    assert list(prices.index.day) == [5, 8, 9]
    assert prices.iloc[-1, 0] == 121.0
    assert total.iloc[-1, 0] == 242.0
    result = run_backtest(
        prices,
        {prices.index[0]: Allocation({Instrument("LQQ-FR", "EUR"): 1.0})},
        100.0,
        total_return_prices=total,
        base_currency="EUR",
    )
    assert result.nav.iloc[-1] == pytest.approx(110.0)
    with pytest.raises(ValueError, match="not tradable"):
        research_prices(
            conn, ["MS139003"], "2024-01-01", "2024-02-01", snapshot_id=snapshot_id
        )
    proxy, _ = research_prices(
        conn,
        ["MS139003"],
        "2024-01-01",
        "2024-02-01",
        snapshot_id=snapshot_id,
        allow_index_proxy=True,
    )
    assert proxy.iloc[-1, 0] == 242.0
    with pytest.raises(ValueError, match="mixed currencies"):
        research_prices(
            conn,
            ["LQQ-FR", "MS139003"],
            "2024-01-01",
            "2024-02-01",
            snapshot_id=snapshot_id,
            allow_index_proxy=True,
        )


def test_rejects_modified_original(snapshot: Path) -> None:
    (snapshot.parent / "raw" / "LQQ-FR.xlsx").write_text("changed")
    with pytest.raises(ValueError, match="checksum mismatch"):
        import_snapshot(duckdb.connect(":memory:"), snapshot)
