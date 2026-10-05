"""Audit trail logging for tool calls executed through Portfolio Engine MCP."""

from __future__ import annotations

import threading
from collections import deque
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any


@dataclass(frozen=True, slots=True)
class AuditRecord:
    """Single tool execution audit record."""

    timestamp: str
    tool_name: str
    role: str
    arguments: dict[str, Any]
    status: str  # "SUCCESS" or "ERROR"
    duration_ms: float
    error_code: str | None = None
    error_message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class AuditTrail:
    """Thread-safe in-memory ring-buffer for MCP tool execution auditing."""

    def __init__(self, maxlen: int = 1000) -> None:
        self._records: deque[AuditRecord] = deque(maxlen=maxlen)
        self._lock = threading.Lock()

    def record(
        self,
        tool_name: str,
        role: str,
        arguments: dict[str, Any],
        status: str,
        duration_ms: float,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> AuditRecord:
        """Append an execution record to the audit trail."""
        rec = AuditRecord(
            timestamp=datetime.now(UTC).isoformat(),
            tool_name=tool_name,
            role=role,
            arguments=dict(arguments),
            status=status,
            duration_ms=round(duration_ms, 2),
            error_code=error_code,
            error_message=error_message,
        )
        with self._lock:
            self._records.append(rec)
        return rec

    def get_records(self, limit: int = 50) -> list[dict[str, Any]]:
        """Retrieve recent audit records in reverse chronological order."""
        with self._lock:
            items = list(self._records)
        items.reverse()
        return [rec.to_dict() for rec in items[:limit]]

    def clear(self) -> None:
        """Clear audit history."""
        with self._lock:
            self._records.clear()


_DEFAULT_AUDIT_TRAIL: AuditTrail | None = None
_AUDIT_LOCK = threading.Lock()


def get_default_audit_trail() -> AuditTrail:
    """Get or create singleton audit trail."""
    global _DEFAULT_AUDIT_TRAIL
    with _AUDIT_LOCK:
        if _DEFAULT_AUDIT_TRAIL is None:
            _DEFAULT_AUDIT_TRAIL = AuditTrail()
        return _DEFAULT_AUDIT_TRAIL
