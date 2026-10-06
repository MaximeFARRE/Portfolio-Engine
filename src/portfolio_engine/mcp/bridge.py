"""HTTP Bridge allowing stdio MCP servers to delegate to a running FastAPI owner."""

from __future__ import annotations

import os
from typing import Any

import httpx

from portfolio_engine.mcp.errors import McpError, McpErrorCode


def detect_api_url(explicit_url: str | None = None) -> str | None:
    """Detect if a local FastAPI Portfolio Engine server is running."""
    if explicit_url:
        clean = explicit_url.strip()
        if clean.lower() in ("none", "direct", "false", "off", "disabled"):
            return None
        return clean.rstrip("/")

    env_url = os.environ.get("PORTFOLIO_ENGINE_API_URL")
    if env_url:
        clean_env = env_url.strip()
        if clean_env.lower() in ("none", "direct", "false", "off", "disabled"):
            return None
        return clean_env.rstrip("/")

    # Probe default local FastAPI port
    default_url = "http://127.0.0.1:8000"
    try:
        resp = httpx.get(f"{default_url}/api/health", timeout=0.25)
        if resp.status_code == 200:
            return default_url
    except Exception:
        pass

    return None


def call_remote_mcp(
    api_url: str,
    tool_name: str,
    arguments: dict[str, Any],
    role: str,
    timeout: float = 180.0,
) -> dict[str, Any]:
    """Forward an MCP tool invocation to the FastAPI owner over HTTP."""
    clean_url = api_url.rstrip("/")
    endpoint = f"{clean_url}/api/mcp/invoke"
    payload = {
        "tool_name": tool_name,
        "arguments": arguments,
        "role": role,
    }
    try:
        resp = httpx.post(endpoint, json=payload, timeout=timeout)
        if resp.status_code == 200:
            data = resp.json()
            if isinstance(data, dict):
                return data
            return {"status": "ok", "result": data}
        raise McpError(
            code=McpErrorCode.INTERNAL_ERROR,
            message=f"FastAPI bridge returned HTTP {resp.status_code}: {resp.text}",
            suggestion="Verify FastAPI server logs or check API endpoint health.",
        )
    except httpx.RequestError as exc:
        raise McpError(
            code=McpErrorCode.DATA_STORE_ERROR,
            message=(
                f"Failed to communicate with Portfolio Engine API at {clean_url}: {exc}"
            ),
            suggestion=(
                "Verify the FastAPI server is running with 'uv run python -m "
                "portfolio_engine.app.cli'."
            ),
        ) from exc
