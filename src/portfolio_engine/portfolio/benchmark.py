"""Blended and Composite Benchmark Construction & Relative Performance Analytics.

Supports single and multi-asset composite benchmarks (e.g. 60/40 Equity/Bonds),
computing true frictionless Total Return trajectories with periodic rebalancing,
tracking error, information ratio, beta, alpha, and capture ratios.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from math import isclose, isfinite, sqrt
from typing import Any, Literal

try:
    import numpy as np
    import pandas as pd

    from portfolio_engine.analytics.returns import (
        annualized_volatility,
        cagr,
        maximum_drawdown,
        sharpe_ratio,
        simple_returns,
    )
    from portfolio_engine.factors.models import capm_regression
except (ImportError, ModuleNotFoundError):
    pass

PERIODS_PER_YEAR = 252.0


@dataclass(frozen=True, slots=True)
class CompositeBenchmarkSpec:
    """Specification of a blended/composite benchmark."""

    name: str
    components: Mapping[str, float]
    rebalance_frequency: Literal["none", "daily", "monthly", "quarterly", "annual"] = "monthly"

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("Benchmark name cannot be empty.")
        if not self.components:
            raise ValueError("Composite benchmark must contain at least one constituent.")
        tot = sum(self.components.values())
        if not isclose(tot, 1.0, abs_tol=1e-3):
            raise ValueError(f"Benchmark component weights must sum to 1.0 (got {tot:.4f}).")
        for sym, w in self.components.items():
            if not isfinite(w) or w < 0.0:
                raise ValueError(f"Constituent weight for {sym} must be non-negative and finite (got {w}).")

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "components": dict(self.components),
            "rebalance_frequency": self.rebalance_frequency,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CompositeBenchmarkSpec:
        return cls(
            name=str(data.get("name", "Custom Benchmark")),
            components=data.get("components", {}),
            rebalance_frequency=data.get("rebalance_frequency", "monthly"),
        )


@dataclass(frozen=True, slots=True)
class BenchmarkComparisonMetrics:
    """Institutional relative performance and risk diagnostics against benchmark."""

    benchmark_name: str
    benchmark_cumulative_return: float
    benchmark_cagr: float
    benchmark_volatility: float
    benchmark_sharpe: float
    benchmark_max_drawdown: float
    active_return: float
    alpha_annualized: float
    beta: float
    r_squared: float
    correlation: float
    tracking_error: float
    information_ratio: float
    up_capture_ratio: float | None = None
    down_capture_ratio: float | None = None


def build_composite_benchmark_nav(
    spec: CompositeBenchmarkSpec | str | dict[str, Any],
    tr_prices: pd.DataFrame,
    initial_nav: float = 100.0,
) -> pd.Series[float]:
    """Compute frictionless Total Return NAV trajectory for a single or composite benchmark.

    Parameters:
        spec: CompositeBenchmarkSpec, benchmark symbol string (e.g. 'SPY'), or dict spec.
        tr_prices: DataFrame of aligned total return prices containing all benchmark constituents.
        initial_nav: Base NAV at inception (default: 100.0).

    Returns:
        pd.Series[float] of benchmark NAV values over the aligned calendar.
    """
    if isinstance(spec, str):
        sym = spec.strip().upper()
        clean_spec = CompositeBenchmarkSpec(
            name=sym,
            components={sym: 1.0},
            rebalance_frequency="none",
        )
    elif isinstance(spec, dict):
        clean_spec = CompositeBenchmarkSpec.from_dict(spec)
    else:
        clean_spec = spec

    symbols = [s.strip().upper() for s in clean_spec.components.keys()]
    missing = set(symbols) - set(tr_prices.columns)
    if missing:
        raise ValueError(
            f"Missing total return price data for benchmark constituents: {sorted(missing)}"
        )

    # Slice and sort calendar
    bench_prices = tr_prices[symbols].dropna()
    if bench_prices.empty or len(bench_prices) < 2:
        raise ValueError("Insufficient price observations to construct benchmark NAV.")

    weights_dict = {s: float(clean_spec.components[s]) for s in symbols}

    # If single asset and no rebalance, exact price proportional scaling
    if len(symbols) == 1 and clean_spec.rebalance_frequency in ("none", "daily"):
        first_px = float(bench_prices.iloc[0, 0])
        nav_series = initial_nav * (bench_prices.iloc[:, 0] / first_px)
        nav_series.name = clean_spec.name
        return nav_series

    # Multi-asset: periodic rebalance compounding
    # Generate rebalance schedule
    dates = bench_prices.index
    rebal_freq = clean_spec.rebalance_frequency

    rebal_mask = np.zeros(len(dates), dtype=bool)
    rebal_mask[0] = True

    if rebal_freq == "daily":
        rebal_mask[:] = True
    elif rebal_freq == "monthly":
        month_ends = pd.Series(dates, index=dates).resample("ME").last().dropna()
        rebal_mask = dates.isin(month_ends)
        rebal_mask[0] = True
    elif rebal_freq == "quarterly":
        quarter_ends = pd.Series(dates, index=dates).resample("QE").last().dropna()
        rebal_mask = dates.isin(quarter_ends)
        rebal_mask[0] = True
    elif rebal_freq == "annual":
        year_ends = pd.Series(dates, index=dates).resample("YE").last().dropna()
        rebal_mask = dates.isin(year_ends)
        rebal_mask[0] = True
    # 'none': only first day

    # Calculate constituent simple returns
    daily_returns = bench_prices.pct_change().fillna(0.0)

    # Simulate frictionless rebalancing (institutional index methodology)
    nav_values = np.zeros(len(dates), dtype=float)
    current_nav = initial_nav
    current_weights = np.array([weights_dict[s] for s in symbols], dtype=float)

    nav_values[0] = current_nav

    for t in range(1, len(dates)):
        # Apply day t constituent returns
        r_t = daily_returns.iloc[t].to_numpy(dtype=float)
        port_ret = float(np.sum(current_weights * r_t))
        current_nav = current_nav * (1.0 + port_ret)
        nav_values[t] = current_nav

        # Update post-return weights (drift)
        drifted_weights = current_weights * (1.0 + r_t) / (1.0 + port_ret)

        # Check if rebalance scheduled for end of day t
        if rebal_mask[t]:
            current_weights = np.array([weights_dict[s] for s in symbols], dtype=float)
        else:
            current_weights = drifted_weights

    res_series = pd.Series(nav_values, index=dates, name=clean_spec.name, dtype=float)
    return res_series


def compute_benchmark_comparison_metrics(
    portfolio_nav: pd.Series[float],
    benchmark_nav: pd.Series[float],
    benchmark_name: str = "Benchmark",
    risk_free_rate: float = 0.0,
    periods_per_year: float = PERIODS_PER_YEAR,
) -> BenchmarkComparisonMetrics:
    """Calculate institutional performance & risk diagnostics relative to benchmark.

    Evaluates:
    - Benchmark KPIs (CAGR, Vol, Sharpe, Max Drawdown)
    - Active Return (Portfolio CAGR - Benchmark CAGR)
    - Jensen's Alpha, CAPM Beta, R-squared
    - Tracking Error & Information Ratio
    - Up Capture Ratio & Down Capture Ratio
    """
    common_idx = portfolio_nav.index.intersection(benchmark_nav.index)
    if len(common_idx) < 5:
        raise ValueError("At least 5 overlapping observations required for benchmark comparison.")

    p_nav = portfolio_nav.loc[common_idx]
    b_nav = benchmark_nav.loc[common_idx]

    port_returns = simple_returns(p_nav).dropna()
    bench_returns = simple_returns(b_nav).dropna()

    common_ret_idx = port_returns.index.intersection(bench_returns.index)
    p_ret = port_returns.loc[common_ret_idx]
    b_ret = bench_returns.loc[common_ret_idx]

    b_total = float(b_nav.iloc[-1] / b_nav.iloc[0] - 1.0)
    p_total = float(p_nav.iloc[-1] / p_nav.iloc[0] - 1.0)
    b_cagr = float(cagr(b_nav, days_per_year=365.25))
    p_cagr = float(cagr(p_nav, days_per_year=365.25))
    b_vol = float(annualized_volatility(b_ret, periods_per_year))
    b_mdd = float(maximum_drawdown(b_ret))
    try:
        b_sharpe = float(sharpe_ratio(b_ret, periods_per_year, risk_free_rate))
    except ValueError:
        b_sharpe = 0.0

    # Active return
    active_ret = float(p_cagr - b_cagr)

    # Tracking error & Information Ratio
    diff = p_ret - b_ret
    te = float(np.std(diff, ddof=1) * sqrt(periods_per_year))
    mean_diff = float(np.mean(diff) * periods_per_year)
    ir = float(mean_diff / te) if te > 1e-12 else 0.0

    # CAPM regression
    corr = float(p_ret.corr(b_ret)) if len(p_ret) > 1 else 1.0
    reg = capm_regression(
        p_ret,
        b_ret,
        annual_risk_free_rate=risk_free_rate,
        periods_per_year=periods_per_year,
    )
    alpha = float(reg.alpha_annualized)
    beta_val = float(reg.betas.iloc[0]) if len(reg.betas) > 0 else 1.0
    r_sq = float(reg.r_squared)

    # Capture ratios
    up_idx = b_ret[b_ret > 0.0].index
    down_idx = b_ret[b_ret < 0.0].index

    up_capture: float | None = None
    if len(up_idx) >= 2:
        up_b_cum = float(np.prod(1.0 + b_ret.loc[up_idx]) - 1.0)
        up_p_cum = float(np.prod(1.0 + p_ret.loc[up_idx]) - 1.0)
        if abs(up_b_cum) > 1e-6:
            up_capture = float((up_p_cum / up_b_cum) * 100.0)

    down_capture: float | None = None
    if len(down_idx) >= 2:
        down_b_cum = float(np.prod(1.0 + b_ret.loc[down_idx]) - 1.0)
        down_p_cum = float(np.prod(1.0 + p_ret.loc[down_idx]) - 1.0)
        if abs(down_b_cum) > 1e-6:
            down_capture = float((down_p_cum / down_b_cum) * 100.0)

    return BenchmarkComparisonMetrics(
        benchmark_name=benchmark_name,
        benchmark_cumulative_return=b_total,
        benchmark_cagr=b_cagr,
        benchmark_volatility=b_vol,
        benchmark_sharpe=b_sharpe,
        benchmark_max_drawdown=b_mdd,
        active_return=active_ret,
        alpha_annualized=alpha,
        beta=beta_val,
        r_squared=r_sq,
        correlation=corr,
        tracking_error=te,
        information_ratio=ir,
        up_capture_ratio=up_capture,
        down_capture_ratio=down_capture,
    )
