# Development Roadmap

## Phase 0 — Foundation

Goal:
Create a clean, tested Python project.

Deliverables:
- package structure
- pyproject.toml
- pytest
- linting / formatting
- type checking
- CI
- logging foundation
- configuration conventions

No finance models yet.


## Phase 1 — Returns & Basic Analytics

Goal:
Build a trustworthy mathematical foundation.

Implement:
- simple returns
- log returns
- cumulative returns
- annualized return
- CAGR
- annualized volatility
- drawdown series
- maximum drawdown
- Sharpe
- Sortino
- Calmar

All calculations require reference tests.


## Phase 2 — Portfolio Core

Implement:
- instrument representation
- positions
- weights
- cash
- portfolio valuation
- rebalancing
- NAV

Golden test:
A 100% SPY portfolio must reproduce the underlying total-return series within defined tolerance.


## Phase 3 — Backtesting Engine

Implement:

signal
→ target allocation
→ order generation
→ execution
→ costs
→ holdings
→ NAV

Must explicitly prevent look-ahead bias.

Add:
- transaction costs
- slippage
- cash
- financing
- leverage


## Phase 4 — Validation Engine

Implement:
- train/test
- walk-forward
- rolling OOS
- parameter sensitivity
- robustness reporting
- benchmark comparison


## Phase 5 — Risk Engine

Implement:
- covariance
- EWMA
- Ledoit-Wolf
- VaR
- CVaR
- marginal risk
- component risk
- risk contribution


## Phase 6 — Portfolio Optimization

Implement sequentially:

1. Equal Weight
2. Minimum Variance
3. Mean-Variance
4. Maximum Sharpe
5. Risk Parity
6. Maximum Diversification
7. Black-Litterman
8. HRP
9. CVaR optimization


## Phase 7 — Advanced Validation

Implement:
- bootstrap
- Monte Carlo
- stress testing
- parameter perturbation
- transaction-cost sensitivity
- model comparison


## Phase 8 — Factor Models & Attribution

Implement:
- factor exposure
- factor risk decomposition
- performance attribution
- FX attribution


## Phase 9 — Reporting & Monitoring

Only after the analytical engine is stable:

- dashboards
- automated reports
- portfolio monitoring
- alerts


## Phase 10 — Application (Completed)

Build the final user interface around the validated engine.

Deliverables:
- FastAPI backend exposing decoupled quantitative API (`/api/optimize`, `/api/backtest`, `/api/tearsheet`, `/api/presets`)
- Single-Screen Studio workspace with modern Fintech UI/UX design system
- Extensible Navigation Shell (Studio, Macro, Live Strategies, Assets Hub)
- Interactive multi-series NAV & Drawdown visualizer with inspection crosshair
- Donut & risk contribution breakdown with Euler marginal risk table
- Deep-dive tabs (Historical Stress testing, CAPM Factor Decomposition, Surveillance/Drift Alerts, Monthly Returns Matrix)
- 1-Click Tearsheet export modal (HTML/PDF/JSON)

The UI consumes the engine.
The engine never depends on the UI.