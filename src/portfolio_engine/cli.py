"""Command-line entry point for a JSON backtest specification."""

import argparse
import json
from pathlib import Path
import sqlite3

from portfolio_engine.strategy_lab.runs import KINDS, ExperimentStore, execute, json_ready, summarize


def main() -> None:
    parser = argparse.ArgumentParser(prog="pe")
    commands = parser.add_subparsers(dest="command", required=True)
    for kind in KINDS:
        command = commands.add_parser(kind, help=f"Run or register a {kind} configuration")
        command.add_argument("config", type=Path)
        if kind != "strategy":
            command.add_argument("--save", action="store_true", help="Store full results and return their identifier")
            command.add_argument("--details", action="store_true", help="Return full results including time series")
        command.add_argument("--name", help="Name for a saved experiment")

    experiments = commands.add_parser("experiments", help="Manage saved research")
    actions = experiments.add_subparsers(dest="action", required=True)
    listing = actions.add_parser("list")
    listing.add_argument("--kind", choices=KINDS)
    listing.add_argument("--query")
    listing.add_argument("--since", help="Earliest UTC creation date (YYYY-MM-DD)")
    listing.add_argument("--limit", type=int, default=50)
    for verb in ("show", "export", "delete", "rerun"):
        item = actions.add_parser(verb)
        item.add_argument("id")
        if verb == "export":
            item.add_argument("--output", type=Path)
    actions.add_parser("compare").add_argument("ids", nargs="+")
    strategies = commands.add_parser("strategies", help="Discover strategy families")
    action = strategies.add_subparsers(dest="action", required=True)
    action.add_parser("list")
    describe = action.add_parser("describe")
    describe.add_argument("name")
    args = parser.parse_args()
    try:
        if args.command == "strategies":
            from portfolio_engine.strategy_lab.strategies import FREQUENCIES, PARAMETERS, STRATEGIES
            if args.action == "list":
                print(json.dumps(STRATEGIES))
            else:
                print(json.dumps({"name": args.name, "description": STRATEGIES[args.name],
                                  "parameters": PARAMETERS[args.name],
                                  "frequency": list(FREQUENCIES),
                                  "availability_lag": 1, "constraints": ["max_weights", "min_exposure", "max_exposure"],
                                  "config": "See README for inputs and availability requirements"}))
            return
        if args.command == "experiments":
            store = ExperimentStore()
            if args.action == "list":
                output = store.list(kind=args.kind, query=args.query, since=args.since, limit=args.limit)
            elif args.action == "compare":
                output = store.compare(*args.ids)
            elif args.action == "show":
                output = store.get(args.id)
            elif args.action == "export":
                payload = store.export(args.id, args.output)
                if args.output is None:
                    print(payload, end="")
                    return
                output = {"id": args.id, "path": str(args.output)}
            elif args.action == "delete":
                store.delete(args.id)
                output = {"deleted": args.id}
            else:
                output = store.rerun(args.id)
                output["experiment"].pop("result")
        else:
            config = json.loads(args.config.read_text(encoding="utf-8"))
            if args.command == "strategy" or args.save:
                output = ExperimentStore().run(args.command, config, name=args.name)
                if args.command == "strategy" or not args.details:
                    output.pop("result")
            else:
                if args.name:
                    raise ValueError("--name requires --save")
                result = execute(args.command, config, details=args.details)
                output = json_ready(result if args.details else summarize(args.command, result))
        print(json.dumps(output, allow_nan=False, separators=(",", ":")))
    except (ValueError, TypeError, KeyError, RuntimeError, OSError, sqlite3.Error) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    main()
