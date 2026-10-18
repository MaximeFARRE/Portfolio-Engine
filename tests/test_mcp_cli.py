"""Tests for the MCP command-line transport selection."""

from __future__ import annotations

import sys
from typing import Any

from portfolio_engine.mcp import cli


class _FakeServer:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def run(self, **kwargs: Any) -> None:
        self.calls.append(kwargs)


def test_cli_starts_streamable_http_on_requested_address(monkeypatch) -> None:
    server = _FakeServer()
    monkeypatch.setattr(cli, "create_mcp_server", lambda **_: server)
    monkeypatch.setattr(cli, "detect_api_url", lambda _: None)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "portfolio-mcp",
            "--transport",
            "streamable-http",
            "--role",
            "READ",
            "--port",
            "8123",
        ],
    )

    cli.main()

    assert server.calls == [
        {
            "transport": "streamable-http",
            "host": "127.0.0.1",
            "port": 8123,
            "streamable_http_path": "/mcp",
        }
    ]


def test_cli_keeps_stdio_as_default(monkeypatch) -> None:
    server = _FakeServer()
    monkeypatch.setattr(cli, "create_mcp_server", lambda **_: server)
    monkeypatch.setattr(cli, "detect_api_url", lambda _: None)
    monkeypatch.setattr(sys, "argv", ["portfolio-mcp", "--role", "READ"])

    cli.main()

    assert server.calls == [{"transport": "stdio"}]
