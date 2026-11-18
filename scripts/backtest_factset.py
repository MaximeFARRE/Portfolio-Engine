"""Run a single-series FactSet buy-and-hold research backtest."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import duckdb

from portfolio_engine.backtest import ExecutionConfig, run_backtest
from portfolio_engine.core import Instrument
from portfolio_engine.data.factset_store import research_prices
from portfolio_engine.portfolio import Allocation


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("symbol", choices=["LQQ-FR", "DBPG-DE", "MS139003"])
    parser.add_argument("--start", required=True, help="inclusive YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="exclusive YYYY-MM-DD")
    parser.add_argument("--db", type=Path, default=Path("data/portfolio_engine.duckdb"))
    parser.add_argument("--snapshot", help="required if more than one snapshot exists")
    parser.add_argument("--cost-bps", type=float, default=0.0)
    parser.add_argument("--allow-index-proxy", action="store_true")
    args = parser.parse_args()
    if not args.db.is_file():
        parser.error(f"database does not exist: {args.db}")
    conn = duckdb.connect(str(args.db), read_only=True)
    try:
        snapshots = conn.execute("SELECT snapshot_id FROM factset_snapshots").fetchall()
        if not args.snapshot and len(snapshots) != 1:
            parser.error("specify --snapshot when the database has multiple snapshots")
        snapshot_id = args.snapshot or snapshots[0][0]
        prices, total_returns = research_prices(
            conn,
            [args.symbol],
            args.start,
            args.end,
            snapshot_id=snapshot_id,
            allow_index_proxy=args.allow_index_proxy,
        )
        currency = "USD" if args.symbol == "MS139003" else "EUR"
        signals = {
            prices.index[0]: Allocation({Instrument(args.symbol, currency): 1.0})
        }
        result = run_backtest(
            prices,
            signals,
            100.0,
            base_currency=currency,
            execution_config=ExecutionConfig(
                transaction_cost_rate=args.cost_bps / 10_000
            ),
            total_return_prices=total_returns,
        )
        print(
            json.dumps(
                {
                    "symbol": args.symbol,
                    "currency": currency,
                    "snapshot_id": snapshot_id,
                    "first_observation": prices.index[0].date().isoformat(),
                    "last_observation": prices.index[-1].date().isoformat(),
                    "initial_nav": 100.0,
                    "final_nav": float(result.nav.iloc[-1]),
                    "orders": len(result.fills),
                    "cost_bps_per_side": args.cost_bps,
                    "execution": "next available filtered observation",
                    "warning": (
                        "research price proxy; sessions and price adjustments "
                        "not independently validated"
                    ),
                },
                indent=2,
            )
        )
    finally:
        conn.close()


if __name__ == "__main__":
    main()
