# Contributing to Portfolio Engine

## Development setup

Use Python 3.12+ and [uv](https://docs.astral.sh/uv/):

```bash
uv sync --all-groups
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv run pytest
```

## Pull requests

Keep pull requests focused, document financial assumptions, and include tests
for meaningful financial logic and relevant edge cases. Do not introduce
look-ahead bias, hidden forward fills, or implicit total-return assumptions.

Use Conventional Commit titles, for example `feat(risk): add expected shortfall`
or `fix(backtest): reject same-bar execution`. CI must pass before merge.

Every pull request merged into `main` creates a patch release automatically.
Use the manual release workflow only for an intentional minor or major release.
