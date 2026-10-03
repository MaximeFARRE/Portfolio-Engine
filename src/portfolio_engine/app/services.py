"""Service layer integrating Portfolio Engine modules for the application."""

from __future__ import annotations

from typing import Any, Literal, cast

import numpy as np
import pandas as pd

from portfolio_engine import (
    Allocation,
    ExecutionConfig,
    Instrument,
    annualized_arithmetic_return,
    annualized_volatility,
    cagr,
    calmar_ratio,
    capm_regression,
    check_portfolio_health,
    component_risk_contribution,
    drawdown_series,
    equal_risk_contribution,
    equal_weight,
    generate_tearsheet,
    hierarchical_risk_parity,
    historical_cvar,
    historical_stress_test,
    historical_var,
    load_yahoo_adjusted_close,
    load_yahoo_close,
    marginal_risk_contribution,
    maximum_diversification,
    maximum_drawdown,
    maximum_sharpe,
    mean_variance,
    minimum_cvar,
    minimum_variance,
    run_backtest,
    sample_covariance,
    sharpe_ratio,
    simple_returns,
    sortino_ratio,
    tearsheet_to_html,
    tearsheet_to_json,
    tearsheet_to_markdown,
)
from portfolio_engine.app.schemas import (
    AssetWeight,
    BacktestRequest,
    BacktestResponse,
    BenchmarkComparisonResult,
    FactorRiskResult,
    KeyPerformanceIndicators,
    MonitoringAlertResult,
    OptimizationRequest,
    OptimizationResponse,
    PresetPortfolio,
    StressScenarioResult,
    TearsheetRequest,
    TimeseriesPoint,
)
from portfolio_engine.reporting.monitoring import RiskLimits

PERIODS_PER_YEAR = 252.0

PRESET_PORTFOLIOS: list[PresetPortfolio] = [
    PresetPortfolio(
        id="all_weather",
        name="Ray Dalio All-Weather",
        description=(
            "Balanced risk parity across equities, long-term bonds, "
            "intermediate bonds, and commodities."
        ),
        tickers=["SPY", "TLT", "IEF", "GLD", "DBC"],
        default_strategy="equal_risk_contribution",
        tags=["Balanced", "Risk Parity", "Macro Resilient"],
    ),
    PresetPortfolio(
        id="classic_60_40",
        name="Classique 60/40 Portfolio",
        description=(
            "Traditional benchmark allocation: 60% US Equities and "
            "40% US Aggregate/Treasury Bonds."
        ),
        tickers=["SPY", "TLT"],
        default_strategy="equal_weight",
        custom_weights={"SPY": 0.60, "TLT": 0.40},
        tags=["Classic", "Core", "Benchmark"],
    ),
    PresetPortfolio(
        id="permanent_portfolio",
        name="Harry Browne Permanent Portfolio",
        description=(
            "Designed to preserve wealth across Prosperity, Deflation, "
            "Inflation, and Recession."
        ),
        tickers=["SPY", "TLT", "GLD", "SHY"],
        default_strategy="equal_weight",
        tags=["Defensive", "Multi-Cycle", "Wealth Preservation"],
    ),
    PresetPortfolio(
        id="core_growth_diversified",
        name="Global Growth & Real Assets",
        description=(
            "Diversified equity, tech, international, fixed income, and "
            "commodities allocation."
        ),
        tickers=["SPY", "QQQ", "EEM", "TLT", "GLD", "VNQ"],
        default_strategy="hierarchical_risk_parity",
        tags=["Growth", "HRP", "Multi-Asset"],
    ),
]

STRATEGY_LABELS: dict[str, str] = {
    "equal_risk_contribution": "Equal Risk Contribution (Risk Parity)",
    "hierarchical_risk_parity": "Hierarchical Risk Parity (HRP)",
    "maximum_sharpe": "Maximum Sharpe Ratio",
    "minimum_variance": "Minimum Variance",
    "minimum_cvar": "Minimum CVaR (95%)",
    "maximum_diversification": "Maximum Diversification",
    "mean_variance": "Mean-Variance (Markowitz)",
    "equal_weight": "Equal Weight (1/N)",
}


