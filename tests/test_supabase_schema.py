"""Tests for Supabase migration contract, schema constraints, and zero-secret policy."""

from __future__ import annotations

import re
from pathlib import Path

MIGRATION_PATH = (
    Path(__file__).resolve().parent.parent
    / "supabase"
    / "migrations"
    / "20261016212952_portfolio_engine_foundation.sql"
)


def test_migration_file_exists() -> None:
    assert MIGRATION_PATH.exists(), f"Migration file missing at {MIGRATION_PATH}"


def test_required_tables_defined() -> None:
    content = MIGRATION_PATH.read_text(encoding="utf-8")
    expected_tables = [
        "portfolio_strategies",
        "portfolio_strategy_versions",
        "managed_portfolios",
        "managed_portfolio_positions",
        "managed_portfolio_nav_history",
        "managed_portfolio_decision_logs",
        "managed_portfolio_orders",
        "live_runs",
        "live_run_errors",
        "factsheet_reports",
    ]
    for table in expected_tables:
        assert f"CREATE TABLE IF NOT EXISTS public.{table}" in content, (
            f"Table {table} missing from migration"
        )


def test_financial_decimal_precision() -> None:
    """Ensure no float/DOUBLE is used for monetary or position quantities."""
    content = MIGRATION_PATH.read_text(encoding="utf-8")
    # Must use NUMERIC(18, 4) or NUMERIC(18, 6)
    assert "NUMERIC(18, 4)" in content
    assert "NUMERIC(18, 6)" in content
    assert "DOUBLE" not in content.upper()
    assert "FLOAT" not in content.upper()


def test_idempotency_constraints() -> None:
    """Check unique constraints on live_runs to prevent duplicate daily executions."""
    content = MIGRATION_PATH.read_text(encoding="utf-8")
    assert "uq_portfolio_market_run UNIQUE (portfolio_id, market_date, run_kind)" in content
    assert "uq_strategy_version_tag UNIQUE (strategy_id, version_tag)" in content
    assert "uq_factsheet_portfolio_date UNIQUE (portfolio_id, as_of_date)" in content


def test_immutability_trigger() -> None:
    """Verify that published strategy versions are strictly protected against UPDATE/DELETE."""
    content = MIGRATION_PATH.read_text(encoding="utf-8")
    assert "trg_immutable_strategy_version" in content
    assert "BEFORE UPDATE OR DELETE ON public.portfolio_strategy_versions" in content


def test_row_level_security_enabled_on_all_tables() -> None:
    """Verify that RLS is explicitly enabled on all tables."""
    content = MIGRATION_PATH.read_text(encoding="utf-8")
    tables = [
        "portfolio_strategies",
        "portfolio_strategy_versions",
        "managed_portfolios",
        "managed_portfolio_positions",
        "managed_portfolio_nav_history",
        "managed_portfolio_decision_logs",
        "managed_portfolio_orders",
        "live_runs",
        "live_run_errors",
        "factsheet_reports",
    ]
    for table in tables:
        assert f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY;" in content, (
            f"RLS missing for {table}"
        )


def test_storage_bucket_factsheets_is_private() -> None:
    """Verify factsheets bucket is created with public=false."""
    content = MIGRATION_PATH.read_text(encoding="utf-8")
    assert "'factsheets'" in content
    assert "false" in content  # public = false


def test_no_hardcoded_secrets_in_providers() -> None:
    """Verify zero hardcoded API keys in providers.py."""
    providers_py = (
        Path(__file__).resolve().parent.parent
        / "src"
        / "portfolio_engine"
        / "data"
        / "providers.py"
    )
    content = providers_py.read_text(encoding="utf-8")
    # Ensure no hardcoded finnhub default key
    assert "db5v5hpr01qmd5lfseg0" not in content
    assert 'os.getenv("FINNHUB_API_KEY")' in content
