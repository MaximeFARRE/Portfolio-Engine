# Portfolio Engine MCP Tools Reference

Complete reference catalog of all tools exposed by the **Portfolio Engine** Model Context Protocol (MCP) server.

---

## Tool Summary by Domain

| Domain | Tool | Required Role | Summary |
| :--- | :--- | :---: | :--- |
| **System** | `get_engine_status` | `READ` | Engine operational status, database stats, active role. |
| | `get_strategy_capabilities` | `READ` | Supported optimizers, estimators, and parameter options. |
| | `get_audit_trail` | `READ` | Recent invocations, execution timings, and error traces. |
| **Instruments** | `add_instrument_by_isin` | `WRITE` | Validate ISIN (Luhn), resolve Yahoo listing, fetch bars into DuckDB. |
| | `get_instrument` | `READ` | Fetch instrument metadata and cached status. |
| | `search_instruments` | `READ` | Keyword and ISIN search across database. |
| | `refresh_instrument` | `WRITE` | Download latest market bars for an existing symbol. |
| | `remove_instrument` | `ADMIN` | Delete instrument and market history from database. |
| | `list_cached_instruments` | `READ` | Catalog of all cached assets with observation date ranges. |
| | `get_data_quality` | `READ` | Identify missing dates, NaN prices, zero volume anomalies. |
| **Strategies** | `create_strategy` | `WRITE` | Validate and register a new strategy definition (`STRAT-XXXXX`). |
| | `validate_strategy` | `READ` | Dry-run feasibility validation ($\sum lb \le 1 \le \sum ub$). |
| | `get_strategy` | `READ` | Load strategy specification by ID. |
| | `list_strategies` | `READ` | List all registered strategies. |
| | `clone_strategy` | `WRITE` | Duplicate strategy with selective parameter overrides. |
| | `delete_strategy` | `ADMIN` | Permanently remove strategy definition. |
| **Optimization & Macro** | `get_regional_equity_monitor` | `READ` | Multi-regional equity dashboard: 7 pillars, valuations, Fed model ERP, and CLI spreads. |
| | `get_macro_regimes` | `READ` | Ray Dalio 4-quadrant growth/inflation, 10Y-2Y yield curve spread, and asset tilts. |
| | `get_macro_series` | `READ` | Historical observations for macroeconomic series Point-in-Time. |
| | `get_vix_history` | `READ` | CBOE VIX historical time series, percentiles, and market volatility regime. |
| | `get_fear_and_greed_index` | `READ` | Multi-factor sentiment index, historical moving averages, and classification. |
| | `get_yield_curve_history` | `READ` | 10Y-2Y Treasury yield curve slope (T10Y2Y) and recession inversion status. |
| | `get_monetary_policy_history` | `READ` | Federal Funds rate series and central bank stance classification. |
| | `get_portfolio_macro_attribution` | `READ` | Portfolio performance decomposed across Dalio macroeconomic quadrants. |
| | `refresh_macro_historical_data` | `WRITE` | Check/refresh historical ALFRED macroeconomic series with vintage safeguards. |
| | `compute_efficient_frontier` | `READ` | Markowitz Efficient Frontier curve, Tangency portfolio, and Min Variance weights. |
| | `run_validation_simulation` | `RUN` | Forward Monte Carlo fan chart projection and transaction cost sensitivity curve. |
| **Backtesting & Risk** | `run_backtest` | `RUN` | Execute next-observation backtest, record `EXP-XXXXX`. |
| | `get_experiment_summary` | `READ` | High-level KPIs (low token footprint). |
| | `get_experiment_metrics` | `READ` | Detailed statistics: win rate, best/worst days, Sharpe, Sortino. |
| | `get_experiment_nav` | `READ` | Downsampled NAV trajectory (`monthly`, `weekly`, `daily`). |
| | `get_experiment_drawdowns` | `READ` | Chronological list of top 5 deepest drawdown episodes. |
| | `get_experiment_allocations`| `READ` | Exact historical asset weights at each rebalance period. |
| | `get_experiment_risk` | `READ` | Parametric and historical VaR & CVaR (95%, 99%). |
| | `get_experiment_stress_test` | `READ` | Historical crisis replay (2008 GFC, 2020 Covid, Rate shock) and CAPM market beta. |
| | `list_experiments` | `READ` | Recent backtest runs with summary stats. |
| | `compare_experiments` | `READ` | Multi-experiment cross-comparison matrix. |
| | `export_tearsheet` | `READ` | Export institutional tearsheet in Markdown, JSON, or HTML. |
| **Research** | `run_strategy_tournament` | `RUN` | Train/Val/OOS tournament across 8 optimizers with quarantined holdout. |
| | `get_pareto_front` | `READ` | Non-dominated Pareto frontier candidates. |
| | `save_strategy_from_candidate` | `WRITE` | Promote tournament candidate to a registered strategy. |
| | `reveal_tournament_holdout` | `RUN` | Explicitly reveal quarantined holdout window performance. |

