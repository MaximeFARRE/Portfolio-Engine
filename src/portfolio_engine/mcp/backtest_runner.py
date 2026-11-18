"""Backtest runner and granular query engine for MCP."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd

from portfolio_engine.analytics.returns import (
    annualized_volatility,
    cagr,
    calmar_ratio,
    maximum_drawdown,
    sharpe_ratio,
    simple_returns,
    sortino_ratio,
)
from portfolio_engine.backtest.engine import run_backtest
from portfolio_engine.backtest.execution import ExecutionConfig
from portfolio_engine.core import Instrument
from portfolio_engine.data.factset_store import FACTSET_SYMBOLS, load_factset_universe
from portfolio_engine.data.store import DataStore
from portfolio_engine.mcp.errors import McpError, McpErrorCode
from portfolio_engine.portfolio import Allocation
from portfolio_engine.risk.metrics import historical_cvar, historical_var
from portfolio_engine.strategies.definition import compile_strategy
from portfolio_engine.strategies.registry import StrategyRegistry
from portfolio_engine.strategies.strategy import OptimizationStrategy


def init_backtest_schema(conn: Any) -> None:
    """Ensure backtest_runs table exists in DuckDB."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS backtest_runs (
            experiment_id VARCHAR PRIMARY KEY,
            strategy_id VARCHAR,
            strategy_name VARCHAR,
            created_at TIMESTAMPTZ,
            universe VARCHAR,
            benchmark VARCHAR,
            start_date VARCHAR,
            end_date VARCHAR,
            initial_cash DOUBLE,
            transaction_cost_bps DOUBLE,
            slippage_bps DOUBLE,
            metrics_json VARCHAR,
            nav_json VARCHAR,
            allocations_json VARCHAR,
            drawdowns_json VARCHAR,
            risk_json VARCHAR
        );
        """
    )


def _next_experiment_id(conn: Any) -> str:
    row = conn.execute("SELECT COUNT(*) FROM backtest_runs").fetchone()
    count = int(row[0]) if row else 0
    return f"EXP-{count + 1:05d}"


def _generate_rebalance_dates(
    index: pd.DatetimeIndex, frequency: str
) -> list[pd.Timestamp]:
    """Generate calendar period end dates strictly preceding the final observation."""
    if frequency.lower() in ("none", "never", "aucun", "buy_and_hold", "static"):
        return [pd.Timestamp(index[0])]

    period_freq = {
        "daily": "D",
        "weekly": "W",
        "monthly": "M",
        "quarterly": "Q",
        "annual": "Y",
    }.get(frequency.lower(), "M")

    tz_naive_index = index.tz_localize(None) if index.tz is not None else index
    period_ends = (
        pd.Series(index, index=index)
        .groupby(tz_naive_index.to_period(period_freq))
        .last()
    )
    return [pd.Timestamp(ts) for ts in period_ends if ts < index[-1]]


def _compute_drawdowns(nav: pd.Series[float], top_n: int = 5) -> list[dict[str, Any]]:
    """Compute top drawdown episodes with peak, trough, and recovery dates."""
    if len(nav) < 2:
        return []
    peak = nav.cummax()
    dd = nav / peak - 1.0

    episodes: list[dict[str, Any]] = []
    in_dd = False
    start_idx = 0
    trough_idx = 0
    max_drop = 0.0

    for i in range(len(nav)):
        val = float(dd.iloc[i])
        if val < 0:
            if not in_dd:
                in_dd = True
                start_idx = max(0, i - 1)
                trough_idx = i
                max_drop = val
            elif val < max_drop:
                max_drop = val
                trough_idx = i
        elif in_dd:
            start_dt = str(nav.index[start_idx].date())
            trough_dt = str(nav.index[trough_idx].date())
            rec_dt = str(nav.index[i].date())
            dur = (nav.index[i] - nav.index[start_idx]).days
            episodes.append(
                {
                    "depth": round(max_drop, 4),
                    "start_date": start_dt,
                    "trough_date": trough_dt,
                    "recovery_date": rec_dt,
                    "duration_days": int(dur),
                    "recovered": True,
                }
            )
            in_dd = False

    if in_dd:
        start_dt = str(nav.index[start_idx].date())
        trough_dt = str(nav.index[trough_idx].date())
        dur = (nav.index[-1] - nav.index[start_idx]).days
        episodes.append(
            {
                "depth": round(max_drop, 4),
                "start_date": start_dt,
                "trough_date": trough_dt,
                "recovery_date": None,
                "duration_days": int(dur),
                "recovered": False,
            }
        )

    episodes.sort(key=lambda x: x["depth"])
    return episodes[:top_n]


def run_strategy_backtest(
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
    data_store: DataStore | None = None,
    strategy_registry: StrategyRegistry | None = None,
) -> dict[str, Any]:
    """Execute strategy backtest and record experiment in DuckDB."""
    store = data_store or DataStore()
    strat_reg = strategy_registry or StrategyRegistry(store)
    conn = store._conn
    init_backtest_schema(conn)

    clean_strat_id = strategy_id.strip().upper()
    strat_def = strat_reg.get_strategy(clean_strat_id)
    if not strat_def:
        raise McpError(
            code=McpErrorCode.INSTRUMENT_NOT_FOUND,
            message=f"Strategy '{clean_strat_id}' does not exist.",
            suggestion="Call list_strategies to view valid strategy IDs.",
        )

    symbols = list(strat_def.universe)
    if benchmark and benchmark.strip().upper() not in symbols:
        symbols.append(benchmark.strip().upper())

    uses_factset = bool(set(symbols) & FACTSET_SYMBOLS)
    snapshot_id = None
    currency = "USD"
    try:
        if uses_factset:
            market_prices, tr_prices, currency, snapshot_id = load_factset_universe(
                conn, symbols, start, end
            )
        else:
            market_prices, tr_prices = store.get_aligned_prices(
                symbols, start=start, end=end
            )
    except Exception as exc:  # noqa: BLE001
        raise McpError(
            code=McpErrorCode.INSUFFICIENT_HISTORY,
            message=f"Failed to fetch market data for universe {symbols}: {exc}",
            suggestion=(
                "Use symbols from one FactSet snapshot and the same currency."
                if uses_factset
                else "Ensure assets are cached with add_instrument_by_isin."
            ),
        ) from exc

    if pd.DatetimeIndex(market_prices.index).normalize().has_duplicates:
        raise McpError(
            code=McpErrorCode.INVALID_ARGUMENTS,
            message="Multiple market observations share a date; daily backtests require one price per date.",
        )

    if len(market_prices) < 20:
        raise McpError(
            code=McpErrorCode.INSUFFICIENT_HISTORY,
            message=(
                f"Insufficient market observations ({len(market_prices)}) "
                f"between {start} and {end}. At least 20 observations required."
            ),
        )

    opt_strat = compile_strategy(strat_def)
    strategy_market = market_prices[strat_def.universe]
    effective_rebalance = (rebalance_override or strat_def.rebalance).strip().lower()
    rebalance_dates = _generate_rebalance_dates(
        cast_idx := pd.DatetimeIndex(strategy_market.index), effective_rebalance
    )
    if not rebalance_dates:
        rebalance_dates = [pd.Timestamp(cast_idx[0])]

    # A predetermined allocation needs no estimation window. Invest on the
    # next observation, then follow the requested calendar rebalance schedule.
    if (
        isinstance(opt_strat, OptimizationStrategy)
        and opt_strat.method == "fixed_allocation"
    ):
        rebalance_dates = sorted({pd.Timestamp(cast_idx[0]), *rebalance_dates})

    signals = opt_strat.generate_signals(strategy_market, rebalance_dates)
    if uses_factset and currency != "USD":
        signals = {
            date: Allocation(
                {Instrument(inst.symbol, currency): weight
                 for inst, weight in alloc.weights.items()},
                cash_weight=alloc.cash_weight,
                allow_leverage=alloc.allow_leverage,
            )
            for date, alloc in signals.items()
        }
    if not signals:
        raise McpError(
            code=McpErrorCode.CONSTRAINTS_INFEASIBLE,
            message="No allocation signals could be generated for the window.",
        )

    exec_config = ExecutionConfig(
        transaction_cost_rate=transaction_cost_bps / 10_000.0,
        buy_cost_rate=buy_cost_bps / 10_000.0 if buy_cost_bps is not None else None,
        sell_cost_rate=sell_cost_bps / 10_000.0 if sell_cost_bps is not None else None,
        fixed_buy_cost=fixed_buy_cost,
        fixed_sell_cost=fixed_sell_cost,
        slippage_rate=slippage_bps / 10_000.0,
    )

    strategy_tr = tr_prices[strat_def.universe]
    backtest_res = run_backtest(
        strategy_market,
        signals,
        initial_cash=initial_cash,
        execution_config=exec_config,
        total_return_prices=strategy_tr,
        base_currency=currency,
    )

    nav = backtest_res.nav
    returns = simple_returns(nav).dropna()
    total_costs = sum(f.fill.transaction_cost for f in backtest_res.fills)

    cagr_val = cagr(nav, days_per_year=365.25) if len(nav) > 1 else 0.0
    vol_val = annualized_volatility(returns) if len(returns) > 1 else 0.0
    sharpe_val = sharpe_ratio(returns) if len(returns) > 1 else 0.0
    sortino_val = sortino_ratio(returns) if len(returns) > 1 else 0.0
    calmar_val = calmar_ratio(returns) if len(returns) > 1 else 0.0
    mdd_val = maximum_drawdown(returns) if len(returns) > 1 else 0.0
    total_ret = float(nav.iloc[-1] / nav.iloc[0] - 1.0) if len(nav) > 1 else 0.0

    ret_arr = returns.to_numpy(dtype=float)
    win_rate = float(np.mean(ret_arr > 0.0)) if len(ret_arr) > 0 else 0.0
    best_day = float(np.max(ret_arr)) if len(ret_arr) > 0 else 0.0
    worst_day = float(np.min(ret_arr)) if len(ret_arr) > 0 else 0.0

    var_95 = float(historical_var(returns, 0.95)) if len(returns) > 1 else 0.0
    cvar_95 = float(historical_cvar(returns, 0.95)) if len(returns) > 1 else 0.0
    var_99 = float(historical_var(returns, 0.99)) if len(returns) > 1 else 0.0
    cvar_99 = float(historical_cvar(returns, 0.99)) if len(returns) > 1 else 0.0

    # Rebalance analytics
    fills_by_date: dict[str, list[Any]] = {}
    for f in backtest_res.fills:
        d_str = str(f.timestamp.date())
        fills_by_date.setdefault(d_str, []).append(f)

    date_keys = sorted(fills_by_date.keys())
    is_buy_and_hold = effective_rebalance in ("none", "never", "aucun", "buy_and_hold")
    rebalance_dates_list = (
        date_keys[1:] if not is_buy_and_hold and len(date_keys) > 1 else []
    )
    total_rebalances = len(rebalance_dates_list)
    years = (
        (pd.Timestamp(end) - pd.Timestamp(start)).days / 365.25
        if pd.Timestamp(end) > pd.Timestamp(start)
        else 1.0
    )
    rebalances_per_year = round(total_rebalances / max(years, 1.0 / 12.0), 2)

    total_buys = sum(1 for f in backtest_res.fills if f.fill.order.quantity > 0)
    total_sells = sum(1 for f in backtest_res.fills if f.fill.order.quantity < 0)
    total_trades = total_buys + total_sells
    avg_trades_per_rebal = (
        round(total_trades / total_rebalances, 1) if total_rebalances > 0 else 0.0
    )

    rebalance_events: list[dict[str, Any]] = []
    for idx, d_str in enumerate(date_keys):
        day_fills = fills_by_date[d_str]
        b_cnt = sum(1 for f in day_fills if f.fill.order.quantity > 0)
        s_cnt = sum(1 for f in day_fills if f.fill.order.quantity < 0)
        day_cost = sum(f.fill.transaction_cost for f in day_fills)
        rebalance_events.append(
            {
                "date": d_str,
                "type": "initial_allocation" if idx == 0 else "rebalance",
                "buy_trades": b_cnt,
                "sell_trades": s_cnt,
                "total_trades": b_cnt + s_cnt,
                "total_cost": round(day_cost, 2),
                "traded_symbols": sorted(
                    list({f.fill.order.instrument.symbol for f in day_fills})
                ),
            }
        )

    rebalance_stats = {
        "is_buy_and_hold": is_buy_and_hold,
        "rebalance_frequency": effective_rebalance,
        "total_rebalances": total_rebalances,
        "rebalances_per_year": rebalances_per_year,
        "total_trades": total_trades,
        "buy_trades": total_buys,
        "sell_trades": total_sells,
        "avg_trades_per_rebalance": avg_trades_per_rebal,
        "events": rebalance_events,
    }

    metrics: dict[str, Any] = {
        "data_source": "FactSet" if uses_factset else "market data cache",
        "snapshot_id": snapshot_id,
        "base_currency": currency,
        "data_convention": "FactSet Gross TR; proxy, calendrier non vérifié" if uses_factset else None,
        "cagr": round(float(cagr_val), 4),
        "annual_volatility": round(float(vol_val), 4),
        "sharpe_ratio": round(float(sharpe_val), 4),
        "sortino_ratio": round(float(sortino_val), 4),
        "calmar_ratio": round(float(calmar_val), 4),
        "max_drawdown": round(float(mdd_val), 4),
        "total_return": round(float(total_ret), 4),
        "total_costs": round(float(total_costs), 2),
        "win_rate": round(float(win_rate), 4),
        "best_day": round(float(best_day), 4),
        "worst_day": round(float(worst_day), 4),
        "observations": len(returns),
        "rebalance_count": total_rebalances,
        "rebalances_per_year": rebalances_per_year,
        "buy_trades": total_buys,
        "sell_trades": total_sells,
        "total_trades": total_trades,
    }

    risk_metrics = {
        "var_95": round(var_95, 4),
        "cvar_95": round(cvar_95, 4),
        "var_99": round(var_99, 4),
        "cvar_99": round(cvar_99, 4),
    }

    alloc_records: list[dict[str, Any]] = []
    for dt_ts, alloc in signals.items():
        w_dict = {inst.symbol: round(float(w), 4) for inst, w in alloc.weights.items()}
        alloc_records.append({"date": str(dt_ts.date()), "weights": w_dict})

    nav_series_data = [
        {
            "date": pd.Timestamp(str(dt)).strftime("%Y-%m-%d"),
            "nav": round(float(v), 2),
        }
        for dt, v in nav.items()
    ]

    drawdowns_data = _compute_drawdowns(nav, top_n=5)

    exp_id = _next_experiment_id(conn)
    now_ts = datetime.now(UTC)

    conn.execute(
        """
        INSERT INTO backtest_runs (
            experiment_id, strategy_id, strategy_name, created_at,
            universe, benchmark, start_date, end_date, initial_cash,
            transaction_cost_bps, slippage_bps, metrics_json, nav_json,
            allocations_json, drawdowns_json, risk_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            exp_id,
            clean_strat_id,
            strat_def.name,
            now_ts,
            json.dumps(strat_def.universe),
            benchmark,
            str(nav.index[0].date()),
            str(nav.index[-1].date()),
            float(initial_cash),
            float(transaction_cost_bps),
            float(slippage_bps),
            json.dumps(metrics),
            json.dumps(nav_series_data),
            json.dumps(alloc_records),
            json.dumps(drawdowns_data),
            json.dumps(risk_metrics),
        ],
    )

    return {
        "status": "COMPLETED",
        "data_source": "FactSet" if uses_factset else "market data cache",
        "snapshot_id": snapshot_id,
        "currency": currency,
        "data_convention": (
            "FactSet gross total return; price proxy; World index non-tradable; "
            "sessions and adjustments unverified" if uses_factset else None
        ),
        "experiment_id": exp_id,
        "strategy_id": clean_strat_id,
        "name": strat_def.name,
        "universe": strat_def.universe,
        "benchmark": benchmark,
        "period": {
            "start": str(nav.index[0].date()),
            "end": str(nav.index[-1].date()),
        },
        "summary": {
            "cagr": metrics["cagr"],
            "annual_volatility": metrics["annual_volatility"],
            "sharpe_ratio": metrics["sharpe_ratio"],
            "max_drawdown": metrics["max_drawdown"],
            "calmar_ratio": metrics["calmar_ratio"],
            "total_return": metrics["total_return"],
            "total_costs": metrics["total_costs"],
        },
        "rebalance_stats": rebalance_stats,
    }


