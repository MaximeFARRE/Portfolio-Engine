"""CLI entrypoint to run the Portfolio Engine MCP server in stdio mode."""

from __future__ import annotations

import argparse

from portfolio_engine.data.store import get_default_datastore
from portfolio_engine.mcp.permissions import McpRole
from portfolio_engine.mcp.server import create_mcp_server


def main() -> None:
    """Run Portfolio Engine MCP server over standard I/O."""
    parser = argparse.ArgumentParser(
        description="Portfolio Engine Model Context Protocol (MCP) Server"
    )
    parser.add_argument(
        "--role",
        choices=["READ", "RUN", "WRITE", "ADMIN"],
        default=None,
        help="Access permission level (default: ADMIN / PORTFOLIO_MCP_ROLE)",
    )
    parser.add_argument(
        "--db",
        default=None,
        help="DuckDB database path (default: data/portfolio_engine.duckdb)",
    )
    args = parser.parse_args()

    role = McpRole.from_string(args.role)
    store = get_default_datastore(args.db) if args.db else None
    server = create_mcp_server(role=role, store=store)
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