---

## 1. System & Discovery Tools

### `get_engine_status()`
Returns overall health, database mode, and available permissions.
- **Parameters**: None
- **Response**:
```json
{
  "status": "READY",
  "version": "1.0.0",
  "active_role": "ADMIN",
  "database": {
    "engine": "DuckDB",
    "instruments_count": 14,
    "market_bars_count": 32540
  }
}
```

### `get_strategy_capabilities()`
Enables LLM to discover what optimization models and covariance estimators are supported before formulating strategies.
- **Parameters**: None
- **Response**: Contains lists of supported allocators (`equal_weight`, `erc`, `hrp`, `min_var`, `max_sharpe`, `max_div`, `min_cvar`, `fixed_allocation`), valid rebalance frequencies, and covariance estimators (`ledoit_wolf`, `sample`, `ewma`).

### `get_audit_trail(limit: int = 20)`
Retrieves execution audit log from the in-memory ring buffer.
- **Parameters**:
  - `limit` (default: 20, max: 200): Number of records.
- **Response**:
```json
{
  "count": 2,
  "records": [
    {
      "timestamp": "2026-10-06T00:19:30.123456+00:00",
      "tool_name": "run_backtest",
      "role": "ADMIN",
      "duration_ms": 34.2,
      "status": "SUCCESS"
    }
  ]
}
```

---

## 2. Instruments & Data Ingestion

### `add_instrument_by_isin(isin, preferred_currency=None, preferred_exchange=None, history_years=10)`
Validates ISO 6166 checksum (Luhn mod-10), resolves Yahoo listing, and caches historical daily bars into DuckDB.
- **Parameters**:
  - `isin` (string, required): 12-character alphanumeric ISIN (e.g., `"US78462F1030"`).
  - `preferred_currency` (string, optional): Disambiguation currency (e.g., `"EUR"`, `"USD"`).
  - `preferred_exchange` (string, optional): Disambiguation exchange (e.g., `"XETRA"`, `"LSE"`).
  - `history_years` (int, default: 10): Years of daily bars to backfill.
- **Error if ambiguous**: Returns `INSTRUMENT_RESOLUTION_AMBIGUOUS` with candidate listings to guide prompt.

### `get_data_quality(symbol)`
Audits market data for missing dates, zero-volume days, and price continuity.
- **Parameters**: `symbol` (string, required)
- **Response**: Total bars, date coverage, gap count, and data quality status.

---

## 3. Strategy Builder & Registry

### `create_strategy(definition: dict)`
Registers a declarative strategy definition in DuckDB. Returns assigned ID (e.g. `STRAT-00001`).
- **Parameters**:
  - `definition` (dict, required): See [STRATEGY_SCHEMA.md](./STRATEGY_SCHEMA.md) for full schema.
- **Response**:
```json
{
  "status": "CREATED",
  "strategy_id": "STRAT-00001",
  "name": "Defensive Risk Parity",
  "universe": ["SPY", "TLT", "GLD"]
}
```

### `validate_strategy(definition: dict)`
Dry-run check verifying universe existence, allocation type feasibility, and weight boundaries without persisting.

---

## 4. Backtesting & Granular Query Engine

### `run_backtest(strategy_id, start, end, benchmark=None, initial_cash=100000.0, transaction_cost_bps=5.0, slippage_bps=5.0)`
Executes deterministic backtest with next-observation execution and explicit trading costs.
- **Parameters**:
  - `strategy_id` (string): ID of registered strategy.
  - `start` (string): Backtest start date (`YYYY-MM-DD`).
  - `end` (string): Backtest end date (`YYYY-MM-DD`).
  - `benchmark` (string, optional): Benchmark symbol (e.g. `"SPY"`).
  - `transaction_cost_bps` (float, default: 5.0): Broker fee in basis points.
  - `slippage_bps` (float, default: 5.0): Market impact in basis points.
