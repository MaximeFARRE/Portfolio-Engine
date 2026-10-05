# Contributing to Portfolio Engine

## Development setup

Use Python 3.12+ and [uv](https://docs.astral.sh/uv/):

```bash
# Install dependencies
uv sync --all-groups

# Code formatting & linting
uv run ruff format --check .
uv run ruff check .

# Static type checking
uv run mypy src

# Run test suite
PORTFOLIO_ENGINE_DB=":memory:" uv run pytest
```

## Pull requests & Commit Policy

1. **Granular Commits**: Follow the Conventional Commits specification (e.g. `feat(mcp): ...`, `fix(backtest): ...`, `test(risk): ...`). Keep commits atomic and focused on single coherent units of work.
2. **Quantitative Correctness**: Document all financial assumptions (lookback windows, annualization factors, execution lag). Strictly prevent look-ahead bias, retroactive price mutations, or implicit forward fills.
3. **Automated Testing**: Any new financial logic, optimizer, or MCP tool requires dedicated unit, integration, and edge-case tests.
4. **CI Standards**: `ruff`, `mypy src`, and the full `pytest` suite must pass cleanly without warnings or type errors before submitting.

