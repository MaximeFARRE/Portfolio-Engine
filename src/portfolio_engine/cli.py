"""Command-line entry point for a JSON backtest specification."""

import argparse
from dataclasses import fields, is_dataclass
import json
from pathlib import Path

import pandas as pd

from portfolio_engine.strategy_lab.backtest import run_backtest


def _json_ready(value):
    if isinstance(value, pd.DataFrame):
        return json.loads(value.to_json(orient="index", date_format="iso"))
    if isinstance(value, pd.Series):
        return json.loads(value.to_json(date_format="iso"))
    if is_dataclass(value):
        return {field.name: _json_ready(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, dict):
        return {key: _json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_ready(item) for item in value]
    return value


def main() -> None:
    parser = argparse.ArgumentParser(prog="pe")
    commands = parser.add_subparsers(dest="command", required=True)
    backtest = commands.add_parser("backtest", help="Run a backtest from a JSON file")
    backtest.add_argument("config", type=Path)
    analytics = commands.add_parser("analytics", help="Compare backtests from a JSON file")
    analytics.add_argument("config", type=Path)
    optimizer = commands.add_parser("optimize", help="Optimize or historically reoptimize from JSON")
    optimizer.add_argument("config", type=Path)
    search = commands.add_parser("strategy-search", help="Search strategies with separate research, validation and test periods")
    search.add_argument("config", type=Path)
    validation = commands.add_parser("validate", help="Run chronological validation and robustness diagnostics")
    validation.add_argument("config", type=Path)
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
        if args.command == "analytics":
            from portfolio_engine.strategy_lab.analytics import compare
            config = json.loads(args.config.read_text(encoding="utf-8"))
            runs = {name: run_backtest(**spec) for name, spec in config.pop("runs").items()}
            benchmarks = {name: run_backtest(**spec) for name, spec in config.pop("benchmarks", {}).items()}
            print(json.dumps(_json_ready(compare(runs, benchmark_runs=benchmarks, **config)), allow_nan=False))
            return
        if args.command == "optimize":
            from portfolio_engine.strategy_lab.optimization import historical_backtest, optimize
            config = json.loads(args.config.read_text(encoding="utf-8"))
            mode = config.pop("mode", "single")
            if mode == "single":
                result = optimize(**config)
                print(json.dumps(_json_ready(result), allow_nan=False))
            elif mode == "historical":
                from portfolio_engine.strategy_lab.analytics import analyze
                result = historical_backtest(**config)
                # Multi-index transaction history is represented as records.
                transactions = result.transactions.reset_index()
                output = {"nav": result.nav, "weights": result.weights,
                          "transactions": json.loads(transactions.to_json(orient="records", date_format="iso")),
                          "metadata": result.metadata, "analytics": analyze(result)}
                print(json.dumps(_json_ready(output), allow_nan=False))
            else:
                raise ValueError("mode must be single or historical")
            return
        if args.command == "strategy-search":
            from portfolio_engine.strategy_lab.strategy_optimization import search_strategies
            config = json.loads(args.config.read_text(encoding="utf-8"))
            print(json.dumps(_json_ready(search_strategies(**config)), allow_nan=False))
            return
        if args.command == "validate":
            from portfolio_engine.strategy_lab.validation import validate_strategy
            config = json.loads(args.config.read_text(encoding="utf-8"))
            print(json.dumps(_json_ready(validate_strategy(**config)), allow_nan=False))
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
