"""Common performance analytics for completed BT backtests."""

from dataclasses import dataclass
from typing import Mapping

import ffn
import numpy as np
import pandas as pd

from portfolio_engine.strategy_lab.backtest import BacktestResult


@dataclass
class PerformanceAnalysis:
    """Metrics and chart-ready histories, with the original run provenance."""

    metrics: dict
    base_100: pd.Series
    drawdown: pd.Series
    returns: pd.Series
    monthly_returns: pd.Series
    annual_returns: pd.Series
    rolling: pd.DataFrame
    allocations: pd.DataFrame
    exposure: pd.Series | None
    benchmark_base_100: pd.Series | None
    metadata: dict


def _validated_levels(levels: pd.Series, name: str) -> pd.Series:
    if not isinstance(levels, pd.Series) or len(levels) < 2:
        raise ValueError(f"{name} requires at least two observations")
    if not isinstance(levels.index, pd.DatetimeIndex) or levels.index.tz is not None:
        raise ValueError(f"{name} requires timezone-naive dates")
    if levels.index.has_duplicates or not levels.index.is_monotonic_increasing:
        raise ValueError(f"{name} dates must be unique and increasing")
    values = levels.astype(float)
    if not np.isfinite(values.to_numpy()).all() or (values <= 0).any():
        raise ValueError(f"{name} must contain finite positive levels without gaps")
    return values


def _finite(value):
    return float(value) if value is not None and np.isfinite(value) else None


def _constant(values: pd.Series) -> bool:
    if values.empty:
        return True
    spread = float(values.max() - values.min())
    return spread <= 4 * np.finfo(float).eps * max(abs(float(values.max())), abs(float(values.min())))


def _trading(result: BacktestResult) -> dict:
    """Reconstruct pre-trade weights including cash; turnover excludes entry."""
    tx = result.transactions
    if tx.empty:
        return {"fees": 0.0, "orders": 0, "initial_orders": 0, "rebalance_dates": 0,
                "turnover": 0.0, "turnover_annualized": 0.0, "rebalance_dates_annualized": 0.0}
    if not {"price", "quantity", "commission"}.issubset(tx.columns):
        raise ValueError("Transactions require price, quantity and commission")
    if not np.isfinite(tx[["price", "quantity", "commission"]].to_numpy(dtype=float)).all():
        raise ValueError("Invalid transaction data")
    if (tx["price"] <= 0).any() or (tx["commission"] < 0).any():
        raise ValueError("Invalid transaction price or commission")
    first_date = tx.index.get_level_values(0).min()
    dates = tx.index.get_level_values(0).unique()
    turnover = 0.0
    for day in dates:
        if day == first_date:
            continue
        trades = tx.xs(day, level=0)
        notionals = (trades["price"] * trades["quantity"]).groupby(level=0).sum()
        fees = trades["commission"].sum()
        after_nav = float(result.nav.loc[day])
        before_nav = after_nav + fees
        after_assets = result.weights.loc[day] * after_nav
        if set(notionals.index) - set(after_assets.index):
            raise ValueError("Transaction asset absent from allocation history")
        before_assets = after_assets.sub(notionals, fill_value=0)
        after_cash = float(result.cash.loc[day])
        before_cash = after_cash + notionals.sum() + fees
        before_weights = pd.concat([before_assets / before_nav, pd.Series({"__cash__": before_cash / before_nav})])
        after_weights = pd.concat([after_assets / after_nav, pd.Series({"__cash__": after_cash / after_nav})])
        turnover += float((after_weights - before_weights).abs().sum() / 2)
    years = (result.nav.index[-1] - result.nav.index[0]).total_seconds() / (365.25 * 86400)
    rebalances = len(dates) - 1
    return {"fees": float(tx.commission.sum()), "orders": len(tx),
            "initial_orders": int((tx.index.get_level_values(0) == first_date).sum()),
            "rebalance_dates": rebalances, "turnover": turnover,
            "turnover_annualized": turnover / years if years > 0 else None,
            "rebalance_dates_annualized": rebalances / years if years > 0 else None}


