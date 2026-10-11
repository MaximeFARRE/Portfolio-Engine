# Portfolio Engine Model Context Protocol (MCP)

This document specifies the Model Context Protocol (MCP) server for **Portfolio Engine**, enabling AI assistants (Claude Desktop, Cursor, ChatGPT, Codex, and custom autonomous agents) to directly orchestrate portfolio research, quantitative backtesting, and systematic strategy optimization without hallucinating or performing calculations themselves.

---

## 1. Architecture: The Quantitative Truth Principle

```text
┌────────────────────────────────────────────────────────┐
│                        AI Agent                        │
│   (Hypothesis Generation, Reasoning, Experiment Loop)  │
└───────────────────────────┬────────────────────────────┘
                            │ Structured MCP Tool Calls (JSON)
                            ▼
┌────────────────────────────────────────────────────────┐
│                 Portfolio Engine MCP                   │
│   (Role Enforcement, Stdio Transport, Audit Trail)     │
└───────────────────────────┬────────────────────────────┘
                            │ Native In-Memory / DuckDB Calls
                            ▼
┌────────────────────────────────────────────────────────┐
│               Quantitative Truth Core                  │
│                                                        │
│  ├── Ingestion & ISO 6166 ISIN Resolver                │
│  ├── Strategy Builder & Linear Constraint Feasibility   │
│  ├── Next-Observation Backtest & Cost Accounting       │
│  ├── Risk & Performance Decomposition (VaR/CVaR/CAGR)   │
│  └── Tournament Engine & Multi-Objective Pareto Front  │
└────────────────────────────────────────────────────────┘
```

The AI **never calculates financial metrics**. It acts as a research director:
1. Formulates hypotheses (e.g., *"Does Risk Parity outperform 60/40 during high-inflation regimes?"*).
2. Uses MCP tools to query instruments, compile strategies, run backtests, or launch tournaments.
3. Reads the structured results returned by the engine.
4. Explores non-dominated Pareto candidates and promotes winning strategies.

---

## 2. Quickstart & Transport (`stdio`)

The primary transport is **standard I/O (`stdio`)**. The server binary is exposed via `portfolio-mcp` or `uv run portfolio-mcp`.

### Running manually:
```bash
# Default RUN role
uv run portfolio-mcp

# With specific permissions (READ, RUN, WRITE, ADMIN)
PORTFOLIO_MCP_ROLE=ADMIN uv run portfolio-mcp
```

---

## 3. Client Configuration

### Claude Desktop
Add this to `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "portfolio-engine": {
      "command": "uv",
      "args": [
        "--directory",
        "/Users/macbook/Documents/Projet perso/Portfolio-Engine",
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

### Cursor (`.cursor/mcp.json` or Global Settings)
```json
{
  "mcpServers": {
    "portfolio-engine": {
      "command": "uv",
      "args": [
        "--directory",
        "/Users/macbook/Documents/Projet perso/Portfolio-Engine",
        "run",
        "portfolio-mcp"
      ],
      "env": {
        "PORTFOLIO_MCP_ROLE": "RUN"
      }
    }
  }
}
```

---

## 4. Security & Role Permissions Model

Permissions are enforced hierarchically via `PORTFOLIO_MCP_ROLE`:

| Role | Hierarchy | Allowed Operations |
| :--- | :---: | :--- |
| **`READ`** | 1 | Introspect engine, list cached instruments, read data quality, get strategy definitions, fetch experiment metrics, drawdowns, and Pareto frontiers. |
| **`RUN`** | 2 | Everything in `READ` + execute single backtests (`run_backtest`) and research tournaments (`run_strategy_tournament`). |
| **`WRITE`** | 3 | Everything in `RUN` + add instruments by ISIN (`add_instrument_by_isin`), create/clone strategies (`create_strategy`), promote Pareto candidates (`save_strategy_from_candidate`), and refresh market data. |
| **`ADMIN`** | 4 | Full access, including destructive actions (`delete_strategy`, `remove_instrument`) and unrestricted audit access. |

---

## 5. Machine-Actionable AI Error Schema

Every error returned by the server provides machine-readable error codes and deterministic corrective suggestions to guide the model's next prompt:

```json
{
  "status": "error",
  "error_code": "CONSTRAINTS_INFEASIBLE",
  "message": "Constraint bounds sum(lower_bounds)=1.20 exceeds 1.0; no feasible allocation exists.",
  "suggestion": "Adjust lower_bounds so that sum(lower_bounds) <= 1.0 <= sum(upper_bounds)."
}
```

### Common Error Codes:
- `PERMISSION_DENIED`: Current `PORTFOLIO_MCP_ROLE` lacks privilege for this tool.
- `INVALID_ARGUMENTS`: Malformed parameters, unrecognized method, or empty universe.
- `INSTRUMENT_NOT_FOUND`: ISIN or strategy ID not found in database.
- `INSTRUMENT_RESOLUTION_AMBIGUOUS`: ISIN matched multiple listings across currencies/exchanges; requires disambiguation parameter.
- `INSUFFICIENT_HISTORY`: Requested date range has fewer observations than required lookback.
- `CONSTRAINTS_INFEASIBLE`: Mathematical bounds or target return constraints are mutually inconsistent.
- `STRATEGY_INVALID`: Strategy definition failed Pydantic schema validation.

---

## 6. Audit Trail & Observability

Every tool execution is recorded in an in-memory ring buffer (default 200 entries) accessible via `get_audit_trail`:
- Timestamp (UTC)
- Tool name
- Role used
- Execution latency in milliseconds
- Call arguments
- Status (`SUCCESS` or `ERROR`)
- Error code and message (if failed)

---

## 7. Documentation Index

- [MCP Tool Catalog (29 Tools)](./MCP_TOOLS.md)
- [Declarative Strategy Schema & Examples](./STRATEGY_SCHEMA.md)
- [Financial Conventions & Zero Look-Ahead Guarantees](./FINANCIAL_CONVENTIONS.md)
