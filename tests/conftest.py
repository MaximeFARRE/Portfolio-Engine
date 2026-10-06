"""Global pytest configuration and fixtures for Portfolio Engine."""

from __future__ import annotations

import os
from collections.abc import Generator

import pytest

from portfolio_engine.data.store import reset_default_datastore


@pytest.fixture(autouse=True)
def setup_test_datastore() -> Generator[None, None, None]:
    """Ensure tests run against an isolated in-memory DuckDB datastore."""
    original_db = os.environ.get("PORTFOLIO_ENGINE_DB")
    os.environ["PORTFOLIO_ENGINE_DB"] = ":memory:"
    reset_default_datastore()
    yield
    reset_default_datastore()
    if original_db is not None:
        os.environ["PORTFOLIO_ENGINE_DB"] = original_db
    else:
        os.environ.pop("PORTFOLIO_ENGINE_DB", None)