def _relative_metrics(returns, benchmark_returns, total_return, benchmark_total_return,
                      annualization, period_rf):
    realized = returns.dropna()
    reference = benchmark_returns.dropna()
    active = (returns - benchmark_returns).dropna()
    tracking = (0.0 if _constant(active) else active.std(ddof=1) * np.sqrt(annualization)) if len(active) >= 2 else np.nan
    variance = 0.0 if _constant(reference) else reference.var(ddof=1)
    beta = realized.cov(reference) / variance if len(active) >= 2 and variance > 0 else np.nan
    alpha = ((realized.mean() - period_rf) - beta * (reference.mean() - period_rf)) * annualization
    return {"benchmark_total_return": benchmark_total_return,
            "excess_total_return": total_return - benchmark_total_return,
            "tracking_error": _finite(tracking), "beta": _finite(beta), "alpha": _finite(alpha),
            "information_ratio": _finite(active.mean() * annualization / tracking) if tracking > 0 else None}


def analyze(result: BacktestResult, *, risk_free: float = 0.0,
            annualization: int = 252, rolling_window: int = 63,
            benchmark_initial: float | None = None) -> PerformanceAnalysis:
    """Analyze one run. Annual rates are decimal; calculations use observed sessions."""
    nav = _validated_levels(result.nav, "NAV")
    if not np.isfinite(risk_free) or risk_free <= -1:
        raise ValueError("Annual risk-free rate must be finite and greater than -1")
    if isinstance(annualization, bool) or not isinstance(annualization, int) or annualization < 1:
        raise ValueError("annualization must be a positive integer")
    if isinstance(rolling_window, bool) or not isinstance(rolling_window, int) or rolling_window < 2:
        raise ValueError("rolling_window must be at least two")
    initial = float(result.metadata["initial_cash"])
    if not np.isfinite(initial) or initial <= 0:
        raise ValueError("Initial cash must be positive and finite")
    if not result.weights.index.equals(nav.index) or not result.cash.index.equals(nav.index):
        raise ValueError("Portfolio histories must share the NAV dates")
    if not np.isfinite(result.weights.to_numpy(dtype=float)).all() or not np.isfinite(result.cash.to_numpy(dtype=float)).all():
        raise ValueError("Missing allocation or cash history")
    if result.exposure is not None and (not result.exposure.index.equals(nav.index) or not np.isfinite(result.exposure.to_numpy(dtype=float)).all()):
        raise ValueError("Exposure history must be finite and share the NAV dates")
    returns = ffn.to_returns(nav).rename("returns")
    realized = returns.dropna()  # no fictitious return before the first observation
    base = (nav / initial * 100).rename("base_100")
    # Include capital before initial fees in the high-water mark without adding a market session.
    anchored = pd.concat([pd.Series([initial], index=[nav.index[0] - pd.Timedelta(nanoseconds=1)]), nav])
    drawdown = ffn.to_drawdown_series(anchored).iloc[1:].rename("drawdown")
    period_returns = returns.copy()
    period_returns.iloc[0] = nav.iloc[0] / initial - 1
    monthly = ((1 + period_returns).groupby(period_returns.index.to_period("M")).prod() - 1)
    annual = ((1 + period_returns).groupby(period_returns.index.to_period("Y")).prod() - 1)
    monthly.index = monthly.index.astype(str)
    annual.index = annual.index.astype(str)
    years = (nav.index[-1] - nav.index[0]).total_seconds() / (365.25 * 86400)
    cagr = (nav.iloc[-1] / initial) ** (1 / years) - 1 if years > 0 else np.nan
    vol = (0.0 if _constant(realized) else realized.std(ddof=1) * np.sqrt(annualization)) if len(realized) >= 2 else np.nan
    sharpe = ffn.calc_sharpe(realized, rf=float(risk_free), nperiods=annualization) if len(realized) >= 2 else np.nan
    sortino = ffn.calc_sortino_ratio(realized, rf=float(risk_free), nperiods=annualization) if len(realized) >= 2 else np.nan
    max_dd = float(drawdown.min())
    metrics = {"total_return": float(nav.iloc[-1] / initial - 1), "cagr": _finite(cagr),
               "volatility": _finite(vol), "sharpe": _finite(sharpe), "sortino": _finite(sortino),
               "max_drawdown": max_dd, "calmar": _finite(cagr / abs(max_dd)) if max_dd < 0 else None,
               **_trading(result)}
    period_rf = (1 + risk_free) ** (1 / annualization) - 1
    rolling_mean = returns.rolling(rolling_window, min_periods=rolling_window).mean()
    rolling_std = returns.rolling(rolling_window, min_periods=rolling_window).std(ddof=1)
    rolling_max = returns.rolling(rolling_window, min_periods=rolling_window).max()
    rolling_min = returns.rolling(rolling_window, min_periods=rolling_window).min()
    rolling_std = rolling_std.mask((rolling_max - rolling_min) <= 4 * np.finfo(float).eps * np.maximum(rolling_max.abs(), rolling_min.abs()), 0.0)
    rolling = pd.DataFrame({"return": nav.pct_change(rolling_window, fill_method=None),
                            "volatility": rolling_std * np.sqrt(annualization),
                            "sharpe": ((rolling_mean - period_rf) / rolling_std.replace(0, np.nan)) * np.sqrt(annualization)})
    benchmark_base = None
    if result.benchmark is not None:
        benchmark = _validated_levels(result.benchmark, "Benchmark")
        if not benchmark.index.equals(nav.index):
            raise ValueError("Benchmark and NAV must have identical session dates")
        reference_initial = float(benchmark.iloc[0] if benchmark_initial is None else benchmark_initial)
        if not np.isfinite(reference_initial) or reference_initial <= 0:
            raise ValueError("Benchmark initial value must be positive and finite")
        benchmark_base = (benchmark / reference_initial * 100).rename("benchmark_base_100")
        bench_returns = ffn.to_returns(benchmark)
        metrics.update(_relative_metrics(returns, bench_returns, metrics["total_return"],
                                         float(benchmark.iloc[-1] / reference_initial - 1),
                                         annualization, period_rf))
        rolling_var = bench_returns.rolling(rolling_window, min_periods=rolling_window).var(ddof=1)
        bench_max = bench_returns.rolling(rolling_window, min_periods=rolling_window).max()
        bench_min = bench_returns.rolling(rolling_window, min_periods=rolling_window).min()
        rolling_var = rolling_var.mask((bench_max - bench_min) <= 4 * np.finfo(float).eps * np.maximum(bench_max.abs(), bench_min.abs()), 0.0)
        rolling["beta"] = returns.rolling(rolling_window, min_periods=rolling_window).cov(bench_returns) / rolling_var.replace(0, np.nan)
        active = returns - bench_returns
        active_std = active.rolling(rolling_window, min_periods=rolling_window).std(ddof=1)
        active_max = active.rolling(rolling_window, min_periods=rolling_window).max()
        active_min = active.rolling(rolling_window, min_periods=rolling_window).min()
        active_std = active_std.mask((active_max - active_min) <= 4 * np.finfo(float).eps * np.maximum(active_max.abs(), active_min.abs()), 0.0)
        rolling["tracking_error"] = active_std * np.sqrt(annualization)
    return PerformanceAnalysis(metrics, base, drawdown, returns, monthly, annual, rolling,
                               result.weights.copy(), None if result.exposure is None else result.exposure.copy(),
                               benchmark_base, {**result.metadata, "risk_free": risk_free, "annualization": annualization,
                                                "rolling_window": rolling_window, "benchmark_initial": benchmark_initial,
                                                "conventions": "ACT/365.25; sample volatility; initial fee included in total return, excluded from periodic risk; turnover excludes first trading date"})


