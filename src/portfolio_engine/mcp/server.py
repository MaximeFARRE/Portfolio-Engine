"""Portfolio Engine MCP server definition and tool registry."""

from __future__ import annotations

import time
from typing import Any

import pandas as pd
from mcp.server.mcpserver import MCPServer

from portfolio_engine.data.store import DataStore, get_default_datastore
from portfolio_engine.mcp.audit import AuditTrail, get_default_audit_trail
from portfolio_engine.mcp.errors import McpError, McpErrorCode
from portfolio_engine.mcp.permissions import McpRole, check_permission


def create_mcp_server(
    role: McpRole | str | None = None,
    store: DataStore | None = None,
    audit_trail: AuditTrail | None = None,
) -> MCPServer:
    """Build and configure the Portfolio Engine MCP Server."""
    active_role = McpRole.from_string(role)
    data_store = store or get_default_datastore()
    audit = audit_trail or get_default_audit_trail()

    mcp = MCPServer(
        name="portfolio-engine",
        version="0.1.1",
        description="Quantitative Research, Risk & Optimization Engine MCP Interface.",
    )

    @mcp.tool()
    def get_engine_status() -> dict[str, Any]:
        """Return engine version, database status, records count, and active role."""
        t0 = time.perf_counter()
        tool_name = "get_engine_status"
        try:
            check_permission(McpRole.READ, active_role)

            conn = data_store._conn
            inst_count = conn.execute(
                "SELECT COUNT(*) FROM instruments"
            ).fetchone()[0]  # type: ignore[index]
            bars_count = conn.execute(
                "SELECT COUNT(*) FROM market_bars"
            ).fetchone()[0]  # type: ignore[index]

            db_desc = (
                str(data_store._db_path)
                if data_store._db_path
                else ":memory:"
            )
            result: dict[str, Any] = {
                "status": "READY",
                "version": "0.1.1",
                "database": db_desc,
                "active_role": active_role.name,
                "instruments_count": int(inst_count),
                "market_bars_count": int(bars_count),
                "capabilities": {
                    "data_providers": ["yahoo", "stooq", "fred"],
                    "optimizers": 8,
                    "validation_modes": [
                        "train_val_oos",
                        "walk_forward",
                        "monte_carlo",
                    ],
                },
            }
            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments={},
                status="SUCCESS",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
            return result
        except McpError as exc:
            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments={},
                status="ERROR",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                error_code=exc.code,
                error_message=exc.message,
            )
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments={},
                status="ERROR",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                error_code=McpErrorCode.INTERNAL_ERROR.value,
                error_message=str(exc),
            )
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to query engine status: {exc}",
            ).to_dict()

    @mcp.tool()
    def get_strategy_capabilities() -> dict[str, Any]:
        """Discover allocators, covariance estimators, and parameters supported."""
        t0 = time.perf_counter()
        tool_name = "get_strategy_capabilities"
        try:
            check_permission(McpRole.READ, active_role)

            capabilities: dict[str, Any] = {
                "allocators": [
                    {
                        "method": "equal_weight",
                        "description": "1/N Naive Diversification benchmark.",
                        "parameters": {},
                    },
                    {
                        "method": "equal_risk_contribution",
                        "description": (
                            "Equal Risk Contribution (ERC) balancing "
                            "marginal risk contributions."
                        ),
                        "parameters": {
                            "lower_bounds": "float",
                            "upper_bounds": "float",
                        },
                    },
                    {
                        "method": "hierarchical_risk_parity",
                        "description": (
                            "Hierarchical Risk Parity (HRP) tree-clustering."
                        ),
                        "parameters": {},
                    },
                    {
                        "method": "minimum_variance",
                        "description": (
                            "Global Minimum Variance portfolio on estimated "
                            "covariance matrix."
                        ),
                        "parameters": {
                            "covariance_estimator": [
                                "ledoit_wolf",
                                "sample",
                                "ewma",
                            ]
                        },
                    },
                    {
                        "method": "mean_variance",
                        "description": "Markowitz Mean-Variance utility maximization.",
                        "parameters": {
                            "risk_aversion": "float (default 3.0)",
                            "target_return": "float | null",
                            "lower_bounds": "float",
                            "upper_bounds": "float",
                        },
                    },
                    {
                        "method": "maximum_sharpe",
                        "description": "Tangency portfolio maximizing Sharpe Ratio.",
                        "parameters": {
                            "risk_free_rate": "float (default 0.0)",
                            "lower_bounds": "float",
                            "upper_bounds": "float",
                        },
                    },
                    {
                        "method": "maximum_diversification",
                        "description": (
                            "Choueifaty Diversification Ratio maximization."
                        ),
                        "parameters": {
                            "lower_bounds": "float",
                            "upper_bounds": "float",
                        },
                    },
                    {
                        "method": "minimum_cvar",
                        "description": (
                            "Expected Shortfall (CVaR) minimization via LP."
                        ),
                        "parameters": {
                            "cvar_confidence": "float (default 0.95)",
                            "target_return": "float | null",
                        },
                    },
                    {
                        "method": "fixed_allocation",
                        "description": "Constant static allocation weights.",
                        "parameters": {"fixed_weights": "dict[str, float]"},
                    },
                ],
                "covariance_estimators": [
                    {
                        "method": "ledoit_wolf",
                        "description": (
                            "Analytical shrinkage toward constant correlation."
                        ),
                    },
                    {
                        "method": "sample",
                        "description": "Sample covariance matrix.",
                    },
                    {
                        "method": "ewma",
                        "description": (
                            "Exponentially weighted moving average covariance."
                        ),
                    },
                ],
                "rebalancing_frequencies": [
                    "daily",
                    "weekly",
                    "monthly",
                    "quarterly",
                    "annual",
                ],
                "execution_parameters": {
                    "transaction_cost_bps": "float (proportional fee in bps)",
                    "slippage_bps": "float (slippage penalty in bps)",
                    "initial_cash": "float (starting capital)",
                },
                "signals": ["none"],
                "risk_overlays": ["none"],
            }
            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments={},
                status="SUCCESS",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
            return capabilities
        except McpError as exc:
            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments={},
                status="ERROR",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                error_code=exc.code,
                error_message=exc.message,
            )
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to query strategy capabilities: {exc}",
            ).to_dict()

    @mcp.tool()
    def list_cached_instruments() -> dict[str, Any]:
        """List instruments stored in DuckDB with date ranges and counts."""
        t0 = time.perf_counter()
        tool_name = "list_cached_instruments"
        try:
            check_permission(McpRole.READ, active_role)

            query = """
                SELECT
                    i.symbol,
                    i.name,
                    i.asset_class,
                    i.currency,
                    i.exchange,
                    COUNT(b.timestamp) AS bar_count,
                    MIN(b.timestamp) AS min_timestamp,
                    MAX(b.timestamp) AS max_timestamp
                FROM instruments i
                LEFT JOIN market_bars b ON i.symbol = b.symbol
                GROUP BY i.symbol, i.name, i.asset_class, i.currency, i.exchange
                ORDER BY i.symbol ASC
            """
            rows = data_store._conn.execute(query).fetchall()
            instruments: list[dict[str, Any]] = []
            for r in rows:
                sym, name, a_class, curr, exch, count, min_ts, max_ts = r
                first_d = (
                    str(pd.to_datetime(min_ts).date()) if min_ts else None
                )
                last_d = (
                    str(pd.to_datetime(max_ts).date()) if max_ts else None
                )
                instruments.append(
                    {
                        "symbol": sym,
                        "name": name,
                        "asset_class": a_class,
                        "currency": curr,
                        "exchange": exch,
                        "observations": int(count) if count else 0,
                        "first_date": first_d,
                        "last_date": last_d,
                    }
                )

            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments={},
                status="SUCCESS",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
            return {"count": len(instruments), "instruments": instruments}
        except McpError as exc:
            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments={},
                status="ERROR",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                error_code=exc.code,
                error_message=exc.message,
            )
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to list instruments: {exc}",
            ).to_dict()

    @mcp.tool()
    def get_data_quality(symbol: str) -> dict[str, Any]:
        """Inspect data health and history completeness for a ticker in DuckDB."""
        t0 = time.perf_counter()
        tool_name = "get_data_quality"
        args = {"symbol": symbol}
        try:
            check_permission(McpRole.READ, active_role)

            clean_symbol = symbol.strip().upper()
            if not clean_symbol:
                raise McpError(
                    code=McpErrorCode.INVALID_ARGUMENTS,
                    message="Symbol cannot be empty.",
                    suggestion="Provide a valid ticker symbol, e.g., 'SPY'.",
                )

            bars_df = data_store.get_market_bars(clean_symbol)
            if bars_df.empty:
                raise McpError(
                    code=McpErrorCode.INSTRUMENT_NOT_FOUND,
                    message=f"No market data cached for symbol '{clean_symbol}'.",
                    suggestion="Fetch this instrument first via data loader.",
                )

            actions_df = data_store.get_corporate_actions(clean_symbol)
            dividends_count = (
                len(actions_df[actions_df["action_type"] == "dividend"])
                if not actions_df.empty
                else 0
            )
            splits_count = (
                len(actions_df[actions_df["action_type"] == "split"])
                if not actions_df.empty
                else 0
            )

            bars_df["date"] = pd.to_datetime(bars_df["timestamp"]).dt.date
            sorted_bars = bars_df.sort_values("timestamp")
            first_obs = sorted_bars.iloc[0]
            last_obs = sorted_bars.iloc[-1]

            zero_closes = int((sorted_bars["close"] <= 0).sum())
            nan_closes = int(sorted_bars["close"].isna().sum())

            is_healthy = (
                zero_closes == 0 and nan_closes == 0 and len(sorted_bars) >= 20
            )
            quality_report: dict[str, Any] = {
                "symbol": clean_symbol,
                "total_observations": len(sorted_bars),
                "first_date": str(first_obs["date"]),
                "last_date": str(last_obs["date"]),
                "latest_close": float(last_obs["close"]),
                "dividends_recorded": dividends_count,
                "splits_recorded": splits_count,
                "anomalies": {
                    "zero_or_negative_closes": zero_closes,
                    "nan_closes": nan_closes,
                },
                "status": "HEALTHY" if is_healthy else "WARNING",
            }

            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments=args,
                status="SUCCESS",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
            return quality_report
        except McpError as exc:
            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments=args,
                status="ERROR",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                error_code=exc.code,
                error_message=exc.message,
            )
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to check data quality for '{symbol}': {exc}",
            ).to_dict()

    @mcp.tool()
    def get_audit_trail(limit: int = 20) -> dict[str, Any]:
        """Retrieve recent tool invocations and statuses from the audit log."""
        try:
            check_permission(McpRole.READ, active_role)
            entries = audit.get_records(limit=min(limit, 200))
            return {"count": len(entries), "records": entries}
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to retrieve audit trail: {exc}",
            ).to_dict()

    return mcp
