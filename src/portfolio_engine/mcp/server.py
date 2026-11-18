"""Portfolio Engine MCP server definition and tool registry."""

from __future__ import annotations

import functools
import inspect
import json
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any, TypeVar, cast

import numpy as np
import pandas as pd
from mcp.server.mcpserver import MCPServer

from portfolio_engine.data.resolver import (
    AmbiguousListingError,
    InstrumentResolutionError,
    InstrumentResolver,
)
from portfolio_engine.data.store import DataStore, get_default_datastore
from portfolio_engine.data.types import InstrumentRecord
from portfolio_engine.mcp.audit import AuditTrail, get_default_audit_trail
from portfolio_engine.mcp.backtest_runner import (
    downsample_nav_points,
    get_backtest_record,
    init_backtest_schema,
    run_strategy_backtest,
)
from portfolio_engine.mcp.bridge import call_remote_mcp, detect_api_url
from portfolio_engine.mcp.errors import McpError, McpErrorCode
from portfolio_engine.mcp.permissions import McpRole, check_permission
from portfolio_engine.mcp.research_runner import (
    get_pareto_frontier,
    run_tournament_research,
    save_candidate_as_strategy,
)
from portfolio_engine.strategies.definition import (
    StrategyDefinition,
    validate_strategy_definition,
)
from portfolio_engine.strategies.registry import StrategyRegistry

F = TypeVar("F", bound=Callable[..., Any])


class _LazyProxy:
    """Transparent lazy proxy delaying object instantiation until attribute access."""

    def __init__(self, factory: Callable[[], Any]) -> None:
        object.__setattr__(self, "_factory", factory)
        object.__setattr__(self, "_instance", None)

    def _get_target(self) -> Any:
        inst = object.__getattribute__(self, "_instance")
        if inst is None:
            inst = object.__getattribute__(self, "_factory")()
            object.__setattr__(self, "_instance", inst)
        return inst

    def __getattr__(self, name: str) -> Any:
        return getattr(self._get_target(), name)

    def __setattr__(self, name: str, value: Any) -> None:
        setattr(self._get_target(), name, value)


