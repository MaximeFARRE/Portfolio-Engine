"""CLI entrypoint to launch the Portfolio Engine Studio application."""

from __future__ import annotations

import argparse

import uvicorn


def main() -> None:
    """Parse arguments and start the uvicorn web server."""
    parser = argparse.ArgumentParser(description="Portfolio Engine Studio Server")
    parser.add_argument("--host", default="127.0.0.1", help="Host address to bind to")
    parser.add_argument("--port", type=int, default=8000, help="Port number")
    parser.add_argument(
        "--reload", action="store_true", help="Enable auto-reload for development"
    )

    args = parser.parse_args()
    print(f"Starting Portfolio Engine Studio on http://{args.host}:{args.port}")
    uvicorn.run(
        "portfolio_engine.app.api:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )


if __name__ == "__main__":
    main()