def load_aligned_prices(
    tickers: list[str], start_date: str, end_date: str
) -> pd.DataFrame:
    """Load and inner-align daily adjusted prices for given tickers."""
    unique_tickers = list(dict.fromkeys(tickers))
    series = [
        load_yahoo_adjusted_close(ticker, start_date, end_date)
        for ticker in unique_tickers
    ]
    prices = pd.concat(series, axis=1, join="inner").dropna()
    if prices.empty:
        raise ValueError(
            f"No overlapping data found for {unique_tickers} between "
            f"{start_date} and {end_date}."
        )
    return prices


def compute_portfolio_nav(
    prices: pd.DataFrame,
    weights: dict[str, float],
    rebalance_frequency: str = "monthly",
    initial_capital: float = 10_000.0,
    cost_bps: float = 5.0,
) -> pd.Series[float]:
    """Calculate daily portfolio Net Asset Value (NAV) with rebalancing and costs."""
    weight_series = pd.Series(weights)[prices.columns].astype(float)
    total_w = weight_series.sum()
    if total_w > 0:
        weight_series = weight_series / total_w

    daily_returns = prices.pct_change().dropna()
    if daily_returns.empty:
        return pd.Series([initial_capital], index=prices.index, name="NAV")

    if rebalance_frequency == "none":
        quantities = (initial_capital * weight_series) / prices.iloc[0]
        nav_values = prices.to_numpy(dtype=float) @ quantities.to_numpy(dtype=float)
        initial_cost = initial_capital * (cost_bps / 10_000.0)
        nav_values = nav_values - initial_cost
        return pd.Series(nav_values, index=prices.index, name="NAV", dtype=float)

    period_group: list[str]
    if rebalance_frequency == "monthly":
        period_group = [d.strftime("%Y-%m") for d in daily_returns.index]
    elif rebalance_frequency == "quarterly":
        period_group = [
            f"{d.year}-Q{(d.month - 1) // 3 + 1}" for d in daily_returns.index
        ]
    elif rebalance_frequency == "annual":
        period_group = [str(d.year) for d in daily_returns.index]
    else:
        period_group = [d.strftime("%Y-%m") for d in daily_returns.index]

    nav_list = [initial_capital]
    current_nav = initial_capital * (1.0 - (cost_bps / 10_000.0))
    current_weights = weight_series.copy().to_numpy(dtype=float)

    for i in range(len(daily_returns.index)):
        if i > 0 and period_group[i] != period_group[i - 1]:
            turnover = (
                float(np.sum(np.abs(current_weights - weight_series.to_numpy()))) / 2.0
            )
            rebalance_cost = current_nav * turnover * (cost_bps / 10_000.0)
            current_nav -= rebalance_cost
            current_weights = weight_series.copy().to_numpy(dtype=float)

        ret_vec = daily_returns.iloc[i].to_numpy(dtype=float)
        port_ret = float(np.dot(current_weights, ret_vec))
        current_nav = current_nav * (1.0 + port_ret)
        asset_values = current_weights * (1.0 + ret_vec)
        current_weights = asset_values / np.sum(asset_values)
        nav_list.append(current_nav)

    return pd.Series(nav_list, index=prices.index, name="NAV", dtype=float)


