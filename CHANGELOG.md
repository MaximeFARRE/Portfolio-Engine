# CHANGELOG

<!-- version list -->

## v0.1.5 (2026-11-18)


## v0.1.4 (2026-10-11)

### Features

- **analytics**: Multi-Regional Equity Market Monitor with 7 pillars (Valuation, Fundamentals, OECD CLI Cycle, Monetary Rates, Credit OAS, Price Momentum, and EUR Currency Translation)
- **analytics**: Authentic Fed Model Equity Risk Premium (ERP) calculations across US, Eurozone, Japan, and Emerging Markets
- **analytics**: Point-in-Time expanding percentiles (`expanding_percentile`) and Z-scores (`expanding_zscore`) without look-ahead bias
- **data**: Add `FinnhubProvider` supporting 80+ fundamental metrics, company profiles, insider transactions, and analyst recommendations
- **data**: Add `ShillerProvider` supporting Robert Shiller (Yale University / Multpl) secular S&P 500 CAPE, trailing P/E, and dividend yields from 1871 to present
- **data**: Add `AlfredProvider` for point-in-time archival vintage ingestion from St. Louis Fed ALFRED
- **mcp**: Expand tool catalog to 29 tools with `get_regional_equity_monitor`, `get_macro_series`, `get_vix_history`, `get_yield_curve_history`, `get_monetary_policy_history`, and `get_portfolio_macro_attribution`
- **ui**: Single-Screen Studio Regional Equity Monitor tab with valuation gauges, trend badges, and relative spread tables

### Bug Fixes

- **optimization**: Prevent Minimum Variance optimizer from collapsing into trivial 100% cash by enforcing explicit cash boundaries
- **data**: Maintain strict `None` integrity for missing macroeconomic forecasts instead of copying previous values
- **ui**: Improve contrast and readability in macroeconomic alerts synthesis

## v0.1.3 (2026-10-06)

### Bug Fixes

- **app**: Clarify in-sample analysis
  ([`416f0f0`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/416f0f05f745b86a02ecea760d34b114d930bfa5))

- **app**: Execute analysis through backtest engine
  ([`94cd093`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/94cd093e457088a24233301c81ab9a233850b7d8))

- **app**: Export tearsheets from analysis runs
  ([`fc1111d`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/fc1111d9cc7e5f72fb312f1965c4fcc88c86a110))

- **app**: Label current analysis as in-sample
  ([`fa9e5b0`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/fa9e5b0fdbc574a68c11102f1479e1cfc7c3e39c))

- **app**: Label out-of-sample results
  ([`011f497`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/011f497881751ad8b45655e87a526e9040f29dcc))

- **data**: Improve DuckDB lock conflict handling and add --db option to portfolio-mcp
  ([`7b77e8d`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/7b77e8db22ae753ddad85af963912d0cdae8a63e))

- **research**: Isolate infeasible candidates
  ([`322f436`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/322f43607883f8ea7895c5d8cec2616cc227de9e))

- **ui**: Display failed research candidates
  ([`beee68f`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/beee68f12c9a0fcbc2e363f15c783049335d854d))

- **ui**: Repair research tournament rendering
  ([`72b6a4d`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/72b6a4d90519e9bcd1acf94d616758cc3b78ee45))

### Code Style

- **mcp**: Apply ruff code formatting and clean up store typing
  ([`8010f7f`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/8010f7f7ba50b5c3e7ab48f35ae397363e27a79a))

- **ui**: Adopt institutional white theme and remove emojis across dashboard
  ([`ae26735`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/ae2673589e9caaedf652dd37b16628eefaabd2c0))

### Documentation

- Document Web Studio, MCP server, and DuckDB HTTP bridge architecture in README
  ([`f072a5e`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/f072a5e80b937c670df4c2149430f07be9937fbf))

- Update README, roadmap, project status, conventions, and changelog across all 12 phases
  ([`4853b85`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/4853b85a5a5445f3fc9fcaaf70cadc5ba2267840))

- **mcp**: Add MCP overview, tools reference catalog, and strategy schema
  ([`ae6d719`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/ae6d719e3597c27cca485c57ee7bf494e6078b6e))

### Features

- **api**: Add asset catalogue endpoint and enrich asset metadata
  ([`47fc7db`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/47fc7dba1f589b827d25b1a507c1092fe53fd6fa))

- **api**: Add optimization-lab endpoint and Markowitz frontier calculation
  ([`2d65d99`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/2d65d99eb3bf759d9a0a62a07ac32ff39c730dcb))

- **api**: Add research tournament and holdout endpoints
  ([`4e68965`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/4e6896545c414f0bac306e0c79ba9a9645a8263d))

- **api**: Add validation-simulation endpoint with Monte Carlo fan charts and cost sensitivity
  ([`c93e3b6`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/c93e3b6ce8cf26579196881651d551406ccedbff))

- **app**: Add drawdown duration analytics and enriched asset metadata
  ([`f44aa72`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/f44aa72aa7549a991789ff5511b87e34697f28cd))

