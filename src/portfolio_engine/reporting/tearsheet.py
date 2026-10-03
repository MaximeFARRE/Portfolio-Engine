"""Comprehensive quantitative portfolio performance and risk tearsheet."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, cast

import numpy as np
import pandas as pd

from portfolio_engine.analytics.returns import (
    annualized_arithmetic_return,
    annualized_volatility,
    cagr,
    calmar_ratio,
    maximum_drawdown,
    sharpe_ratio,
    simple_returns,
    sortino_ratio,
)
from portfolio_engine.factors.models import FactorRegressionResult, fit_factor_model
from portfolio_engine.risk.metrics import historical_cvar, historical_var
from portfolio_engine.validation.stress import historical_stress_test


@dataclass(frozen=True, slots=True)
class PerformanceSummary:
    """Core return, risk, and ratio statistics."""

    start_date: str
    end_date: str
    total_observations: int
    calendar_years: float
    initial_nav: float
    final_nav: float
    cumulative_return: float
    cagr: float
    annualized_arithmetic_return: float
    annualized_volatility: float
    sharpe_ratio: float
    sortino_ratio: float
    calmar_ratio: float
    maximum_drawdown: float
    win_rate_daily: float
    best_day: float
    worst_day: float


@dataclass(frozen=True, slots=True)
class TailRiskSummary:
    """Value-at-Risk, Expected Shortfall, and distribution shape metrics."""

    var_95: float
    cvar_95: float
    var_99: float
    cvar_99: float
    skewness: float
    excess_kurtosis: float


@dataclass(frozen=True, slots=True)
class BenchmarkComparisonSummary:
    """Relative performance and regression statistics against benchmark."""

    benchmark_cumulative_return: float
    benchmark_cagr: float
    benchmark_volatility: float
    benchmark_sharpe: float
    benchmark_max_drawdown: float
    alpha_annualized: float
    beta: float
    r_squared: float
    correlation: float
    tracking_error: float
    information_ratio: float


@dataclass(frozen=True, slots=True)
class PortfolioTearsheet:
    """Comprehensive multi-dimensional performance and risk report."""

    title: str
    performance: PerformanceSummary
    tail_risk: TailRiskSummary
    monthly_returns: pd.DataFrame
    crisis_stress_tests: pd.DataFrame
    benchmark: BenchmarkComparisonSummary | None
    factor_exposures: FactorRegressionResult | None

    def to_dict(self) -> dict[str, Any]:
        """Convert tearsheet data to a JSON-serializable dictionary."""
        d: dict[str, Any] = {
            "title": self.title,
            "performance": asdict(self.performance),
            "tail_risk": asdict(self.tail_risk),
            "monthly_returns": self.monthly_returns.to_dict(orient="index"),
            "crisis_stress_tests": self.crisis_stress_tests.to_dict(orient="records"),
        }
        if self.benchmark is not None:
            d["benchmark"] = asdict(self.benchmark)
        if self.factor_exposures is not None:
            d["factor_exposures"] = {
                "alpha_annualized": self.factor_exposures.alpha_annualized,
                "betas": self.factor_exposures.betas.to_dict(),
                "r_squared": self.factor_exposures.r_squared,
                "t_stats": self.factor_exposures.t_stats.to_dict(),
                "p_values": self.factor_exposures.p_values.to_dict(),
            }
        return d


def generate_tearsheet(
    nav_or_returns: pd.Series[float],
    *,
    title: str = "Portfolio Performance Tearsheet",
    benchmark_nav_or_returns: pd.Series[float] | None = None,
    factor_returns: pd.DataFrame | None = None,
    annual_risk_free_rate: float = 0.0,
    periods_per_year: float = 252.0,
    is_nav: bool = True,
) -> PortfolioTearsheet:
    """Generate a quantitative tearsheet from portfolio NAV or simple returns.

    Args:
        nav_or_returns: Daily NAV levels (default) or simple returns.
        title: Descriptive title for the report.
        benchmark_nav_or_returns: Optional benchmark Series.
        factor_returns: Optional multi-factor return DataFrame.
        annual_risk_free_rate: Constant annual risk-free rate.
        periods_per_year: Annualization factor (default 252).
        is_nav: True if input is NAV levels, False if simple returns.

    Returns:
        PortfolioTearsheet containing performance, risk, and periodic tables.
    """
    _validate_series(nav_or_returns, "nav_or_returns")
    idx = cast(pd.DatetimeIndex, nav_or_returns.index)

    if is_nav:
        nav_series = nav_or_returns.astype(float)
        ret_series = simple_returns(nav_series).dropna()
    else:
        ret_series = nav_or_returns.dropna().astype(float)
        nav_series = (1.0 + ret_series).cumprod() * 100.0

    ret_idx = cast(pd.DatetimeIndex, ret_series.index)
    t_obs = len(ret_series)
    if t_obs < 2:
        raise ValueError(
            "at least 2 observations are required for tearsheet generation"
        )

    elapsed_days = float((idx[-1] - idx[0]).total_seconds() / 86_400.0)
    calendar_years = max(elapsed_days / 365.25, 1.0 / periods_per_year)

    init_nav = float(nav_series.iloc[0])
    final_nav = float(nav_series.iloc[-1])
    cum_ret = float((final_nav / init_nav) - 1.0)
    cagr_val = float(cagr(nav_series, days_per_year=365.25))
    arith_ann = float(
        annualized_arithmetic_return(ret_series, periods_per_year=periods_per_year)
    )
    vol_ann = float(
        annualized_volatility(ret_series, periods_per_year=periods_per_year)
    )
    sharpe_val = float(
        sharpe_ratio(
            ret_series,
            periods_per_year=periods_per_year,
            annual_risk_free_rate=annual_risk_free_rate,
        )
    )
    sortino_val = float(
        sortino_ratio(
            ret_series,
            periods_per_year=periods_per_year,
            annual_risk_free_rate=annual_risk_free_rate,
        )
    )
    max_dd = float(maximum_drawdown(ret_series))
    calmar_val = (
        float(calmar_ratio(ret_series, periods_per_year=periods_per_year))
        if max_dd < 0.0
        else 0.0
    )

    ret_arr = ret_series.to_numpy(dtype=float)
    win_rate = float(np.mean(ret_arr > 0.0))
    best_day = float(np.max(ret_arr))
    worst_day = float(np.min(ret_arr))

    perf_summary = PerformanceSummary(
        start_date=idx[0].date().isoformat(),
        end_date=idx[-1].date().isoformat(),
        total_observations=t_obs,
        calendar_years=calendar_years,
        initial_nav=init_nav,
        final_nav=final_nav,
        cumulative_return=cum_ret,
        cagr=cagr_val,
        annualized_arithmetic_return=arith_ann,
        annualized_volatility=vol_ann,
        sharpe_ratio=sharpe_val,
        sortino_ratio=sortino_val,
        calmar_ratio=calmar_val,
        maximum_drawdown=max_dd,
        win_rate_daily=win_rate,
        best_day=best_day,
        worst_day=worst_day,
    )

    # Tail risk metrics
    var95 = float(historical_var(ret_series, confidence=0.95))
    cvar95 = float(historical_cvar(ret_series, confidence=0.95))
    var99 = float(historical_var(ret_series, confidence=0.99))
    cvar99 = float(historical_cvar(ret_series, confidence=0.99))

    mean_r = float(np.mean(ret_arr))
    std_r = float(np.std(ret_arr, ddof=1))
    std_r = std_r if std_r > 0 else 1.0
    skewness = float(np.mean(((ret_arr - mean_r) / std_r) ** 3))
    kurt = float(np.mean(((ret_arr - mean_r) / std_r) ** 4) - 3.0)

    tail_summary = TailRiskSummary(
        var_95=var95,
        cvar_95=cvar95,
        var_99=var99,
        cvar_99=cvar99,
        skewness=skewness,
        excess_kurtosis=kurt,
    )

    # Monthly returns matrix
    monthly_df = _build_monthly_returns_table(ret_series)

    # Stress test
    crisis_df = historical_stress_test(ret_series, periods_per_year=periods_per_year)

    # Benchmark comparisons
    bench_summary: BenchmarkComparisonSummary | None = None
    if benchmark_nav_or_returns is not None:
        _validate_series(benchmark_nav_or_returns, "benchmark_nav_or_returns")
        b_ret = (
            simple_returns(benchmark_nav_or_returns).dropna()
            if is_nav
            else benchmark_nav_or_returns.dropna().astype(float)
        )
        b_idx = cast(pd.DatetimeIndex, b_ret.index)
        common_dates = ret_idx.intersection(b_idx)
        if len(common_dates) >= 2:
            p_sub = ret_series.loc[common_dates]
            b_sub = b_ret.loc[common_dates]
            b_nav_sub = (1.0 + b_sub).cumprod()

            b_cum = float(b_nav_sub.iloc[-1] - 1.0)
            b_cagr = float(cagr(b_nav_sub, days_per_year=365.25))
            b_vol = float(
                annualized_volatility(b_sub, periods_per_year=periods_per_year)
            )
            b_sharpe = float(
                sharpe_ratio(
                    b_sub,
                    periods_per_year=periods_per_year,
                    annual_risk_free_rate=annual_risk_free_rate,
                )
            )
            b_dd = float(maximum_drawdown(b_sub))

            corr = float(p_sub.corr(b_sub))
            reg = fit_factor_model(
                p_sub,
                b_sub.to_frame(name="BENCHMARK"),
                annual_risk_free_rate=annual_risk_free_rate,
                periods_per_year=periods_per_year,
            )
            diff_ret = p_sub - b_sub
            te = float(
                annualized_volatility(diff_ret, periods_per_year=periods_per_year)
            )
            ir = (
                float(
                    annualized_arithmetic_return(
                        diff_ret, periods_per_year=periods_per_year
                    )
                    / te
                )
                if te > 0
                else 0.0
            )

            bench_summary = BenchmarkComparisonSummary(
                benchmark_cumulative_return=b_cum,
                benchmark_cagr=b_cagr,
                benchmark_volatility=b_vol,
                benchmark_sharpe=b_sharpe,
                benchmark_max_drawdown=b_dd,
                alpha_annualized=reg.alpha_annualized,
                beta=float(reg.betas["BENCHMARK"]),
                r_squared=reg.r_squared,
                correlation=corr,
                tracking_error=te,
                information_ratio=ir,
            )

    # Factor regression
    factor_res: FactorRegressionResult | None = None
    if factor_returns is not None:
        factor_res = fit_factor_model(
            ret_series,
            factor_returns,
            annual_risk_free_rate=annual_risk_free_rate,
            periods_per_year=periods_per_year,
        )

    return PortfolioTearsheet(
        title=title,
        performance=perf_summary,
        tail_risk=tail_summary,
        monthly_returns=monthly_df,
        crisis_stress_tests=crisis_df,
        benchmark=bench_summary,
        factor_exposures=factor_res,
    )


def _build_monthly_returns_table(returns: pd.Series[float]) -> pd.DataFrame:
    idx = cast(pd.DatetimeIndex, returns.index)
    month_names = [
        "Jan",
        "Feb",
        "Mar",
        "Apr",
        "May",
        "Jun",
        "Jul",
        "Aug",
        "Sep",
        "Oct",
        "Nov",
        "Dec",
    ]

    monthly_series = (1.0 + returns).groupby([idx.year, idx.month]).prod() - 1.0
    years = sorted(list(set(idx.year)))
    data: list[dict[str, float | None]] = []

    for yr in years:
        row: dict[str, float | None] = {}
        yr_rets: list[float] = []
        for m in range(1, 13):
            m_name = month_names[m - 1]
            if (yr, m) in monthly_series.index:
                val = float(monthly_series.loc[(yr, m)])
                row[m_name] = val
                yr_rets.append(val)
            else:
                row[m_name] = None
        if yr_rets:
            yr_total = float(np.prod([1.0 + r for r in yr_rets]) - 1.0)
            row["Year"] = yr_total
        else:
            row["Year"] = None
        data.append(row)

    df = pd.DataFrame(data, index=pd.Index(years, name="Year"))
    return df


def _validate_series(series: pd.Series[float], name: str) -> None:
    if not isinstance(series, pd.Series):
        raise TypeError(f"{name} must be a pandas Series")
    if series.empty:
        raise ValueError(f"{name} must not be empty")
    if not isinstance(series.index, pd.DatetimeIndex):
        raise ValueError(f"{name} must have a DatetimeIndex")
    if not np.isfinite(series.to_numpy(dtype=float)).all():
        raise ValueError(f"{name} contains non-finite values")