def load_aligned_market_and_total_return_prices(
    tickers: list[str], start_date: str, end_date: str
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load common raw execution and adjusted total-return price calendars."""
    unique_tickers = list(dict.fromkeys(tickers))
    market_prices = pd.concat(
        [load_yahoo_close(ticker, start_date, end_date) for ticker in unique_tickers],
        axis=1,
        join="inner",
    ).dropna()
    total_return_prices = pd.concat(
        [
            load_yahoo_adjusted_close(ticker, start_date, end_date)
            for ticker in unique_tickers
        ],
        axis=1,
        join="inner",
    ).dropna()
    common_index = market_prices.index.intersection(total_return_prices.index)
    if len(common_index) < 2:
        raise ValueError(
            "At least two common raw and adjusted price observations are required."
        )
    return (
        market_prices.loc[common_index, unique_tickers],
        total_return_prices.loc[common_index, unique_tickers],
    )


def studio_rebalance_signals(
    prices: pd.DataFrame,
    weights: dict[str, float],
    rebalance_frequency: str,
) -> dict[pd.Timestamp, Allocation]:
    """Create explicit close signals for next-observation target execution."""
    instruments = {ticker: Instrument(ticker) for ticker in prices.columns}
    allocation = Allocation(
        {instruments[ticker]: float(weights[ticker]) for ticker in prices.columns}
    )
    index = pd.DatetimeIndex(prices.index)
    signal_dates = {pd.Timestamp(index[0])}
    period_frequency = {
        "monthly": "M",
        "quarterly": "Q",
        "annual": "Y",
    }.get(rebalance_frequency)
    if period_frequency is not None:
        period_end_dates = (
            pd.Series(index, index=index)
            .groupby(index.to_period(period_frequency))
            .last()
        )
        signal_dates.update(
            pd.Timestamp(timestamp)
            for timestamp in period_end_dates
            if timestamp < index[-1]
        )
    return {timestamp: allocation for timestamp in signal_dates}


def _portfolio_weights_at_last_mark(
    holdings: pd.DataFrame,
    market_prices: pd.DataFrame,
    nav: pd.Series[float],
) -> dict[str, float]:
    """Value the final engine holdings using the final executable prices."""
    final_nav = float(nav.iloc[-1])
    if final_nav <= 0.0:
        raise ValueError("final portfolio NAV must be positive")
    final_quantities = holdings.iloc[-1]
    final_prices = market_prices.iloc[-1]
    return {
        ticker: float(final_quantities[ticker] * final_prices[ticker] / final_nav)
        for ticker in market_prices.columns
    } | {"CASH": float(final_quantities["CASH"] / final_nav)}


def compute_kpis(nav: pd.Series[float]) -> KeyPerformanceIndicators:
    """Calculate tearsheet performance and tail risk metrics from a NAV series."""
    returns = simple_returns(nav).dropna()
    t_obs = len(returns)

    total_ret = float(nav.iloc[-1] / nav.iloc[0] - 1.0) if len(nav) > 1 else 0.0
    cagr_val = cagr(nav, days_per_year=365.25) if len(nav) > 1 else 0.0
    arith_ann = (
        annualized_arithmetic_return(returns, periods_per_year=PERIODS_PER_YEAR)
        if t_obs > 0
        else 0.0
    )
    vol_val = annualized_volatility(returns, PERIODS_PER_YEAR) if t_obs > 1 else 0.0
    sharpe_val = sharpe_ratio(returns, PERIODS_PER_YEAR) if t_obs > 1 else 0.0
    sortino_val = sortino_ratio(returns, PERIODS_PER_YEAR) if t_obs > 1 else 0.0
    calmar_val = calmar_ratio(returns, PERIODS_PER_YEAR) if t_obs > 1 else 0.0
    mdd_val = maximum_drawdown(returns) if t_obs > 1 else 0.0

    ret_arr = returns.to_numpy(dtype=float)
    win_rate = float(np.mean(ret_arr > 0.0)) if t_obs > 0 else 0.0
    best_day = float(np.max(ret_arr)) if t_obs > 0 else 0.0
    worst_day = float(np.min(ret_arr)) if t_obs > 0 else 0.0

    var_95 = float(historical_var(returns, 0.95)) if t_obs > 1 else 0.0
    cvar_95 = float(historical_cvar(returns, 0.95)) if t_obs > 1 else 0.0
    var_99 = float(historical_var(returns, 0.99)) if t_obs > 1 else 0.0
    cvar_99 = float(historical_cvar(returns, 0.99)) if t_obs > 1 else 0.0

    if t_obs > 2:
        mean_r = float(np.mean(ret_arr))
        std_r = float(np.std(ret_arr, ddof=1))
        std_r = std_r if std_r > 0 else 1.0
        skewness = float(np.mean(((ret_arr - mean_r) / std_r) ** 3))
        excess_kurt = float(np.mean(((ret_arr - mean_r) / std_r) ** 4) - 3.0)
    else:
        skewness = 0.0
        excess_kurt = 0.0

    idx = nav.index
    elapsed_days = float((idx[-1] - idx[0]).total_seconds() / 86_400.0)
    calendar_years = max(elapsed_days / 365.25, 1.0 / PERIODS_PER_YEAR)

    return KeyPerformanceIndicators(
        total_return=float(total_ret),
        cagr=float(cagr_val),
        annualized_arithmetic_return=float(arith_ann),
        annual_volatility=float(vol_val),
        sharpe_ratio=float(sharpe_val),
        sortino_ratio=float(sortino_val),
        calmar_ratio=float(calmar_val),
        max_drawdown=float(mdd_val),
        win_rate_daily=win_rate,
        best_day=best_day,
        worst_day=worst_day,
        var_95_daily=var_95,
        cvar_95_daily=cvar_95,
        var_99_daily=var_99,
        cvar_99_daily=cvar_99,
        skewness=skewness,
        excess_kurtosis=excess_kurt,
        total_observations=t_obs,
        calendar_years=calendar_years,
        final_value=float(nav.iloc[-1]),
    )


def optimize_portfolio(request: OptimizationRequest) -> OptimizationResponse:
    """Execute mathematical portfolio optimization according to specified parameters."""
    prices = load_aligned_prices(request.tickers, request.start_date, request.end_date)
    returns = pd.DataFrame(
        {symbol: simple_returns(prices[symbol]) for symbol in prices.columns},
        index=prices.index,
    ).dropna()

    expected_returns = pd.Series(
        {
            asset: annualized_arithmetic_return(
                returns[asset], periods_per_year=PERIODS_PER_YEAR
            )
            for asset in returns.columns
        },
        dtype=float,
    )
    covariance = sample_covariance(returns, periods_per_year=PERIODS_PER_YEAR)

    strategy = request.strategy
    weights_series: pd.Series[float]

    if strategy == "equal_weight":
        weights_series = equal_weight(returns.columns)
    elif strategy == "minimum_variance":
        weights_series = minimum_variance(covariance)
    elif strategy == "equal_risk_contribution":
        weights_series = equal_risk_contribution(covariance)
    elif strategy == "maximum_diversification":
        weights_series = maximum_diversification(covariance)
    elif strategy == "maximum_sharpe":
        weights_series = maximum_sharpe(
            expected_returns, covariance, risk_free_rate=request.risk_free_rate
        )
    elif strategy == "hierarchical_risk_parity":
        weights_series = hierarchical_risk_parity(covariance)
    elif strategy == "minimum_cvar":
        weights_series = minimum_cvar(returns, confidence_level=request.cvar_confidence)
    elif strategy == "mean_variance":
        weights_series = mean_variance(
            expected_returns, covariance, risk_aversion=request.risk_aversion
        )
    else:
        weights_series = equal_risk_contribution(covariance)

    risk_contrib_series = component_risk_contribution(weights_series, covariance)
    total_risk_contrib = float(risk_contrib_series.sum())
    risk_shares = (
        (risk_contrib_series / total_risk_contrib)
        if total_risk_contrib > 0
        else pd.Series(1.0 / len(weights_series), index=weights_series.index)
    )
    marginal_risks = marginal_risk_contribution(weights_series, covariance)

    weights_dict = {
        ticker: float(weights_series[ticker]) for ticker in weights_series.index
    }
    risk_contrib_dict = {
        ticker: float(risk_shares[ticker]) for ticker in risk_shares.index
    }

    exp_port_return = float(
        np.dot(
            expected_returns.to_numpy(dtype=float),
            weights_series.to_numpy(dtype=float),
        )
    )
    port_vol = float(
        np.sqrt(
            weights_series.to_numpy()
            @ covariance.to_numpy()
            @ weights_series.to_numpy()
        )
    )
    port_sharpe = (
        float((exp_port_return - request.risk_free_rate) / port_vol)
        if port_vol > 0
        else 0.0
    )

    assets_breakdown = [
        AssetWeight(
            ticker=ticker,
            weight=weights_dict[ticker],
            risk_contribution=risk_contrib_dict[ticker],
            marginal_risk=float(marginal_risks[ticker]),
        )
        for ticker in weights_series.index
    ]

    return OptimizationResponse(
        strategy=strategy,
        strategy_label=STRATEGY_LABELS.get(strategy, strategy),
        tickers=list(weights_series.index),
        weights=weights_dict,
        risk_contributions=risk_contrib_dict,
        expected_annual_return=exp_port_return,
        annual_volatility=port_vol,
        sharpe_ratio=port_sharpe,
        assets_breakdown=assets_breakdown,
    )


def run_studio_analysis(request: BacktestRequest) -> BacktestResponse:
    """Calculate the current in-sample portfolio analysis and diagnostics.

    This service estimates optimizer inputs and evaluates the resulting allocation
    over the same requested window. It is not an out-of-sample backtest.
    """
    all_tickers = list(request.tickers)
    if request.benchmark and request.benchmark not in all_tickers:
        all_tickers.append(request.benchmark)

    market_prices, total_return_prices = load_aligned_market_and_total_return_prices(
        all_tickers, request.start_date, request.end_date
    )
    asset_market_prices = market_prices[request.tickers]
    asset_total_return_prices = total_return_prices[request.tickers]

    if request.custom_weights:
        weights_dict = request.custom_weights
        weights_series = pd.Series(weights_dict)[request.tickers].astype(float)
        strategy_label = "Custom Allocation"
    else:
        chosen_strat = (
            request.strategy
            if request.strategy in STRATEGY_LABELS
            else "equal_risk_contribution"
        )
        opt_req = OptimizationRequest(
            tickers=request.tickers,
            strategy=cast(Any, chosen_strat),
            start_date=request.start_date,
            end_date=request.end_date,
        )
        opt_res = optimize_portfolio(opt_req)
        weights_dict = opt_res.weights
        weights_series = pd.Series(weights_dict)[request.tickers].astype(float)
        strategy_label = opt_res.strategy_label

    portfolio_result = run_backtest(
        prices=asset_market_prices,
        signals=studio_rebalance_signals(
            asset_market_prices, weights_dict, request.rebalance_frequency
        ),
        initial_cash=request.initial_capital,
        execution_config=ExecutionConfig(
            transaction_cost_rate=request.transaction_cost_bps / 10_000.0,
            slippage_rate=request.slippage_bps / 10_000.0,
        ),
        total_return_prices=asset_total_return_prices,
    )
    portfolio_nav = portfolio_result.nav

    port_kpis = compute_kpis(portfolio_nav)
    port_dd = drawdown_series(simple_returns(portfolio_nav).dropna())

    # Rolling 60-day stats
    port_returns = simple_returns(portfolio_nav).dropna()
    rolling_vol_series = port_returns.rolling(window=60).std(ddof=1) * np.sqrt(
        PERIODS_PER_YEAR
    )
    rolling_mean_series = port_returns.rolling(window=60).mean() * PERIODS_PER_YEAR
    rolling_sharpe_series = rolling_mean_series / rolling_vol_series.replace(
        0.0, np.nan
    )

    bench_kpis: KeyPerformanceIndicators | None = None
    bench_nav: pd.Series[float] | None = None
    bench_dd: pd.Series[float] | None = None
    bench_comparison: BenchmarkComparisonResult | None = None

    if request.benchmark in market_prices.columns:
        benchmark_market_prices = market_prices[[request.benchmark]]
        benchmark_total_return_prices = total_return_prices[[request.benchmark]]
        bench_nav = run_backtest(
            prices=benchmark_market_prices,
            signals=studio_rebalance_signals(
                benchmark_market_prices,
                {request.benchmark: 1.0},
                "none",
            ),
            initial_cash=request.initial_capital,
            total_return_prices=benchmark_total_return_prices,
        ).nav
        bench_kpis = compute_kpis(bench_nav)
        bench_dd = drawdown_series(simple_returns(bench_nav).dropna())

        # Full Benchmark Comparison
        bench_returns = simple_returns(bench_nav).dropna()
        common_idx = port_returns.index.intersection(bench_returns.index)
        if len(common_idx) >= 2:
            p_slice = port_returns.loc[common_idx]
            b_slice = bench_returns.loc[common_idx]

            corr = float(p_slice.corr(b_slice))
            diff = p_slice - b_slice
            te = float(np.std(diff, ddof=1) * np.sqrt(PERIODS_PER_YEAR))
            mean_diff = float(np.mean(diff) * PERIODS_PER_YEAR)
            ir = float(mean_diff / te) if te > 0.0 else 0.0

            reg = capm_regression(p_slice, b_slice, periods_per_year=PERIODS_PER_YEAR)
            beta_val = float(reg.betas.iloc[0]) if len(reg.betas) > 0 else 1.0

            bench_comparison = BenchmarkComparisonResult(
                benchmark_cumulative_return=bench_kpis.total_return,
                benchmark_cagr=bench_kpis.cagr,
                benchmark_volatility=bench_kpis.annual_volatility,
                benchmark_sharpe=bench_kpis.sharpe_ratio,
                benchmark_max_drawdown=bench_kpis.max_drawdown,
                alpha_annualized=float(reg.alpha_annualized),
                beta=beta_val,
                r_squared=float(reg.r_squared),
                correlation=corr,
                tracking_error=te,
                information_ratio=ir,
            )

    timeseries: list[TimeseriesPoint] = []
    sample_step = max(1, len(portfolio_nav) // 800)
    for i in range(0, len(portfolio_nav), sample_step):
        date_ts = portfolio_nav.index[i]
        date_str = date_ts.strftime("%Y-%m-%d")
        p_nav = float(portfolio_nav.iloc[i])
        p_dd = float(port_dd.loc[date_ts]) if date_ts in port_dd.index else 0.0
        r_vol = (
            float(rolling_vol_series.loc[date_ts])
            if date_ts in rolling_vol_series.index
            and not np.isnan(rolling_vol_series.loc[date_ts])
            else None
        )
        r_sharpe = (
            float(rolling_sharpe_series.loc[date_ts])
            if date_ts in rolling_sharpe_series.index
            and not np.isnan(rolling_sharpe_series.loc[date_ts])
            else None
        )
        b_nav = float(bench_nav.iloc[i]) if bench_nav is not None else None
        b_dd = (
            float(bench_dd.loc[date_ts])
            if bench_dd is not None and date_ts in bench_dd.index
            else None
        )

        timeseries.append(
            TimeseriesPoint(
                date=date_str,
                portfolio_nav=p_nav,
                portfolio_drawdown=p_dd,
                portfolio_rolling_vol=r_vol,
                portfolio_rolling_sharpe=r_sharpe,
                benchmark_nav=b_nav,
                benchmark_drawdown=b_dd,
            )
        )

    last_idx_str = portfolio_nav.index[-1].strftime("%Y-%m-%d")
    if timeseries and timeseries[-1].date != last_idx_str:
        timeseries.append(
            TimeseriesPoint(
                date=last_idx_str,
                portfolio_nav=float(portfolio_nav.iloc[-1]),
                portfolio_drawdown=(
                    float(port_dd.iloc[-1]) if len(port_dd) > 0 else 0.0
                ),
                portfolio_rolling_vol=(
                    float(rolling_vol_series.iloc[-1])
                    if len(rolling_vol_series) > 0
                    and not np.isnan(rolling_vol_series.iloc[-1])
                    else None
                ),
                portfolio_rolling_sharpe=(
                    float(rolling_sharpe_series.iloc[-1])
                    if len(rolling_sharpe_series) > 0
                    and not np.isnan(rolling_sharpe_series.iloc[-1])
                    else None
                ),
                benchmark_nav=(
                    float(bench_nav.iloc[-1]) if bench_nav is not None else None
                ),
                benchmark_drawdown=(
                    float(bench_dd.iloc[-1])
                    if bench_dd is not None and len(bench_dd) > 0
                    else None
                ),
            )
        )

    returns = pd.DataFrame(
        {
            symbol: simple_returns(asset_total_return_prices[symbol])
            for symbol in asset_total_return_prices.columns
        },
        index=asset_total_return_prices.index,
    ).dropna()
    covariance = sample_covariance(returns, periods_per_year=PERIODS_PER_YEAR)
    risk_contrib_series = component_risk_contribution(weights_series, covariance)
    total_risk_contrib = float(risk_contrib_series.sum())
    risk_shares = (
        (risk_contrib_series / total_risk_contrib)
        if total_risk_contrib > 0
        else pd.Series(1.0 / len(weights_series), index=weights_series.index)
    )
    marginal_risks = marginal_risk_contribution(weights_series, covariance)

    assets_breakdown = [
        AssetWeight(
            ticker=ticker,
            weight=float(weights_series[ticker]),
            risk_contribution=float(risk_shares[ticker]),
            marginal_risk=float(marginal_risks[ticker]),
        )
        for ticker in weights_series.index
    ]

    bench_returns_opt = (
        simple_returns(bench_nav).dropna() if bench_nav is not None else None
    )
    stress_scenarios: list[StressScenarioResult] = []

    port_stress_df = historical_stress_test(port_returns)
    bench_stress_df = (
        historical_stress_test(bench_returns_opt)
        if bench_returns_opt is not None
        else None
    )

    if not port_stress_df.empty:
        for _, row in port_stress_df.iterrows():
            sc_name = str(row["scenario"])
            b_ret = None
            if bench_stress_df is not None and not bench_stress_df.empty:
                b_match = bench_stress_df[bench_stress_df["scenario"] == sc_name]
                if not b_match.empty:
                    b_ret = float(b_match.iloc[0]["cumulative_return"])

            stress_scenarios.append(
                StressScenarioResult(
                    name=sc_name,
                    description=str(row.get("description", sc_name)),
                    start_date=str(row["start"]),
                    end_date=str(row["end"]),
                    portfolio_return=float(row["cumulative_return"]),
                    benchmark_return=b_ret,
                    max_drawdown=float(row["max_drawdown"]),
                )
            )

    factor_decomp: FactorRiskResult | None = None
    if bench_returns_opt is not None and len(port_returns) > 30:
        common_idx = port_returns.index.intersection(bench_returns_opt.index)
        if len(common_idx) > 30:
            reg = capm_regression(
                port_returns.loc[common_idx],
                bench_returns_opt.loc[common_idx],
                periods_per_year=PERIODS_PER_YEAR,
            )
            beta_val = float(reg.betas.iloc[0]) if len(reg.betas) > 0 else 1.0
            tot_vol = annualized_volatility(
                port_returns.loc[common_idx], periods_per_year=PERIODS_PER_YEAR
            )
            idio_vol = float(reg.residual_volatility_annualized)
            sys_vol = float(np.sqrt(max(0.0, tot_vol**2 - idio_vol**2)))
            factor_decomp = FactorRiskResult(
                benchmark=request.benchmark,
                alpha_annualized=float(reg.alpha_annualized),
                beta=beta_val,
                r_squared=float(reg.r_squared),
                systematic_risk=sys_vol,
                idiosyncratic_risk=idio_vol,
                total_risk=float(tot_vol),
            )

    risk_limits = RiskLimits(
        max_drawdown_limit=-0.15,
        max_volatility_limit=0.25,
        max_single_asset_weight=0.50,
    )
    health_alerts = check_portfolio_health(
        current_weights=_portfolio_weights_at_last_mark(
            portfolio_result.holdings, asset_market_prices, portfolio_nav
        ),
        risk_limits=risk_limits,
        nav_history=portfolio_nav,
        recent_returns=port_returns.tail(60),
    )
    monitoring_results = [
        MonitoringAlertResult(
            rule=alert.category,
            severity=cast(
                Literal["info", "warning", "critical"],
                alert.severity.value.lower(),
            ),
            message=alert.message,
            triggered=True,
            current_value=float(alert.current_value),
            threshold_value=float(alert.threshold_value),
        )
        for alert in health_alerts
    ]
    if not monitoring_results:
        monitoring_results.append(
            MonitoringAlertResult(
                rule="HEALTH_CHECK",
                severity="info",
                message=(
                    "Les indicateurs de risque simulés respectent les seuils "
                    "configurés."
                ),
                triggered=False,
                current_value=0.0,
                threshold_value=0.0,
            )
        )

    monthly_data: dict[str, dict[str, float]] = {}
    monthly_series = port_returns.resample("ME").apply(
        lambda r: float(np.prod(1.0 + r) - 1.0)
    )
    for ts, m_ret in monthly_series.items():
        ts_obj = pd.Timestamp(str(ts))
        year_str = str(ts_obj.year)
        month_str = f"{ts_obj.month:02d}"
        if year_str not in monthly_data:
            monthly_data[year_str] = {}
        monthly_data[year_str][month_str] = float(m_ret)

    return BacktestResponse(
        strategy=request.strategy,
        strategy_label=strategy_label,
        tickers=request.tickers,
        weights=weights_dict,
        assets_breakdown=assets_breakdown,
        kpis=port_kpis,
        benchmark_kpis=bench_kpis,
        benchmark_comparison=bench_comparison,
        timeseries=timeseries,
        stress_scenarios=stress_scenarios,
        factor_decomposition=factor_decomp,
        monitoring_alerts=monitoring_results,
        monthly_returns=monthly_data,
    )


def generate_app_tearsheet(request: TearsheetRequest) -> dict[str, Any]:
    """Generate complete HTML/JSON/Markdown tearsheet for the portfolio."""
    all_tickers = list(request.tickers)
    if request.benchmark and request.benchmark not in all_tickers:
        all_tickers.append(request.benchmark)

    prices = load_aligned_prices(all_tickers, request.start_date, request.end_date)
    asset_prices = prices[request.tickers]

    portfolio_nav = compute_portfolio_nav(
        asset_prices,
        request.weights,
        rebalance_frequency="monthly",
        initial_capital=10_000.0,
    )

    bench_nav: pd.Series[float] | None = None
    if request.benchmark in prices.columns:
        bench_raw = prices[request.benchmark]
        bench_nav = (bench_raw / bench_raw.iloc[0]) * 10_000.0

    tearsheet = generate_tearsheet(
        nav_or_returns=portfolio_nav,
        benchmark_nav_or_returns=bench_nav,
        title="Portfolio Engine - Strategy Tearsheet",
        is_nav=True,
    )

    if request.format == "html":
        content = tearsheet_to_html(tearsheet)
        media_type = "text/html"
    elif request.format == "markdown":
        content = tearsheet_to_markdown(tearsheet)
        media_type = "text/markdown"
    else:
        content = tearsheet_to_json(tearsheet)
        media_type = "application/json"

    return {
        "format": request.format,
        "content": content,
        "media_type": media_type,
        "title": tearsheet.title,
    }
