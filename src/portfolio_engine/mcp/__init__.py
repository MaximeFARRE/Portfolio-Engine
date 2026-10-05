"""Portfolio Engine Model Context Protocol (MCP) server package."""

from __future__ import annotations

from portfolio_engine.mcp.audit import AuditRecord, AuditTrail, get_default_audit_trail
from portfolio_engine.mcp.errors import McpError, McpErrorCode
from portfolio_engine.mcp.permissions import McpRole, check_permission
from portfolio_engine.mcp.server import create_mcp_server

__all__ = [
    "AuditRecord",
    "AuditTrail",
    "McpError",
    "McpErrorCode",
    "McpRole",
    "check_permission",
    "create_mcp_server",
    "get_default_audit_trail",
]
