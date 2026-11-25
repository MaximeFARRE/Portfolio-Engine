"""Command-line entry point for a JSON backtest specification."""

import argparse
import json
from pathlib import Path

from portfolio_engine.strategy_lab.backtest import run_backtest


def main() -> None:
    parser = argparse.ArgumentParser(prog="pe")
    commands = parser.add_subparsers(dest="command", required=True)
    backtest = commands.add_parser("backtest", help="Run a backtest from a JSON file")
    backtest.add_argument("config", type=Path)
    strategies = commands.add_parser("strategies", help="Discover strategy families")
    action = strategies.add_subparsers(dest="action", required=True)
    action.add_parser("list")
    describe = action.add_parser("describe")
    describe.add_argument("name")
    args = parser.parse_args()
    try:
        if args.command == "strategies":
            from portfolio_engine.strategy_lab.strategies import PARAMETERS, STRATEGIES
            if args.action == "list":
                print(json.dumps(STRATEGIES))
            else:
                print(json.dumps({"name": args.name, "description": STRATEGIES[args.name],
                                  "parameters": PARAMETERS[args.name],
                                  "frequency": ["daily", "weekly", "monthly", "quarterly"],
                                  "availability_lag": 1, "constraints": ["max_weights", "min_exposure", "max_exposure"],
                                  "config": "See README for inputs and availability requirements"}))
            return
        result = run_backtest(**json.loads(args.config.read_text(encoding="utf-8")))
        output = {
            "nav": json.loads(result.nav.to_json(date_format="iso")),
            "cash": json.loads(result.cash.to_json(date_format="iso")),
            "weights": json.loads(result.weights.to_json(orient="index", date_format="iso")),
            "positions": json.loads(result.positions.to_json(orient="index", date_format="iso")),
            "transactions": json.loads(result.transactions.reset_index().to_json(orient="records", date_format="iso")),
            "exposure": None if result.exposure is None else json.loads(result.exposure.to_json(date_format="iso")),
            "benchmark": None if result.benchmark is None else json.loads(result.benchmark.to_json(date_format="iso")),
            "metadata": result.metadata,
        }
        print(json.dumps(output, allow_nan=False))
    except (ValueError, TypeError, KeyError, OSError) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    main()
