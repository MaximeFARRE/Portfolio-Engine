# Portfolio Research Engine

A reproducible, testable foundation for quantitative portfolio research.

The project is in Phase 1. It currently provides canonical simple,
logarithmic, cumulative, CAGR, and arithmetic annualized return calculations.
It does not yet include
portfolio models, strategies, execution, or backtesting.

## Requirements

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/)

## Local setup

```bash
uv sync --all-groups
```

## Development checks

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv run pytest
```

## Project layout

```text
src/portfolio_engine/  Python package
tests/                 Automated tests
```

Future domain modules will be introduced only when their corresponding roadmap
phase begins.

## Return data convention

Return functions calculate the return of the exact series supplied to them.
They do not adjust raw prices or infer distributions, splits, or total returns.
For investment performance, callers must provide an explicitly documented
adjusted-price or total-return series; data-source and adjustment methodology
belong to the future data layer.

## SPY demonstration

```bash
uv run python examples/spy_summary.py
```

The demonstration downloads Yahoo Finance daily adjusted prices for SPY and
prints the currently implemented return metrics. Yahoo's requested end date is
exclusive; the data remains subject to Yahoo's adjustment methodology.
