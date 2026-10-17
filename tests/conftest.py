"""Global pytest configuration and fixtures for Portfolio Engine."""

from __future__ import annotations

import os
from collections.abc import Generator

import pytest

from portfolio_engine.data.store import reset_default_datastore


@pytest.fixture(autouse=True)
def setup_test_datastore() -> Generator[None, None, None]:
    """Ensure tests run against an isolated in-memory DuckDB datastore and mock email provider."""
    original_db = os.environ.get("PORTFOLIO_ENGINE_DB")
    original_resend = os.environ.get("RESEND_API_KEY")
    os.environ["PORTFOLIO_ENGINE_DB"] = ":memory:"
    os.environ.pop("RESEND_API_KEY", None)
    reset_default_datastore()
    yield
    reset_default_datastore()
    if original_db is not None:
        os.environ["PORTFOLIO_ENGINE_DB"] = original_db
    else:
        os.environ.pop("PORTFOLIO_ENGINE_DB", None)
    if original_resend is not None:
        os.environ["RESEND_API_KEY"] = original_resend
    else:
        os.environ.pop("RESEND_API_KEY", None)
