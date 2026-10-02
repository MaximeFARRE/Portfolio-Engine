"""Tests for the package logging foundation."""

from __future__ import annotations

import io
import json
import logging

from portfolio_engine.logging import configure_logging


def test_configure_logging_emits_structured_json() -> None:
    stream = io.StringIO()

    configure_logging(logging.INFO, stream)
    logging.getLogger("portfolio_engine.test").info("research run started")

    record = json.loads(stream.getvalue())

    assert record["level"] == "INFO"
    assert record["logger"] == "portfolio_engine.test"
    assert record["message"] == "research run started"
    assert record["timestamp"].endswith("+00:00")


def test_configure_logging_replaces_existing_root_handlers() -> None:
    first_stream = io.StringIO()
    second_stream = io.StringIO()

    configure_logging(stream=first_stream)
    configure_logging(stream=second_stream)
    logging.getLogger().warning("only second stream receives this")

    assert first_stream.getvalue() == ""
    assert json.loads(second_stream.getvalue())["message"] == (
        "only second stream receives this"
    )
