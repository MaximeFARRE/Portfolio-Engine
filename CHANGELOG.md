# CHANGELOG

<!-- version list -->

## v0.5.0 (2026-10-06)

### Features

- **Model Context Protocol (MCP) Server**: Full stdio-based AI orchestration layer (`portfolio-mcp` CLI) with 21 quantitative domain tools.
- **Hierarchical Role Permissions**: Granular access control (`READ`, `RUN`, `WRITE`, `ADMIN`) via `PORTFOLIO_MCP_ROLE`.
- **Automated Instrument Ingestion**: ISO 6166 ISIN validation (Luhn mod-10) and Yahoo Finance listing resolver with ambiguity detection.
- **Declarative Strategy Builder**: Pydantic v2 strategy schemas, algebraic feasibility verification ($\sum lb \le 1 \le \sum ub$), and persistent DuckDB registry (`StrategyRegistry`, `STRAT-XXXXX`).
- **Token-Conscious Experiment Registry**: Downsampled NAV trajectories, top drawdown episodes, and historical allocation weight queries (`EXP-XXXXX`).
- **Strategy Tournament & Pareto Promotion**: Multi-objective non-dominated front exploration and direct candidate-to-strategy promotion.
- **Audit & Observability**: Thread-safe in-memory ring buffer recording tool execution timings, status, and machine-actionable error codes (`McpError`).

### Documentation

- Added comprehensive guides: `MCP.md`, `MCP_TOOLS.md`, and `STRATEGY_SCHEMA.md`.

---

## v0.4.0 (2026-10-04)

### Features

- **Research Tournament Engine**: Systematic sweep across candidate models over chronological Train, Validation, and Walk-Forward OOS windows.
- **Holdout Quarantine**: Enforced isolation of out-of-sample holdout periods to prevent data snooping.
- **Multi-Objective Pareto Dominance**: Fast non-dominated sorting (`non_dominated_sort`) balancing Sharpe, CAGR, Max Drawdown, and Turnover.
- **DuckDB Research Registry**: Persistent storage for tournament experiments and candidate records (`ExperimentRegistry`).

---

## v0.3.0 (2026-10-04)

### Features

- **Portfolio Studio Web Application**: Modern Fintech SPA with dark-mode aesthetic and zero-framework Vanilla CSS/JS client.
- **Decoupled FastAPI Backend**: Production endpoints for optimization (`/api/optimize`), backtesting (`/api/backtest`), and tearsheets (`/api/tearsheet`).
- **Interactive Visualizers**: Multi-series NAV and Drawdown charts with hover inspection crosshairs, asset allocation donuts, and Euler marginal risk contribution tables.
- **Deep-Dive Tabs**: Historical crisis stress replay (2008 GFC, 2020 Covid), CAPM factor regression, drift surveillance alerts, and monthly returns heatmap.

---

## v0.2.0 (2026-10-03)

### Features

- **8 Portfolio Optimizers**: Equal Weight, Minimum Variance (Ledoit-Wolf & sample), Mean-Variance, Maximum Sharpe, Equal Risk Contribution (ERC), Maximum Diversification, Hierarchical Risk Parity (HRP), and Minimum CVaR.
- **Black-Litterman Estimation**: Reverse optimization combining market cap priors with subjective view matrices.
- **Performance Attribution**: Brinson-Fachler, Brinson-Hood-Beebower, and Carino multi-period compounding.
- **Risk Decomposition**: Euler marginal, component, and percentage volatility contributions.

---

## v0.1.2 (2026-10-03)

### Features

- **app**: Implement Phase 10 Portfolio Studio web application and API
  ([`b454f50`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/b454f50f5741cd2aa6150758edff03c44fc01a51))

---

## v0.1.1 (2026-10-03)

### Chores

- Establish GitHub repository automation ([`1393364`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/1393364af6d40a22f95080ce6d7742d38ef0fa33))

---

## v0.1.0 (2026-10-03)

- Initial Release

