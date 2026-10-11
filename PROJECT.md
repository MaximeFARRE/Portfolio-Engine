# Portfolio Research Engine

## Objective

Create a professional quantitative portfolio research platform capable of supporting the complete lifecycle of portfolio research:

Data → Research → Risk → Optimization → Backtesting → Validation → Attribution → Monitoring.

The system is intended to reach standards compatible with professional asset-management or quantitative-research workflows.


## Long-Term Capabilities

### Data
- market prices
- total return series
- FX
- interest rates
- benchmark data
- economic data
- factor data
- instrument metadata
- local files
- APIs
- databases

### Portfolio Analytics
- performance
- drawdowns
- volatility
- downside risk
- Sharpe / Sortino / Calmar
- beta / alpha
- tracking error
- correlations
- rolling statistics
- risk contribution

### Risk Models
- historical covariance
- EWMA covariance
- shrinkage covariance
- factor risk models
- VaR
- Expected Shortfall
- scenario analysis

### Portfolio Construction
- Equal Weight
- Minimum Variance
- Mean-Variance
- Maximum Sharpe
- Risk Parity / ERC
- Maximum Diversification
- Black-Litterman
- HRP
- CVaR optimization
- constrained optimization

### Strategy Research
- systematic allocation rules
- trend signals
- volatility signals
- leverage strategies
- tactical allocation
- user-defined strategies

### Backtesting
- realistic execution timing
- cash
- leverage
- financing
- fees
- slippage
- transaction costs
- rebalancing
- portfolio accounting

### Validation
- train/test
- walk-forward
- rolling out-of-sample
- parameter sensitivity
- bootstrap
- Monte Carlo
- historical stress tests
- hypothetical stress tests

### Attribution
- allocation effect
- security selection
- factor attribution
- FX attribution
- leverage contribution
- transaction-cost contribution

### Monitoring
- NAV
- exposure
- risk
- factor exposures
- drift
- limits
- alerts


## Current Implementation Status

The project has achieved its primary mission and completed all 16 roadmap phases:
- **Core Quant Engine**: Fully implemented with 8 optimizers, Black-Litterman, Walk-Forward, and stress testing.
- **Data & Storage**: Persistent column-oriented DuckDB storage for bars, corporate actions, and point-in-time macro data with 6 providers (`Stooq, Yahoo, FRED, ALFRED, Finnhub, Shiller`).
- **Interactive UI**: High-performance Single-Screen Portfolio Studio powered by a decoupled FastAPI backend with Multi-Regional Equity Monitor.
- **Autonomous AI Control**: Model Context Protocol (MCP) server with 29 domain tools, 4-tier security roles, and full audit trail.

## Non-Goals (Out of Scope)

The project deliberately remains focused on **research, risk, optimization, and backtesting**:
- Live trading execution & real-time broker order routing (Interactive Brokers, Alpaca, etc.)
- Black-box opaque deep neural networks without mathematical risk interpretability
- Distributed microservices architecture (a fast, single-process in-memory/DuckDB engine is preferred)

## Technology Ecosystem

- **Language**: Python 3.12+
- **Database**: DuckDB (in-memory and embedded persistent storage)
- **Math & Optimization**: NumPy, pandas, SciPy, cvxpy, scikit-learn, statsmodels
- **Data Validation & Schemas**: Pydantic v2
- **Agentic AI & Protocol**: Model Context Protocol (`mcp>=1.2.0`), FastMCP / MCPServer
- **Web Application**: FastAPI, Uvicorn, Vanilla CSS/JS Single-Screen Studio
- **Quality Assurance**: pytest, ruff, mypy, conventional commits

## Production Architecture Layout

```text
src/portfolio_engine/
├── app/             FastAPI application, REST API schemas, and Web Studio SPA
├── core/            Instruments, types, and logging configuration
├── data/            DuckDB analytical store, providers (Stooq, Yahoo, FRED, ALFRED, Finnhub, Shiller), and Total Return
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