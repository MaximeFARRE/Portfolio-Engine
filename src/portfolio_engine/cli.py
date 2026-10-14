"""Unified Command-Line Interface (CLI) for Portfolio Engine.

Commands:
    live run-daily       Execute daily end-of-day NAV mark-to-market fixing, drift triggers,
                         optional auto-rebalance, and month-end factsheets.
    live fix             Execute mark-to-market NAV fixing for a fund or all funds.
    studio               Launch the Portfolio Engine Studio web server (FastAPI + UI).
    mcp                  Run the Model Context Protocol (MCP) server over stdio.
"""

from __future__ import annotations

import argparse
import json
import sys

from portfolio_engine.data.store import get_default_datastore


def _cmd_live_run_daily(args: argparse.Namespace) -> int:
    from portfolio_engine.portfolio.runner import run_daily_eod_pipeline

    store = get_default_datastore(args.db)
    print(f"🌙 Starting Daily EOD Paper Live Pipeline (as_of_date: {args.date or 'TODAY'})...")
    report = run_daily_eod_pipeline(
        store=store,
        as_of_date=args.date,
        auto_rebalance=args.auto_rebalance,
        update_market_data=args.update_market_data,
        provider=args.provider,
        archive_factsheets=not args.no_factsheets,
        reports_dir=args.reports_dir,
    )

    print(f"✅ EOD Pipeline Finished for {report.date}:")
    print(f"   - Portfolios processed: {report.portfolios_processed}")
    print(f"   - Market bars updated:  {report.market_bars_updated}")
    print(f"   - Alerts detected:      {len(report.alerts_detected)}")
    for alert in report.alerts_detected:
        print(f"     ⚠️ [{alert['fund_name']}] Trigger: {alert['trigger_type']} -> {alert['reasons']}")
    print(f"   - Rebalances executed:  {len(report.rebalances_executed)}")
    for reb in report.rebalances_executed:
        print(f"     🔄 [{reb['portfolio_id']}] Orders: {reb['orders_count']} | NAV: ${reb['nav_after']:,.2f}")
    print(f"   - Factsheets archived:  {len(report.factsheets_archived)}")
    for fs_path in report.factsheets_archived:
        print(f"     📄 {fs_path}")

    if args.json:
        print("\nJSON Report Output:")
        print(json.dumps(report.to_dict(), indent=2))

    return 0


def _cmd_live_fix(args: argparse.Namespace) -> int:
    from portfolio_engine.portfolio.managed import (
        record_all_funds_daily_nav_fixing,
        record_daily_nav_fixing,
    )

    store = get_default_datastore(args.db)
    if args.fund:
        print(f"Calculating NAV fixing for portfolio {args.fund} on {args.date or 'TODAY'}...")
        rec = record_daily_nav_fixing(store, args.fund, as_of_date=args.date)
        print(f"✅ NAV Fixing: {rec.portfolio_id} on {rec.date}")
        print(f"   NAV: ${rec.nav:,.2f} | Cash: ${rec.cash:,.2f} | Invested: ${rec.invested_value:,.2f} | Return: {rec.daily_return:+.2%}")
        if args.json:
            print(json.dumps(rec.to_dict(), indent=2))
    else:
        print(f"Calculating NAV fixing for ALL active funds on {args.date or 'TODAY'}...")
        recs = record_all_funds_daily_nav_fixing(store, as_of_date=args.date)
        print(f"✅ Completed NAV Fixing for {len(recs)} funds:")
        for r in recs:
            print(f"   - {r.portfolio_id}: NAV ${r.nav:,.2f} ({r.daily_return:+.2%})")
        if args.json:
            print(json.dumps([r.to_dict() for r in recs], indent=2))

    return 0


