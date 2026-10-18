"""CLI entrypoint to run the Portfolio Engine MCP server in stdio mode."""

from __future__ import annotations

import argparse

from portfolio_engine.data.store import get_default_datastore
from portfolio_engine.mcp.bridge import detect_api_url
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
    parser.add_argument(
        "--api-url",
        default=None,
        help=(
            "FastAPI server URL for HTTP bridge (default: auto-detected from "
            "http://127.0.0.1:8000 or PORTFOLIO_ENGINE_API_URL)"
        ),
    )
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
        help="MCP transport (default: stdio).",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="HTTP bind host for streamable-http (default: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8001,
        help="HTTP bind port for streamable-http (default: 8001).",
    )
    args = parser.parse_args()

    role = McpRole.from_string(args.role)
    api_url = detect_api_url(args.api_url)
    store = None
    if not api_url and args.db:
        store = get_default_datastore(args.db)

    server = create_mcp_server(role=role, store=store, api_url=api_url)
    if args.transport == "streamable-http":
        server.run(
            transport="streamable-http",
            host=args.host,
            port=args.port,
            streamable_http_path="/mcp",
        )
        return

    server.run(transport="stdio")


if __name__ == "__main__":
    main()
