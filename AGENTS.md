# AGENTS.md

## Project Mission

Build a professional-grade Portfolio Research, Risk, Optimization and Backtesting Engine.

The system must eventually support:
- financial data ingestion and normalization
- portfolio accounting
- risk analytics
- portfolio optimization
- systematic strategies
- realistic backtesting
- out-of-sample validation
- stress testing
- performance attribution
- portfolio monitoring
- reporting

The priority is NOT feature count.

The priorities are:

1. Financial correctness
2. Reproducibility
3. Testability
4. Simplicity
5. Modularity
6. Maintainability
7. Performance
8. UI / presentation

A sophisticated model built on incorrect data or a biased backtest is considered worse than a simple correct model.


# Engineering Principles

Follow these principles strictly.

## 1. Think First

Before modifying code:

- understand the requested goal
- inspect the relevant existing code
- identify dependencies and side effects
- identify financial assumptions
- identify edge cases
- propose the smallest reasonable implementation

For non-trivial tasks, write a short implementation plan before coding.

Do not start coding immediately when the problem is ambiguous.


## 2. Simplicity First

Prefer the simplest correct implementation.

Avoid:
- premature abstraction
- unnecessary design patterns
- speculative features
- large dependency trees
- clever code
- hidden magic
- premature optimization

Do not create abstractions until there is a real use case for them.


## 3. Surgical Changes

Modify only what is necessary for the current task.

Do not:
- refactor unrelated code
- rename unrelated files
- reorganize modules without need
- add unrelated features
- change public APIs unnecessarily

If a larger refactor appears necessary, explain why before doing it.


## 4. Goal-Driven Execution

Every task must have:

- a clear objective
- explicit acceptance criteria
- tests
- a definition of done

Do not stop at "the code runs".

The task is complete only when the requested behavior is demonstrated.


# Quantitative Finance Rules

These rules are mandatory.

## No Look-Ahead Bias

At time t, a model may only use information that would have been available at time t.

Signals based on closing data at t cannot normally earn the return that occurred during t.

Execution timing must always be explicit.


## Point-in-Time Thinking

Whenever applicable, distinguish:

- observation date
- publication date
- availability date
- execution date

Never silently assume revised or future information was historically available.


## Total Return

Performance calculations must explicitly state whether they use:

- price returns
- total returns
- adjusted prices

Dividends, splits and distributions must not be silently ignored.


## Costs Matter

Backtests must eventually support:

- management fees
- ETF expense ratios
- transaction costs
- bid/ask spread
- slippage
- financing / borrowing cost
- leverage cost
- taxes when explicitly requested

Zero-cost assumptions must be explicit.


## Daily Leveraged ETFs

Never approximate a daily-reset leveraged ETF by simply multiplying long-term returns by its leverage factor.

Daily compounding, financing costs, fees and volatility drag must be respected.


## Benchmark Everything

Important financial calculations must be validated against at least one of:

- an analytically known result
- a manually calculated example
- an independent trusted library
- a second implementation
- real published instrument data

Never trust an implementation only because its output looks plausible.


## Optimization

Never present the numerically optimal parameter as automatically meaningful.

Prefer:
- stable parameter regions
- robustness
- low sensitivity
- out-of-sample performance

over isolated historical maxima.


## Backtest Integrity

Research results must distinguish:

- in-sample
- validation
- out-of-sample
- walk-forward
- full-history descriptive results

Do not call a period "out-of-sample" if it influenced model design.


# Software Architecture Principles

Business logic must not depend on the UI.

Strategies must not implement their own:
- performance engine
- risk engine
- transaction accounting
- backtesting infrastructure

Shared functionality belongs in shared modules.

Keep separate concepts separate:

Data
→ Estimation
→ Portfolio
→ Strategy
→ Execution
→ Backtest
→ Risk
→ Validation
→ Attribution
→ Reporting


# Codebase Architecture & File Sitemap

To avoid blind file searches, navigate directly to the authoritative domain module:

| Domain | Authoritative Path | Key Responsibilities |
| :--- | :--- | :--- |
| **Data Providers** | `src/portfolio_engine/data/providers.py` | Stooq, Yahoo, FRED, ALFRED (PIT vintages), Finnhub, Shiller |
| **Data Store & Storage** | `src/portfolio_engine/data/store.py` | DuckDB `macro_series`, `market_bars`, `ensure_macro_series` |
| **Regional Equity & Valuation** | `src/portfolio_engine/analytics/regional_equity.py` | 7 regional pillars, ETF holdings multiples, ERP, OECD CLI |
| **Core Analytics** | `src/portfolio_engine/analytics/` | Returns, volatility, drawdowns, Sharpe, Sortino, Calmar |
| **Optimizers** | `src/portfolio_engine/optimization/` | Equal Weight, MinVar, MVO, Max Sharpe, ERC, MaxDiv, HRP, Min CVaR |
| **Backtesting Engine** | `src/portfolio_engine/backtest/engine.py` | Order generation, next-observation fill, financing & costs |
| **Portfolio Accounting** | `src/portfolio_engine/portfolio/` | Positions, allocations, rebalancing, NAV tracking |
| **Validation & Splits** | `src/portfolio_engine/validation/` | Chronological train/val/OOS splits, walk-forward, sensitivity |
| **Tournament Research** | `src/portfolio_engine/research/` | Tournament sweep, Pareto multi-objective ranking, holdout quarantine |
| **Factor Risk & Attribution** | `src/portfolio_engine/factors/`, `attribution/` | CAPM, Carino multi-period, Dalio 4-quadrant macro regimes |
| **MCP Server & Agent Tools** | `src/portfolio_engine/mcp/` | Model Context Protocol server, stdio transport, 29 tools |
| **API & Web Studio** | `src/portfolio_engine/app/` | FastAPI REST endpoints, schemas, and Single-Screen Studio UI |