def _cmd_studio(args: argparse.Namespace) -> int:
    import uvicorn

    print(f"Starting Portfolio Engine Studio on http://{args.host}:{args.port}")
    uvicorn.run(
        "portfolio_engine.app.api:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )
    return 0


def _cmd_mcp(args: argparse.Namespace) -> int:
    from portfolio_engine.mcp.bridge import detect_api_url
    from portfolio_engine.mcp.permissions import McpRole
    from portfolio_engine.mcp.server import create_mcp_server

    role = McpRole.from_string(args.role)
    api_url = detect_api_url(args.api_url)
    store = None
    if not api_url and args.db:
        store = get_default_datastore(args.db)

    server = create_mcp_server(role=role, store=store, api_url=api_url)
    server.run(transport="stdio")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="portfolio-engine",
        description="Institutional Portfolio Research, Risk, Optimization and Backtesting Engine",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # 1. live subcommands
    live_parser = subparsers.add_parser("live", help="Paper live portfolio management and automated runners")
    live_sub = live_parser.add_subparsers(dest="live_command", required=True)

    # live run-daily
    run_daily_p = live_sub.add_parser(
        "run-daily",
        help="Run daily EOD pipeline (market ingestion, NAV fixing, alerts, rebalance, factsheets)",
    )
    run_daily_p.add_argument("--date", default=None, help="Valuation date YYYY-MM-DD (default: current date)")
    run_daily_p.add_argument(
        "--auto-rebalance",
        action="store_true",
        help="Automatically execute rebalancing if triggers are active",
    )
    run_daily_p.add_argument(
        "--update-market-data",
        action="store_true",
        help="Fetch closing market bars for fund universe before fixing NAV",
    )
    run_daily_p.add_argument(
        "--provider",
        choices=["stooq", "yahoo"],
        default="stooq",
        help="Market data provider (default: stooq)",
    )
    run_daily_p.add_argument(
        "--no-factsheets",
        action="store_true",
        help="Skip automatic month-end factsheet generation",
    )
    run_daily_p.add_argument(
        "--reports-dir",
        default="reports/factsheets",
        help="Target directory for archived factsheets",
    )
    run_daily_p.add_argument("--db", default=None, help="DuckDB database path")
    run_daily_p.add_argument("--json", action="store_true", help="Print structured JSON report to stdout")
    run_daily_p.set_defaults(func=_cmd_live_run_daily)

    # live fix
    fix_p = live_sub.add_parser("fix", help="Execute immediate mark-to-market NAV fixing")
    fix_p.add_argument("--fund", default=None, help="Fund portfolio ID (or all if omitted)")
    fix_p.add_argument("--date", default=None, help="Valuation date YYYY-MM-DD (default: today)")
    fix_p.add_argument("--db", default=None, help="DuckDB database path")
    fix_p.add_argument("--json", action="store_true", help="Print JSON output")
    fix_p.set_defaults(func=_cmd_live_fix)

    # 2. studio subcommand
    studio_p = subparsers.add_parser("studio", help="Launch Portfolio Engine Studio Web Interface")
    studio_p.add_argument("--host", default="127.0.0.1", help="Host address to bind to")
    studio_p.add_argument("--port", type=int, default=8000, help="Port number")
    studio_p.add_argument("--reload", action="store_true", help="Enable auto-reload for development")
    studio_p.set_defaults(func=_cmd_studio)

    # 3. mcp subcommand
    mcp_p = subparsers.add_parser("mcp", help="Run Model Context Protocol (MCP) server")
    mcp_p.add_argument(
        "--role",
        choices=["READ", "RUN", "WRITE", "ADMIN"],
        default=None,
        help="Access permission level (default: ADMIN / PORTFOLIO_MCP_ROLE)",
    )
    mcp_p.add_argument("--db", default=None, help="DuckDB database path")
    mcp_p.add_argument("--api-url", default=None, help="FastAPI server URL for HTTP bridge")
    mcp_p.set_defaults(func=_cmd_mcp)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if hasattr(args, "func"):
        return args.func(args)
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