def compare(results: Mapping[str, BacktestResult], *,
            benchmark_runs: Mapping[str, BacktestResult] | None = None, **options) -> dict:
    """Compare runs only when currency, date range and sessions match exactly."""
    if not results:
        raise ValueError("At least one result is required")
    first = next(iter(results.values()))
    if not first.metadata.get("currency"):
        raise ValueError("Run currency must be specified")
    observed_benchmarks = {}
    for name, result in list(results.items()) + list((benchmark_runs or {}).items()):
        if not result.nav.index.equals(first.nav.index):
            raise ValueError(f"Run {name} has different session dates")
        if result.metadata.get("currency") != first.metadata.get("currency"):
            raise ValueError(f"Run {name} has a different currency")
        benchmark_id = result.metadata.get("benchmark")
        if benchmark_id and result.benchmark is not None:
            benchmark = _validated_levels(result.benchmark, "Benchmark")
            if not benchmark.index.equals(result.nav.index):
                raise ValueError(f"Run {name} has different benchmark dates")
            normalized = benchmark / benchmark.iloc[0]
            if benchmark_id in observed_benchmarks and not np.allclose(normalized, observed_benchmarks[benchmark_id], rtol=1e-12, atol=1e-12):
                raise ValueError(f"Benchmark {benchmark_id} differs between runs")
            observed_benchmarks[benchmark_id] = normalized
    analyses = {name: analyze(result, **options) for name, result in results.items()}
    references = {name: analyze(result, **options) for name, result in (benchmark_runs or {}).items()}
    settings = next(iter(analyses.values())).metadata
    annualization = settings["annualization"]
    period_rf = (1 + settings["risk_free"]) ** (1 / annualization) - 1
    relative = {
        name: {reference: {**analysis.metrics, **_relative_metrics(
                            analysis.returns, other.returns, analysis.metrics["total_return"],
                            other.metrics["total_return"], annualization, period_rf)}
               for reference, other in references.items()}
        for name, analysis in analyses.items()
    }
    return {"runs": analyses, "base_100": pd.concat({name: a.base_100 for name, a in analyses.items()}, axis=1),
            "benchmarks": {name: a.benchmark_base_100 for name, a in analyses.items() if a.benchmark_base_100 is not None},
            "reference_runs": references, "relative_metrics": relative}


