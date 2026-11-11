# Portfolio Research Engine

> **Local portfolio research, optimization, and backtesting engine.**

[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![DuckDB](https://img.shields.io/badge/DuckDB-1.1+-FFF000.svg?style=flat-square&logo=duckdb&logoColor=black)](https://duckdb.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![MCP 1.2+](https://img.shields.io/badge/MCP-Enabled-9B59B6.svg?style=flat-square)](https://modelcontextprotocol.io/)
[![Tests Passing](https://img.shields.io/badge/tests-375%2B%20passing-brightgreen.svg?style=flat-square)](https://pytest.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=flat-square)](LICENSE)

---

### Navigation
[Overview](#overview) · [Why I Built This](#why-i-built-this) · [System Architecture](#system-architecture) · [Key Features](#key-features) · [Quickstart](#quickstart) · [AI Agent Protocol (MCP)](#ai-agent-protocol-mcp) · [Documentation](#documentation)

---

## Overview

**Portfolio Research Engine** is an institutional-grade quantitative platform designed to bridge the gap between academic portfolio theory and realistic execution.

Most retail tools suffer from subtle financial biases: retroactively revised macroeconomic data, look-ahead execution timing, artificial cash assumptions, or silent forward-filling of prices. The engine supports next-observation fills, financing costs, research tournaments, and historical macro vintages. Point-in-time reliability depends on the availability and completeness of the underlying vintages and on each research path.

It powers both a modern **Single-Screen Research Studio** and a native **Model Context Protocol (MCP)** server enabling AI agents (Claude, Cursor, Codex) to autonomously orchestrate research without hallucinating calculations.

```text
375+ Automated Tests  │  150+ Years Secular Depth  │  29 Autonomous MCP Tools  │  8 Optimizers
```

---

## Why I Built This

> *"A sophisticated model built on biased data or unrealistic execution is worse than a simple coin toss."*

When conducting quantitative portfolio research, standard libraries and retail platforms often take dangerous shortcuts:
- **Look-Ahead Bias & Revisions**: Using current FRED figures instead of archival Point-in-Time vintages silently leaks future GDP or CPI revisions into historical backtests.
- **Unrealistic Execution**: Assuming same-bar closing fills at zero cost, with zero slippage, free leverage, or unconstrained cash allocation.
- **Ungrounded Proxies**: Fabricating analyst consensus forecasts when none exist, or proxying daily leveraged ETFs with naive linear multipliers.

**I built this platform to solve these problems from first principles**: combining column-oriented DuckDB storage, expanding statistical estimators, 8 mathematical optimizers (Mean-Variance, Risk Parity, HRP, CVaR), and full macroeconomic regime awareness (Ray Dalio 4-quadrant cycles, Fed model equity risk premia, and Robert Shiller secular records back to 1871).

---

## System Architecture

```mermaid
graph TD
    subgraph Data ["1. Ingestion Layer (Point-in-Time & Live)"]
        D1["Stooq & Yahoo<br/>(OHLCV & Corporate Actions)"]
        D2["FRED & ALFRED Vintages<br/>(PIT Macro & Yields)"]
        D3["Finnhub API<br/>(80+ Certified Metrics)"]
        D4["Robert Shiller / Yale<br/>(Secular CAPE 1871-2026)"]
    end

    subgraph Storage ["2. Analytical Storage (DuckDB)"]
        S1[("market_bars")]
        S2[("macro_series")]
        S3[("corporate_actions")]
    end

    subgraph Core ["3. Quantitative Research Core"]
        C1["Valuation & Regional Monitor<br/>(7 Pillars, Fed Model ERP)"]
        C2["Mathematical Optimizers<br/>(MinVar, ERC, MVO, HRP, Min CVaR)"]
        C3["Backtesting Engine<br/>(Next-bar Fill, Slippage, Borrowing)"]
        C4["Risk & Attribution<br/>(Ledoit-Wolf, VaR/CVaR, Dalio Regimes)"]
        C5["Tournament Engine<br/>(Multi-Objective Pareto Frontier)"]
    end

    subgraph Delivery ["4. Applications & Agents"]
        A1["Single-Screen Studio SPA<br/>(FastAPI Backend)"]
        A2["Model Context Protocol (MCP)<br/>(29 Autonomous Agent Tools)"]
    end

    Data --> Storage
    Storage --> Core
    Core --> Delivery
```

---

## Key Features

| Capability | Module / Component | Status | Description |
| :--- | :--- | :---: | :--- |
| **Multi-Regional Equity Monitor** | `analytics/regional_equity.py` | ✅ Implemented | 7 pillars (US, Europe, Japan, EM), Fed Model ERP, OECD CLI cycles, and EUR FX total return. |
| **Secular Valuation & Shiller CAPE** | `data/providers.py` (Shiller) | ✅ Implemented | S&P 500 records dating back to 1871, expanding Point-in-Time percentiles & Z-scores without look-ahead. |
| **Stock Fundamentals & Multiples** | `data/providers.py` (Finnhub) | ✅ Implemented | 80+ certified ratios (P/E, P/B, EV/EBITDA, ROE, Beta), insider transactions, and sell-side consensus trends. |
| **Archival Macro Vintages** | `data/providers.py` (ALFRED) | ✅ Implemented | St. Louis Fed archival snapshots; historical coverage and availability must be verified. |
| **8 Portfolio Optimizers** | `optimization/` | ✅ Implemented | Equal Weight, Min Variance (cash-constrained), Markowitz MVO, Max Sharpe, ERC, MaxDiv, HRP, Min CVaR. |
| **Deterministic Backtesting** | `backtest/engine.py` | ✅ Implemented | Next-observation raw execution, adverse slippage, transaction costs, and calendar-day financing rates. |
| **Macro Regimes & Attribution** | `attribution/macro_regimes.py`| ✅ Implemented | Ray Dalio 4-quadrant growth/inflation attribution, yield curve slope (10Y-2Y), and credit stress tracking. |
| **Research Tournaments** | `research/tournament.py` | ✅ Implemented | Candidate sweeps, train/val/OOS walk-forward splits, non-dominated Pareto ranking, and holdout quarantine. |
| **Autonomous AI Tools** | `mcp/server.py` | ✅ Implemented | Stdio server exposing 29 tools for autonomous LLM research orchestration with 4-tier security roles. |
| **Single-Screen Studio UI** | `app/` | ✅ Implemented | High-performance dark-mode SPA: frontier curves, drawdowns, stress tests, and tearsheet exports. |
| **Systematic Alpha Signals** | `strategies/` | ✅ Implemented | Trend filters (`sma_trend`, `sma_crossover`), momentum rankings, volatility targeting, and regime switching. |
| **Broker Execution Routing** | `execution/live.py` | 📌 Planned | Read-only paper trading and execution gateway (deliberately out of research scope). |

---

## Quickstart

The local application is the supported workflow for research and backtesting. Cloud deployment is outside the current development scope. Historical FRED values are revised and must not be treated as point-in-time; macro regime analysis requires sufficiently complete ALFRED vintage snapshots. Snapshots imported before the conservative next-day availability convention must be reimported.


### 1. Installation

Requires **Python 3.12+** and [uv](https://docs.astral.sh/uv/):

```bash
# Clone the repository
git clone https://github.com/MaximeFARRE/Portfolio-Engine.git
cd Portfolio-Engine

# Install dependencies and sync virtual environment
uv sync --all-groups
```

### 2. Launch Portfolio Studio Web App

```bash
uv run python -m portfolio_engine.app.cli
```
Open **`http://127.0.0.1:8000`** in your browser.

### 3. Launch Model Context Protocol (MCP) Server

Connect Claude Desktop, Cursor, or autonomous AI agents via stdio:

```bash
# Run with the default ADMIN permissions
uv run portfolio-mcp

# Run with full administration privileges
PORTFOLIO_MCP_ROLE=ADMIN uv run portfolio-mcp
```

### Use with ChatGPT via a temporary local tunnel

ChatGPT requires a public HTTPS MCP endpoint. For a simple local setup, install
[`cloudflared`](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/)
and run these commands in separate terminals:

```bash
# Terminal 1: expose read-only MCP tools locally
uv run portfolio-mcp --transport streamable-http --role READ --port 8001

# Terminal 2: create a temporary HTTPS URL
cloudflared tunnel --url http://127.0.0.1:8001
```

In ChatGPT, add a custom MCP server using the HTTPS URL printed by Cloudflare,
with `/mcp` appended, and select no authentication. The URL works only while
both commands are running. This setup exposes read-only tools publicly; do not
use it with sensitive data or change the role to `WRITE` or `ADMIN`.

### 4. Run Test Suite

```bash
# Fast targeted tests (2-4 seconds)
uv run pytest tests/test_regional_equity.py tests/test_data_providers.py

# Full institutional test suite (375+ tests)
uv run pytest
```

---

## AI Agent Protocol (MCP)

Portfolio Engine implements the **Model Context Protocol (MCP)**, allowing AI assistants (Claude, Cursor, Codex) to act as quantitative research directors.

> **The Quantitative Truth Principle**: The AI never calculates metrics or financial arithmetic. It formulates hypotheses, queries instruments, compiles declarative strategies, runs backtests, and explores Pareto frontiers using certified engine tools.

<details>
<summary><b>🤖 Claude Desktop Configuration</b></summary>

Add the server to your `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "portfolio-engine": {
      "command": "uv",
      "args": [
        "--directory",
        "/absolute/path/to/Portfolio-Engine",
        "run",
        "portfolio-mcp"
      ],
      "env": {
        "PORTFOLIO_MCP_ROLE": "ADMIN"
      }
    }
  }
}
```
</details>

<details>
<summary><b>🛠️ Available MCP Tools (29 Tools across 8 Domains)</b></summary>

- **System & Discovery**: `get_engine_status`, `get_strategy_capabilities`, `get_audit_trail`
- **Instruments & ISINs**: `add_instrument_by_isin`, `get_instrument`, `search_instruments`, `refresh_instrument`, `remove_instrument`, `list_cached_instruments`, `get_data_quality`
- **Strategy Registry**: `create_strategy`, `validate_strategy`, `get_strategy`, `list_strategies`, `clone_strategy`, `delete_strategy`
- **Regional & Macro Monitoring**: `get_regional_equity_monitor`, `get_macro_regimes`, `get_macro_series`, `get_vix_history`, `get_fear_and_greed_index`, `get_yield_curve_history`, `get_monetary_policy_history`, `get_portfolio_macro_attribution`, `refresh_macro_historical_data`
- **Optimization**: `compute_efficient_frontier`, `run_validation_simulation`
- **Backtesting & Risk**: `run_backtest`, `get_experiment_summary`, `get_experiment_metrics`, `get_experiment_nav`, `get_experiment_drawdowns`, `get_experiment_allocations`, `get_experiment_risk`, `get_experiment_stress_test`, `list_experiments`, `compare_experiments`, `export_tearsheet`
- **Tournament Research**: `run_strategy_tournament`, `get_pareto_front`, `save_strategy_from_candidate`, `reveal_tournament_holdout`
</details>

---

## Technical Details

<details>
<summary><b>📐 Financial Conventions & Zero Look-Ahead Rules</b></summary>

1. **Next-Observation Fill**: Signals generated at close $t$ execute strictly at next observable price $t+1$.
2. **Point-in-Time Percentiles**: Expanding rank $P_t = \frac{\sum_{s=0}^t \mathbb{I}(x_s \le x_t)}{t + 1} \times 100\%$ never peeks beyond date $t$.
3. **Calendar-Day Financing**: Borrowing and leverage financing costs compound over real calendar-day intervals.
4. **Fed Model Equity Risk Premium**: $\text{ERP} = \text{Earnings Yield } (100 / (P/E)) - Y_{10\text{Y sovereign}}$.
5. **EUR Investor Currency Compounding**: $R_{\text{EUR}} = (1 + R_{\text{local}}) \cdot (1 + R_{\text{fx}}) - 1$.
6. **Cash in Minimum Variance**: Cash bounds $[lb_{\text{cash}}, ub_{\text{cash}}]$ are strictly respected to prevent uninformative 100% cash collapse.
</details>

<details>
<summary><b>🗄️ DuckDB Storage & HTTP Concurrency Bridge</b></summary>

DuckDB enforces single-process write locks on database files. When the Studio Web App and an MCP AI client run concurrently:
- **FastAPI** acts as the sole write owner of `data/portfolio_engine.duckdb`.
- **`portfolio-mcp`** detects the active FastAPI server (`http://127.0.0.1:8000`) and automatically routes tool calls through the `/api/mcp/invoke` HTTP bridge.
- **Standalone fallback**: When the web server is offline, `portfolio-mcp` connects directly to DuckDB.
</details>

<details>
<summary><b>📂 Repository Sitemap</b></summary>

```text
src/portfolio_engine/
├── app/             FastAPI application, REST API schemas, and Web Studio SPA
├── core/            Instruments, types, and structured logging
├── data/            DuckDB analytical store, 6 data providers, and total return engine
├── analytics/       Returns, volatility, drawdowns, and multi-regional equity monitor (7 pillars)
├── portfolio/       Positions, allocation accounting, rebalancing, and NAV tracking
├── backtest/        Deterministic order generation, execution, financing, and cash ledger
├── risk/            Sample/EWMA/Ledoit-Wolf covariance, VaR, CVaR, Euler risk contributions
├── estimation/      Black-Litterman prior-view reverse optimization
├── optimization/    8 mathematical optimizers (Equal Weight, MinVar, MVO, Max Sharpe, ERC, MaxDiv, HRP, Min CVaR)
├── strategies/      Declarative definitions, feasibility bounds, and StrategyRegistry
├── validation/      Chronological splits, sensitivity surfaces, walk-forward, benchmark comparison
├── research/        Tournament engine, multi-objective Pareto ranking, and holdout quarantine
├── factors/         CAPM, multi-factor regression, systematic and specific risk decomposition
├── attribution/     Brinson-Fachler, Brinson-Hood-Beebower, and multi-period Carino linking
├── reporting/       Tearsheets (HTML/MD/JSON) and allocation drift/surveillance alerts
└── mcp/             Model Context Protocol server, stdio transport, role permissions & audit
```
</details>

---

## Documentation

For in-depth references, consult the dedicated guides:
- **[Data Providers & Cache Architecture](docs/DATA_PROVIDERS.md)** : Coverages, Finnhub free vs paid, ALFRED vintages, and DuckDB caching.
- **[Regional Equity Monitor Methodology](docs/REGIONAL_EQUITY_MONITOR.md)** : The 7 analytical pillars, Fed model ERP, and OECD CLI dynamics.
- **[Aggressive ETF Strategy Brief](docs/STRATEGIE_AGRESSIVE_ETF.md)** : Research objective, leveraged-ETF safeguards, and outstanding design decisions.
- **[Financial Conventions & Mathematical Standards](FINANCIAL_CONVENTIONS.md)** : Authoritative financial calculations and formulas.
- **[MCP Tool Catalog (29 Tools)](MCP_TOOLS.md)** : Complete reference signatures for autonomous AI agent tools.
- **[Development Roadmap](ROADMAP.md)** : Detailed milestone history across all 16 phases.
- **[Declarative Strategy Schema](STRATEGY_SCHEMA.md)** : JSON specifications for systematic strategies.

---

## License

Distributed under the **MIT License**. See `LICENSE` for more information.
