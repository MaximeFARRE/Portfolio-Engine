"""Tests for MCP FastAPI HTTP Bridge architecture."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from portfolio_engine.app.api import app
from portfolio_engine.mcp.bridge import detect_api_url
from portfolio_engine.mcp.server import create_mcp_server


def test_detect_api_url_explicit() -> None:
    """Test explicit api_url parsing and disabling."""
    assert detect_api_url("http://localhost:8000/") == "http://localhost:8000"
    assert (
        detect_api_url("https://api.portfolio.local") == "https://api.portfolio.local"
    )
    assert detect_api_url("none") is None
    assert detect_api_url("direct") is None
    assert detect_api_url("false") is None
    assert detect_api_url("disabled") is None


def test_detect_api_url_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test environment variable fallback."""
    monkeypatch.setenv("PORTFOLIO_ENGINE_API_URL", "http://custom-host:9000/")
    assert detect_api_url() == "http://custom-host:9000"

    monkeypatch.setenv("PORTFOLIO_ENGINE_API_URL", "none")
    assert detect_api_url() is None


def test_detect_api_url_probing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test auto-probing default 127.0.0.1:8000."""
    monkeypatch.delenv("PORTFOLIO_ENGINE_API_URL", raising=False)

    with patch("httpx.get") as mock_get:
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_get.return_value = mock_resp

        assert detect_api_url() == "http://127.0.0.1:8000"

    with patch("httpx.get", side_effect=httpx.ConnectError("refused")):
        assert detect_api_url() is None


def test_fastapi_mcp_invoke_endpoint() -> None:
    """Test /api/mcp/invoke endpoint directly on FastAPI app."""
    client = TestClient(app)
    resp = client.post(
        "/api/mcp/invoke",
        json={
            "tool_name": "get_strategy_capabilities",
            "arguments": {},
            "role": "READ",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "allocators" in data
    assert any(a["method"] == "equal_risk_contribution" for a in data["allocators"])


def test_fastapi_mcp_invoke_status_endpoint() -> None:
    """Test get_engine_status through /api/mcp/invoke."""
    client = TestClient(app)
    resp = client.post(
        "/api/mcp/invoke",
        json={
            "tool_name": "get_engine_status",
            "arguments": {},
            "role": "ADMIN",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "READY"
    assert "capabilities" in data


@pytest.mark.anyio
async def test_mcp_bridge_client_flow() -> None:
    """Test create_mcp_server with api_url routes calls over HTTP bridge."""
    client = TestClient(app)

    def mock_post(
        url: str, json: dict[str, Any], timeout: float = 180.0
    ) -> httpx.Response:
        resp = client.post("/api/mcp/invoke", json=json)
        return httpx.Response(
            status_code=resp.status_code,
            json=resp.json(),
            request=httpx.Request("POST", url),
        )

    with patch("httpx.post", side_effect=mock_post):
        server = create_mcp_server(role="ADMIN", api_url="http://test-server:8000")
        res = await server.call_tool("get_strategy_capabilities", {})
        assert hasattr(res, "is_error") and res.is_error is False
        assert hasattr(res, "structured_content") and res.structured_content is not None
        assert "allocators" in res.structured_content


@pytest.mark.anyio
async def test_mcp_bridge_connection_error() -> None:
    """Test bridge returns structured error when FastAPI is unreachable."""
    server = create_mcp_server(role="ADMIN", api_url="http://127.0.0.1:9999")
    res = await server.call_tool("get_strategy_capabilities", {})
    assert res is not None
    assert hasattr(res, "content") and len(res.content) > 0
    text = getattr(res.content[0], "text", "")
    assert "DATA_STORE_ERROR" in text or "Failed to communicate" in text
