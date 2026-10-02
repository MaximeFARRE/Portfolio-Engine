# Portfolio Research Engine

A reproducible, testable foundation for quantitative portfolio research.

The project is in Phase 1. It currently provides canonical simple,
logarithmic, and cumulative return calculations. It does not yet include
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