def create_mcp_server(
    role: McpRole | str | None = None,
    store: DataStore | None = None,
    audit_trail: AuditTrail | None = None,
    resolver: InstrumentResolver | None = None,
    strategy_reg: StrategyRegistry | None = None,
    api_url: str | None = None,
) -> MCPServer:
    """Build and configure the Portfolio Engine MCP Server.

    If api_url is provided (or auto-detected), the MCP server operates in HTTP bridge
    mode, delegating all tool calls to the running FastAPI server. This ensures that
    only one process (FastAPI) holds the DuckDB database write lock.
    """
    active_role = McpRole.from_string(role)
    data_store: DataStore = cast(
        DataStore,
        store if store is not None else _LazyProxy(get_default_datastore),
    )
    audit: AuditTrail = cast(
        AuditTrail,
        audit_trail if audit_trail is not None else _LazyProxy(get_default_audit_trail),
    )
    inst_resolver: InstrumentResolver = cast(
        InstrumentResolver,
        resolver if resolver is not None else _LazyProxy(InstrumentResolver),
    )
    strat_registry: StrategyRegistry = cast(
        StrategyRegistry,
        strategy_reg
        if strategy_reg is not None
        else _LazyProxy(lambda: StrategyRegistry(data_store)),
    )

    mcp = MCPServer(
        name="portfolio-engine",
        version="0.1.1",
        description="Quantitative Research, Risk & Optimization Engine MCP Interface.",
    )

    def tool(
        name: str | None = None, description: str | None = None
    ) -> Callable[[F], F]:
        """Register tool with MCPServer, delegating to remote API if api_url is set."""

        def decorator(fn: F) -> F:
            tool_name = name or fn.__name__

            @functools.wraps(fn)
            def wrapper(*args: Any, **kwargs: Any) -> Any:
                effective_api = (
                    detect_api_url(api_url)
                    if api_url is not None
                    else (detect_api_url() if store is None else None)
                )
                if effective_api:
                    sig = inspect.signature(fn)
                    bound = sig.bind(*args, **kwargs)
                    bound.apply_defaults()
                    try:
                        return call_remote_mcp(
                            api_url=effective_api,
                            tool_name=tool_name,
                            arguments=bound.arguments,
                            role=active_role.name,
                        )
                    except McpError as exc:
                        return exc.to_dict()
                return fn(*args, **kwargs)

            mcp.tool(name=name, description=description)(wrapper)
            return cast(F, wrapper)

        return decorator

    @tool()
    def get_engine_status() -> dict[str, Any]:
        """Return engine version, database status, records count, and active role."""
        t0 = time.perf_counter()
        tool_name = "get_engine_status"
        try:
            check_permission(McpRole.READ, active_role)

            conn = data_store._conn
            inst_count = conn.execute("SELECT COUNT(*) FROM instruments").fetchone()[0]  # type: ignore[index]
            bars_count = conn.execute("SELECT COUNT(*) FROM market_bars").fetchone()[0]  # type: ignore[index]

            db_desc = str(data_store._db_path) if data_store._db_path else ":memory:"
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

    @tool()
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
                    "none",
                    "daily",
                    "weekly",
                    "monthly",
                    "quarterly",
                    "annual",
                ],
                "execution_parameters": {
                    "transaction_cost_bps": "float (proportional fee in bps)",
                    "buy_cost_bps": "float | null (optional separate buy fee in bps)",
                    "sell_cost_bps": "float | null (optional separate sell fee in bps)",
                    "fixed_buy_cost": "float (fixed fee in portfolio currency per buy order)",
                    "fixed_sell_cost": "float (fixed fee in portfolio currency per sell order)",
                    "slippage_bps": "float (slippage penalty in bps)",
                    "initial_cash": "float (starting capital)",
                },
                "signals": [
                    {
                        "type": "none",
                        "description": (
                            "Full universe allocation without signal filter."
                        ),
                    },
                    {
                        "type": "sma_trend",
                        "description": (
                            "Moving average trend filter (Price > SMA(lookback))."
                        ),
                        "parameters": {"lookback": "int (default 200)"},
                    },
                    {
                        "type": "sma_crossover",
                        "description": (
                            "Golden Cross trend filter (Fast SMA > Slow SMA)."
                        ),
                        "parameters": {
                            "fast_lookback": "int (default 50)",
                            "slow_lookback": "int (default 200)",
                        },
                    },
                    {
                        "type": "time_series_momentum",
                        "description": (
                            "Absolute momentum filter (Trailing Return > threshold)."
                        ),
                        "parameters": {
                            "lookback": "int (default 252)",
                            "threshold": "float (default 0.0)",
                        },
                    },
                    {
                        "type": "cross_sectional_momentum",
                        "description": (
                            "Relative cross-sectional momentum ranking top K assets."
                        ),
                        "parameters": {
                            "lookback": "int (default 252)",
                            "skip_recent": "int (default 21)",
                            "top_k": "int (default 3)",
                        },
                    },
                ],
                "volatility_targeting": {
                    "description": (
                        "Dynamic exposure scaling to maintain target "
                        "annualized portfolio volatility."
                    ),
                    "parameters": {
                        "target_volatility": "float (e.g. 0.10 for 10% target vol)",
                        "lookback_periods": "int (default 21)",
                        "max_leverage": "float (default 1.0)",
                        "volatility_estimator": ["sample", "ewma", "ledoit_wolf"],
                    },
                },
                "risk_overlays": [
                    {
                        "type": "none",
                        "description": "No regime overlay.",
                    },
                    {
                        "type": "drawdown_filter",
                        "description": "Severe drawdown de-risking into cash.",
                        "parameters": {
                            "drawdown_threshold": "float (default -0.10)",
                            "deleveraging_factor": "float (default 0.50)",
                        },
                    },
                    {
                        "type": "volatility_filter",
                        "description": (
                            "Elevated market volatility de-risking into cash."
                        ),
                        "parameters": {
                            "lookback_window": "int (default 21)",
                            "annualized_vol_threshold": "float (default 0.25)",
                            "deleveraging_factor": "float (default 0.50)",
                        },
                    },
                ],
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

    @tool()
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
                    i.isin,
                    COUNT(b.timestamp) AS bar_count,
                    MIN(b.timestamp) AS min_timestamp,
                    MAX(b.timestamp) AS max_timestamp
                FROM instruments i
                LEFT JOIN market_bars b ON i.symbol = b.symbol
                GROUP BY i.symbol, i.name, i.asset_class, i.currency, i.exchange, i.isin
                ORDER BY i.symbol ASC
            """
            rows = data_store._conn.execute(query).fetchall()
            instruments: list[dict[str, Any]] = []
            for r in rows:
                sym, name, a_class, curr, exch, isin_val, count, min_ts, max_ts = r
                first_d = str(pd.to_datetime(min_ts).date()) if min_ts else None
                last_d = str(pd.to_datetime(max_ts).date()) if max_ts else None
                instruments.append(
                    {
                        "symbol": sym,
                        "name": name,
                        "asset_class": a_class,
                        "currency": curr,
                        "exchange": exch,
                        "isin": isin_val,
                        "observations": int(count) if count else 0,
                        "first_date": first_d,
                        "last_date": last_d,
                    }
                )

            has_factset = data_store._conn.execute(
                "SELECT count(*) FROM information_schema.tables "
                "WHERE table_name = 'factset_history'"
            ).fetchone()[0]
            if has_factset:
                rows = data_store._conn.execute(
                    """SELECT symbol, COUNT(*), MIN(observation_date),
                    MAX(observation_date) FROM factset_history
                    GROUP BY symbol ORDER BY symbol"""
                ).fetchall()
                for symbol, count, first, last in rows:
                    is_index = symbol == "MS139003"
                    instruments.append(
                        {
                            "symbol": symbol,
                            "name": (
                                "FactSet World x2 (non-tradable index proxy)"
                                if is_index else f"FactSet {symbol} (ETF x2)"
                            ),
                            "asset_class": "index proxy" if is_index else "etf",
                            "currency": "USD" if is_index else "EUR",
                            "exchange": "FactSet",
                            "isin": None,
                            "observations": count,
                            "first_date": str(first),
                            "last_date": str(last),
                            "warning": (
                                "Gross total return; proxy; trading sessions and "
                                "price adjustments unverified"
                            ),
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

    @tool()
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
                    message=(f"No market data cached for symbol '{clean_symbol}'."),
                    suggestion="Add it first via add_instrument_by_isin.",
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

            is_healthy = zero_closes == 0 and nan_closes == 0 and len(sorted_bars) >= 20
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

    @tool()
    def add_instrument_by_isin(
        isin: str,
        preferred_currency: str | None = None,
        preferred_exchange: str | None = None,
        history_years: int = 10,
    ) -> dict[str, Any]:
        """Validate ISIN, resolve listing, fetch history, and cache in DuckDB."""
        t0 = time.perf_counter()
        tool_name = "add_instrument_by_isin"
        args = {
            "isin": isin,
            "preferred_currency": preferred_currency,
            "preferred_exchange": preferred_exchange,
            "history_years": history_years,
        }
        try:
            check_permission(McpRole.WRITE, active_role)

            clean_isin = isin.strip().upper()
            # 1. Resolve ISIN
            listing = inst_resolver.resolve_isin(
                clean_isin,
                preferred_currency=preferred_currency,
                preferred_exchange=preferred_exchange,
            )

            # 2. Ingest metadata into DuckDB
            data_store.insert_instruments(
                [
                    InstrumentRecord(
                        symbol=listing.symbol,
                        name=listing.name,
                        asset_class=listing.asset_class,
                        currency=listing.currency,
                        exchange=listing.exchange,
                        isin=clean_isin,
                    )
                ]
            )

            # 3. Ingest market history
            end_d = datetime.now(UTC).date()
            start_d = end_d - timedelta(days=int(max(history_years, 1) * 365.25))
            data_store.ensure_market_data([listing.symbol], start=start_d, end=end_d)

            # 4. Verify quality
            quality = get_data_quality(listing.symbol)

            response: dict[str, Any] = {
                "status": "READY",
                "isin": clean_isin,
                "symbol": listing.symbol,
                "name": listing.name,
                "asset_class": listing.asset_class,
                "currency": listing.currency,
                "exchange": listing.exchange,
                "provider": listing.provider,
                "history": {
                    "first_date": quality.get("first_date"),
                    "last_date": quality.get("last_date"),
                    "observations": quality.get("total_observations", 0),
                },
                "data_quality": quality.get("status", "READY"),
            }

            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments=args,
                status="SUCCESS",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
            return response
        except AmbiguousListingError as exc:
            err = McpError(
                code=McpErrorCode.INSTRUMENT_RESOLUTION_AMBIGUOUS,
                message=exc.message,
                details=exc.details,
                suggestion=(
                    "Specify 'preferred_currency' (e.g. 'EUR') or "
                    "'preferred_exchange' (e.g. 'LSE') to select a listing."
                ),
            )
            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments=args,
                status="ERROR",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                error_code=err.code,
                error_message=err.message,
            )
            return err.to_dict()
        except InstrumentResolutionError as exc:
            err = McpError(
                code=McpErrorCode.INSTRUMENT_NOT_FOUND,
                message=exc.message,
                details=exc.details,
                suggestion="Verify the ISIN or check provider listings.",
            )
            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments=args,
                status="ERROR",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                error_code=err.code,
                error_message=err.message,
            )
            return err.to_dict()
        except ValueError as exc:
            err = McpError(
                code=McpErrorCode.INVALID_ARGUMENTS,
                message=str(exc),
                suggestion="Check the 12-character format and check digit.",
            )
            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments=args,
                status="ERROR",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                error_code=err.code,
                error_message=err.message,
            )
            return err.to_dict()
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
            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments=args,
                status="ERROR",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                error_code=McpErrorCode.INTERNAL_ERROR.value,
                error_message=str(exc),
            )
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to add instrument for ISIN '{isin}': {exc}",
            ).to_dict()

    @tool()
    def get_instrument(identifier: str) -> dict[str, Any]:
        """Fetch instrument metadata and cache summary by symbol or ISIN."""
        t0 = time.perf_counter()
        tool_name = "get_instrument"
        args = {"identifier": identifier}
        try:
            check_permission(McpRole.READ, active_role)

            clean_id = identifier.strip().upper()
            inst = data_store.get_instrument(clean_id)
            if not inst:
                raise McpError(
                    code=McpErrorCode.INSTRUMENT_NOT_FOUND,
                    message=f"Instrument '{clean_id}' not found in database.",
                    suggestion="Add it first via add_instrument_by_isin.",
                )

            # Check cached observations
            sym = inst["symbol"]
            bars_df = data_store.get_market_bars(sym)
            first_d = (
                str(bars_df["timestamp"].min().date()) if not bars_df.empty else None
            )
            last_d = (
                str(bars_df["timestamp"].max().date()) if not bars_df.empty else None
            )

            res = dict(inst)
            res["observations"] = len(bars_df)
            res["first_date"] = first_d
            res["last_date"] = last_d

            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments=args,
                status="SUCCESS",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
            return res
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
                message=f"Failed to get instrument '{identifier}': {exc}",
            ).to_dict()

    @tool()
    def search_instruments(query: str, limit: int = 10) -> dict[str, Any]:
        """Search reference market data provider for instruments."""
        t0 = time.perf_counter()
        tool_name = "search_instruments"
        args = {"query": query, "limit": limit}
        try:
            check_permission(McpRole.READ, active_role)

            results = inst_resolver.search(query, limit=limit)
            response = {"count": len(results), "results": results}

            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments=args,
                status="SUCCESS",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
            return response
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Search failed for '{query}': {exc}",
            ).to_dict()

    @tool()
    def compare_instruments(
        symbols: list[str],
        period: str = "1Y",
        start_date: str | None = None,
        end_date: str | None = None,
        risk_free_rate: float = 0.0,
    ) -> dict[str, Any]:
        """Compare multiple financial assets across return, drawdown, volatility, and correlation.

        Parameters:
            symbols: List of at least two asset symbols (e.g. ['SPY', 'QQQ', 'GLD']).
            period: Horizon shortcut ('YTD', '1Y', '2Y', '3Y', '5Y', '10Y', '20Y', 'MAX').
            start_date: Optional explicit ISO start date ('YYYY-MM-DD'). Overrides period.
            end_date: Optional explicit ISO end date ('YYYY-MM-DD'). Defaults to latest available.
            risk_free_rate: Risk-free rate used for Sharpe ratio calculation (e.g. 0.02 for 2%).

        Returns:
            Dictionary with period details, metrics per asset (total_return, cagr, volatility, max_drawdown, sharpe_ratio),
            normalized base-100 trajectories, and pairwise correlation matrix of daily returns.
        """
        t0 = time.perf_counter()
        tool_name = "compare_instruments"
        args = {
            "symbols": symbols,
            "period": period,
            "start_date": start_date,
            "end_date": end_date,
            "risk_free_rate": risk_free_rate,
        }
        try:
            check_permission(McpRole.READ, active_role)

            if not symbols or len(symbols) < 2:
                raise McpError(
                    code=McpErrorCode.INVALID_ARGUMENTS,
                    message="At least 2 distinct symbols are required to perform a comparison.",
                    suggestion="Pass at least two symbols, e.g. symbols=['SPY', 'QQQ'].",
                )

            from portfolio_engine.app.schemas import AssetComparisonRequest
            from portfolio_engine.app.services import compare_hub_assets_service

            req = AssetComparisonRequest(
                symbols=symbols,
                period=period.upper(),  # type: ignore[arg-type]
                start_date=start_date,
                end_date=end_date,
                risk_free_rate=risk_free_rate,
            )
            res = compare_hub_assets_service(req, data_store=data_store)
            result = res.model_dump()
            result["status"] = "SUCCESS"

            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except McpError as exc:
            if audit:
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
            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="ERROR",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                    error_code=McpErrorCode.INTERNAL_ERROR.value,
                    error_message=str(exc),
                )
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to compare instruments {symbols}: {exc}",
            ).to_dict()

    @tool()
    def get_portfolio_correlation(
        symbols: list[str],
        weights: dict[str, float] | None = None,
        period: str = "1Y",
        start_date: str | None = None,
        end_date: str | None = None,
        benchmark: str | None = None,
    ) -> dict[str, Any]:
        """Compute pairwise correlation matrix and institutional diversification diagnostics for assets.

        Evaluates daily return Pearson correlation matrix, Choueifaty Diversification Ratio (DR),
        volatility reduction percentage, Meucci's effective number of bets (ENB / PCA entropy),
        and extreme pairs (strongest diversifier and redundancy).

        Parameters:
            symbols: List of at least two asset tickers (e.g. ['SPY', 'TLT', 'GLD']).
            weights: Optional portfolio weights dict (e.g. {'SPY': 0.4, 'TLT': 0.4, 'GLD': 0.2}).
                     Defaults to equal weighting across symbols if omitted.
            period: Horizon shortcut ('YTD', '1Y', '2Y', '3Y', '5Y', '10Y', '20Y', 'MAX').
            start_date: Optional explicit ISO start date ('YYYY-MM-DD'). Overrides period.
            end_date: Optional explicit ISO end date ('YYYY-MM-DD'). Defaults to latest available.
            benchmark: Optional benchmark ticker (e.g. 'SPY') to include in the correlation matrix.

        Returns:
            Dictionary containing:
            - symbols: Ordered list of tickers in matrix
            - matrix: 2D Pearson correlation matrix
            - labels: Ticker to asset name mapping
            - asset_volatilities: Annualized volatility per constituent
            - portfolio_weights: Normalized weights used for portfolio diversification metrics
            - average_correlation: Mean off-diagonal pairwise correlation
            - diversification_ratio: Choueifaty Diversification Ratio (DR = sum(w_i * sigma_i) / sigma_p)
            - volatility_reduction_pct: % of constituent risk eliminated by diversification
            - effective_number_of_bets: Meucci's effective number of uncorrelated bets (PCA entropy)
            - min_correlation_pair: Pair with lowest correlation (strongest portfolio diversifier)
            - max_correlation_pair: Pair with highest correlation (potential redundancy)
            - observations: Number of trading days evaluated
            - start_date, end_date: Effective date range
        """
        t0 = time.perf_counter()
        tool_name = "get_portfolio_correlation"
        args = {
            "symbols": symbols,
            "weights": weights,
            "period": period,
            "start_date": start_date,
            "end_date": end_date,
            "benchmark": benchmark,
        }
        try:
            check_permission(McpRole.READ, active_role)

            if not symbols or len(symbols) < 2:
                raise McpError(
                    code=McpErrorCode.INVALID_ARGUMENTS,
                    message="At least 2 distinct symbols are required to compute correlations.",
                    suggestion="Pass at least two symbols, e.g. symbols=['SPY', 'TLT'].",
                )

            from portfolio_engine.app.schemas import PortfolioCorrelationRequest
            from portfolio_engine.app.services import get_correlation_service

            req = PortfolioCorrelationRequest(
                symbols=symbols,
                weights=weights,
                period=period.upper(),  # type: ignore[arg-type]
                start_date=start_date,
                end_date=end_date,
                benchmark=benchmark,
            )
            res = get_correlation_service(req, data_store=data_store)
            result = res.model_dump()
            result["status"] = "SUCCESS"

            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except McpError as exc:
            if audit:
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
            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="ERROR",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                    error_code=McpErrorCode.INTERNAL_ERROR.value,
                    error_message=str(exc),
                )
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to compute portfolio correlation: {exc}",
            ).to_dict()

    @tool()
    def get_correlation_matrix(
        symbols: list[str],
        weights: dict[str, float] | None = None,
        period: str = "1Y",
        start_date: str | None = None,
        end_date: str | None = None,
        benchmark: str | None = None,
    ) -> dict[str, Any]:
        """Alias for get_portfolio_correlation to compute pairwise correlation matrix and diversification."""
        return get_portfolio_correlation(
            symbols=symbols,
            weights=weights,
            period=period,
            start_date=start_date,
            end_date=end_date,
            benchmark=benchmark,
        )

    @tool()
    def refresh_instrument(symbol: str, history_years: int = 10) -> dict[str, Any]:
        """Refresh market bars and corporate actions up to the current date."""
        t0 = time.perf_counter()
        tool_name = "refresh_instrument"
        args = {"symbol": symbol, "history_years": history_years}
        try:
            check_permission(McpRole.WRITE, active_role)

            clean_sym = symbol.strip().upper()
            inst = data_store.get_instrument(clean_sym)
            if not inst:
                raise McpError(
                    code=McpErrorCode.INSTRUMENT_NOT_FOUND,
                    message=f"Instrument '{clean_sym}' not found in database.",
                    suggestion="Add the instrument first via add_instrument_by_isin.",
                )

            end_d = datetime.now(UTC).date()
            start_d = end_d - timedelta(days=int(max(history_years, 1) * 365.25))
            data_store.ensure_market_data([clean_sym], start=start_d, end=end_d)

            quality = get_data_quality(clean_sym)
            res = {
                "status": "REFRESHED",
                "symbol": clean_sym,
                "observations": quality.get("total_observations", 0),
                "first_date": quality.get("first_date"),
                "last_date": quality.get("last_date"),
                "data_quality": quality.get("status"),
            }

            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments=args,
                status="SUCCESS",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
            return res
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
                message=f"Failed to refresh '{symbol}': {exc}",
            ).to_dict()

    @tool()
    def remove_instrument(symbol: str) -> dict[str, Any]:
        """Delete an instrument and its historical bars from DuckDB."""
        t0 = time.perf_counter()
        tool_name = "remove_instrument"
        args = {"symbol": symbol}
        try:
            check_permission(McpRole.ADMIN, active_role)

            clean_sym = symbol.strip().upper()
            removed = data_store.remove_instrument(clean_sym)
            if not removed:
                raise McpError(
                    code=McpErrorCode.INSTRUMENT_NOT_FOUND,
                    message=f"Instrument '{clean_sym}' does not exist in database.",
                )

            res = {
                "status": "REMOVED",
                "symbol": clean_sym,
                "message": f"Instrument '{clean_sym}' and its bars were deleted.",
            }
            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments=args,
                status="SUCCESS",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
            return res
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
                message=f"Failed to remove '{symbol}': {exc}",
            ).to_dict()

    @tool()
    def validate_strategy(definition: dict[str, Any]) -> dict[str, Any]:
        """Check quantitative feasibility, weight bounds, and syntax of a strategy."""
        t0 = time.perf_counter()
        tool_name = "validate_strategy"
        args = {"strategy_name": definition.get("name")}
        try:
            check_permission(McpRole.READ, active_role)
            valid, errors = validate_strategy_definition(definition)
            result = {
                "valid": valid,
                "errors": errors,
                "strategy_name": definition.get("name"),
            }
            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments=args,
                status="SUCCESS",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
            return result
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.STRATEGY_INVALID,
                message=f"Validation failed: {exc}",
            ).to_dict()

    @tool()
    def create_strategy(definition: dict[str, Any]) -> dict[str, Any]:
        """Validate and persist a new declarative strategy configuration."""
        t0 = time.perf_counter()
        tool_name = "create_strategy"
        args = {"strategy_name": definition.get("name")}
        try:
            check_permission(McpRole.WRITE, active_role)

            try:
                strat_def = StrategyDefinition.model_validate(definition)
            except Exception as exc:  # noqa: BLE001
                raise McpError(
                    code=McpErrorCode.STRATEGY_INVALID,
                    message=f"Strategy schema validation error: {exc}",
                    suggestion=(
                        "Verify required fields: name, universe, allocation, "
                        "rebalance, constraints."
                    ),
                ) from exc

            valid, errors = validate_strategy_definition(strat_def)
            if not valid:
                raise McpError(
                    code=McpErrorCode.STRATEGY_INVALID,
                    message=(f"Strategy constraints invalid: {'; '.join(errors)}"),
                    details={"errors": errors},
                    suggestion=(
                        "Adjust lower_bounds, upper_bounds, or fixed_weights "
                        "to be feasible."
                    ),
                )

            # Check universe symbols in cache
            warnings: list[str] = []
            for sym in strat_def.universe:
                if not data_store.get_instrument(sym):
                    warnings.append(
                        f"Symbol '{sym}' is not yet cached in database. "
                        "Call add_instrument_by_isin before running backtest."
                    )

            strat_id = strat_registry.save_strategy(strat_def)
            res = {
                "status": "CREATED",
                "strategy_id": strat_id,
                "name": strat_def.name,
                "universe": strat_def.universe,
                "method": strat_def.allocation.type,
                "rebalance": strat_def.rebalance,
                "warnings": warnings,
            }

            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments=args,
                status="SUCCESS",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
            return res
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
                message=f"Failed to create strategy: {exc}",
            ).to_dict()

    @tool()
    def get_strategy(strategy_id: str) -> dict[str, Any]:
        """Fetch full declarative definition of a registered strategy by ID."""
        t0 = time.perf_counter()
        tool_name = "get_strategy"
        args = {"strategy_id": strategy_id}
        try:
            check_permission(McpRole.READ, active_role)

            clean_id = strategy_id.strip().upper()
            strat = strat_registry.get_strategy(clean_id)
            if not strat:
                raise McpError(
                    code=McpErrorCode.INSTRUMENT_NOT_FOUND,
                    message=f"Strategy '{clean_id}' not found.",
                    suggestion="Call list_strategies to view existing strategy IDs.",
                )

            res = {
                "strategy_id": clean_id,
                "definition": strat.model_dump(),
            }

            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments=args,
                status="SUCCESS",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
            return res
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to get strategy '{strategy_id}': {exc}",
            ).to_dict()

    @tool()
    def list_strategies(limit: int = 100) -> dict[str, Any]:
        """List all strategies saved in the strategy registry."""
        t0 = time.perf_counter()
        tool_name = "list_strategies"
        try:
            check_permission(McpRole.READ, active_role)
            items = strat_registry.list_strategies(limit=min(limit, 200))
            res = {"count": len(items), "strategies": items}

            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments={},
                status="SUCCESS",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
            return res
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to list strategies: {exc}",
            ).to_dict()

    @tool()
    def clone_strategy(
        strategy_id: str,
        new_name: str | None = None,
        overrides: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Clone an existing strategy with optional parameter overrides."""
        t0 = time.perf_counter()
        tool_name = "clone_strategy"
        args = {"strategy_id": strategy_id, "new_name": new_name}
        try:
            check_permission(McpRole.WRITE, active_role)

            clean_id = strategy_id.strip().upper()
            try:
                new_id, cloned_def = strat_registry.clone_strategy(
                    clean_id, new_name=new_name, overrides=overrides
                )
            except KeyError as exc:
                raise McpError(
                    code=McpErrorCode.INSTRUMENT_NOT_FOUND,
                    message=f"Strategy '{clean_id}' not found.",
                ) from exc

            res = {
                "status": "CLONED",
                "original_strategy_id": clean_id,
                "new_strategy_id": new_id,
                "name": cloned_def.name,
                "definition": cloned_def.model_dump(),
            }

            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments=args,
                status="SUCCESS",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
            return res
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to clone strategy '{strategy_id}': {exc}",
            ).to_dict()

    @tool()
    def delete_strategy(strategy_id: str) -> dict[str, Any]:
        """Delete a strategy from the registry."""
        t0 = time.perf_counter()
        tool_name = "delete_strategy"
        args = {"strategy_id": strategy_id}
        try:
            check_permission(McpRole.WRITE, active_role)

            clean_id = strategy_id.strip().upper()
            deleted = strat_registry.delete_strategy(clean_id)
            if not deleted:
                raise McpError(
                    code=McpErrorCode.INSTRUMENT_NOT_FOUND,
                    message=f"Strategy '{clean_id}' not found to delete.",
                )

            res = {"status": "DELETED", "strategy_id": clean_id}

            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments=args,
                status="SUCCESS",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
            return res
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to delete strategy '{strategy_id}': {exc}",
            ).to_dict()

    @tool()
    def run_backtest(
        strategy_id: str,
        start: str,
        end: str,
        benchmark: str | None = None,
        initial_cash: float = 100_000.0,
        transaction_cost_bps: float = 5.0,
        buy_cost_bps: float | None = None,
        sell_cost_bps: float | None = None,
        fixed_buy_cost: float = 0.0,
        fixed_sell_cost: float = 0.0,
        slippage_bps: float = 5.0,
        rebalance_override: str | None = None,
    ) -> dict[str, Any]:
        """Execute next-observation strategy backtest and persist experiment results."""
        t0 = time.perf_counter()
        tool_name = "run_backtest"
        args = {
            "strategy_id": strategy_id,
            "start": start,
            "end": end,
            "benchmark": benchmark,
            "rebalance_override": rebalance_override,
        }
        try:
            check_permission(McpRole.RUN, active_role)

            res = run_strategy_backtest(
                strategy_id=strategy_id,
                start=start,
                end=end,
                benchmark=benchmark,
                initial_cash=initial_cash,
                transaction_cost_bps=transaction_cost_bps,
                buy_cost_bps=buy_cost_bps,
                sell_cost_bps=sell_cost_bps,
                fixed_buy_cost=fixed_buy_cost,
                fixed_sell_cost=fixed_sell_cost,
                slippage_bps=slippage_bps,
                rebalance_override=rebalance_override,
                data_store=data_store,
                strategy_registry=strat_registry,
            )

            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments=args,
                status="SUCCESS",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
            return res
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
                message=f"Backtest execution failed: {exc}",
            ).to_dict()

    @tool()
    def get_experiment_summary(experiment_id: str) -> dict[str, Any]:
        """Fetch high-level KPI summary and dates for an experiment."""
        t0 = time.perf_counter()
        tool_name = "get_experiment_summary"
        args = {"experiment_id": experiment_id}
        try:
            check_permission(McpRole.READ, active_role)
            rec = get_backtest_record(experiment_id, data_store._conn)
            m = rec["metrics"]
            res = {
                "experiment_id": rec["experiment_id"],
                "strategy_id": rec["strategy_id"],
                "strategy_name": rec["strategy_name"],
                "universe": rec["universe"],
                "benchmark": rec["benchmark"],
                "period": {"start": rec["start_date"], "end": rec["end_date"]},
                "summary": {
                    "cagr": m.get("cagr"),
                    "annual_volatility": m.get("annual_volatility"),
                    "sharpe_ratio": m.get("sharpe_ratio"),
                    "max_drawdown": m.get("max_drawdown"),
                    "calmar_ratio": m.get("calmar_ratio"),
                    "total_return": m.get("total_return"),
                    "total_costs": m.get("total_costs"),
                },
            }
            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments=args,
                status="SUCCESS",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
            return res
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to get experiment summary: {exc}",
            ).to_dict()

    @tool()
    def get_experiment_metrics(experiment_id: str) -> dict[str, Any]:
        """Fetch detailed metrics including win rate, best/worst days, counts."""
        try:
            check_permission(McpRole.READ, active_role)
            rec = get_backtest_record(experiment_id, data_store._conn)
            return {
                "experiment_id": rec["experiment_id"],
                "metrics": rec["metrics"],
            }
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to get experiment metrics: {exc}",
            ).to_dict()

    @tool()
    def get_experiment_nav(
        experiment_id: str, downsample: str = "monthly"
    ) -> dict[str, Any]:
        """Fetch NAV time-series with optional downsampling."""
        try:
            check_permission(McpRole.READ, active_role)
            rec = get_backtest_record(experiment_id, data_store._conn)
            sampled = downsample_nav_points(rec["nav"], frequency=downsample)
            return {
                "experiment_id": rec["experiment_id"],
                "downsample": downsample,
                "count": len(sampled),
                "nav": sampled,
            }
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to get experiment NAV: {exc}",
            ).to_dict()

    @tool()
    def get_experiment_drawdowns(experiment_id: str) -> dict[str, Any]:
        """Fetch top historical drawdown episodes with durations and recovery dates."""
        try:
            check_permission(McpRole.READ, active_role)
            rec = get_backtest_record(experiment_id, data_store._conn)
            return {
                "experiment_id": rec["experiment_id"],
                "drawdowns": rec["drawdowns"],
            }
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to get experiment drawdowns: {exc}",
            ).to_dict()

    @tool()
    def get_experiment_allocations(experiment_id: str) -> dict[str, Any]:
        """Fetch asset allocation weights recorded at each scheduled rebalance date."""
        try:
            check_permission(McpRole.READ, active_role)
            rec = get_backtest_record(experiment_id, data_store._conn)
            return {
                "experiment_id": rec["experiment_id"],
                "allocations": rec["allocations"],
            }
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to get experiment allocations: {exc}",
            ).to_dict()

    @tool()
    def get_experiment_risk(experiment_id: str) -> dict[str, Any]:
        """Fetch tail risk metrics (VaR 95/99, CVaR / Expected Shortfall 95/99)."""
        try:
            check_permission(McpRole.READ, active_role)
            rec = get_backtest_record(experiment_id, data_store._conn)
            return {
                "experiment_id": rec["experiment_id"],
                "risk": rec["risk"],
            }
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to get experiment risk: {exc}",
            ).to_dict()

    @tool()
    def list_experiments(limit: int = 50) -> dict[str, Any]:
        """List summary records of recent backtest experiments."""
        t0 = time.perf_counter()
        tool_name = "list_experiments"
        try:
            check_permission(McpRole.READ, active_role)
            init_backtest_schema(data_store._conn)
            rows = data_store._conn.execute(
                """
                SELECT
                    experiment_id, strategy_id, strategy_name, created_at,
                    start_date, end_date, metrics_json
                FROM backtest_runs
                ORDER BY created_at DESC
                LIMIT ?
                """,
                [min(limit, 100)],
            ).fetchall()

            experiments: list[dict[str, Any]] = []
            for r in rows:
                eid, sid, sname, dt, s_dt, e_dt, m_json = r
                m = json.loads(m_json) if m_json else {}
                experiments.append(
                    {
                        "experiment_id": str(eid),
                        "strategy_id": str(sid),
                        "strategy_name": str(sname),
                        "created_at": (
                            dt.isoformat() if isinstance(dt, datetime) else str(dt)
                        ),
                        "period": {"start": str(s_dt), "end": str(e_dt)},
                        "sharpe_ratio": m.get("sharpe_ratio"),
                        "cagr": m.get("cagr"),
                        "max_drawdown": m.get("max_drawdown"),
                    }
                )

            res = {"count": len(experiments), "experiments": experiments}
            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments={},
                status="SUCCESS",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
            return res
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to list experiments: {exc}",
            ).to_dict()

    @tool()
    def compare_experiments(experiment_ids: list[str]) -> dict[str, Any]:
        """Compare performance, risk, and metrics across experiments."""
        t0 = time.perf_counter()
        tool_name = "compare_experiments"
        args = {"experiment_ids": experiment_ids}
        try:
            check_permission(McpRole.READ, active_role)
            comparisons: list[dict[str, Any]] = []
            for eid in experiment_ids:
                rec = get_backtest_record(eid, data_store._conn)
                m = rec["metrics"]
                comparisons.append(
                    {
                        "experiment_id": rec["experiment_id"],
                        "strategy_name": rec["strategy_name"],
                        "cagr": m.get("cagr"),
                        "annual_volatility": m.get("annual_volatility"),
                        "sharpe_ratio": m.get("sharpe_ratio"),
                        "sortino_ratio": m.get("sortino_ratio"),
                        "calmar_ratio": m.get("calmar_ratio"),
                        "max_drawdown": m.get("max_drawdown"),
                        "total_return": m.get("total_return"),
                        "total_costs": m.get("total_costs"),
                    }
                )

            res = {"count": len(comparisons), "comparison": comparisons}
            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments=args,
                status="SUCCESS",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
            return res
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to compare experiments: {exc}",
            ).to_dict()

    @tool()
    def run_strategy_tournament(
        universe: list[str],
        benchmark: str | None = None,
        train_start: str = "2018-01-01",
        train_end: str = "2020-12-31",
        val_start: str | None = "2021-01-01",
        val_end: str | None = "2021-12-31",
        oos_start: str | None = "2022-01-01",
        oos_end: str | None = "2023-12-31",
        holdout_start: str | None = "2024-01-01",
        holdout_end: str | None = "2024-12-31",
        rebalance_frequency: str = "monthly",
        transaction_cost_bps: float = 5.0,
        slippage_bps: float = 5.0,
        min_weight: float = 0.0,
        max_weight: float = 1.0,
        experiment_name: str | None = None,
    ) -> dict[str, Any]:
        """Run candidate strategy tournament across Train/Val/OOS splits."""
        t0 = time.perf_counter()
        tool_name = "run_strategy_tournament"
        args = {"universe": universe, "benchmark": benchmark}
        try:
            check_permission(McpRole.RUN, active_role)
            res = run_tournament_research(
                universe=universe,
                benchmark=benchmark,
                train_start=train_start,
                train_end=train_end,
                val_start=val_start,
                val_end=val_end,
                oos_start=oos_start,
                oos_end=oos_end,
                holdout_start=holdout_start,
                holdout_end=holdout_end,
                rebalance_frequency=rebalance_frequency,
                transaction_cost_bps=transaction_cost_bps,
                slippage_bps=slippage_bps,
                min_weight=min_weight,
                max_weight=max_weight,
                experiment_name=experiment_name,
                data_store=data_store,
            )
            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments=args,
                status="SUCCESS",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
            return res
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
                message=f"Strategy tournament execution failed: {exc}",
            ).to_dict()

    @tool()
    def get_pareto_front(experiment_id: str) -> dict[str, Any]:
        """Fetch non-dominated Pareto frontier candidates for an experiment."""
        try:
            check_permission(McpRole.READ, active_role)
            return get_pareto_frontier(
                experiment_id=experiment_id, data_store=data_store
            )
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to fetch Pareto frontier: {exc}",
            ).to_dict()

    @tool()
    def save_strategy_from_candidate(
        experiment_id: str,
        candidate_id: str,
        strategy_name: str | None = None,
    ) -> dict[str, Any]:
        """Promote a research tournament candidate into a registered strategy."""
        t0 = time.perf_counter()
        tool_name = "save_strategy_from_candidate"
        args = {
            "experiment_id": experiment_id,
            "candidate_id": candidate_id,
            "strategy_name": strategy_name,
        }
        try:
            check_permission(McpRole.WRITE, active_role)
            res = save_candidate_as_strategy(
                experiment_id=experiment_id,
                candidate_id=candidate_id,
                strategy_name=strategy_name,
                data_store=data_store,
                strategy_registry=strat_registry,
            )
            audit.record(
                tool_name=tool_name,
                role=active_role.name,
                arguments=args,
                status="SUCCESS",
                duration_ms=(time.perf_counter() - t0) * 1000.0,
            )
            return res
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
                message=f"Failed to promote candidate to strategy: {exc}",
            ).to_dict()

    @tool()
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

    @tool()
    def get_macro_regimes() -> dict[str, Any]:
        """Retrieve current macroeconomic regime, yield curve, and asset tilts."""
        t0 = time.perf_counter()
        tool_name = "get_macro_regimes"
        try:
            check_permission(McpRole.READ, active_role)
            from portfolio_engine.app.services import compute_macro_regimes

            res = compute_macro_regimes()
            result = res.model_dump()
            result["status"] = "COMPLETED"
            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments={},
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except McpError as exc:
            if audit:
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
                message=f"Failed to compute macro regimes: {exc}",
            ).to_dict()

    @tool()
    def get_macro_snapshot() -> dict[str, Any]:
        """Retrieve executive macroeconomic snapshot: quadrant, credit stress, yield curve, and alert status."""
        t0 = time.perf_counter()
        tool_name = "get_macro_snapshot"
        try:
            check_permission(McpRole.READ, active_role)
            from portfolio_engine.app.services import compute_macro_regimes

            regimes = compute_macro_regimes()
            result = {
                "status": "COMPLETED",
                "active_quadrant": regimes.active_quadrant,
                "quadrant_label": regimes.quadrant_label,
                "quadrant_description": regimes.quadrant_description,
                "growth_score": regimes.growth_score,
                "growth_status": regimes.growth_status,
                "inflation_score": regimes.inflation_score,
                "inflation_status": regimes.inflation_status,
                "yield_curve_spread_10y_2y": regimes.yield_curve_spread_10y_2y,
                "yield_curve_inverted": regimes.yield_curve_inverted,
                "real_yield_10y": regimes.real_yield_10y,
                "credit_spread_hy": regimes.credit_spread_hy,
                "vix_index": regimes.vix_index,
                "fed_funds_rate": regimes.fed_funds_rate,
                "cpi_inflation_yoy": regimes.cpi_inflation_yoy,
                "financial_stress_alert": regimes.financial_stress_alert,
                "favorable_assets": regimes.favorable_assets,
                "unfavorable_assets": regimes.unfavorable_assets,
            }
            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments={},
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except McpError as exc:
            if audit:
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
                message=f"Failed to retrieve macro snapshot: {exc}",
            ).to_dict()

    @tool()
    def refresh_macro_historical_data(start_year: int = 1960) -> dict[str, Any]:
        """Fetch and backfill deep historical Point-in-Time macroeconomic data (up to 50-70 years) from ALFRED into DuckDB.

        Args:
            start_year: Earliest year to request from ALFRED (default: 1960 for 65+ years).
        """
        t0 = time.perf_counter()
        tool_name = "refresh_macro_historical_data"
        args = {"start_year": start_year}
        try:
            check_permission(McpRole.WRITE, active_role)
            from portfolio_engine.app.services import refresh_macro_history_service

            res = refresh_macro_history_service(start_year=start_year, data_store=data_store)
            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return res
        except McpError as exc:
            if audit:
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
                message=f"Failed to refresh historical macro data: {exc}",
            ).to_dict()

    @tool()
    def get_market_feature_history(
        feature_keys: list[str],
        start_date: str | None = None,
        end_date: str | None = None,
        available_at: str | None = None,
        refresh: bool = False,
        force: bool = False,
    ) -> dict[str, Any]:
        """Retrieve historical market features with optional PIT availability cut-off."""
        t0 = time.perf_counter()
        tool_name = "get_market_feature_history"
        args = {
            "feature_keys": feature_keys,
            "start_date": start_date,
            "end_date": end_date,
            "available_at": available_at,
            "refresh": refresh,
            "force": force,
        }
        try:
            check_permission(McpRole.READ, active_role)
            if not feature_keys:
                raise McpError(
                    code=McpErrorCode.INVALID_ARGUMENTS,
                    message="feature_keys cannot be empty.",
                    suggestion="Provide one or more feature keys, e.g. ['return_252d', 'vix'].",
                )
            if refresh:
                from portfolio_engine.app.services import materialize_market_features_service

                materialize_market_features_service(data_store=data_store, force=force)
            from portfolio_engine.analytics.market_features import MARKET_FEATURE_VERSION

            values = data_store.get_market_feature_values(
                feature_keys=feature_keys,
                start=start_date,
                end=end_date,
                available_at=available_at,
                calculation_version=MARKET_FEATURE_VERSION,
            )
            if not values.empty:
                values["observation_date"] = values["observation_date"].astype(str)
                for column in ("available_at", "computed_at"):
                    values[column] = values[column].map(lambda value: value.isoformat())
            result = {
                "status": "COMPLETED",
                "calculation_version": MARKET_FEATURE_VERSION,
                "values": values.to_dict(orient="records"),
            }
            if audit:
                audit.record(
                    tool_name=tool_name, role=active_role.name, arguments=args,
                    status="SUCCESS", duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to retrieve market feature history: {exc}",
            ).to_dict()

    @tool()
    def get_vix_history(period: str = "1Y") -> dict[str, Any]:
        """Retrieve historical CBOE VIX daily curve, metrics and volatility regimes.

        Args:
            period: Horizon filter: '1M', '6M', '1Y', '3Y', '5Y', '10Y', or 'MAX'.
        """
        t0 = time.perf_counter()
        tool_name = "get_vix_history"
        args = {"period": period}
        try:
            check_permission(McpRole.READ, active_role)
            from portfolio_engine.app.services import get_vix_history_service

            res = get_vix_history_service(period=period, data_store=data_store)
            result = res.model_dump()
            result["status"] = "COMPLETED"
            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except McpError as exc:
            if audit:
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
                message=f"Failed to fetch VIX history: {exc}",
            ).to_dict()

    @tool()
    def get_fear_and_greed_index(period: str = "1Y") -> dict[str, Any]:
        """Retrieve CNN Fear and Greed index, 7-day/30-day moving averages, historical timeseries and component pillars.

        Args:
            period: Horizon filter: '1M', '3M', '6M', '1Y', '3Y', '5Y', or 'MAX'.
        """
        t0 = time.perf_counter()
        tool_name = "get_fear_and_greed_index"
        args = {"period": period}
        try:
            check_permission(McpRole.READ, active_role)
            from portfolio_engine.app.services import get_fear_and_greed_service

            res = get_fear_and_greed_service(period=period, data_store=data_store)
            result = res.model_dump()
            result["status"] = "COMPLETED"
            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except McpError as exc:
            if audit:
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
                message=f"Failed to fetch Fear and Greed index: {exc}",
            ).to_dict()

    @tool()
    def get_yield_curve_history(period: str = "1Y") -> dict[str, Any]:
        """Retrieve historical yield curve spreads (10Y-2Y, 10Y-3M) and inversion metrics.

        Args:
            period: Horizon filter: '1M', '6M', '1Y', '3Y', '5Y', '10Y', or 'MAX'.
        """
        t0 = time.perf_counter()
        tool_name = "get_yield_curve_history"
        args = {"period": period}
        try:
            check_permission(McpRole.READ, active_role)
            from portfolio_engine.app.services import get_yield_curve_history_service

            res = get_yield_curve_history_service(period=period, data_store=data_store)
            result = res.model_dump()
            result["status"] = "COMPLETED"
            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except McpError as exc:
            if audit:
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
                message=f"Failed to fetch yield curve history: {exc}",
            ).to_dict()

    @tool()
    def get_monetary_policy_history(period: str = "1Y") -> dict[str, Any]:
        """Retrieve historical Fed Funds rate, real interest rate, and monetary policy stance.

        Args:
            period: Horizon filter: '1M', '6M', '1Y', '3Y', '5Y', '10Y', or 'MAX'.
        """
        t0 = time.perf_counter()
        tool_name = "get_monetary_policy_history"
        args = {"period": period}
        try:
            check_permission(McpRole.READ, active_role)
            from portfolio_engine.app.services import get_monetary_policy_history_service

            res = get_monetary_policy_history_service(period=period, data_store=data_store)
            result = res.model_dump()
            result["status"] = "COMPLETED"
            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except McpError as exc:
            if audit:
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
                message=f"Failed to fetch monetary policy history: {exc}",
            ).to_dict()

    @tool()
    def get_economic_calendar(
        category: str | None = None,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        """Retrieve 15-day major economic calendar window (J-7 to J+7) with market impacts.

        Args:
            category: Optional category filter: 'central_bank', 'inflation', 'employment',
                      'activity_pmi', 'consumer', or None/'all' for all events.
            force_refresh: Force bypass cache and query live calendar sources.
        """
        t0 = time.perf_counter()
        tool_name = "get_economic_calendar"
        args = {"category": category, "force_refresh": force_refresh}
        try:
            check_permission(McpRole.READ, active_role)
            from portfolio_engine.app.services import get_economic_calendar_service

            res = get_economic_calendar_service(
                data_store=data_store, force_refresh=force_refresh
            )
            result = res.model_dump()
            result["status"] = "COMPLETED"

            clean_cat = category.strip().lower() if category and category.strip() else None
            if clean_cat and clean_cat != "all":
                filtered_events = [
                    ev for ev in result.get("all_events", [])
                    if ev.get("category", "").lower() == clean_cat
                ]
                result["filtered_category"] = clean_cat
                result["filtered_events_count"] = len(filtered_events)
                result["filtered_events"] = filtered_events

            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except McpError as exc:
            if audit:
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
                message=f"Failed to fetch economic calendar: {exc}",
            ).to_dict()

    @tool()
    def get_regional_equity_monitor(
        region: str | None = None,
        as_of: str | None = None,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        """Retrieve multi-regional Equity Market Monitor across US, Europe, Japan/Asia, and EM.

        Provides 6 comparative analytical pillars per region:
        - Valuation: Trailing P/E, Forward P/E, P/B, Dividend Yield, Earnings Yield, ERP, expanding percentiles.
        - Fundamentals: Realized trailing EPS growth YoY and ROE (with PIT consensus disclosures).
        - Macro Cycle: OECD CLI level, 3m direction, 6m acceleration, and 4-quadrant phase.
        - Monetary & Rates: Policy rates, 10Y sovereign yields, curve slope (10Y-2Y), real rates.
        - Credit: HY spreads, credit stress levels, and historical data notes.
        - Momentum: Trailing returns (1m, 3m, 6m, 12m), price vs SMA200/50, 60d realized vol.
        - Currency: Local return vs EUR total return translation for EUR-based investors.
        - Relative Spreads: P/E ratios and discounts vs US, relative CLI acceleration, ERP spreads.

        Args:
            region: Optional specific region filter: 'us', 'europe', 'japan', 'em', or None for all regions.
            as_of: Optional Point-in-Time observation cutoff (YYYY-MM-DD) preventing look-ahead bias.
            force_refresh: Force bypass cache and recompute metrics.
        """
        t0 = time.perf_counter()
        tool_name = "get_regional_equity_monitor"
        args = {"region": region, "as_of": as_of, "force_refresh": force_refresh}
        try:
            check_permission(McpRole.READ, active_role)
            from portfolio_engine.app.services import (
                get_regional_equity_monitor_service,
            )

            res = get_regional_equity_monitor_service(
                data_store=data_store, as_of=as_of, force_refresh=force_refresh
            )
            result = res.model_dump()
            result["status"] = "COMPLETED"

            clean_reg = region.strip().lower() if region and region.strip() else None
            if clean_reg:
                if clean_reg not in result["regions"]:
                    raise McpError(
                        code=McpErrorCode.INVALID_ARGUMENTS,
                        message=f"Unknown region '{clean_reg}'. Must be one of: {list(result['regions'].keys())}",
                        suggestion="Choose from: 'us', 'europe', 'japan', 'em'.",
                    )
                result["filtered_region"] = clean_reg
                result["selected_region_profile"] = result["regions"][clean_reg]

            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except McpError as exc:
            if audit:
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
                message=f"Failed to fetch regional equity monitor: {exc}",
            ).to_dict()

    @tool()
    def get_commodity_market_monitor(
        commodity: str | None = None,
        as_of: str | None = None,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        """Retrieve institutional Commodity Market Monitor across Brent Crude, WTI Crude, Gold, and Copper.

        Provides 5 institutional analytical pillars per commodity:
        - Real Deflated Valuation: Nominal spot/futures price, Base 100 CPI real price, 10Y real moving average ($ constants),
          expanding historical real percentile (PIT), distance to 10Y real MA, and distance to secular peak (e.g. Brent $224 in 2008).
        - Macroeconomic Drivers: US 10Y TIPS real yields (DFII10), Broad US Dollar Index (DTWEXBGS), CPI trailing YoY, and narrative impact.
        - Physical Fundamentals & Term Structure: Backwardation vs Contango, annualized roll yield estimate, physical inventory/production metrics
          and physical spreads (e.g. Brent-WTI spread, refinery runs, central bank net gold purchases).
        - Speculative Positioning (CFTC COT) & Trend: Non-commercial net % open interest, net speculative contracts,
          3Y COT percentile/z-score, and multi-horizon trend momentum (6M, 12M, distance vs SMA200).
        - Cross-Asset Relative Ratios & Arbitrages: Gold/Oil (Brent), Copper/Gold (economic cycle barometer),
          Brent/WTI spread ($/bbl), and actionable cycle signals.

        Args:
            commodity: Optional specific commodity filter: 'brent_oil', 'crude_oil', 'gold', 'copper', or None for all commodities.
            as_of: Optional descriptive date cutoff (YYYY-MM-DD); revised inputs are not point-in-time.
            force_refresh: Force bypass cache and recompute metrics.
        """
        t0 = time.perf_counter()
        tool_name = "get_commodity_market_monitor"
        args = {"commodity": commodity, "as_of": as_of, "force_refresh": force_refresh}
        try:
            check_permission(McpRole.READ, active_role)
            from portfolio_engine.app.services import (
                get_commodity_market_monitor_service,
            )

            res = get_commodity_market_monitor_service(
                data_store=data_store, as_of=as_of, force_refresh=force_refresh
            )
            result = res.model_dump()
            result["status"] = "COMPLETED"

            clean_comm = commodity.strip().lower() if commodity and commodity.strip() else None
            if clean_comm:
                if clean_comm not in result["commodities"]:
                    raise McpError(
                        code=McpErrorCode.INVALID_ARGUMENTS,
                        message=f"Unknown commodity '{clean_comm}'. Must be one of: {list(result['commodities'].keys())}",
                        suggestion="Choose from: 'brent_oil', 'crude_oil', 'gold', 'copper'.",
                    )
                result["filtered_commodity"] = clean_comm
                result["selected_commodity_profile"] = result["commodities"][clean_comm]

            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except McpError as exc:
            if audit:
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
                message=f"Failed to fetch commodity market monitor: {exc}",
            ).to_dict()

    @tool()
    def get_fixed_income_monitor(
        pillar: str | None = None,
        as_of: str | None = None,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        """Retrieve institutional Fixed Income, Credit and Inflation Market Monitor.

        Provides 5 comprehensive institutional dimensions:
        1. Sovereign Rates & ACM Term Premium: US yield curve (2Y, 5Y, 10Y, 30Y), TIPS real yields (5Y, 10Y),
           NY Fed Adrian, Crump & Moench (ACM) term premium decomposition (10Y Yield = Expected Short Rates + Term Premium),
           and European sovereign yields (ECB deposit rate, Bund 10Y, OAT/Bund spread, BTP/Bund spread).
        2. Curve Dynamics & Slope Regimes: 10Y-2Y, 10Y-3M, 30Y-5Y spreads, and empirical 4-state classification
           (Bull Steepening, Bear Steepening, Bull Flattening, Bear Flattening) over 1M/3M/12M horizons.
        3. Credit Risk Remuneration & OAS: Option-adjusted spreads by rating across US IG, BBB, BB, HY (Master II)
           and Euro IG / Euro HY, with 10Y/20Y Point-in-Time percentiles, quality spread (HY - IG), and complacency alerts.
        4. Inflation Nominal vs Real: 5Y and 10Y Breakevens, 5Y5Y Forward Inflation Expectations, Fisher decomposition,
           and bond allocation verdict (Nominal vs TIPS).
        5. Credit Conditions & Systemic Stress: Chicago Fed NFCI / ANFCI, Fed Senior Loan Officer Survey (SLOOS net % tightening),
           and commercial bank credit growth YoY.
        6. Relative Value & Cross-Asset Arbitrages: Equity Risk Premium (ERP US vs 10Y nominal and real),
           HY Yield / Treasury multiple, and Breakeven vs inflation target.

        Args:
            pillar: Optional specific pillar filter: 'rates', 'curve', 'credit', 'inflation', 'credit_conditions', 'relative_value', or None for all.
            as_of: Optional Point-in-Time observation cutoff (YYYY-MM-DD) preventing look-ahead bias.
            force_refresh: Force bypass cache and recompute metrics.
        """
        t0 = time.perf_counter()
        tool_name = "get_fixed_income_monitor"
        args = {"pillar": pillar, "as_of": as_of, "force_refresh": force_refresh}
        try:
            check_permission(McpRole.READ, active_role)
            from portfolio_engine.app.services import (
                get_fixed_income_monitor_service,
            )

            res = get_fixed_income_monitor_service(
                data_store=data_store, as_of=as_of, force_refresh=force_refresh
            )
            result = res.model_dump()
            result["status"] = "COMPLETED"

            clean_pil = pillar.strip().lower() if pillar and pillar.strip() else None
            valid_pillars = ["rates", "curve", "credit", "inflation", "credit_conditions", "relative_value"]
            if clean_pil:
                if clean_pil not in valid_pillars:
                    raise McpError(
                        code=McpErrorCode.INVALID_ARGUMENTS,
                        message=f"Unknown pillar '{clean_pil}'. Must be one of: {valid_pillars}",
                        suggestion=f"Choose from: {valid_pillars}.",
                    )
                result["filtered_pillar"] = clean_pil
                result["selected_pillar_data"] = result.get(clean_pil)

            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except McpError as exc:
            if audit:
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
                message=f"Failed to fetch fixed income monitor: {exc}",
            ).to_dict()

    @tool()
    def get_macro_series(
        series_ids: list[str],
        start_date: str = "2015-01-01",
        end_date: str | None = None,
        as_of: str | None = None,
    ) -> dict[str, Any]:
        """Fetch current macro history, or archived vintages when ``as_of`` is set.

        An as-of query only uses explicitly imported conservative ALFRED snapshots.
        Snapshot coverage must be checked before using results in a backtest.
        """
        t0 = time.perf_counter()
        tool_name = "get_macro_series"
        args = {
            "series_ids": series_ids,
            "start_date": start_date,
            "end_date": end_date,
            "as_of": as_of,
        }
        try:
            check_permission(McpRole.READ, active_role)
            from datetime import date

            if not series_ids:
                return McpError(
                    code=McpErrorCode.INVALID_ARGUMENTS,
                    message="At least one series identifier must be provided.",
                ).to_dict()

            store = data_store
            end_d = end_date or str(date.today())
            clean_ids = [s.strip().upper() for s in series_ids]
            if as_of is None:
                store.ensure_macro_series(clean_ids, start_date, end_d)
            df = store.get_macro_series(
                clean_ids, as_of=as_of,
                provider="alfred_next_day" if as_of is not None else None,
            )
            if not df.empty:
                dates = pd.to_datetime(df["observation_date"])
                df = df[(dates >= pd.Timestamp(start_date)) & (dates <= pd.Timestamp(end_d))]
            if df.empty:
                result = {
                    "status": "COMPLETED",
                    "series_ids": clean_ids,
                    "as_of": as_of,
                    "count": 0,
                    "observations": [],
                }
            else:
                df["observation_date"] = df["observation_date"].astype(str)
                df["publication_date"] = df["publication_date"].astype(str)
                records = df.to_dict(orient="records")
                result = {
                    "status": "COMPLETED",
                    "series_ids": clean_ids,
                    "as_of": as_of,
                    "count": len(records),
                    "observations": records,
                }

            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except McpError as exc:
            if audit:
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
                message=f"Failed to fetch macro series: {exc}",
            ).to_dict()

    @tool()
    def compute_efficient_frontier(
        universe: list[str],
        start_date: str = "2015-01-01",
        end_date: str = "2025-01-01",
        risk_free_rate: float = 0.0,
        num_points: int = 30,
    ) -> dict[str, Any]:
        """Compute Markowitz Efficient Frontier curve and optimal portfolios."""
        t0 = time.perf_counter()
        tool_name = "compute_efficient_frontier"
        args = {
            "universe": universe,
            "start_date": start_date,
            "end_date": end_date,
            "risk_free_rate": risk_free_rate,
            "num_points": num_points,
        }
        try:
            check_permission(McpRole.READ, active_role)
            if not universe or len(universe) < 2:
                raise McpError(
                    code=McpErrorCode.INVALID_ARGUMENTS,
                    message="universe must contain at least 2 distinct assets.",
                    suggestion="Provide at least two symbols, e.g. ['SPY', 'TLT'].",
                )

            from portfolio_engine.app.schemas import OptimizationLabRequest
            from portfolio_engine.app.services import compute_optimization_lab

            req = OptimizationLabRequest(
                tickers=[t.strip().upper() for t in universe],
                start_date=start_date,
                end_date=end_date,
                risk_free_rate=risk_free_rate,
                num_frontier_points=num_points,
            )
            res = compute_optimization_lab(req)
            result = res.model_dump()
            result["status"] = "COMPLETED"
            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except McpError as exc:
            if audit:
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
                message=f"Failed to compute efficient frontier: {exc}",
            ).to_dict()

    @tool()
    def run_validation_simulation(
        universe: list[str],
        weights: dict[str, float] | None = None,
        strategy: str = "equal_risk_contribution",
        start_date: str = "2015-01-01",
        end_date: str = "2025-01-01",
        initial_capital: float = 10000.0,
        horizon_years: int = 3,
        num_simulations: int = 500,
    ) -> dict[str, Any]:
        """Run forward Monte Carlo simulation and cost sensitivity analysis."""
        t0 = time.perf_counter()
        tool_name = "run_validation_simulation"
        args = {
            "universe": universe,
            "weights": weights,
            "strategy": strategy,
            "start_date": start_date,
            "end_date": end_date,
            "initial_capital": initial_capital,
            "horizon_years": horizon_years,
            "num_simulations": num_simulations,
        }
        try:
            check_permission(McpRole.RUN, active_role)
            if not universe or len(universe) < 2:
                raise McpError(
                    code=McpErrorCode.INVALID_ARGUMENTS,
                    message="universe must contain at least 2 distinct assets.",
                    suggestion="Provide at least two symbols, e.g. ['SPY', 'TLT'].",
                )

            from portfolio_engine.app.schemas import ValidationSimulationRequest
            from portfolio_engine.app.services import compute_validation_simulation

            clean_weights = None
            if weights is not None:
                clean_weights = {
                    k.strip().upper(): float(v) for k, v in weights.items()
                }

            req = ValidationSimulationRequest(
                tickers=[t.strip().upper() for t in universe],
                weights=clean_weights,
                strategy=strategy,
                start_date=start_date,
                end_date=end_date,
                initial_capital=initial_capital,
                horizon_years=horizon_years,
                num_simulations=num_simulations,
            )
            res = compute_validation_simulation(req)
            result = res.model_dump()
            result["status"] = "COMPLETED"
            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except McpError as exc:
            if audit:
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
                message=f"Failed to run validation simulation: {exc}",
            ).to_dict()

    @tool()
    def get_experiment_stress_test(experiment_id: str) -> dict[str, Any]:
        """Evaluate historical crisis stress tests and factor risk decomposition."""
        t0 = time.perf_counter()
        tool_name = "get_experiment_stress_test"
        args = {"experiment_id": experiment_id}
        try:
            check_permission(McpRole.READ, active_role)
            clean_id = experiment_id.strip().upper()
            rec = get_backtest_record(clean_id, data_store._conn)
            nav_data = rec["nav"]
            if not nav_data:
                raise McpError(
                    code=McpErrorCode.INSTRUMENT_NOT_FOUND,
                    message=f"Experiment '{clean_id}' has no NAV series recorded.",
                )

            df_nav = pd.DataFrame(nav_data)
            df_nav["date"] = pd.to_datetime(df_nav["date"])
            nav_series = df_nav.set_index("date")["nav"].astype(float)
            port_returns = nav_series.pct_change().dropna()

            from portfolio_engine.validation.stress import historical_stress_test

            stress_df = historical_stress_test(port_returns)
            stress_records = (
                stress_df.to_dict(orient="records") if not stress_df.empty else []
            )

            bench_symbol = rec.get("benchmark")
            factor_info = None
            if bench_symbol and len(port_returns) > 30:
                try:
                    bench_series = data_store.get_prices(
                        bench_symbol,
                        start=port_returns.index[0].date().isoformat(),
                        end=port_returns.index[-1].date().isoformat(),
                    )
                    if not bench_series.empty:
                        bench_rets = bench_series.astype(float).pct_change().dropna()
                        p_series = port_returns.copy()
                        p_series.index = pd.DatetimeIndex(
                            p_series.index.tz_localize(None)
                            if p_series.index.tz
                            else p_series.index
                        ).normalize()
                        b_series = bench_rets.copy()
                        b_series.index = pd.DatetimeIndex(
                            b_series.index.tz_localize(None)
                            if b_series.index.tz
                            else b_series.index
                        ).normalize()
                        common_idx = p_series.index.intersection(b_series.index)
                        if len(common_idx) > 30:
                            p_ret = p_series.loc[common_idx]
                            b_ret = b_series.loc[common_idx]
                            cov_mat = np.cov(p_ret, b_ret)
                            beta = (
                                float(cov_mat[0, 1] / cov_mat[1, 1])
                                if cov_mat[1, 1] > 0
                                else 1.0
                            )
                            alpha = float((p_ret.mean() - beta * b_ret.mean()) * 252.0)
                            corr = float(np.corrcoef(p_ret, b_ret)[0, 1])
                            factor_info = {
                                "benchmark": bench_symbol,
                                "beta": round(beta, 4),
                                "alpha_annualized": round(alpha, 4),
                                "correlation": round(corr, 4),
                            }
                except Exception:
                    pass

            result = {
                "status": "COMPLETED",
                "experiment_id": clean_id,
                "strategy_id": rec["strategy_id"],
                "stress_scenarios": stress_records,
                "market_factor": factor_info,
            }
            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except McpError as exc:
            if audit:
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
                message=f"Failed to compute stress test: {exc}",
            ).to_dict()

    @tool()
    def get_portfolio_macro_attribution(
        universe: list[str] | None = None,
        weights: list[float] | None = None,
        experiment_id: str | None = None,
        start_date: str = "2015-01-01",
        end_date: str | None = None,
        benchmark: str = "SPY",
    ) -> dict[str, Any]:
        """Compute Point-in-Time macroeconomic regime attribution for a portfolio.

        Evaluates empirical performance strictly without look-ahead bias across
        the 4 Dalio quadrants: Goldilocks, Surchauffe, Stagflation, and Déflation.

        Accepts either an existing experiment_id or an explicit asset universe.

        Args:
            universe: Optional list of tickers (e.g. ['SPY', 'TLT', 'GLD']).
            weights: Optional portfolio weights (sums to 1.0; defaults to equal weighting).
            experiment_id: Optional registered experiment ID to analyze.
            start_date: Evaluation start date (YYYY-MM-DD, default '2015-01-01').
            end_date: Optional evaluation end date (YYYY-MM-DD).
            benchmark: Benchmark ticker for relative regime alpha/tracking (default 'SPY').
        """
        t0 = time.perf_counter()
        tool_name = "get_portfolio_macro_attribution"
        args = {
            "universe": universe,
            "weights": weights,
            "experiment_id": experiment_id,
            "start_date": start_date,
            "end_date": end_date,
            "benchmark": benchmark,
        }
        try:
            check_permission(McpRole.READ, active_role)
            from portfolio_engine.attribution import (
                classify_historical_macro_regimes,
                compute_macro_regime_attribution,
            )

            port_ret: pd.Series[float]
            bench_ret: pd.Series[float] | None = None
            asset_ret: pd.DataFrame | None = None
            weights_dict: dict[str, float] | None = None

            if experiment_id:
                clean_id = experiment_id.strip().upper()
                rec = get_backtest_record(clean_id, data_store._conn)
                nav_data = rec["nav"]
                if not nav_data:
                    raise McpError(
                        code=McpErrorCode.INSTRUMENT_NOT_FOUND,
                        message=f"Experiment '{clean_id}' has no NAV series recorded.",
                    )
                df_nav = pd.DataFrame(nav_data)
                df_nav["date"] = pd.to_datetime(df_nav["date"])
                nav_series = df_nav.set_index("date")["nav"].astype(float)
                port_ret = nav_series.pct_change().dropna()
            elif universe:
                from portfolio_engine.app.services import (
                    load_aligned_market_and_total_return_prices,
                )
                from portfolio_engine.returns import simple_returns

                clean_tickers = [u.strip().upper() for u in universe if u.strip().upper() != "CASH"]
                if not clean_tickers:
                    raise McpError(
                        code=McpErrorCode.INVALID_ARGUMENTS,
                        message="Universe must contain at least one valid ticker.",
                    )

                bench_clean = benchmark.strip().upper() if benchmark else "SPY"
                all_tickers = list(clean_tickers)
                if bench_clean not in all_tickers:
                    all_tickers.append(bench_clean)

                end_d = end_date or date.today().strftime("%Y-%m-%d")
                market_prices, tr_prices = load_aligned_market_and_total_return_prices(
                    all_tickers, start_date, end_d
                )
                if market_prices.empty or len(market_prices) < 2:
                    raise McpError(
                        code=McpErrorCode.INVALID_ARGUMENTS,
                        message="Insufficient price history for requested dates.",
                    )

                if weights is not None:
                    if len(weights) != len(clean_tickers):
                        raise McpError(
                            code=McpErrorCode.INVALID_ARGUMENTS,
                            message=f"Length of weights ({len(weights)}) does not match universe ({len(clean_tickers)}).",
                        )
                    weights_dict = {t: float(w) for t, w in zip(clean_tickers, weights, strict=True)}
                else:
                    eq_w = 1.0 / len(clean_tickers)
                    weights_dict = {t: eq_w for t in clean_tickers}

                asset_ret = simple_returns(tr_prices[clean_tickers]).dropna()
                w_series = pd.Series(weights_dict)[clean_tickers]
                port_ret = (asset_ret[clean_tickers] * w_series).sum(axis=1)
                bench_ret = simple_returns(tr_prices[bench_clean]).dropna() if bench_clean in tr_prices else None
            else:
                raise McpError(
                    code=McpErrorCode.INVALID_ARGUMENTS,
                    message="Either universe or experiment_id must be provided.",
                )

            regimes_df = classify_historical_macro_regimes(
                trading_dates=port_ret.index,
                store=data_store,
                fetch_if_missing=False,
            )
            attrib = compute_macro_regime_attribution(
                portfolio_returns=port_ret,
                benchmark_returns=bench_ret,
                asset_returns=asset_ret,
                weights=weights_dict,
                regimes=regimes_df,
            )

            result = {
                "status": "COMPLETED",
                "methodology": attrib.methodology,
                "source": attrib.source,
                "regimes": [item.model_dump() for item in attrib.regimes],
            }
            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except McpError as exc:
            if audit:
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
                message=f"Failed to compute portfolio macro regime attribution: {exc}",
            ).to_dict()

    @tool()
    def reveal_tournament_holdout(experiment_id: str) -> dict[str, Any]:
        """Reveal and evaluate quarantined holdout performance for a tournament."""
        t0 = time.perf_counter()
        tool_name = "reveal_tournament_holdout"
        clean_exp_id = experiment_id.strip()
        args = {"experiment_id": clean_exp_id}
        try:
            check_permission(McpRole.RUN, active_role)
            from portfolio_engine.app.services import _experiment_record_to_response
            from portfolio_engine.research.registry import ExperimentRegistry
            from portfolio_engine.research.tournament import (
                ResearchTournament,
                TournamentConfig,
            )

            registry = ExperimentRegistry(data_store)
            exp = registry.get_experiment(clean_exp_id)
            if exp is None:
                raise McpError(
                    code=McpErrorCode.INSTRUMENT_NOT_FOUND,
                    message=f"Experiment '{clean_exp_id}' not found in registry.",
                    suggestion="Verify experiment_id via list_experiments.",
                )

            if not exp.holdout_start or not exp.holdout_end:
                raise McpError(
                    code=McpErrorCode.INVALID_ARGUMENTS,
                    message="Experiment does not have a quarantined holdout period.",
                )

            market_prices, tr_prices = data_store.get_aligned_prices(
                exp.universe, start=exp.holdout_start, end=exp.holdout_end
            )
            cfg = TournamentConfig(
                universe=exp.universe,
                benchmark=exp.benchmark,
                train_start=exp.train_start,
                train_end=exp.train_end,
                holdout_start=exp.holdout_start,
                holdout_end=exp.holdout_end,
            )
            tournament = ResearchTournament(
                config=cfg, datastore=data_store, registry=registry
            )
            strat_market = market_prices[exp.universe].copy()
            strat_tr = tr_prices[exp.universe].copy()
            if getattr(strat_market.index, "tz", None) is not None:
                strat_market.index = pd.DatetimeIndex(strat_market.index).tz_localize(
                    None
                )
            if getattr(strat_tr.index, "tz", None) is not None:
                strat_tr.index = pd.DatetimeIndex(strat_tr.index).tz_localize(None)

            updated_exp = tournament.reveal_holdout(
                exp.experiment_id,
                strat_market,
                total_return_prices=strat_tr,
            )
            res = _experiment_record_to_response(updated_exp)
            result = res.model_dump()
            result["status"] = "COMPLETED"
            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except McpError as exc:
            if audit:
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
                message=f"Failed to reveal tournament holdout: {exc}",
            ).to_dict()

    @tool()
    def export_tearsheet(
        identifier: str,
        format: str = "markdown",
    ) -> dict[str, Any]:
        """Export comprehensive institutional tearsheet in Markdown, JSON, or HTML."""
        t0 = time.perf_counter()
        tool_name = "export_tearsheet"
        clean_format = format.strip().lower()
        if clean_format not in ("markdown", "json", "html"):
            clean_format = "markdown"
        args = {"identifier": identifier, "format": clean_format}
        try:
            check_permission(McpRole.READ, active_role)
            from portfolio_engine.app.schemas import TearsheetRequest
            from portfolio_engine.app.services import (
                STUDIO_ANALYSIS_RUNS,
                generate_app_tearsheet,
            )
            from portfolio_engine.reporting.formats import (
                tearsheet_to_html,
                tearsheet_to_json,
                tearsheet_to_markdown,
            )
            from portfolio_engine.reporting.tearsheet import generate_tearsheet

            clean_id = identifier.strip()

            if clean_id in STUDIO_ANALYSIS_RUNS:
                sheet = generate_app_tearsheet(
                    TearsheetRequest(run_id=clean_id, format=clean_format)  # type: ignore[arg-type]
                )
                result = {
                    "status": "COMPLETED",
                    "identifier": clean_id,
                    "format": clean_format,
                    "title": sheet["title"],
                    "content": sheet["content"],
                }
            else:
                rec = get_backtest_record(clean_id.upper(), data_store._conn)
                nav_data = rec["nav"]
                if not nav_data:
                    raise McpError(
                        code=McpErrorCode.INSTRUMENT_NOT_FOUND,
                        message=f"Experiment '{clean_id}' has no NAV series.",
                    )
                df_nav = pd.DataFrame(nav_data)
                df_nav["date"] = pd.to_datetime(df_nav["date"])
                nav_series = df_nav.set_index("date")["nav"].astype(float)
                if getattr(nav_series.index, "tz", None) is not None:
                    nav_series.index = pd.DatetimeIndex(nav_series.index).tz_localize(
                        None
                    )

                bench_nav_series = None
                bench_symbol = rec.get("benchmark")
                if bench_symbol:
                    try:
                        bench_bars = data_store.get_market_bars(
                            [bench_symbol],
                            start=nav_series.index[0].date().isoformat(),
                            end=nav_series.index[-1].date().isoformat(),
                        )
                        if not bench_bars.empty:
                            b_df = bench_bars.set_index("timestamp")["close"].astype(
                                float
                            )
                            if getattr(b_df.index, "tz", None) is not None:
                                b_df.index = pd.DatetimeIndex(b_df.index).tz_localize(
                                    None
                                )
                            bench_nav_series = b_df
                    except Exception:
                        pass

                tearsheet = generate_tearsheet(
                    nav_or_returns=nav_series,
                    benchmark_nav_or_returns=bench_nav_series,
                    title=f"Tearsheet - {rec.get('strategy_name', clean_id)}",
                    is_nav=True,
                )

                if clean_format == "html":
                    content = tearsheet_to_html(tearsheet)
                elif clean_format == "markdown":
                    content = tearsheet_to_markdown(tearsheet)
                else:
                    content = tearsheet_to_json(tearsheet)

                result = {
                    "status": "COMPLETED",
                    "identifier": clean_id,
                    "format": clean_format,
                    "title": tearsheet.title,
                    "content": content,
                }

            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except McpError as exc:
            if audit:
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
                message=f"Failed to export tearsheet: {exc}",
            ).to_dict()

    @tool()
    def create_managed_fund(
        name: str,
        strategy_type: str,
        initial_cash: float,
        target_weights: dict[str, float],
        benchmark: dict[str, Any] | str,
        ucits_mode: str = "etf_cis",
        min_cash_pct: float = 0.02,
        max_cash_pct: float = 0.25,
        max_equity_pct: float | None = None,
        min_equity_pct: float | None = None,
        max_fixed_income_pct: float | None = None,
        min_fixed_income_pct: float | None = None,
        target_volatility: float | None = None,
        max_volatility: float | None = None,
        max_drawdown_limit: float | None = None,
        drift_tolerance_pct: float = 0.03,
        base_currency: str = "EUR",
        portfolio_id: str | None = None,
    ) -> dict[str, Any]:
        """Create and initialize a persistent live managed fund or risk-profile portfolio.

        Enforces European UCITS diversification rules (Directive 2009/65/EC), cash liquidity buffer,
        asset class exposure corridors, and blended composite benchmark tracking.

        Parameters:
            name: Fund or profile name (e.g. 'Fonds Actions US' or 'Profil Équilibré 60/40').
            strategy_type: Strategy style ('passive', 'semi_active', or 'active').
            initial_cash: Starting capital in base currency (e.g. 100000.0).
            target_weights: Target asset allocation dict (e.g. {'SPY': 0.2, 'VGK': 0.2, 'BND': 0.2, 'CASH': 0.4}).
            benchmark: Single ticker string (e.g. 'SPY') or composite benchmark dict:
                       {'name': '60/40 Benchmark', 'components': {'SPY': 0.6, 'BND': 0.4}, 'rebalance_frequency': 'monthly'}.
            ucits_mode: Regulatory diversification mode:
                        'etf_cis' (default: max 20% per ETF/fund),
                        'standard_5_10_40' (max 10% per issuer, sum > 5% <= 40%),
                        'disabled' (unconstrained).
            min_cash_pct: Minimum liquidity cash buffer (default: 0.02 = 2%).
            max_cash_pct: Maximum allowed cash before triggering a drag alert (default: 0.25 = 25%).
            max_equity_pct: Optional maximum total equity exposure (e.g. 0.60 for max 60% equities).
            min_equity_pct: Optional minimum total equity exposure.
            max_fixed_income_pct: Optional maximum total fixed income exposure.
            min_fixed_income_pct: Optional minimum total fixed income exposure.
            target_volatility: Optional annual volatility target (e.g. 0.08 for 8%).
            max_volatility: Optional volatility ceiling.
            max_drawdown_limit: Maximum tolerated drawdown (e.g. 0.15 for 15%).
            drift_tolerance_pct: Allocation drift corridor before triggering rebalancing alerts (default: 0.03 = 3%).
            base_currency: Reference currency (default: 'EUR').
            portfolio_id: Optional custom identifier.

        Returns:
            Dictionary with portfolio_id, status, initial allocation, mandate rules, and execution confirmation.
        """
        t0 = time.perf_counter()
        tool_name = "create_managed_fund"
        args = {
            "name": name,
            "strategy_type": strategy_type,
            "initial_cash": initial_cash,
            "target_weights": target_weights,
            "benchmark": benchmark,
            "ucits_mode": ucits_mode,
        }
        try:
            check_permission(McpRole.WRITE, active_role)

            from portfolio_engine.portfolio.managed import create_managed_portfolio as _create_port
            from portfolio_engine.portfolio.mandate import MandateRules, UcitsMode

            mode_enum = (
                UcitsMode(ucits_mode.lower())
                if ucits_mode.lower() in [m.value for m in UcitsMode]
                else UcitsMode.ETF_CIS
            )
            rules = MandateRules(
                ucits_mode=mode_enum,
                min_cash_pct=min_cash_pct,
                max_cash_pct=max_cash_pct,
                max_equity_pct=max_equity_pct,
                min_equity_pct=min_equity_pct,
                max_fixed_income_pct=max_fixed_income_pct,
                min_fixed_income_pct=min_fixed_income_pct,
                target_volatility=target_volatility,
                max_volatility=max_volatility,
                max_drawdown_limit=max_drawdown_limit,
                drift_tolerance_pct=drift_tolerance_pct,
            )

            port = _create_port(
                store=data_store,
                name=name,
                strategy_type=strategy_type,
                initial_cash=initial_cash,
                target_weights=target_weights,
                benchmark=benchmark,
                mandate_rules=rules,
                base_currency=base_currency,
                portfolio_id=portfolio_id,
                execute_initial_allocation=True,
            )

            result = {
                "status": "SUCCESS",
                "message": f"Fonds/Mandat '{port.name}' créé avec succès.",
                "portfolio": port.to_dict(),
            }

            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except ValueError as exc:
            return McpError(
                code=McpErrorCode.INVALID_ARGUMENTS,
                message=str(exc),
                suggestion="Vérifiez les règles de conformité UCITS (max 20% par ETF) et la somme des poids.",
            ).to_dict()
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to create managed portfolio: {exc}",
            ).to_dict()

    @tool()
    def create_managed_portfolio(
        name: str,
        strategy_type: str,
        initial_cash: float,
        target_weights: dict[str, float],
        benchmark: dict[str, Any] | str,
        ucits_mode: str = "etf_cis",
        min_cash_pct: float = 0.02,
        max_cash_pct: float = 0.25,
        max_equity_pct: float | None = None,
        min_equity_pct: float | None = None,
        max_fixed_income_pct: float | None = None,
        min_fixed_income_pct: float | None = None,
        target_volatility: float | None = None,
        max_volatility: float | None = None,
        max_drawdown_limit: float | None = None,
        drift_tolerance_pct: float = 0.03,
        base_currency: str = "EUR",
        portfolio_id: str | None = None,
    ) -> dict[str, Any]:
        """Alias for create_managed_fund."""
        return create_managed_fund(
            name=name,
            strategy_type=strategy_type,
            initial_cash=initial_cash,
            target_weights=target_weights,
            benchmark=benchmark,
            ucits_mode=ucits_mode,
            min_cash_pct=min_cash_pct,
            max_cash_pct=max_cash_pct,
            max_equity_pct=max_equity_pct,
            min_equity_pct=min_equity_pct,
            max_fixed_income_pct=max_fixed_income_pct,
            min_fixed_income_pct=min_fixed_income_pct,
            target_volatility=target_volatility,
            max_volatility=max_volatility,
            max_drawdown_limit=max_drawdown_limit,
            drift_tolerance_pct=drift_tolerance_pct,
            base_currency=base_currency,
            portfolio_id=portfolio_id,
        )

    @tool()
    def list_managed_funds() -> dict[str, Any]:
        """List all persistent managed funds and profile portfolios with current AUM and status."""
        try:
            check_permission(McpRole.READ, active_role)
            from portfolio_engine.portfolio.managed import list_managed_portfolios as _list_ports

            ports = _list_ports(data_store)
            return {
                "status": "SUCCESS",
                "count": len(ports),
                "portfolios": [p.to_dict() for p in ports],
            }
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to list managed portfolios: {exc}",
            ).to_dict()

    @tool()
    def list_managed_portfolios() -> dict[str, Any]:
        """Alias for list_managed_funds."""
        return list_managed_funds()

    @tool()
    def get_fund_live_status(portfolio_id: str) -> dict[str, Any]:
        """Retrieve live point-in-time valuation, positions, weights, drift, compliance report and alerts for a fund.

        Parameters:
            portfolio_id: Unique identifier of the managed fund/portfolio.

        Returns:
            Dictionary with NAV, cash, invested value, current holdings, target weights,
            drift per asset (with suggested BUY/SELL action), UCITS compliance report, and active alerts.
        """
        try:
            check_permission(McpRole.READ, active_role)
            from portfolio_engine.portfolio.managed import get_portfolio_live_status as _get_status

            status = _get_status(data_store, portfolio_id)
            return {
                "status": "SUCCESS",
                "portfolio_id": status.portfolio_id,
                "name": status.name,
                "as_of_date": status.as_of_date,
                "nav": status.nav,
                "cash": status.cash,
                "invested_value": status.invested_value,
                "positions": [
                    {
                        "symbol": p.symbol,
                        "quantity": p.quantity,
                        "average_cost": p.average_cost,
                        "current_price": p.current_price,
                        "market_value": p.market_value,
                        "current_weight": p.current_weight,
                    }
                    for p in status.positions
                ],
                "target_weights": status.target_weights,
                "current_weights": status.current_weights,
                "drifts": [
                    {
                        "symbol": d.symbol,
                        "target_weight": d.target_weight,
                        "current_weight": d.current_weight,
                        "drift_pct": d.drift_pct,
                        "is_exceeded": d.is_exceeded,
                        "rebalance_direction": d.rebalance_direction,
                    }
                    for d in status.drifts
                ],
                "compliance": {
                    "is_compliant": status.compliance.is_compliant,
                    "has_warnings": status.compliance.has_warnings,
                    "summary": status.compliance.summary,
                    "breaches": [
                        {
                            "rule_name": b.rule_name,
                            "current_value": b.current_value,
                            "threshold_value": b.threshold_value,
                            "message": b.message,
                            "affected_symbols": list(b.affected_symbols),
                        }
                        for b in status.compliance.breaches
                    ],
                    "warnings": [
                        {
                            "rule_name": w.rule_name,
                            "current_value": w.current_value,
                            "threshold_value": w.threshold_value,
                            "message": w.message,
                            "affected_symbols": list(w.affected_symbols),
                        }
                        for w in status.compliance.warnings
                    ],
                },
                "alerts": status.alerts,
            }
        except ValueError as exc:
            return McpError(
                code=McpErrorCode.PORTFOLIO_NOT_FOUND,
                message=str(exc),
                suggestion="Use list_managed_funds to inspect registered portfolio IDs.",
            ).to_dict()
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to get fund status: {exc}",
            ).to_dict()

    @tool()
    def get_managed_portfolio_status(portfolio_id: str) -> dict[str, Any]:
        """Alias for get_fund_live_status."""
        return get_fund_live_status(portfolio_id=portfolio_id)

    @tool()
    def rebalance_managed_fund(
        portfolio_id: str,
        target_weights: dict[str, float],
        rationale: str,
        trigger_type: str = "ai_discretionary",
        trigger_details: dict[str, Any] | None = None,
        macro_context: dict[str, Any] | None = None,
        fee_bps: float = 5.0,
    ) -> dict[str, Any]:
        """Execute portfolio rebalancing for a fund, checking mandate/UCITS compliance and logging the decision.

        Validates all UCITS and mandate rules prior to execution. If compliant, generates SELL and BUY
        orders to align live holdings with target weights, updates DuckDB records, and permanently logs
        the investment thesis in the immutable decision audit trail with its trigger classification.

        Parameters:
            portfolio_id: Identifier of the fund to rebalance.
            target_weights: New desired target weight distribution (symbols -> weights summing to 1.0).
            rationale: Mandatory managerial justification or macroeconomic thesis for the rebalance (min 10 characters).
            trigger_type: Trigger taxonomy ('ai_discretionary', 'strategy_scheduled', 'strategy_drift_breach', 'strategy_risk_breach', 'strategy_regime_change', 'strategy_signal').
            trigger_details: Optional dictionary detailing the trigger (e.g. drift amplitudes, regime name).
            macro_context: Optional dictionary capturing macro regime, yield curve, or spread indicators.
            fee_bps: Transaction fee in basis points (default: 5.0 bps).

        Returns:
            Dictionary with updated NAV, new positions, executed orders, and confirmation message.
        """
        t0 = time.perf_counter()
        tool_name = "rebalance_managed_fund"
        args = {
            "portfolio_id": portfolio_id,
            "target_weights": target_weights,
            "rationale": rationale,
            "trigger_type": trigger_type,
            "macro_context": macro_context,
        }
        try:
            check_permission(McpRole.WRITE, active_role)

            if not rationale or len(rationale.strip()) < 10:
                raise McpError(
                    code=McpErrorCode.INVALID_ARGUMENTS,
                    message="Une justification managériale ou thèse macroéconomique ('rationale') d'au moins 10 caractères est obligatoire pour l'audit.",
                    suggestion="Fournissez un argumentaire clair et détaillé d'au moins 10 caractères justifiant le rééquilibrage.",
                )

            from portfolio_engine.portfolio.managed import (
                execute_portfolio_rebalance as _rebalance,
            )

            status_after, orders = _rebalance(
                store=data_store,
                portfolio_id=portfolio_id,
                new_target_weights=target_weights,
                rationale=rationale,
                author="ai_agent",
                trigger_type=trigger_type,
                trigger_details=trigger_details,
                macro_context=macro_context,
                fee_bps=fee_bps,
            )

            result = {
                "status": "SUCCESS",
                "message": f"Rééquilibrage exécuté avec succès : {len(orders)} ordre(s) passé(s). Déclencheur : {trigger_type}.",
                "portfolio_id": status_after.portfolio_id,
                "nav": status_after.nav,
                "cash": status_after.cash,
                "trigger_type": trigger_type,
                "orders_executed": [
                    {
                        "order_id": o.order_id,
                        "symbol": o.symbol,
                        "side": o.side,
                        "quantity": o.quantity,
                        "price": o.price,
                        "fees": o.fees,
                        "trigger_type": o.trigger_type,
                        "log_id": o.log_id,
                    }
                    for o in orders
                ],
                "current_weights": status_after.current_weights,
                "alerts": status_after.alerts,
            }

            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except ValueError as exc:
            return McpError(
                code=McpErrorCode.INVALID_ARGUMENTS,
                message=str(exc),
                suggestion="Vérifiez les contraintes de mandat (ex: UCITS max 20% par ETF) avant de passer les ordres.",
            ).to_dict()
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to rebalance fund: {exc}",
            ).to_dict()

    @tool()
    def rebalance_managed_portfolio(
        portfolio_id: str,
        target_weights: dict[str, float],
        rationale: str,
        trigger_type: str = "ai_discretionary",
        trigger_details: dict[str, Any] | None = None,
        macro_context: dict[str, Any] | None = None,
        fee_bps: float = 5.0,
    ) -> dict[str, Any]:
        """Alias for rebalance_managed_fund."""
        return rebalance_managed_fund(
            portfolio_id=portfolio_id,
            target_weights=target_weights,
            rationale=rationale,
            trigger_type=trigger_type,
            trigger_details=trigger_details,
            macro_context=macro_context,
            fee_bps=fee_bps,
        )

    @tool()
    def execute_fund_trade(
        portfolio_id: str,
        symbol: str,
        side: str,
        amount: float | None = None,
        quantity: float | None = None,
        rationale: str = "",
        trigger_type: str = "ai_discretionary",
        trigger_details: dict[str, Any] | None = None,
        fee_bps: float = 5.0,
    ) -> dict[str, Any]:
        """Execute a single BUY or SELL trade for a managed fund with mandatory audit trail and pre-trade UCITS compliance.

        Validates all UCITS and mandate rules (20% ETF limit, cash floor) before order execution.
        Records an immutable decision log with its trigger classification and reasons.

        Parameters:
            portfolio_id: Fund identifier.
            symbol: Ticker symbol (e.g. 'SPY', 'VGK').
            side: Order side: 'BUY' or 'SELL'.
            amount: Optional cash amount to trade in fund base currency.
            quantity: Optional number of shares/units to trade.
            rationale: Mandatory managerial or algorithmic thesis (min 10 characters).
            trigger_type: Trigger taxonomy ('ai_discretionary', 'strategy_drift_breach', 'strategy_signal', 'strategy_scheduled').
            trigger_details: Optional details capturing the trigger cause.
            fee_bps: Execution fee in bps (default 5.0).

        Returns:
            Dictionary with order confirmation, fill details, updated NAV, and decision log ID.
        """
        t0 = time.perf_counter()
        tool_name = "execute_fund_trade"
        args = {
            "portfolio_id": portfolio_id,
            "symbol": symbol,
            "side": side,
            "amount": amount,
            "quantity": quantity,
            "trigger_type": trigger_type,
        }
        try:
            check_permission(McpRole.WRITE, active_role)

            if not rationale or len(rationale.strip()) < 10:
                raise McpError(
                    code=McpErrorCode.INVALID_ARGUMENTS,
                    message="Une justification managériale ('rationale') d'au moins 10 caractères est obligatoire pour l'audit.",
                    suggestion="Fournissez un argumentaire clair et détaillé d'au moins 10 caractères justifiant l'opération.",
                )

            from portfolio_engine.portfolio.managed import (
                execute_fund_trade as _trade,
            )

            status_after, order, dec_log = _trade(
                store=data_store,
                portfolio_id=portfolio_id,
                symbol=symbol,
                side=side.upper(),  # type: ignore[arg-type]
                amount=amount,
                quantity=quantity,
                rationale=rationale,
                trigger_type=trigger_type,
                trigger_details=trigger_details,
                author="ai_agent",
                fee_bps=fee_bps,
            )

            result = {
                "status": "SUCCESS",
                "message": f"Ordre {order.side} de {order.quantity:.2f} {order.symbol} exécuté à {order.price:.2f}.",
                "order_id": order.order_id,
                "log_id": dec_log.log_id,
                "trigger_type": order.trigger_type,
                "portfolio_id": portfolio_id,
                "symbol": order.symbol,
                "side": order.side,
                "quantity": order.quantity,
                "price": order.price,
                "fees": order.fees,
                "nav": status_after.nav,
                "cash": status_after.cash,
                "current_weights": status_after.current_weights,
            }

            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except ValueError as exc:
            return McpError(
                code=McpErrorCode.INVALID_ARGUMENTS,
                message=str(exc),
                suggestion="Vérifiez les règles de mandat (plafond 20% ETF, liquidité) ou le solde disponible.",
            ).to_dict()
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to execute trade: {exc}",
            ).to_dict()

    @tool()
    def adjust_fund_cash(
        portfolio_id: str,
        amount: float,
        rationale: str,
    ) -> dict[str, Any]:
        """Adjust fund cash via deposit (> 0) or withdrawal (< 0) with mandatory decision log.

        Parameters:
            portfolio_id: Fund identifier.
            amount: Cash delta (> 0 for capital inflow, < 0 for redemption).
            rationale: Mandatory managerial justification (min 10 characters).

        Returns:
            Dictionary with updated cash balance and NAV.
        """
        t0 = time.perf_counter()
        tool_name = "adjust_fund_cash"
        args = {"portfolio_id": portfolio_id, "amount": amount, "rationale": rationale}
        try:
            check_permission(McpRole.WRITE, active_role)

            if not rationale or len(rationale.strip()) < 10:
                raise McpError(
                    code=McpErrorCode.INVALID_ARGUMENTS,
                    message="Une justification managériale ('rationale') d'au moins 10 caractères est obligatoire pour l'audit.",
                    suggestion="Expliquez la raison du flux de trésorerie (ex: souscription client, rachat, distribution).",
                )

            from portfolio_engine.portfolio.managed import (
                adjust_fund_cash as _adjust_cash,
            )

            status_after, dec_log = _adjust_cash(
                store=data_store,
                portfolio_id=portfolio_id,
                amount=amount,
                rationale=rationale,
                author="ai_agent",
            )

            result = {
                "status": "SUCCESS",
                "message": f"Flux de trésorerie de {amount:+,.2f} enregistré.",
                "portfolio_id": portfolio_id,
                "new_cash": status_after.cash,
                "nav": status_after.nav,
                "log_id": dec_log.log_id,
            }

            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except ValueError as exc:
            return McpError(
                code=McpErrorCode.INVALID_ARGUMENTS,
                message=str(exc),
                suggestion="Vérifiez le montant du retrait par rapport à la trésorerie disponible.",
            ).to_dict()
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to adjust cash: {exc}",
            ).to_dict()

    @tool()
    def evaluate_rebalance_triggers(portfolio_id: str) -> dict[str, Any]:
        """Diagnose whether a managed fund requires rebalancing due to allocation drift or mandate risk breaches.

        Returns:
            Diagnostic report indicating should_rebalance, the trigger_type, reasons, and trigger_details.
        """
        t0 = time.perf_counter()
        tool_name = "evaluate_rebalance_triggers"
        args = {"portfolio_id": portfolio_id}
        try:
            check_permission(McpRole.READ, active_role)

            from portfolio_engine.portfolio.managed import (
                evaluate_strategy_rebalance_trigger as _eval_trigger,
            )

            diag = _eval_trigger(store=data_store, portfolio_id=portfolio_id)
            result = diag.to_dict()
            result["status"] = "SUCCESS"
            result["portfolio_id"] = portfolio_id

            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except ValueError as exc:
            return McpError(
                code=McpErrorCode.PORTFOLIO_NOT_FOUND,
                message=str(exc),
                suggestion="Vérifiez l'identifiant du portefeuille avec list_managed_funds.",
            ).to_dict()
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to evaluate triggers: {exc}",
            ).to_dict()

    @tool()
    def get_fund_decision_logs(portfolio_id: str) -> dict[str, Any]:
        """Retrieve chronological decision log history and macro theses for a managed fund/portfolio.

        Parameters:
            portfolio_id: Unique identifier of the managed fund.

        Returns:
            List of historical decision logs with timestamp, author, event type, summary, rationale, and macro context.
        """
        try:
            check_permission(McpRole.READ, active_role)
            from portfolio_engine.portfolio.managed import get_decision_logs as _get_logs

            logs = _get_logs(data_store, portfolio_id)
            return {
                "status": "SUCCESS",
                "portfolio_id": portfolio_id,
                "count": len(logs),
                "decision_logs": [
                    {
                        "log_id": l.log_id,
                        "timestamp": l.timestamp.isoformat(),
                        "author": l.author,
                        "event_type": l.event_type,
                        "trigger_type": l.trigger_type,
                        "trigger_details": l.trigger_details,
                        "summary": l.summary,
                        "rationale": l.rationale,
                        "macro_context": l.macro_context,
                    }
                    for l in logs
                ],
            }
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to get decision logs: {exc}",
            ).to_dict()

    @tool()
    def get_portfolio_decision_logs(portfolio_id: str) -> dict[str, Any]:
        """Alias for get_fund_decision_logs."""
        return get_fund_decision_logs(portfolio_id=portfolio_id)

    @tool()
    def generate_fund_factsheet(
        portfolio_id: str,
        as_of_date: str | None = None,
        include_html: bool = False,
    ) -> dict[str, Any]:
        """Generate an institutional monthly factsheet for a managed fund/portfolio.

        Computes trailing performance vs composite benchmark, monthly return heatmap matrix,
        risk and tail statistics (Sharpe, Sortino, VaR/CVaR, Tracking Error, Beta),
        look-through asset class / geographic / currency exposures, top holdings,
        and managerial commentary drawn from the decision audit trail.

        Parameters:
            portfolio_id: Unique identifier of the managed fund.
            as_of_date: Optional reporting date string ('YYYY-MM-DD'). Defaults to latest available date.
            include_html: Whether to include full standalone printable HTML markup in the response.

        Returns:
            Structured factsheet dictionary and optional HTML markup.
        """
        t0 = time.perf_counter()
        tool_name = "generate_fund_factsheet"
        args = {
            "portfolio_id": portfolio_id,
            "as_of_date": as_of_date,
            "include_html": include_html,
        }
        try:
            check_permission(McpRole.READ, active_role)

            from portfolio_engine.reporting.factsheet import (
                generate_fund_factsheet as _gen_factsheet,
            )

            fs = _gen_factsheet(data_store, portfolio_id=portfolio_id, as_of_date=as_of_date)
            result = fs.to_dict()
            result["status"] = "SUCCESS"
            if include_html:
                result["html_markup"] = fs.to_html()

            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except ValueError as exc:
            return McpError(
                code=McpErrorCode.PORTFOLIO_NOT_FOUND,
                message=str(exc),
                suggestion="Use list_managed_funds to inspect valid portfolio IDs.",
            ).to_dict()
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to generate factsheet: {exc}",
            ).to_dict()

    @tool()
    def generate_portfolio_factsheet(
        portfolio_id: str,
        as_of_date: str | None = None,
        include_html: bool = False,
    ) -> dict[str, Any]:
        """Alias for generate_fund_factsheet."""
        return generate_fund_factsheet(
            portfolio_id=portfolio_id,
            as_of_date=as_of_date,
            include_html=include_html,
        )

    @tool()
    def record_daily_fund_fixing(
        portfolio_id: str,
        as_of_date: str | None = None,
    ) -> dict[str, Any]:
        """Record official daily mark-to-market NAV fixing and continuous daily return for a fund.

        Parameters:
            portfolio_id: Unique identifier of the managed fund.
            as_of_date: Optional valuation date string ('YYYY-MM-DD'). Defaults to today.

        Returns:
            NAV fixing summary including NAV, cash, invested value, and daily return.
        """
        t0 = time.perf_counter()
        tool_name = "record_daily_fund_fixing"
        args = {"portfolio_id": portfolio_id, "as_of_date": as_of_date}
        try:
            check_permission(McpRole.WRITE, active_role)

            from portfolio_engine.portfolio.managed import record_daily_nav_fixing as _fix

            rec = _fix(data_store, portfolio_id=portfolio_id, as_of_date=as_of_date)
            result = {"status": "SUCCESS", "fixing": rec.to_dict()}

            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except ValueError as exc:
            return McpError(
                code=McpErrorCode.PORTFOLIO_NOT_FOUND,
                message=str(exc),
                suggestion="Use list_managed_funds to inspect valid portfolio IDs.",
            ).to_dict()
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to record NAV fixing: {exc}",
            ).to_dict()

    @tool()
    def run_eod_paper_pipeline(
        as_of_date: str | None = None,
        auto_rebalance: bool = False,
        update_market_data: bool = False,
        provider: str = "stooq",
        archive_factsheets: bool = True,
        reports_dir: str = "reports/factsheets",
    ) -> dict[str, Any]:
        """Execute automated end-of-day paper live pipeline across all active funds.

        Orchestrates:
        1. Closing market bar updates for all active portfolio assets (optional).
        2. Daily mark-to-market NAV fixing and continuous daily returns.
        3. Systematic trigger diagnostics (drift, mandate breaches, regime shifts).
        4. Algorithmic rebalancing if auto_rebalance is True and triggers fire.
        5. Automatic month-end institutional factsheet HTML generation and archiving.

        Parameters:
            as_of_date: Valuation date string ('YYYY-MM-DD'). Defaults to today.
            auto_rebalance: If True, execute rebalancing when triggers are active.
            update_market_data: If True, fetch today's closing bars from Stooq/Yahoo before fixing.
            provider: Market data provider ('stooq' or 'yahoo').
            archive_factsheets: If True and date is month-end, generate and save factsheets.
            reports_dir: Target directory path for archived factsheets.

        Returns:
            Consolidated execution summary report.
        """
        t0 = time.perf_counter()
        tool_name = "run_eod_paper_pipeline"
        args = {
            "as_of_date": as_of_date,
            "auto_rebalance": auto_rebalance,
            "update_market_data": update_market_data,
            "provider": provider,
            "archive_factsheets": archive_factsheets,
            "reports_dir": reports_dir,
        }
        try:
            check_permission(McpRole.WRITE, active_role)

            from portfolio_engine.portfolio.runner import run_daily_eod_pipeline as _run_eod

            rep = _run_eod(
                store=data_store,
                as_of_date=as_of_date,
                auto_rebalance=auto_rebalance,
                update_market_data=update_market_data,
                provider=provider,
                archive_factsheets=archive_factsheets,
                reports_dir=reports_dir,
            )
            result = {"status": "SUCCESS", "report": rep.to_dict()}

            if audit:
                audit.record(
                    tool_name=tool_name,
                    role=active_role.name,
                    arguments=args,
                    status="SUCCESS",
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                )
            return result
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(
                code=McpErrorCode.INTERNAL_ERROR,
                message=f"Failed to run EOD pipeline: {exc}",
            ).to_dict()

    # =========================================================================
    # Notification & Alert Surveillance Tools
    # =========================================================================

    @tool(
        name="list_alert_rules",
        description="List all configured surveillance rules for risk indicators (VIX, Fear & Greed, yield curve, drawdown, drift, etc.).",
    )
    def list_alert_rules(active_only: bool = False) -> dict[str, Any]:
        t0 = time.perf_counter()
        tool_name = "list_alert_rules"
        args = {"active_only": active_only}
        try:
            check_permission(McpRole.READ, active_role)
            from portfolio_engine.notifications.storage import NotificationStore

            n_store = NotificationStore(data_store)
            rules = n_store.list_rules(active_only=active_only)
            result = {
                "status": "SUCCESS",
                "count": len(rules),
                "rules": [r.to_dict() for r in rules],
            }
            if audit:
                audit.record(tool_name=tool_name, role=active_role.name, arguments=args, status="SUCCESS", duration_ms=(time.perf_counter() - t0) * 1000.0)
            return result
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(code=McpErrorCode.INTERNAL_ERROR, message=f"Failed to list alert rules: {exc}").to_dict()

    @tool(
        name="create_or_update_alert_rule",
        description="Create or modify a surveillance alert rule with threshold, hysteresis re-arm boundary, severity, and cooldown.",
    )
    def create_or_update_alert_rule(
        rule_id: str,
        name: str,
        indicator: str,
        operator: str,
        threshold: float,
        rearm_threshold: float | None = None,
        severity: str = "warning",
        cooldown_minutes: int = 1440,
        max_staleness_hours: float = 48.0,
        channel: str = "both",
        is_active: bool = True,
        parameters: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        tool_name = "create_or_update_alert_rule"
        args = {
            "rule_id": rule_id,
            "name": name,
            "indicator": indicator,
            "operator": operator,
            "threshold": threshold,
            "rearm_threshold": rearm_threshold,
            "severity": severity,
            "cooldown_minutes": cooldown_minutes,
            "max_staleness_hours": max_staleness_hours,
            "channel": channel,
            "is_active": is_active,
        }
        try:
            check_permission(McpRole.WRITE, active_role)
            from portfolio_engine.notifications.models import (
                AlertChannel,
                AlertOperator,
                AlertRule,
                AlertSeverity,
            )
            from portfolio_engine.notifications.storage import NotificationStore

            rule = AlertRule(
                rule_id=rule_id.strip(),
                name=name.strip(),
                indicator=indicator.strip().lower(),
                operator=AlertOperator(operator),
                threshold=float(threshold),
                rearm_threshold=float(rearm_threshold) if rearm_threshold is not None else None,
                severity=AlertSeverity(severity.lower()),
                cooldown_minutes=int(cooldown_minutes),
                max_staleness_hours=float(max_staleness_hours),
                channel=AlertChannel(channel.lower()),
                is_active=bool(is_active),
                parameters=parameters or {},
            )
            n_store = NotificationStore(data_store)
            n_store.create_or_update_rule(rule)
            result = {
                "status": "SUCCESS",
                "message": f"Règle d'alerte '{rule.rule_id}' enregistrée.",
                "rule": rule.to_dict(),
            }
            if audit:
                audit.record(tool_name=tool_name, role=active_role.name, arguments=args, status="SUCCESS", duration_ms=(time.perf_counter() - t0) * 1000.0)
            return result
        except ValueError as exc:
            return McpError(code=McpErrorCode.INVALID_ARGUMENTS, message=str(exc)).to_dict()
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(code=McpErrorCode.INTERNAL_ERROR, message=f"Failed to save alert rule: {exc}").to_dict()

    @tool(
        name="delete_alert_rule",
        description="Delete a surveillance alert rule by its identifier.",
    )
    def delete_alert_rule(rule_id: str) -> dict[str, Any]:
        t0 = time.perf_counter()
        tool_name = "delete_alert_rule"
        args = {"rule_id": rule_id}
        try:
            check_permission(McpRole.WRITE, active_role)
            from portfolio_engine.notifications.storage import NotificationStore

            n_store = NotificationStore(data_store)
            deleted = n_store.delete_rule(rule_id)
            result = {
                "status": "SUCCESS",
                "deleted": deleted,
                "message": f"Règle '{rule_id}' supprimée." if deleted else f"Règle '{rule_id}' non trouvée.",
            }
            if audit:
                audit.record(tool_name=tool_name, role=active_role.name, arguments=args, status="SUCCESS", duration_ms=(time.perf_counter() - t0) * 1000.0)
            return result
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(code=McpErrorCode.INTERNAL_ERROR, message=f"Failed to delete alert rule: {exc}").to_dict()

    @tool(
        name="seed_default_alert_rules",
        description="Populate the standard institutional catalogue of surveillance rules (VIX, F&G, 10Y-2Y yield curve, Sahm rule, HY spread, mandate breach, portfolio drift).",
    )
    def seed_default_alert_rules() -> dict[str, Any]:
        t0 = time.perf_counter()
        tool_name = "seed_default_alert_rules"
        try:
            check_permission(McpRole.WRITE, active_role)
            from portfolio_engine.notifications.rules_engine import seed_default_alert_rules as _seed
            from portfolio_engine.notifications.storage import NotificationStore

            n_store = NotificationStore(data_store)
            created = _seed(n_store)
            result = {
                "status": "SUCCESS",
                "message": f"{len(created)} règles institutionnelles initialisées.",
                "rules": [r.to_dict() for r in created],
            }
            if audit:
                audit.record(tool_name=tool_name, role=active_role.name, arguments={}, status="SUCCESS", duration_ms=(time.perf_counter() - t0) * 1000.0)
            return result
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(code=McpErrorCode.INTERNAL_ERROR, message=f"Failed to seed default rules: {exc}").to_dict()

    @tool(
        name="list_notification_recipients",
        description="List registered notification recipients with their active preferences and verification status.",
    )
    def list_notification_recipients(active_only: bool = True) -> dict[str, Any]:
        t0 = time.perf_counter()
        tool_name = "list_notification_recipients"
        args = {"active_only": active_only}
        try:
            check_permission(McpRole.READ, active_role)
            from portfolio_engine.notifications.storage import NotificationStore

            n_store = NotificationStore(data_store)
            recipients = n_store.list_recipients(active_only=active_only)
            result = {
                "status": "SUCCESS",
                "count": len(recipients),
                "recipients": [r.to_dict() for r in recipients],
            }
            if audit:
                audit.record(tool_name=tool_name, role=active_role.name, arguments=args, status="SUCCESS", duration_ms=(time.perf_counter() - t0) * 1000.0)
            return result
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(code=McpErrorCode.INTERNAL_ERROR, message=f"Failed to list recipients: {exc}").to_dict()

    @tool(
        name="add_or_update_recipient",
        description="Register or modify a recipient for automated morning briefings and evening EOD recaps.",
    )
    def add_or_update_recipient(
        recipient_id: str,
        email: str,
        name: str = "",
        is_active: bool = True,
        preferences: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        tool_name = "add_or_update_recipient"
        args = {"recipient_id": recipient_id, "email": email, "name": name, "is_active": is_active}
        try:
            check_permission(McpRole.WRITE, active_role)
            if "@" not in email or "." not in email:
                raise McpError(code=McpErrorCode.INVALID_ARGUMENTS, message="Format d'adresse email invalide.")

            from portfolio_engine.notifications.models import NotificationRecipient
            from portfolio_engine.notifications.storage import NotificationStore

            rec = NotificationRecipient(
                recipient_id=recipient_id.strip(),
                email=email.strip().lower(),
                name=name.strip(),
                is_active=bool(is_active),
                preferences=preferences or {"reports": ["morning_briefing", "evening_eod"]},
            )
            n_store = NotificationStore(data_store)
            n_store.create_or_update_recipient(rec)
            result = {
                "status": "SUCCESS",
                "message": f"Destinataire '{rec.email}' enregistré.",
                "recipient": rec.to_dict(),
            }
            if audit:
                audit.record(tool_name=tool_name, role=active_role.name, arguments=args, status="SUCCESS", duration_ms=(time.perf_counter() - t0) * 1000.0)
            return result
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(code=McpErrorCode.INTERNAL_ERROR, message=f"Failed to save recipient: {exc}").to_dict()

    @tool(
        name="delete_notification_recipient",
        description="Remove a notification recipient by identifier.",
    )
    def delete_notification_recipient(recipient_id: str) -> dict[str, Any]:
        t0 = time.perf_counter()
        tool_name = "delete_notification_recipient"
        args = {"recipient_id": recipient_id}
        try:
            check_permission(McpRole.WRITE, active_role)
            from portfolio_engine.notifications.storage import NotificationStore

            n_store = NotificationStore(data_store)
            deleted = n_store.delete_recipient(recipient_id)
            result = {
                "status": "SUCCESS",
                "deleted": deleted,
                "message": f"Destinataire '{recipient_id}' supprimé.",
            }
            if audit:
                audit.record(tool_name=tool_name, role=active_role.name, arguments=args, status="SUCCESS", duration_ms=(time.perf_counter() - t0) * 1000.0)
            return result
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(code=McpErrorCode.INTERNAL_ERROR, message=f"Failed to delete recipient: {exc}").to_dict()

    @tool(
        name="list_notification_schedules",
        description="List automated dispatch schedules (e.g. morning briefing at 06:00, evening EOD recap at 22:15).",
    )
    def list_notification_schedules(active_only: bool = False) -> dict[str, Any]:
        t0 = time.perf_counter()
        tool_name = "list_notification_schedules"
        args = {"active_only": active_only}
        try:
            check_permission(McpRole.READ, active_role)
            from portfolio_engine.notifications.storage import NotificationStore

            n_store = NotificationStore(data_store)
            scheds = n_store.list_schedules(active_only=active_only)
            result = {
                "status": "SUCCESS",
                "count": len(scheds),
                "schedules": [s.to_dict() for s in scheds],
            }
            if audit:
                audit.record(tool_name=tool_name, role=active_role.name, arguments=args, status="SUCCESS", duration_ms=(time.perf_counter() - t0) * 1000.0)
            return result
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(code=McpErrorCode.INTERNAL_ERROR, message=f"Failed to list schedules: {exc}").to_dict()

    @tool(
        name="configure_notification_schedule",
        description="Configure report dispatch schedule (local time, timezone, active days, and enabled status).",
    )
    def configure_notification_schedule(
        schedule_id: str,
        report_type: str,
        local_time: str,
        timezone: str = "Europe/Paris",
        active_days: list[int] | None = None,
        is_active: bool = True,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        tool_name = "configure_notification_schedule"
        args = {
            "schedule_id": schedule_id,
            "report_type": report_type,
            "local_time": local_time,
            "timezone": timezone,
            "active_days": active_days,
            "is_active": is_active,
        }
        try:
            check_permission(McpRole.WRITE, active_role)
            from portfolio_engine.notifications.models import NotificationSchedule, ReportType
            from portfolio_engine.notifications.storage import NotificationStore

            days = tuple(active_days) if active_days is not None else (0, 1, 2, 3, 4)
            sched = NotificationSchedule(
                schedule_id=schedule_id.strip(),
                report_type=ReportType(report_type.lower()),
                local_time=local_time.strip(),
                timezone=timezone.strip(),
                active_days=days,
                is_active=bool(is_active),
            )
            n_store = NotificationStore(data_store)
            n_store.create_or_update_schedule(sched)
            result = {
                "status": "SUCCESS",
                "message": f"Planning '{sched.schedule_id}' configuré.",
                "schedule": sched.to_dict(),
            }
            if audit:
                audit.record(tool_name=tool_name, role=active_role.name, arguments=args, status="SUCCESS", duration_ms=(time.perf_counter() - t0) * 1000.0)
            return result
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(code=McpErrorCode.INTERNAL_ERROR, message=f"Failed to configure schedule: {exc}").to_dict()

    @tool(
        name="evaluate_alert_rules",
        description="Run manual surveillance check against latest observations and return newly triggered alert events.",
    )
    def evaluate_alert_rules() -> dict[str, Any]:
        t0 = time.perf_counter()
        tool_name = "evaluate_alert_rules"
        try:
            check_permission(McpRole.WRITE, active_role)
            from portfolio_engine.notifications.dispatcher import collect_latest_indicator_observations
            from portfolio_engine.notifications.rules_engine import evaluate_all_rules as _eval
            from portfolio_engine.notifications.storage import NotificationStore

            n_store = NotificationStore(data_store)
            obs = collect_latest_indicator_observations(data_store)
            for o in obs.values():
                n_store.record_observation(o)

            events = _eval(n_store, obs)
            result = {
                "status": "SUCCESS",
                "triggered_events_count": len(events),
                "events": [e.to_dict() for e in events],
            }
            if audit:
                audit.record(tool_name=tool_name, role=active_role.name, arguments={}, status="SUCCESS", duration_ms=(time.perf_counter() - t0) * 1000.0)
            return result
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(code=McpErrorCode.INTERNAL_ERROR, message=f"Failed to evaluate rules: {exc}").to_dict()

    @tool(
        name="dispatch_scheduled_notifications",
        description="Execute scheduled report generation and email dispatch with strict slot-based idempotency.",
    )
    def dispatch_scheduled_notifications(force_schedule_id: str | None = None) -> dict[str, Any]:
        t0 = time.perf_counter()
        tool_name = "dispatch_scheduled_notifications"
        args = {"force_schedule_id": force_schedule_id}
        try:
            check_permission(McpRole.WRITE, active_role)
            from portfolio_engine.notifications.dispatcher import (
                dispatch_scheduled_notifications as _dispatch,
            )
            from portfolio_engine.notifications.storage import NotificationStore

            n_store = NotificationStore(data_store)
            deliveries = _dispatch(
                store=data_store,
                notification_store=n_store,
                force_schedule_id=force_schedule_id,
            )
            result = {
                "status": "SUCCESS",
                "deliveries_count": len(deliveries),
                "deliveries": [d.to_dict() for d in deliveries],
            }
            if audit:
                audit.record(tool_name=tool_name, role=active_role.name, arguments=args, status="SUCCESS", duration_ms=(time.perf_counter() - t0) * 1000.0)
            return result
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(code=McpErrorCode.INTERNAL_ERROR, message=f"Failed to dispatch notifications: {exc}").to_dict()

    @tool(
        name="send_test_notification",
        description="Send an immediate test email (morning briefing or evening EOD recap) to verify email provider connectivity.",
    )
    def send_test_notification(
        target_email: str,
        report_type: str = "morning_briefing",
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        tool_name = "send_test_notification"
        args = {"target_email": target_email, "report_type": report_type}
        try:
            check_permission(McpRole.WRITE, active_role)
            if "@" not in target_email:
                raise McpError(code=McpErrorCode.INVALID_ARGUMENTS, message="Email destinataire invalide.")

            from portfolio_engine.notifications.dispatcher import send_test_notification as _send_test
            from portfolio_engine.notifications.models import ReportType
            from portfolio_engine.notifications.storage import NotificationStore

            n_store = NotificationStore(data_store)
            deliv = _send_test(
                store=data_store,
                notification_store=n_store,
                target_email=target_email.strip(),
                report_type=ReportType(report_type.lower()),
            )
            result = {
                "status": "SUCCESS" if deliv.status.value == "SENT" else "FAILED",
                "delivery": deliv.to_dict(),
            }
            if audit:
                audit.record(tool_name=tool_name, role=active_role.name, arguments=args, status="SUCCESS", duration_ms=(time.perf_counter() - t0) * 1000.0)
            return result
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(code=McpErrorCode.INTERNAL_ERROR, message=f"Failed to send test email: {exc}").to_dict()

    @tool(
        name="list_alert_events",
        description="List audit history of triggered alert events.",
    )
    def list_alert_events(limit: int = 50, unresolved_only: bool = False) -> dict[str, Any]:
        t0 = time.perf_counter()
        tool_name = "list_alert_events"
        args = {"limit": limit, "unresolved_only": unresolved_only}
        try:
            check_permission(McpRole.READ, active_role)
            from portfolio_engine.notifications.storage import NotificationStore

            n_store = NotificationStore(data_store)
            events = n_store.list_alert_events(limit=int(limit), unresolved_only=unresolved_only)
            result = {
                "status": "SUCCESS",
                "count": len(events),
                "events": [e.to_dict() for e in events],
            }
            if audit:
                audit.record(tool_name=tool_name, role=active_role.name, arguments=args, status="SUCCESS", duration_ms=(time.perf_counter() - t0) * 1000.0)
            return result
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(code=McpErrorCode.INTERNAL_ERROR, message=f"Failed to list alert events: {exc}").to_dict()

    @tool(
        name="list_notification_deliveries",
        description="List outbox delivery history and audit statuses (SENT, FAILED, idempotency keys).",
    )
    def list_notification_deliveries(limit: int = 50) -> dict[str, Any]:
        t0 = time.perf_counter()
        tool_name = "list_notification_deliveries"
        args = {"limit": limit}
        try:
            check_permission(McpRole.READ, active_role)
            from portfolio_engine.notifications.storage import NotificationStore

            n_store = NotificationStore(data_store)
            deliveries = n_store.list_deliveries(limit=int(limit))
            result = {
                "status": "SUCCESS",
                "count": len(deliveries),
                "deliveries": [d.to_dict() for d in deliveries],
            }
            if audit:
                audit.record(tool_name=tool_name, role=active_role.name, arguments=args, status="SUCCESS", duration_ms=(time.perf_counter() - t0) * 1000.0)
            return result
        except McpError as exc:
            return exc.to_dict()
        except Exception as exc:  # noqa: BLE001
            return McpError(code=McpErrorCode.INTERNAL_ERROR, message=f"Failed to list deliveries: {exc}").to_dict()

    return mcp

