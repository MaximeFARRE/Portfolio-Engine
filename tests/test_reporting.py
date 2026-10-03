"""Tests for PortfolioTearsheet generation, JSON, Markdown, and HTML exporters."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.reporting.formats import (
    tearsheet_to_html,
    tearsheet_to_json,
    tearsheet_to_markdown,
)
from portfolio_engine.reporting.tearsheet import (
    PortfolioTearsheet,
    generate_tearsheet,
)


@pytest.fixture
def sample_nav_and_benchmark() -> tuple[pd.Series[float], pd.Series[float]]:
    dates = pd.date_range("2020-01-01", periods=250, freq="B")
    np.random.seed(42)

    p_rets = np.random.normal(0.0006, 0.01, size=250)
    b_rets = np.random.normal(0.0004, 0.012, size=250)

    p_nav = pd.Series(100.0 * np.cumprod(1.0 + p_rets), index=dates)
    b_nav = pd.Series(100.0 * np.cumprod(1.0 + b_rets), index=dates)
    return p_nav, b_nav


def test_generate_tearsheet(
    sample_nav_and_benchmark: tuple[pd.Series[float], pd.Series[float]],
) -> None:
    p_nav, b_nav = sample_nav_and_benchmark

    sheet = generate_tearsheet(
        p_nav,
        title="Test Portfolio Tearsheet",
        benchmark_nav_or_returns=b_nav,
        is_nav=True,
    )

    assert isinstance(sheet, PortfolioTearsheet)
    assert sheet.title == "Test Portfolio Tearsheet"
    assert sheet.performance.total_observations == 249
    assert sheet.performance.cagr > -1.0
    assert sheet.performance.annualized_volatility > 0.0
    assert sheet.performance.maximum_drawdown <= 0.0

    assert sheet.tail_risk.var_95 > 0.0
    assert sheet.tail_risk.cvar_95 >= sheet.tail_risk.var_95

    assert isinstance(sheet.monthly_returns, pd.DataFrame)
    assert not sheet.monthly_returns.empty

    assert sheet.benchmark is not None
    assert np.isclose(sheet.benchmark.beta, 1.0, atol=1.5)


def test_tearsheet_to_json(
    sample_nav_and_benchmark: tuple[pd.Series[float], pd.Series[float]],
) -> None:
    p_nav, b_nav = sample_nav_and_benchmark
    sheet = generate_tearsheet(p_nav, benchmark_nav_or_returns=b_nav)

    json_str = tearsheet_to_json(sheet)
    parsed = json.loads(json_str)

    assert parsed["title"] == "Portfolio Performance Tearsheet"
    assert "performance" in parsed
    assert "cagr" in parsed["performance"]
    assert "tail_risk" in parsed
    assert "benchmark" in parsed


def test_tearsheet_to_markdown(
    sample_nav_and_benchmark: tuple[pd.Series[float], pd.Series[float]],
) -> None:
    p_nav, b_nav = sample_nav_and_benchmark
    sheet = generate_tearsheet(p_nav, benchmark_nav_or_returns=b_nav)

    md_str = tearsheet_to_markdown(sheet)
    assert "# Portfolio Performance Tearsheet" in md_str
    assert "Executive Performance Overview" in md_str
    assert "Risk & Tail Distribution" in md_str
    assert "Benchmark Comparison" in md_str


def test_tearsheet_to_html(
    sample_nav_and_benchmark: tuple[pd.Series[float], pd.Series[float]],
) -> None:
    p_nav, b_nav = sample_nav_and_benchmark
    sheet = generate_tearsheet(p_nav, benchmark_nav_or_returns=b_nav)

    html_str = tearsheet_to_html(sheet, nav_series=p_nav)
    assert "<!DOCTYPE html>" in html_str
    assert "<svg" in html_str
    assert "Key Performance Indicators" in html_str
    assert "Monthly & Annual Performance Matrix" in html_str