def recorded_comparison(records: Mapping[str, dict]) -> dict:
    """Derive cash weights and, only on identical sessions and currency, return correlations.

    This reads stored backtest histories; it never reloads or revises market data.
    Missing or incompatible histories are reported rather than intersected or filled.
    """
    cash_weights, returns, contexts = {}, {}, []
    currencies = set()
    for identifier, record in records.items():
        result = record.get("result") or {}
        cash, nav = result.get("cash"), result.get("nav")
        if isinstance(cash, dict) and isinstance(nav, dict) and cash.keys() == nav.keys() and nav:
            try:
                cash_series = pd.Series(cash, dtype=float).sort_index()
                nav_series = pd.Series(nav, dtype=float).sort_index()
                if (np.isfinite(cash_series).all() and np.isfinite(nav_series).all()
                        and (nav_series > 0).all()):
                    cash_weights[identifier] = cash_series / nav_series
            except (TypeError, ValueError):
                pass
        analytics = result.get("analytics") or {}
        metadata = result.get("metadata") or {}
        settings = analytics.get("metadata") or {}
        contexts.append({key: (settings.get(key) if key in {"risk_free", "annualization"}
                               else metadata.get(key)) for key in
                         ("fee_rate", "benchmark", "price_fields", "input_hash_sha256",
                          "risk_free", "annualization")})
        raw_returns = analytics.get("returns")
        currency = (result.get("metadata") or {}).get("currency")
        currencies.add(currency)
        if isinstance(raw_returns, dict) and raw_returns:
            try:
                values = pd.Series(raw_returns, dtype=float).sort_index()
                if values.index.is_unique and np.isfinite(values.dropna()).all():
                    returns[identifier] = values
            except (TypeError, ValueError):
                pass
    reason = None
    correlation = None
    if len(records) < 2:
        reason = "Select at least two backtests to compare correlations."
    elif len(currencies) != 1 or None in currencies or "" in currencies:
        reason = "Currencies are missing or differ."
    elif len(returns) != len(records):
        reason = "Recorded return histories are missing or invalid."
    else:
        first = next(iter(returns.values()))
        if any(not first.index.equals(values.index) for values in returns.values()):
            reason = "Session dates differ; no intersection or filling was applied."
        elif any(not first.notna().equals(values.notna()) for values in returns.values()):
            reason = "Return availability differs across sessions."
        elif first.iloc[1:].isna().any():
            reason = "Return histories contain missing observations after the first session."
        elif len(first.dropna()) < 2:
            reason = "At least two shared returns are required."
        else:
            correlation = pd.DataFrame(returns).dropna().corr()
    provenance_warning = None
    if len(contexts) > 1:
        different = [key for key in ("fee_rate", "benchmark", "risk_free", "annualization")
                     if any(context[key] != contexts[0][key] for context in contexts[1:])]
        same_fields = all(context["price_fields"] == contexts[0]["price_fields"] for context in contexts[1:])
        if not same_fields:
            different.append("price_fields")
        if same_fields and any(context["input_hash_sha256"] != contexts[0]["input_hash_sha256"]
                               for context in contexts[1:]):
            different.append("input_hash_sha256")
        if different:
            provenance_warning = "Conventions or input provenance differ: " + ", ".join(different)
        elif any(context["input_hash_sha256"] is None for context in contexts):
            provenance_warning = "Input provenance is incomplete."
    return {"cash_weights": cash_weights, "correlation": correlation, "comparison_warning": reason,
            "provenance_warning": provenance_warning}
