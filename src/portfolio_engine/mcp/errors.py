"""Semantic, structured errors for the Portfolio Engine MCP server."""

from __future__ import annotations

from enum import StrEnum
from typing import Any


class McpErrorCode(StrEnum):
    """Machine-readable error codes for AI reasoning and orchestration."""

    PERMISSION_DENIED = "PERMISSION_DENIED"
    INVALID_ARGUMENTS = "INVALID_ARGUMENTS"
    INSTRUMENT_NOT_FOUND = "INSTRUMENT_NOT_FOUND"
    INSTRUMENT_RESOLUTION_AMBIGUOUS = "INSTRUMENT_RESOLUTION_AMBIGUOUS"
    PORTFOLIO_NOT_FOUND = "PORTFOLIO_NOT_FOUND"
    INSUFFICIENT_HISTORY = "INSUFFICIENT_HISTORY"
    MISSING_BENCHMARK_DATA = "MISSING_BENCHMARK_DATA"
    CONSTRAINTS_INFEASIBLE = "CONSTRAINTS_INFEASIBLE"
    STRATEGY_INVALID = "STRATEGY_INVALID"
    HOLDOUT_ALREADY_REVEALED = "HOLDOUT_ALREADY_REVEALED"
    DATA_STORE_ERROR = "DATA_STORE_ERROR"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class McpError(Exception):
    """Base exception for all structured MCP failures."""

    def __init__(
        self,
        code: McpErrorCode | str,
        message: str,
        details: dict[str, Any] | None = None,
        suggestion: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code.value if isinstance(code, McpErrorCode) else str(code)
        self.message = message
        self.details = details or {}
        self.suggestion = suggestion

    def to_dict(self) -> dict[str, Any]:
        """Serialize into a clean, machine-actionable dictionary."""
        payload: dict[str, Any] = {
            "status": "error",
            "error_code": self.code,
            "message": self.message,
        }
        if self.details:
            payload["details"] = self.details
        if self.suggestion:
            payload["suggestion"] = self.suggestion
        return payload