- **Response**:
```json
{
  "status": "COMPLETED",
  "experiment_id": "EXP-00001",
  "strategy_id": "STRAT-00001",
  "summary": {
    "cagr": 0.0842,
    "annual_volatility": 0.1120,
    "sharpe_ratio": 0.7518,
    "max_drawdown": -0.1420,
    "total_costs": 142.50
  }
}
```

### Granular Query Tools (Token-Conscious)
To keep LLM context sizes small, query specific components on demand:
- `get_experiment_summary(experiment_id)`: Quick high-level review (~150 tokens).
- `get_experiment_nav(experiment_id, downsample="monthly")`: Downsamples NAV points to monthly or weekly slices.
- `get_experiment_drawdowns(experiment_id)`: Top 5 deepest drawdowns with start, trough, recovery date, and duration.
- `get_experiment_allocations(experiment_id)`: Allocation weights history at each rebalance timestamp.
- `get_experiment_risk(experiment_id)`: Historical and parametric VaR and CVaR at 95% and 99%.
- `compare_experiments(experiment_ids: list[str])`: Side-by-side performance table.

---

## 5. Research Tournament & Pareto Frontier

### `run_strategy_tournament(...)`
Runs a multi-strategy research tournament across Train, Validation, and Walk-Forward Out-Of-Sample (OOS) splits.
- **Parameters**:
  - `universe` (list[str]): Asset universe (minimum 2 assets).
  - `train_start`, `train_end`: In-sample training window.
  - `val_start`, `val_end`: Validation window.
  - `oos_start`, `oos_end`: Walk-forward out-of-sample window.
  - `holdout_start`, `holdout_end`: Strict holdout period (kept quarantined).
  - `rebalance_frequency`: Frequency of rebalancing.
- **Response**:
```json
{
  "status": "COMPLETED",
  "experiment_id": "exp_a1b2c3d4",
  "candidates_count": 9,
  "pareto_candidates_count": 3,
  "splits": {
    "train": ["2018-01-01", "2019-12-31"],
    "val": ["2020-01-01", "2020-12-31"],
    "oos": ["2021-01-01", "2022-12-31"],
    "holdout_quarantined": true
  },
  "top_candidates": [...]
}
```

### `get_pareto_front(experiment_id)`
Extracts non-dominated Pareto optimal candidates balancing Sharpe, Max Drawdown, CAGR, and Turnover.

### `save_strategy_from_candidate(experiment_id, candidate_id, strategy_name=None)`
Converts a Pareto-optimal research candidate into a production strategy stored in `StrategyRegistry` (`STRAT-XXXXX`), closing the research-to-production loop.

### `reveal_tournament_holdout(experiment_id)`
Explicitly unseals and evaluates the quarantined holdout window for a completed tournament experiment.
- **Parameters**: `experiment_id` (string, required)
- **Response**: Updated `TournamentResponse` with `holdout_revealed: true` and holdout metrics for all candidates.

---

## 6. Macro & Quantitative Optimization Lab

### `get_macro_regimes()`
Retrieves Ray Dalio 4-quadrant macro analysis (Growth vs. Inflation), 10Y-2Y yield curve spread, FRED macro indicators (CPI, FEDFUNDS, VIX), and strategic asset class tilts.
- **Parameters**: None
- **Response**:
```json
{
  "status": "COMPLETED",
  "active_quadrant": "Q2",
  "quadrant_label": "Inflation / Surchauffe",
  "yield_curve_spread_10y_2y": 0.22,
  "yield_curve_inverted": false,
  "favorable_assets": ["Matières premières", "Or", "TIPS"],
  "unfavorable_assets": ["Obligations nominales long terme"]
}
```

