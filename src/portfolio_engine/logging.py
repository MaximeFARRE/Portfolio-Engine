"""Structured logging configuration for application entry points."""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime
from typing import TextIO


class JsonFormatter(logging.Formatter):
    """Format log records as newline-delimited JSON."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        return json.dumps(payload, default=str, sort_keys=True)


def configure_logging(level: int = logging.INFO, stream: TextIO | None = None) -> None:
    """Configure the root logger with a single JSON stream handler.

    Applications should call this once at their entry point. Reconfiguration
    replaces existing root handlers to keep output deterministic.
    """
    handler = logging.StreamHandler(stream or sys.stderr)
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=level, handlers=[handler], force=True)
