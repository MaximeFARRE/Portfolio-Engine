# Portfolio Research Engine

A reproducible, testable foundation for quantitative portfolio research.

The project has completed all 12 development roadmap phases. It provides canonical
simple, logarithmic, cumulative, CAGR, arithmetic annualized return, volatility,
drawdown, and risk-adjusted return calculations, plus a long-only single-currency
portfolio core with positions, target weights, cash, valuation, rebalancing, and NAV.
It provides a deterministic backtesting engine with next-observation execution,
proportional costs, slippage, financing, and explicit leverage. It provides train/test,
walk-forward, and rolling out-of-sample validation, parameter sensitivity, robustness
summaries, and benchmark comparison. It provides covariance estimation, historical
VaR/CVaR, covariance risk decomposition, Black-Litterman estimation, eight portfolio
optimizers (Equal Weight, Minimum Variance, Mean-Variance, Maximum Sharpe, Equal Risk
Contribution, Maximum Diversification, HRP, Minimum CVaR), factor models & attribution,
automated tearsheet reporting, a modern Single-Screen Portfolio Research Studio with
FastAPI backend, an automated Research Tournament engine with multi-objective Pareto
frontier exploration, and a Model Context Protocol (MCP) server for autonomous AI agents.

## Requirements

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/)

## Local setup

```bash
uv sync --all-groups
```

## Launch Portfolio Studio Web App

```bash
uv run python -m portfolio_engine.app.cli
```
Then open `http://127.0.0.1:8000` in your browser.

## Launch Model Context Protocol (MCP) Server

Connect Claude Desktop, Cursor, ChatGPT, or autonomous AI agents via stdio:

```bash
# Run with default RUN permissions
uv run portfolio-mcp

# Run with full administration privileges
PORTFOLIO_MCP_ROLE=ADMIN uv run portfolio-mcp
```

For complete MCP setup and reference manuals:
- **[MCP Architecture & Setup Guide](MCP.md)**
- **[MCP Tool Catalog (29 Tools)](MCP_TOOLS.md)**
- **[Declarative Strategy Schema & Examples](STRATEGY_SCHEMA.md)**