def get_backtest_record(experiment_id: str, conn: Any) -> dict[str, Any]:
    """Fetch raw backtest row from DuckDB."""
    init_backtest_schema(conn)
    clean_id = experiment_id.strip().upper()
    row = conn.execute(
        """
        SELECT
            experiment_id, strategy_id, strategy_name, created_at,
            universe, benchmark, start_date, end_date, initial_cash,
            transaction_cost_bps, slippage_bps, metrics_json, nav_json,
            allocations_json, drawdowns_json, risk_json
        FROM backtest_runs
        WHERE experiment_id = ?
        """,
        [clean_id],
    ).fetchone()

    if not row:
        raise McpError(
            code=McpErrorCode.INSTRUMENT_NOT_FOUND,
            message=f"Experiment '{clean_id}' not found.",
            suggestion="Call list_experiments to view existing experiment IDs.",
        )

    (
        exp_id,
        strat_id,
        strat_name,
        dt,
        u_json,
        bench,
        st_d,
        end_d,
        cash,
        tc_bps,
        slip_bps,
        m_json,
        n_json,
        a_json,
        dd_json,
        r_json,
    ) = row

    return {
        "experiment_id": str(exp_id),
        "strategy_id": str(strat_id),
        "strategy_name": str(strat_name),
        "created_at": dt.isoformat() if isinstance(dt, datetime) else str(dt),
        "universe": json.loads(u_json) if u_json else [],
        "benchmark": bench,
        "start_date": st_d,
        "end_date": end_d,
        "initial_cash": cash,
        "transaction_cost_bps": tc_bps,
        "slippage_bps": slip_bps,
        "metrics": json.loads(m_json) if m_json else {},
        "nav": json.loads(n_json) if n_json else [],
        "allocations": json.loads(a_json) if a_json else [],
        "drawdowns": json.loads(dd_json) if dd_json else [],
        "risk": json.loads(r_json) if r_json else {},
    }


def downsample_nav_points(
    nav_points: list[dict[str, Any]], frequency: str = "monthly"
) -> list[dict[str, Any]]:
    """Downsample NAV series to save token usage for AI models."""
    if not nav_points or frequency.lower() in ("daily", "none", "all"):
        return nav_points

    df = pd.DataFrame(nav_points)
    dt_series = pd.to_datetime(df["date"])
    if getattr(dt_series.dt, "tz", None) is not None:
        dt_series = dt_series.dt.tz_localize(None)
    df["dt"] = dt_series
    freq_code = {
        "weekly": "W",
        "monthly": "M",
        "quarterly": "Q",
        "annual": "Y",
    }.get(frequency.lower(), "M")
    sampled = df.groupby(df["dt"].dt.to_period(freq_code)).last()
    return [
        {"date": str(r["date"]), "nav": float(r["nav"])} for _, r in sampled.iterrows()
    ]
