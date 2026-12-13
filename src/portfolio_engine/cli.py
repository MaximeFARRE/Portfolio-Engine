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
    for verb in ("show", "export", "delete", "rerun", "open-final"):
        item = actions.add_parser(verb)
        item.add_argument("id")
        if verb == "export":
            item.add_argument("--output", type=Path)
        if verb == "show":
            item.add_argument("--summary", action="store_true", help="Omit large saved results")
    preflight = actions.add_parser("preflight", help="Check study dates against the registry without reading data")
    preflight.add_argument("config", type=Path)
    trials = actions.add_parser("trials", help="Filter saved trials without rerunning the study")
    trials.add_argument("id")
    trials.add_argument("--status", choices=("complete", "rejected", "failed"))
    trials.add_argument("--profile")
    trials.add_argument("--phase", choices=("research", "validation"), default="validation")
    trials.add_argument("--sort", help="Metric, ordered by its engine direction")
    trials.add_argument("--metrics", help="Comma-separated metric names")
    trials.add_argument("--limit", type=int, default=20)
    trials.add_argument("--offset", type=int, default=0)
    freeze = actions.add_parser("freeze-profiles", help="Freeze saved trial IDs without repeating the search")
    freeze.add_argument("id")
    freeze.add_argument("selections", type=Path, help="JSON object mapping profile names to trial IDs")
    actions.add_parser("compare").add_argument("ids", nargs="+")
    data_parser = commands.add_parser("data", help="Discover and inspect Financial Data Engine series")
    data_actions = data_parser.add_subparsers(dest="action", required=True)
    search = data_actions.add_parser("search")
    search.add_argument("query")
    search.add_argument("--catalog", action="store_true", help="Search the bundled catalog instead of registered series")
    search.add_argument("--limit", type=int, default=20)
    inspect = data_actions.add_parser("inspect")
    inspect.add_argument("ids", nargs="+")
    inspect.add_argument("--currency", required=True)
    inspect.add_argument("--allow-index-proxy", action="store_true")
    strategies = commands.add_parser("strategies", help="Discover strategy families")
    action = strategies.add_subparsers(dest="action", required=True)
    action.add_parser("list")
    describe = action.add_parser("describe")
    describe.add_argument("name")

    live_parser = commands.add_parser("live", help="Manage live strategy portfolios")
    live_actions = live_parser.add_subparsers(dest="action", required=True)
    live_list = live_actions.add_parser("list")
    live_list.add_argument("--type", dest="management_type", choices=("classic", "benchmarked", "profiled"))
    live_list.add_argument("--lineup")
    live_list.add_argument("--status", choices=("active", "archived"))
    live_show = live_actions.add_parser("show")
    live_show.add_argument("id")
    live_create = live_actions.add_parser("create")
    live_create.add_argument("config", type=Path)
    live_refresh = live_actions.add_parser("refresh")
    live_refresh.add_argument("--as-of", dest="as_of")
    live_refresh.add_argument("--ids", nargs="*")
    live_reb = live_actions.add_parser("rebalance")
    live_reb.add_argument("id")
    live_reb.add_argument("config", type=Path)
    live_del = live_actions.add_parser("delete")
    live_del.add_argument("id")

    sec_rot = commands.add_parser("sectors-rotation", help="Compute validated GICS sector rotation allocation")
    sec_rot.add_argument("--region", choices=("US", "EU"), default="US")
    sec_rot.add_argument("--method", choices=("dual", "conditional", "bottom3"), default="dual")
    sec_rot.add_argument("--base", choices=("capw", "ew"), default="capw")
    sec_rot.add_argument("--as-of", dest="as_of", help="Optional strict causal cutoff date (YYYY-MM-DD)")

    sec_pros = commands.add_parser("sectors-prospective", help="Manage Lot 13 prospective decision ledger and paper portfolios")
    pros_actions = sec_pros.add_subparsers(dest="action", required=True)
    pros_rec = pros_actions.add_parser("record")
    pros_rec.add_argument("--region", choices=("US", "EU", "ALL"), default="ALL")
    pros_rec.add_argument("--method", choices=("dual", "conditional", "bottom3"), default="dual")
    pros_rec.add_argument("--base", choices=("capw", "ew"), default="capw")
    pros_rec.add_argument("--as-of", dest="as_of")
    pros_rec.add_argument("--ledger", type=Path)
    pros_ver = pros_actions.add_parser("verify")
    pros_ver.add_argument("--ledger", type=Path)
    pros_eval = pros_actions.add_parser("evaluate")
    pros_eval.add_argument("--ledger", type=Path)
    pros_sync = pros_actions.add_parser("sync-paper")
    pros_sync.add_argument("--region", choices=("US", "EU", "ALL"), default="ALL")
    pros_sync.add_argument("--db", type=Path)
    pros_sync.add_argument("--propose", action="store_true")
    args = parser.parse_args()
    try:
        if args.command == "data":
            from portfolio_engine import data
            if args.action == "inspect":
                output = data.inspect_market(args.ids, args.currency, allow_index_proxy=args.allow_index_proxy)
            else:
                if not 1 <= args.limit <= 1000:
                    raise ValueError("limit must be between 1 and 1000")
                matches = (data.search_catalog if args.catalog else data.search)(args.query)
                columns = [x for x in ("series_id", "name", "provider", "provider_code", "frequency",
                                       "currency", "value_kind", "category") if x in matches.columns]
                output = {"total": len(matches), "items": json.loads(matches[columns].head(args.limit).to_json(orient="records"))}
            print(json.dumps(output, allow_nan=False, separators=(",", ":")))
            return
        if args.command == "strategies":
            from portfolio_engine.strategy_lab.strategies import STRATEGIES, describe_strategy
            if args.action == "list":
                print(json.dumps(STRATEGIES))
            else:
                print(json.dumps({**describe_strategy(args.name),
                                  "config": "See README for inputs and availability requirements"}))
            return
        if args.command == "sectors-rotation":
            from portfolio_engine.terminal.sector_rotation import compute_sector_rotation

            output = compute_sector_rotation(
                region=args.region,
                method=args.method,
                base=args.base,
                as_of=args.as_of,
            ).model_dump()
            print(json.dumps(output, allow_nan=False, separators=(",", ":")))
            return
        if args.command == "sectors-prospective":
            from portfolio_engine.live import LiveStore
            from portfolio_engine.terminal.prospective import (
                evaluate_prospective_ledger,
                record_prospective_decision,
                sync_sector_paper_portfolios,
                verify_prospective_ledger,
            )

            if args.action == "record":
                regs = ("US", "EU") if args.region == "ALL" else (args.region,)
                items = []
                for reg in regs:
                    rec, created = record_prospective_decision(
                        region=reg,  # type: ignore[arg-type]
                        method=args.method,
                        base=args.base,
                        as_of=args.as_of,
                        ledger_path=args.ledger,
                    )
                    items.append({"created": created, "record": rec.model_dump()})
                output = {"recorded": items}
            elif args.action == "verify":
                ok, errs = verify_prospective_ledger(ledger_path=args.ledger)
                output = {"chain_valid": ok, "errors": errs}
            elif args.action == "evaluate":
                output = evaluate_prospective_ledger(ledger_path=args.ledger).model_dump()
            else:
                regs = ("US", "EU") if args.region == "ALL" else (args.region,)
                live_store = LiveStore(args.db) if args.db else LiveStore()
                output = {
                    "portfolios": sync_sector_paper_portfolios(
                        live_store,
                        regions=regs,  # type: ignore[arg-type]
                        propose_rebalance=bool(args.propose),
                    )
                }
            print(json.dumps(output, allow_nan=False, separators=(",", ":")))
            return
        if args.command == "live":
            from portfolio_engine.live import (
                CreatePortfolioRequest,
                LiveStore,
                RebalanceRequest,
                build_portfolio_detail,
                build_portfolio_summary,
                refresh_portfolios,
            )
            live_store = LiveStore()
            if args.action == "list":
                items = live_store.list_portfolios(
                    management_type=args.management_type,
                    lineup=args.lineup,
                    status=args.status,
                )
                output = [build_portfolio_summary(live_store, p).model_dump() for p in items]
            elif args.action == "show":
                output = build_portfolio_detail(live_store, args.id).model_dump()
            elif args.action == "create":
                req = CreatePortfolioRequest.model_validate(
                    json.loads(args.config.read_text(encoding="utf-8"))
                )
                created = live_store.create_portfolio(req)
                refresh_portfolios(live_store, portfolio_ids=[created["id"]])
                output = build_portfolio_detail(live_store, created["id"]).model_dump()
            elif args.action == "refresh":
                output = refresh_portfolios(
                    live_store, portfolio_ids=args.ids or None, as_of=args.as_of
                ).model_dump()
            elif args.action == "rebalance":
                req = RebalanceRequest.model_validate(
                    json.loads(args.config.read_text(encoding="utf-8"))
                )
                ev = live_store.record_rebalance(args.id, req)
                refresh_portfolios(live_store, portfolio_ids=[args.id])
                output = ev
            else:
                live_store.delete_portfolio(args.id)
                output = {"deleted": args.id}
            print(json.dumps(output, allow_nan=False, separators=(",", ":")))
            return
        if args.command == "experiments":
            store = ExperimentStore()
            if args.action == "list":
                output = store.list(kind=args.kind, query=args.query, since=args.since, limit=args.limit)
            elif args.action == "compare":
                output = store.compare(*args.ids)
            elif args.action == "show":
                output = store.get(args.id, details=not args.summary)
            elif args.action == "preflight":
                config = json.loads(args.config.read_text(encoding="utf-8"))
                output = store.preflight(config["periods"], protocol=config.get("protocol", "default"),
                                         warmup_start=config.get("base_config", {}).get("warmup_start"))
            elif args.action == "trials":
                output = store.trials(args.id, status=args.status, profile=args.profile, phase=args.phase,
                                      sort=args.sort, limit=args.limit, offset=args.offset,
                                      metrics=args.metrics.split(",") if args.metrics else None)
            elif args.action == "freeze-profiles":
                selections = json.loads(args.selections.read_text(encoding="utf-8"))
                output = store.freeze_profiles(args.id, selections)
                output.pop("result")
            elif args.action == "export":
                payload = store.export(args.id, args.output)
                if args.output is None:
                    print(payload, end="")
                    return
                output = {"id": args.id, "path": str(args.output)}
            elif args.action == "delete":
                store.delete(args.id)
                output = {"deleted": args.id}
            elif args.action == "open-final":
                output = store.open_final(args.id)
                output.pop("result")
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
    except (ValueError, TypeError, KeyError, RuntimeError, ArithmeticError, OSError, sqlite3.Error) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    main()