### `compute_efficient_frontier(universe, start_date="2015-01-01", end_date="2025-01-01", risk_free_rate=0.0, num_points=30)`
Computes Markowitz Efficient Frontier curve, Tangency (Max Sharpe) portfolio, and Minimum Variance portfolio coordinates on demand without registering a strategy.
- **Parameters**:
  - `universe` (list[str]): Asset tickers (minimum 2 assets).
  - `start_date`, `end_date`: Date range (`YYYY-MM-DD`).
  - `risk_free_rate`: Annual risk-free rate (e.g. `0.02`).
  - `num_points`: Number of frontier curve points.

### `run_validation_simulation(universe, weights=None, strategy="equal_risk_contribution", ...)`
Generates forward Monte Carlo fan chart projections (p5, p25, median, p75, p95) and transaction cost sensitivity curves from 0 to 50 bps.
- **Parameters**:
  - `universe` (list[str]): Asset tickers.
  - `weights` (dict, optional): Fixed target weights, e.g. `{"SPY": 0.6, "TLT": 0.4}`.
  - `horizon_years` (int, default: 3): Forward projection horizon.
  - `num_simulations` (int, default: 500): Monte Carlo bootstrap paths.

---

## 7. Stress Testing & Reporting

### `get_experiment_stress_test(experiment_id)`
Replays historical crisis episodes (2008 GFC, 2020 Covid Crash, 2022 Tech/Rate Shock) and computes CAPM market beta, alpha, and correlation for a completed backtest experiment.
- **Parameters**: `experiment_id` (string, required)

### `export_tearsheet(identifier, format="markdown")`
Exports comprehensive institutional tearsheets in `markdown`, `json`, or `html` for an experiment (`EXP-XXXXX`) or Studio run.
- **Parameters**:
  - `identifier` (string, required): Experiment ID or run ID.
  - `format` (string, default: `"markdown"`): Output format (`"markdown"`, `"json"`, or `"html"`).

---

## 8. Regional Equity & Macroeconomic Tools

### `get_regional_equity_monitor(as_of=None)`
Computes the multi-regional Equity Market Monitor across US, Europe, Japan, and Emerging Markets. Evaluates 7 pillars: Valuation (trailing P/E, P/B, Dividend Yield, Fed Model ERP), Fundamentals, OECD CLI Cycle, Monetary Rates, Credit OAS, Price Momentum & Trend, and Currency / FX Translation. Returns relative spreads vs US and cross-variable insight alerts.
- **Parameters**:
  - `as_of` (string, optional): Point-in-Time observation cutoff (`YYYY-MM-DD`).

### `get_macro_series(series_ids, as_of=None)`
Retrieves historical observations for specific macroeconomic series (e.g. `T10Y2Y`, `BAMLH0A0HYM2`, `FEDFUNDS`, `SHILLER_CAPE_US`) with Point-in-Time cutoff filtering.
- **Parameters**:
  - `series_ids` (list[str], required): List of FRED/Shiller series identifiers.
  - `as_of` (string, optional): Point-in-Time observation cutoff date.

### `get_vix_history(period="1Y")`
Returns CBOE VIX historical time series, trailing rolling mean, percentiles, and volatility regime classification (`complacent`, `normal`, `elevated`, `panic`).
- **Parameters**:
  - `period` (string, default: `"1Y"`): Lookback window (`1M`, `3M`, `6M`, `1Y`, `3Y`, `5Y`, `MAX`).

### `get_yield_curve_history(period="1Y")`
Returns the 10-Year minus 2-Year Treasury yield spread (`T10Y2Y`), historical curve steepening/flattening, and recession inversion alert status.
- **Parameters**:
  - `period` (string, default: `"1Y"`): Lookback window.

### `get_monetary_policy_history(period="1Y")`
Returns the Effective Federal Funds Rate (`FEDFUNDS`) historical trajectory and central bank monetary stance classification (`accommodative`, `neutral`, `restrictive`).
- **Parameters**:
  - `period` (string, default: `"1Y"`): Lookback window.

### `get_portfolio_macro_attribution(universe=None, weights=None, experiment_id=None, ...)`
Decomposes portfolio returns across the Ray Dalio 4-quadrant macroeconomic regimes (Growth Up/Down $\times$ Inflation Up/Down) with benchmark relative alpha and regime Sharpe ratios.
- **Parameters**:
  - `experiment_id` (string, optional): Backtest experiment ID (`EXP-XXXXX`).
  - `universe` (list[str], optional): Asset universe tickers.
  - `weights` (list[float], optional): Portfolio asset allocation weights.