## Development checks

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy src
uv run pytest
```

## Project layout

```text
src/portfolio_engine/
├── app/             FastAPI application, REST API schemas, and Web Studio SPA
├── core/            Instruments and logging configuration
├── data/            DuckDB store, providers (Stooq, Yahoo, FRED, ALFRED, Finnhub, Shiller), and total return
├── analytics/       Returns, volatility, drawdowns, ratios, and multi-regional equity monitor
├── portfolio/       Positions, allocation accounting, rebalancing, and NAV
├── backtest/        Order generation, execution, financing, and deterministic backtesting
├── risk/            Sample/EWMA/Ledoit-Wolf covariance, VaR, CVaR, Euler risk contributions
├── estimation/      Black-Litterman prior-view reverse optimization
├── optimization/    Equal Weight, MinVar, MVO, Max Sharpe, ERC, MaxDiv, HRP, Min CVaR
├── strategies/      Declarative definitions, constraints feasibility, and StrategyRegistry
├── validation/      Chronological splits, sensitivity, walk-forward, benchmark comparison
├── research/        Tournament engine, multi-objective Pareto ranking, and holdout quarantine
├── factors/         CAPM, multi-factor regression, systematic and specific risk decomposition
├── attribution/     Brinson-Fachler, Brinson-Hood-Beebower, and multi-period Carino linking
├── reporting/       Tearsheets (HTML/MD/JSON) and allocation drift/risk surveillance alerts
└── mcp/             Model Context Protocol server, stdio transport, role permissions & audit
tests/               Automated test suite (375+ passing unit and integration tests)
examples/            Executable research examples and smoke tests
```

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

## Analytics conventions

- Volatility uses sample standard deviation (`ddof=1`) and square-root-of-time
  annualization.
- Sharpe and Sortino accept a scalar effective annual risk-free rate (zero by
  default), converted geometrically to the return frequency.
- Sortino uses downside deviation across all periods, with the risk-free rate
  as its target.
- Calmar is geometric annualized return divided by absolute maximum drawdown.
  It is undefined when there has been no drawdown.

## Portfolio-core conventions

- Instruments and portfolios use a single explicit base currency; no FX rate is
  inferred or applied.
- Phase 2 portfolios are long-only, with non-negative cash and weights that
  sum to 100% including cash.
- Rebalancing is instantaneous at the supplied prices, with zero transaction
  costs. Orders, execution timing, costs, financing, borrowing and leverage
  are deliberately deferred to Phase 3.
- NAV valuation requires positive, finite, timestamped prices and never
  forward-fills missing data.

## Backtest conventions

- A target allocation signalled using prices at `t` is executed at the next
  supplied observable market-price observation, never at `t`.
- Optional adjusted/total-return prices are kept separate from executable
  prices; their excess holding-period return is modeled as reinvestment.
- Transaction costs apply to absolute executed notional. Buys receive adverse
  upward slippage and sells adverse downward slippage.
- Non-leveraged buys are cash-feasible after costs and slippage; borrowing must
  be explicitly enabled by the target allocation.
- Cash borrowing and short borrowing are charged at configurable effective
  annual rates, compounded over actual calendar-day gaps in dated backtests.
- The engine records fills, holdings and NAV deterministically. It has no
  implicit forward filling, price inference, or cost-free same-bar execution.

## Validation conventions

- Train periods always precede their test periods. Walk-forward refits are
  evaluated only on their following OOS windows.
- OOS windows may not overlap when their returns are combined; this prevents an
  observation from being counted twice.
- Parameter grids are evaluated exhaustively and deterministically. The caller
  supplies the metric, so its financial interpretation remains explicit.
- Strategy and benchmark returns must use exactly the same complete timestamps;
  no calendar alignment or filling is inferred.

## Risk conventions

- Historical covariance uses the sample estimator. EWMA uses normalized
  exponential weights; its zero-mean second-moment variant is explicit.
- Ledoit-Wolf uses a scaled-identity shrinkage target and a maximum-likelihood
  empirical covariance. Annualization is opt-in for all covariance estimators.
- Historical VaR and CVaR are losses, using a conservative discrete quantile.
  A negative VaR therefore means the selected historical loss quantile is a gain.
- Marginal, component, and normalized risk contributions use the supplied
  covariance matrix and Euler decomposition of portfolio volatility.

## Web Studio & REST API

Portfolio Engine includes an interactive Quantitative Research Web Studio and FastAPI REST backend:

```bash
# Launch the Portfolio Engine Studio on http://127.0.0.1:8000
uv run python -m portfolio_engine.app.cli
```

Features exposed in the Studio:
- Interactive Markowitz Efficient Frontier and 8 quantitative allocators
- Dalio 4-quadrant macroeconomic regime detection
- Monte Carlo forward fan chart simulations
- Strategy research tournaments with train/val/OOS and holdout quarantine
- Full tearsheet reporting (HTML, JSON, Markdown)

## Model Context Protocol (MCP) Server

Portfolio Engine provides a stdio MCP server (`portfolio-mcp`) allowing AI assistants (Claude, Cursor, Codex) to directly query the database, ingest market data, formulate strategies, run institutional backtests, and explore Pareto frontiers.

```json
{
  "mcpServers": {
    "portfolio-engine": {
      "command": "uv",
      "args": [
        "--directory",
        "/path/to/Portfolio-Engine",
        "run",
        "portfolio-mcp",
        "--role",
        "ADMIN"
      ]
    }
  }
}
```

### Architecture & DuckDB Concurrency Bridge

DuckDB enforces single-process write locks on `.duckdb` files. When running both the Studio Web App and an MCP AI client concurrently:
- **FastAPI** acts as the sole write owner of `data/portfolio_engine.duckdb`.
- **`portfolio-mcp`** automatically detects the running FastAPI server (`http://127.0.0.1:8000` or `PORTFOLIO_ENGINE_API_URL`) and routes tool executions via the `/api/mcp/invoke` HTTP bridge.
- **Standalone fallback**: When the FastAPI server is not running, `portfolio-mcp` connects directly to DuckDB.