- **app**: Add executable price adapters
  ([`7983227`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/7983227c93e51b3ea446ebef5deffdbb996c2ff9))

- **app**: Add full tearsheet metrics and top navigation header to Studio
  ([`27af9b9`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/27af9b98ceef2165020bc43bdbc69c760395e711))

- **app**: Add out-of-sample analysis mode
  ([`6fb9c9f`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/6fb9c9f08faa7c67e2a9dfbb2627230d2404f6ec))

- **app**: Configure out-of-sample evaluation
  ([`da213a9`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/da213a99ffffb945299ced577274b1e3de4d3f30))

- **app**: Display analysis provenance
  ([`07089ab`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/07089abe31c73647b3d99aa0d4455acd7981bc2d))

- **app**: Expose data provenance and validate weights
  ([`a97a443`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/a97a44344f5eed0cd5303713927726c1f3c829bd))

- **app**: Implement Phase 14 AI Research & Experiment Explorer in Studio Web UI
  ([`2a53e87`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/2a53e875ff4526b6be81cac311988257b31bacf5))

- **macro**: Add macroeconomic regimes and FRED indicators endpoint with tests
  ([`6168857`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/6168857eec717c29ffe6c80557a322ef1a648bd5))

- **mcp**: Implement FastAPI HTTP bridge to eliminate DuckDB file lock contention
  ([`1833784`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/18337840de99a4f5a9147ecfc321191fcb821e44))

- **mcp**: Implement milestone 1 mcp foundation with stdio transport, permissions, audit trail and
  capabilities tools
  ([`25427bc`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/25427bc92cc07a2c091c20c13fb8d7a3a1c341b8))

- **mcp**: Implement milestone 2 instrument resolver, isin validation and automated ingestion tools
  ([`dee85be`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/dee85be7454924d34075c94ec3fa26dfa1783526))

- **mcp**: Implement milestone 3 declarative strategy definitions, builder tools and persistent
  registry
  ([`12b3970`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/12b3970f4c683e602043967fcbb4ccf140073716))

- **mcp**: Implement milestone 4 backtest runner and granular experiment query tools
  ([`be3143d`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/be3143d81c9039d6925a3b89d994be532792ef14))

- **mcp**: Implement milestone 5 research tournament, pareto front, and strategy promotion
  ([`68664ca`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/68664ca3352f454fdd89dcba3120a7aeb70702f5))

- **research**: Implement tournament engine, pareto dominance, and experiment registry
  ([`b358523`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/b3585230231fe3a985b2c0eb97b2726bb9db09ab))

- **strategies**: Add PortfolioStrategy protocol and DataStore cache-aside
  ([`bac4702`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/bac470258bc3898ff824f2ae913f72c53f94f1ff))

- **strategies**: Implement Phase 13 systematic signals, volatility targeting, and regime overlays
  ([`191c463`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/191c463fd15ea822eb3a3ad0a26b06f287fb0c27))

- **ui**: Add Monte Carlo & Robustness tab with interactive fan chart and cost drag analysis
  ([`7578bf9`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/7578bf99cdea88940bb33162b563a7ba1ea06822))

- **ui**: Add Optimization Lab tab with Markowitz efficient frontier and strategy comparison matrix
  ([`7c24817`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/7c24817c3079970b28f6c3164caa3617704428d9))

- **ui**: Add Research Studio view with interactive Pareto frontier chart and holdout quarantine
  ([`1c898cf`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/1c898cfdffd25f19df44072ba537c966d795af5a))

- **ui**: Implement macro terminal with Dalio 4-quadrant regime matrix and multi-indicator chart
  ([`f1b08fe`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/f1b08fe1fbb0dc92f82fc348b7ea8ab67d1ab83b))

- **ui**: Move configuration to top panel with full asset names and benchmark selector
  ([`684d66a`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/684d66a81e804d8ae143a9fd9ca570f6d74d7436))

- **ui**: Redesign studio terminal with institutional white aesthetic and 30s decision flow
  ([`542b430`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/542b430217481e898becf94ec1d043c12fd23abf))

- **validation**: Implement continuous walk-forward backtest execution
  ([`7d2a45a`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/7d2a45a8b049097866998675c70c50587124b3ce))

### Refactoring

- **app**: Reuse engine for tearsheet valuation
  ([`0acc7af`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/0acc7af00e248edec9e1003ce6004fc45555ee40))

### Testing

- **app**: Cover oos and tearsheet boundaries
  ([`b473442`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/b473442f6018fe1b98fb4c1a767947ee4aebebe4))

- **research**: Cover infeasible candidate isolation
  ([`2302fc6`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/2302fc64a71df9b94f268309e8358c6fa1c39697))

- **research**: Use feasible portfolio bounds
  ([`37a54d1`](https://github.com/MaximeFARRE/Portfolio-Engine/commit/37a54d1173b1e1a57e766075a8d90822bdf78c84))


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