# Testing Standards

All meaningful financial logic requires tests.

Use:
- unit tests
- regression tests
- integration tests where appropriate
- golden/reference tests for critical calculations

Tests must include edge cases such as:

- empty inputs
- NaNs
- missing dates
- constant prices
- zero volatility
- extreme losses
- non-overlapping calendars
- invalid weights
- leverage
- cash
- negative returns near -100%

Never weaken or delete a failing test merely to make the suite pass.

## Fast Test Feedback Loop
- **During development**: Always run targeted test files (e.g. `uv run pytest tests/test_regional_equity.py`) to get feedback in 2-5 seconds.
- **Never run full suite repeatedly**: The full test suite has 375+ tests and takes ~2 minutes. Run it only upon task completion.
- **Mock external networks**: Network calls in tests must always be mocked or use `:memory:` store fixtures.



# Numerical Standards

Financial computations must:

- avoid silent rounding
- use explicit annualization assumptions
- clearly define trading days assumptions
- handle NaN/inf deliberately
- validate weights and dimensions
- avoid hidden forward filling

Default trading days may be 252 when appropriate, but must not be hardcoded everywhere.


# Dependencies

Before adding a dependency:

1. verify that the standard library or an existing dependency is insufficient
2. explain what problem the dependency solves
3. prefer mature, maintained libraries
4. isolate external-library-specific code when possible


# Code Quality

Use:

- Python type hints
- concise docstrings for public APIs
- descriptive names
- small functions
- deterministic behavior
- explicit configuration
- structured logging instead of random print statements in production code

Avoid giant modules and giant functions.


# Reproducibility

A research run must eventually be reproducible from:

- configuration
- dataset/version
- code version
- parameters
- execution date
- random seed where applicable


# Performance

Correctness first.

Do not optimize without profiling.

Prefer vectorized NumPy/Polars operations when they improve performance without harming clarity.

Use Numba/Rust/C++ only after identifying a measured bottleneck.


# Workflow for Every Task

Before coding:

1. Restate the objective.
2. Inspect relevant files.
3. Identify assumptions.
4. Write a short plan.

Then:

5. Implement the smallest correct change.
6. Add/update tests.
7. Run targeted tests.
8. Run the full relevant test suite.
9. Review the diff.

Finally report:

- what changed
- why
- tests run
- assumptions
- limitations
- any remaining risks


# Deployment & Cloud Operations Policy

## Never Auto-Deploy to Vercel on Code Modifications

- **No Automatic Cloud Deployments**: The agent MUST NEVER run `vercel --prod` or perform cloud deployments automatically after each modification.
- **Explicit User Confirmation Required**: The agent's role is to propose and indicate when a deployment to production is ready and relevant. The deployment command is executed ONLY AFTER the user explicitly confirms it in the chat.
- **Local Validation First**: Code and logic must be developed, tested (`uv run pytest`), and verified locally before proposing a cloud deployment.


# Review Mode

When asked to review code:

Do not immediately rewrite it.

First look specifically for:

1. financial errors
2. look-ahead bias
3. survivorship bias
4. incorrect return calculations
5. execution timing errors
6. accounting errors
7. numerical instability
8. edge cases
9. unnecessary complexity
10. insufficient tests


# Definition of Done

A feature is not complete because it produces output.

It is complete when:

- behavior is specified
- implementation is understandable
- tests pass
- financial assumptions are explicit
- important edge cases are covered
- no unrelated code was modified
- results can be reproduced

# Current Local Research Priorities

- Work locally: `uv run python -m portfolio_engine.app.cli`. Cloud work is deferred.
- Start from the domain map above and read only the relevant sections of `FINANCIAL_CONVENTIONS.md` and the relevant tests.
- For vintage import examples and limitations, see `docs/DATA_PROVIDERS.md` §3.
- Current FRED history is revised, not point-in-time. Macro regime research requires ALFRED vintage snapshots; missing coverage produces no regime. Snapshots ingested before next-day availability must be reimported.
- A vintage date does not establish an intraday release time; ALFRED snapshots become available on the following UTC day.
- Select tournament candidates using validation; retain OOS and holdout for evaluation, and disclose if either influenced research.
- Run targeted tests first. Tests must mock external network requests.
