"""Role-based access control for Portfolio Engine MCP server."""

from __future__ import annotations

import os
from enum import IntEnum

from portfolio_engine.mcp.errors import McpError, McpErrorCode


class McpRole(IntEnum):
    """Hierarchical permission roles for MCP callers."""

    READ = 1
    RUN = 2
    WRITE = 3
    ADMIN = 4

    @classmethod
    def from_string(cls, name: str | McpRole | None) -> McpRole:
        """Parse role name into McpRole enum. Defaults to ADMIN if unspecified."""
        if isinstance(name, McpRole):
            return name
        if not name:
            env_role = os.environ.get(
                "PORTFOLIO_MCP_ROLE", "ADMIN"
            ).strip().upper()
            return cls[env_role] if env_role in cls.__members__ else cls.ADMIN
        clean = name.strip().upper()
        if clean in cls.__members__:
            return cls[clean]
        valid_roles = list(cls.__members__.keys())
        raise McpError(
            code=McpErrorCode.INVALID_ARGUMENTS,
            message=f"Unknown MCP role: '{name}'. Valid roles: {valid_roles}",
            suggestion="Use one of READ, RUN, WRITE, ADMIN.",
        )


def check_permission(required: McpRole, active: McpRole) -> None:
    """Enforce that active role satisfies required permission level."""
    if active < required:
        raise McpError(
            code=McpErrorCode.PERMISSION_DENIED,
            message=(
                f"Action requires '{required.name}' permission, but active "
                f"role is '{active.name}'."
            ),
            details={
                "required_role": required.name,
                "active_role": active.name,
            },
            suggestion=(
                f"Set PORTFOLIO_MCP_ROLE to at least '{required.name}'."
            ),
        )
