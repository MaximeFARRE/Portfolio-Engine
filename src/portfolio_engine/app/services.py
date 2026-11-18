"""Service layer integrating Portfolio Engine modules for the application."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
import logging
import re
import time
from typing import Any, Literal, cast
from uuid import uuid4

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

from portfolio_engine import (
    Allocation,
    ExecutionConfig,
    Instrument,
    annualized_arithmetic_return,
    annualized_volatility,
    black_litterman_posterior,
    bootstrap_portfolio_metrics,
    cagr,
    calmar_ratio,
    capm_regression,
    check_portfolio_health,
    component_risk_contribution,
    compute_portfolio_correlation_analytics,
    drawdown_series,
    equal_risk_contribution,
    equal_weight,
    equilibrium_returns,
    evaluate_cost_sensitivity,
    feasible_return_range,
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
    view_uncertainty_from_confidences,
)
from portfolio_engine.app.schemas import (
    AddHubAssetRequest,
    AnalysisAssumptions,
    AnnualReturn,
    AssetComparisonCorrelationMatrix,
    AssetComparisonItem,
    AssetComparisonRequest,
    AssetComparisonResponse,
    AssetComparisonTimeseriesPoint,
    AssetInfo,
    AssetLookupResponse,
    AssetUniverseRequest,
    AssetWeight,
    BacktestRequest,
    BacktestResponse,
    BenchmarkComparisonResult,
    BootstrapMetricStats,
    CandidateDto,
    CorrelationPair,
    CostSensitivityPoint,
    DeleteHubAssetResponse,
    DrawdownEpisode,
    FactorRiskResult,
    FearAndGreedComponent,
    FearAndGreedHistoricalPoint,
    FearAndGreedResponse,
    FrontierAssetPoint,
    FrontierPoint,
    HubAssetItem,
    KeyPerformanceIndicators,
    MacroIndicatorSeries,
    MacroPointDto,
    MacroRegimeAnalysis,
    MonitoringAlertResult,
    MonteCarloTrajectoryPoint,
    OptimizationLabRequest,
    OptimizationLabResponse,
    OptimizationRequest,
    OptimizationResponse,
    PresetPortfolio,
    PortfolioCorrelationAnalytics,
    PortfolioCorrelationRequest,
    PortfolioCorrelationResponse,
    RefreshHubAssetRequest,
    RebalanceEvent,
    RebalanceStats,
    RevealHoldoutRequest,
    StressScenarioResult,
    TearsheetRequest,
    TimeseriesPoint,
    TournamentRequest,
    TournamentResponse,
    TradingSummary,
    ValidationSimulationRequest,
    ValidationSimulationResponse,
    VixHistoryResponse,
    VixTimeseriesPoint,
    MonetaryPolicyHistoryResponse,
    MonetaryPolicyPoint,
    YieldCurveHistoryResponse,
    YieldCurvePoint,
    EconomicCalendarResponse,
    EconomicCalendarDay,
    EconomicEventItem,
    RegionalEquityMonitorResponse,
    RegionalEquityProfileItem,
    RegionalRelativeSpreadItem,
    CrossVariableInsightItem,
    RegionalValuationItem,
    RegionalFundamentalsItem,
    RegionalMacroCycleItem,
    RegionalMonetaryRatesItem,
    RegionalCreditItem,
    RegionalMomentumItem,
    RegionalCurrencyItem,
    CommodityMarketMonitorResponse,
    CommodityProfileItem,
    CommodityValuationItem,
    CommodityMacroDriversItem,
    CommodityPhysicalFundamentalsItem,
    CommodityPositioningItem,
    CommodityRelativeRatioItemSchema,
    CommodityInsightItemSchema,
    FixedIncomeMonitorResponse,
    FixedIncomeRatesPillarSchema,
    FixedIncomeYieldCurvePointSchema,
    FixedIncomeCurveDynamicsPillarSchema,
    FixedIncomeCreditSpreadsPillarSchema,
    FixedIncomeCreditRatingPointSchema,
    FixedIncomeInflationPillarSchema,
    FixedIncomeCreditConditionsPillarSchema,
    FixedIncomeRelativeValueItemSchema,
    FixedIncomeInsightItemSchema,
)
from portfolio_engine.backtest import annualized_turnover, total_transaction_cost
from portfolio_engine.data import FredProvider, InstrumentRecord, MacroPoint
from portfolio_engine.reporting.monitoring import RiskLimits
from portfolio_engine.research import (
    CandidateRecord,
    ExperimentRecord,
    ExperimentRegistry,
    ResearchTournament,
    TournamentConfig,
)
from portfolio_engine.validation.simulation import (
    monte_carlo_portfolio_trajectories,
)

PERIODS_PER_YEAR = 252.0
CASH_TICKER = "CASH"


def _risky_tickers(request: AssetUniverseRequest) -> list[str]:
    """Return the market-priced subset of a configured universe."""
    return [ticker for ticker in request.tickers if ticker != CASH_TICKER]


def _asset_bounds(
    request: AssetUniverseRequest, assets: pd.Index
) -> tuple[pd.Series[float], pd.Series[float]]:
    """Return labeled lower and upper bounds in calculation order."""
    configurations = {asset.ticker: asset for asset in request.assets or []}
    lower = pd.Series(
        {ticker: configurations[ticker].min_weight for ticker in assets}, dtype=float
    )
    upper = pd.Series(
        {ticker: configurations[ticker].max_weight for ticker in assets}, dtype=float
    )
    return lower, upper


def _cash_aware_estimates(
    request: AssetUniverseRequest,
    risky_returns: pd.DataFrame,
    risk_free_rate: float,
) -> tuple[pd.DataFrame, pd.Series[float], pd.DataFrame]:
    """Build ordered estimates, using synthetic risk-free Cash returns."""
    expected_returns = pd.Series(
        {
            asset: annualized_arithmetic_return(
                risky_returns[asset], periods_per_year=PERIODS_PER_YEAR
            )
            for asset in risky_returns.columns
        },
        dtype=float,
    )
    covariance = sample_covariance(risky_returns, periods_per_year=PERIODS_PER_YEAR)
    if CASH_TICKER not in request.tickers:
        return risky_returns, expected_returns, covariance

    periodic_cash_return = (1.0 + risk_free_rate) ** (1.0 / PERIODS_PER_YEAR) - 1.0
    returns = risky_returns.assign(**{CASH_TICKER: periodic_cash_return})[
        request.tickers
    ]
    expected_returns.loc[CASH_TICKER] = risk_free_rate
    expected_returns = expected_returns[request.tickers]
    cash_covariance = pd.DataFrame(
        0.0, index=request.tickers, columns=request.tickers, dtype=float
    )
    cash_covariance.loc[risky_returns.columns, risky_returns.columns] = covariance
    return returns, expected_returns, cash_covariance


def _apply_return_estimation(
    request: AssetUniverseRequest,
    expected_returns: pd.Series[float],
    covariance: pd.DataFrame,
    risk_free_rate: float,
) -> tuple[pd.Series[float], pd.DataFrame]:
    """Apply an explicit return-estimation model without treating Cash as risky."""
    if request.return_estimation == "historical":
        return expected_returns, covariance

    risky_assets = expected_returns.index[expected_returns.index != CASH_TICKER]
    risky_covariance = covariance.loc[risky_assets, risky_assets]
    reference = pd.Series(
        request.black_litterman_reference_weights, index=risky_assets, dtype=float
    )
    prior_excess_returns = equilibrium_returns(
        risky_covariance, reference, request.black_litterman_risk_aversion
    )
    if not request.black_litterman_views:
        posterior_excess_returns = prior_excess_returns
        posterior_covariance = risky_covariance
    else:
        labels = [
            f"view_{index + 1}" for index in range(len(request.black_litterman_views))
        ]
        view_matrix = pd.DataFrame(0.0, index=labels, columns=risky_assets)
        view_returns = pd.Series(0.0, index=labels, dtype=float)
        confidences = pd.Series(0.0, index=labels, dtype=float)
        for label, view in zip(labels, request.black_litterman_views, strict=True):
            view_matrix.loc[label, view.ticker] = 1.0
            if view.relative_to is not None:
                view_matrix.loc[label, view.relative_to] = -1.0
            view_returns.loc[label] = view.expected_excess_return
            confidences.loc[label] = view.confidence
        uncertainty = view_uncertainty_from_confidences(
            view_matrix, risky_covariance, confidences, request.black_litterman_tau
        )
        posterior = black_litterman_posterior(
            prior_excess_returns,
            risky_covariance,
            view_matrix,
            view_returns,
            uncertainty,
            request.black_litterman_tau,
        )
        posterior_excess_returns = posterior.posterior_returns
        posterior_covariance = posterior.posterior_return_covariance

    estimated_returns = expected_returns.copy()
    estimated_returns.loc[risky_assets] = posterior_excess_returns + risk_free_rate
    estimated_covariance = covariance.copy()
    estimated_covariance.loc[risky_assets, risky_assets] = posterior_covariance
    return estimated_returns, estimated_covariance


def _validate_solved_weights(
    weights: pd.Series[float],
    lower: pd.Series[float],
    upper: pd.Series[float],
) -> pd.Series[float]:
    """Reject strategy outputs that do not honor the configured contract."""
    ordered = weights.reindex(lower.index)
    if ordered.isna().any() or not np.isclose(float(ordered.sum()), 1.0, atol=1e-8):
        raise RuntimeError("optimizer returned invalid fully invested weights")
    if ((ordered < lower - 1e-8) | (ordered > upper + 1e-8)).any():
        raise ValueError("selected strategy cannot satisfy the asset weight bounds")
    return ordered.clip(lower=0.0)


def _cash_adjusted_min_var_bounds(
    assets: pd.Index, lower: pd.Series[float], upper: pd.Series[float]
) -> tuple[pd.Series[float], pd.Series[float]]:
    """Determine minimum-variance asset bounds honoring cash constraints.

    If cash is present without an explicit limit (default 0% to 100%), cash is set
    to 0% to avoid trivializing the optimization to a 100% cash / 0% variance portfolio.
    If an explicit cash interval is defined (e.g. [5%, 10%]), that interval is honored.
    """
    mv_lower = lower.copy()
    mv_upper = upper.copy()
    if CASH_TICKER not in assets:
        return mv_lower, mv_upper

    c_low = float(lower[CASH_TICKER])
    c_high = float(upper[CASH_TICKER])
    has_custom_limit = not (np.isclose(c_low, 0.0) and np.isclose(c_high, 1.0))

    if not has_custom_limit:
        # Default unconstrained cash: set cash to zero
        mv_lower[CASH_TICKER] = 0.0
        mv_upper[CASH_TICKER] = 0.0
    else:
        # An explicit limit is defined on cash: honor the interval.
        # If only a lower bound was set (e.g. min 5%, max 100%), cap upper bound to avoid 100% cash
        if np.isclose(c_high, 1.0) and c_low > 1e-8:
            mv_lower[CASH_TICKER] = c_low
            mv_upper[CASH_TICKER] = c_low
        else:
            mv_lower[CASH_TICKER] = c_low
            mv_upper[CASH_TICKER] = c_high

    risky_assets = [t for t in assets if t != CASH_TICKER]
    if risky_assets:
        sum_risky_upper = float(upper[risky_assets].sum())
        if sum_risky_upper < 1.0 - 1e-8:
            min_cash_required = 1.0 - sum_risky_upper
            mv_lower[CASH_TICKER] = max(float(mv_lower[CASH_TICKER]), min_cash_required)
            mv_upper[CASH_TICKER] = max(float(mv_upper[CASH_TICKER]), min_cash_required)

        sum_risky_lower = float(lower[risky_assets].sum())
        max_cash_allowed = max(0.0, 1.0 - sum_risky_lower)
        mv_upper[CASH_TICKER] = min(float(mv_upper[CASH_TICKER]), max_cash_allowed)
        mv_lower[CASH_TICKER] = min(float(mv_lower[CASH_TICKER]), float(mv_upper[CASH_TICKER]))

    return mv_lower, mv_upper


def _solve_optimization(
    request: OptimizationRequest,
    returns: pd.DataFrame,
    expected_returns: pd.Series[float],
    covariance: pd.DataFrame,
) -> pd.Series[float]:
    """Solve one optimization request with explicit bounds and Cash rules."""
    assets = expected_returns.index
    lower, upper = _asset_bounds(request, assets)
    strategy = request.strategy

    if strategy == "equal_weight":
        return _validate_solved_weights(equal_weight(assets), lower, upper)
    if strategy == "minimum_variance":
        mv_lower, mv_upper = _cash_adjusted_min_var_bounds(assets, lower, upper)
        return minimum_variance(covariance, lower_bounds=mv_lower, upper_bounds=mv_upper)
    if strategy == "maximum_sharpe":
        return maximum_sharpe(
            expected_returns,
            covariance,
            risk_free_rate=request.risk_free_rate,
            lower_bounds=lower,
            upper_bounds=upper,
        )
    if strategy == "minimum_cvar":
        return minimum_cvar(
            returns,
            confidence_level=request.cvar_confidence,
            lower_bounds=lower,
            upper_bounds=upper,
        )
    if strategy == "mean_variance":
        return mean_variance(
            expected_returns,
            covariance,
            risk_aversion=request.risk_aversion,
            lower_bounds=lower,
            upper_bounds=upper,
        )

    risk_only_strategies = {
        "equal_risk_contribution",
        "maximum_diversification",
        "hierarchical_risk_parity",
    }
    if strategy not in risk_only_strategies:
        raise ValueError(f"unsupported optimization strategy: {strategy}")

    cash_weight = 0.0
    risky_assets = assets
    if CASH_TICKER in assets:
        if not np.isclose(lower[CASH_TICKER], upper[CASH_TICKER]):
            raise ValueError(f"{strategy} requires Cash to have a fixed weight")
        cash_weight = float(lower[CASH_TICKER])
        risky_assets = assets[assets != CASH_TICKER]
    sleeve_weight = 1.0 - cash_weight
    if sleeve_weight <= 1e-12:
        return pd.Series(
            {ticker: float(ticker == CASH_TICKER) for ticker in assets}, dtype=float
        )

    risky_covariance = covariance.loc[risky_assets, risky_assets]
    risky_lower = lower[risky_assets] / sleeve_weight
    risky_upper = upper[risky_assets] / sleeve_weight
    if strategy == "equal_risk_contribution":
        risky_weights = equal_risk_contribution(
            risky_covariance,
            lower_bounds=risky_lower,
            upper_bounds=risky_upper,
        )
    elif strategy == "maximum_diversification":
        risky_weights = maximum_diversification(
            risky_covariance,
            lower_bounds=risky_lower,
            upper_bounds=risky_upper,
        )
    else:
        risky_weights = hierarchical_risk_parity(risky_covariance)

    weights = (risky_weights * sleeve_weight).reindex(assets, fill_value=0.0)
    if CASH_TICKER in assets:
        weights.loc[CASH_TICKER] = cash_weight
    return _validate_solved_weights(weights, lower, upper)


@dataclass(frozen=True, slots=True)
class StudioAnalysisRun:
    """Immutable NAV series retained for a Studio export during this process."""

    portfolio_nav: pd.Series[float]
    benchmark_nav: pd.Series[float] | None


STUDIO_ANALYSIS_RUNS: dict[str, StudioAnalysisRun] = {}

from portfolio_engine.app.assets_data import (
    ASSET_DATABASE,
    ASSET_NAMES,
    PRESET_PORTFOLIOS,
    STRATEGY_LABELS,
    _get_asset_name,
)


def load_aligned_prices(
    tickers: list[str], start_date: str, end_date: str
) -> pd.DataFrame:
    """Load and inner-align daily adjusted prices for given tickers."""
    unique_tickers = list(dict.fromkeys(tickers))
    from portfolio_engine.data.factset_store import FACTSET_SYMBOLS

    if set(unique_tickers) & FACTSET_SYMBOLS:
        return load_aligned_market_and_total_return_prices(
            unique_tickers, start_date, end_date
        )[1]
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


def load_aligned_market_and_total_return_prices(
    tickers: list[str], start_date: str, end_date: str
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load common raw execution and adjusted total-return price calendars."""
    unique_tickers = list(dict.fromkeys(tickers))
    from portfolio_engine.data.factset_store import (
        FACTSET_SYMBOLS,
        load_factset_universe,
    )

    if set(unique_tickers) & FACTSET_SYMBOLS:
        from portfolio_engine.data.store import get_default_datastore

        market, total, _, _ = load_factset_universe(
            get_default_datastore()._conn, unique_tickers, start_date, end_date
        )
        return market, total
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
    currency: str = "USD",
) -> dict[pd.Timestamp, Allocation]:
    """Create explicit close signals for next-observation target execution."""
    instruments = {ticker: Instrument(ticker, currency) for ticker in prices.columns}
    risky_weights = {
        instruments[ticker]: float(weights[ticker]) for ticker in prices.columns
    }
    cash_weight = float(weights.get(CASH_TICKER, 1.0 - sum(risky_weights.values())))
    allocation = Allocation(
        risky_weights,
        cash_weight=cash_weight,
    )
    index = pd.DatetimeIndex(prices.index)
    signal_dates = {pd.Timestamp(index[0])}
    period_frequency = {
        "daily": "D",
        "weekly": "W",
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


def compute_kpis(
    nav: pd.Series[float], risk_free_rate: float = 0.0
) -> KeyPerformanceIndicators:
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
    mdd_val = maximum_drawdown(returns) if t_obs > 1 else 0.0
    try:
        sharpe_val = (
            sharpe_ratio(returns, PERIODS_PER_YEAR, risk_free_rate)
            if t_obs > 1
            else 0.0
        )
    except ValueError:
        sharpe_val = 0.0
    try:
        sortino_val = (
            sortino_ratio(returns, PERIODS_PER_YEAR, risk_free_rate)
            if t_obs > 1
            else 0.0
        )
    except ValueError:
        sortino_val = 0.0
    try:
        calmar_val = calmar_ratio(returns, PERIODS_PER_YEAR) if t_obs > 1 else 0.0
    except ValueError:
        calmar_val = 0.0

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
    risky_tickers = _risky_tickers(request)
    prices = load_aligned_prices(risky_tickers, request.start_date, request.end_date)
    risky_returns = pd.DataFrame(
        {symbol: simple_returns(prices[symbol]) for symbol in prices.columns},
        index=prices.index,
    ).dropna()
    returns, expected_returns, covariance = _cash_aware_estimates(
        request, risky_returns, request.risk_free_rate
    )
    expected_returns, covariance = _apply_return_estimation(
        request, expected_returns, covariance, request.risk_free_rate
    )
    weights_series = _solve_optimization(request, returns, expected_returns, covariance)

    weights_dict = {
        ticker: float(weights_series[ticker]) for ticker in weights_series.index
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
    if port_vol > 0.0:
        marginal_risks = marginal_risk_contribution(weights_series, covariance)
        risk_contrib_series = component_risk_contribution(weights_series, covariance)
        risk_shares = risk_contrib_series / float(risk_contrib_series.sum())
    else:
        marginal_risks = pd.Series(0.0, index=weights_series.index)
        risk_shares = pd.Series(0.0, index=weights_series.index)
    risk_contrib_dict = {
        ticker: float(risk_shares[ticker]) for ticker in risk_shares.index
    }
    port_sharpe = (
        float((exp_port_return - request.risk_free_rate) / port_vol)
        if port_vol > 0
        else 0.0
    )

    assets_breakdown = [
        AssetWeight(
            ticker=ticker,
            name=_get_asset_name(ticker),
            weight=weights_dict[ticker],
            risk_contribution=risk_contrib_dict[ticker],
            marginal_risk=float(marginal_risks[ticker]),
        )
        for ticker in weights_series.index
    ]

    return OptimizationResponse(
        strategy=request.strategy,
        strategy_label=STRATEGY_LABELS.get(request.strategy, request.strategy),
        tickers=list(weights_series.index),
        weights=weights_dict,
        risk_contributions=risk_contrib_dict,
        expected_annual_return=exp_port_return,
        annual_volatility=port_vol,
        sharpe_ratio=port_sharpe,
        assets_breakdown=assets_breakdown,
    )


def compute_optimization_lab(
    request: OptimizationLabRequest,
) -> OptimizationLabResponse:
    """Compute Markowitz Efficient Frontier curve and benchmark strategic portfolios."""
    unique_tickers = list(dict.fromkeys(request.tickers))
    if len(unique_tickers) < 2:
        raise ValueError("Optimization lab requires at least 2 distinct tickers")

    risky_tickers = _risky_tickers(request)
    prices = load_aligned_prices(risky_tickers, request.start_date, request.end_date)
    risky_returns = pd.DataFrame(
        {symbol: simple_returns(prices[symbol]) for symbol in prices.columns},
        index=prices.index,
    ).dropna()
    if len(risky_returns) < 5:
        raise ValueError("Insufficient observation history for optimization lab")
    returns, expected_returns, covariance = _cash_aware_estimates(
        request, risky_returns, request.risk_free_rate
    )
    expected_returns, covariance = _apply_return_estimation(
        request, expected_returns, covariance, request.risk_free_rate
    )
    lower, upper = _asset_bounds(request, expected_returns.index)

    # 1. Individual Assets
    individual_assets: list[FrontierAssetPoint] = []
    for ticker in unique_tickers:
        asset_vol = float(np.sqrt(float(str(covariance.loc[ticker, ticker]))))
        asset_ret = float(expected_returns[ticker])
        asset_sharpe = (
            float((asset_ret - request.risk_free_rate) / asset_vol)
            if asset_vol > 0
            else 0.0
        )
        individual_assets.append(
            FrontierAssetPoint(
                ticker=ticker,
                name=_get_asset_name(ticker),
                annual_volatility=asset_vol,
                expected_annual_return=asset_ret,
                sharpe_ratio=asset_sharpe,
            )
        )

    # Helper to build an OptimizationResponse for a given weight series
    def _build_portfolio_response(
        strategy_name: str, weights_s: pd.Series[float]
    ) -> OptimizationResponse:
        w_dict = {t: float(weights_s[t]) for t in weights_s.index}
        w_arr = weights_s.to_numpy(dtype=float)
        exp_ret = float(np.dot(expected_returns.to_numpy(dtype=float), w_arr))
        vol = float(np.sqrt(w_arr @ covariance.to_numpy(dtype=float) @ w_arr))
        if vol > 0.0:
            risk_contrib_s = component_risk_contribution(weights_s, covariance)
            rc_shares = risk_contrib_s / float(risk_contrib_s.sum())
            marg_risk = marginal_risk_contribution(weights_s, covariance)
        else:
            rc_shares = pd.Series(0.0, index=weights_s.index)
            marg_risk = pd.Series(0.0, index=weights_s.index)
        rc_dict = {t: float(rc_shares[t]) for t in rc_shares.index}
        sr = float((exp_ret - request.risk_free_rate) / vol) if vol > 0 else 0.0
        breakdown = [
            AssetWeight(
                ticker=t,
                name=_get_asset_name(t),
                weight=w_dict[t],
                risk_contribution=rc_dict[t],
                marginal_risk=float(marg_risk[t]),
            )
            for t in weights_s.index
        ]
        return OptimizationResponse(
            strategy=strategy_name,
            strategy_label=STRATEGY_LABELS.get(strategy_name, strategy_name),
            tickers=list(weights_s.index),
            weights=w_dict,
            risk_contributions=rc_dict,
            expected_annual_return=exp_ret,
            annual_volatility=vol,
            sharpe_ratio=sr,
            assets_breakdown=breakdown,
        )

    # 2. Key Portfolios
    portfolios: list[OptimizationResponse] = []

    def _solve_lab_strategy(strategy: str) -> pd.Series[float]:
        optimization_request = OptimizationRequest(
            assets=request.assets,
            strategy=cast(Any, strategy),
            start_date=request.start_date,
            end_date=request.end_date,
            risk_free_rate=request.risk_free_rate,
            # The lab estimates are already updated before strategic portfolios run.
            return_estimation="historical",
        )
        return _solve_optimization(
            optimization_request, returns, expected_returns, covariance
        )

    # Max Sharpe
    try:
        w_max_sharpe = _solve_lab_strategy("maximum_sharpe")
        portfolios.append(_build_portfolio_response("maximum_sharpe", w_max_sharpe))
    except Exception:
        pass

    # Min Variance
    w_min_var = _solve_lab_strategy("minimum_variance")
    portfolios.append(_build_portfolio_response("minimum_variance", w_min_var))

    # Equal Risk Contribution
    try:
        w_erc = _solve_lab_strategy("equal_risk_contribution")
        portfolios.append(_build_portfolio_response("equal_risk_contribution", w_erc))
    except Exception:
        pass

    # Equal Weight
    try:
        w_ew = _solve_lab_strategy("equal_weight")
        portfolios.append(_build_portfolio_response("equal_weight", w_ew))
    except (ValueError, RuntimeError):
        pass

    # Hierarchical Risk Parity
    try:
        w_hrp = _solve_lab_strategy("hierarchical_risk_parity")
        portfolios.append(_build_portfolio_response("hierarchical_risk_parity", w_hrp))
    except Exception:
        pass

    # Maximum Diversification
    try:
        w_max_div = _solve_lab_strategy("maximum_diversification")
        portfolios.append(
            _build_portfolio_response("maximum_diversification", w_max_div)
        )
    except Exception:
        pass

    # 3. Markowitz Efficient Frontier curve
    min_ret = float(
        w_min_var.to_numpy(dtype=float) @ expected_returns.to_numpy(dtype=float)
    )
    _, max_ret = feasible_return_range(
        expected_returns, lower_bounds=lower, upper_bounds=upper
    )

    frontier_curve: list[FrontierPoint] = []
    if max_ret > min_ret:
        target_returns = np.linspace(min_ret, max_ret, request.num_frontier_points)
        for r_target in target_returns:
            try:
                w_mv = mean_variance(
                    expected_returns,
                    covariance,
                    target_return=float(r_target),
                    lower_bounds=lower,
                    upper_bounds=upper,
                )
                w_arr = w_mv.to_numpy(dtype=float)
                v = float(np.sqrt(w_arr @ covariance.to_numpy(dtype=float) @ w_arr))
                r = float(w_arr @ expected_returns.to_numpy(dtype=float))
                s = float((r - request.risk_free_rate) / v) if v > 0 else 0.0
                frontier_curve.append(
                    FrontierPoint(
                        annual_volatility=v,
                        expected_annual_return=r,
                        sharpe_ratio=s,
                        weights={t: float(w_mv[t]) for t in w_mv.index},
                    )
                )
            except Exception:
                continue

    return OptimizationLabResponse(
        frontier_curve=frontier_curve,
        individual_assets=individual_assets,
        portfolios=portfolios,
        risk_free_rate=request.risk_free_rate,
    )


def compute_validation_simulation(
    request: ValidationSimulationRequest,
) -> ValidationSimulationResponse:
    """Run forward Monte Carlo trajectories and cost sensitivity analysis."""
    unique_tickers = list(dict.fromkeys(request.tickers))
    if len(unique_tickers) < 2:
        raise ValueError("Validation simulation requires at least 2 distinct tickers")

    risky_tickers = _risky_tickers(request)
    market_prices, total_return_prices = load_aligned_market_and_total_return_prices(
        risky_tickers, request.start_date, request.end_date
    )
    risky_returns = pd.DataFrame(
        {
            symbol: simple_returns(total_return_prices[symbol])
            for symbol in total_return_prices.columns
        },
        index=total_return_prices.index,
    ).dropna()
    if len(risky_returns) < 20:
        raise ValueError(
            "Insufficient history for validation simulation (need >= 20 days)"
        )
    returns, _, _ = _cash_aware_estimates(request, risky_returns, 0.0)

    # 1. Resolve weights
    if request.weights is not None and len(request.weights) > 0:
        weights_series = pd.Series(request.weights, index=unique_tickers, dtype=float)
    else:
        opt_req = OptimizationRequest(
            assets=request.assets,
            strategy=request.strategy,  # type: ignore[arg-type]
            start_date=request.start_date,
            end_date=request.end_date,
        )
        opt_res = optimize_portfolio(opt_req)
        weights_series = pd.Series(opt_res.weights, dtype=float)

    # 2. Forward Monte Carlo Fan Chart Trajectories
    mean_daily = returns.mean(axis=0)
    cov_daily = sample_covariance(returns)
    num_periods = int(request.horizon_years * 252)

    traj_df = monte_carlo_portfolio_trajectories(
        weights=weights_series,
        mean_returns=mean_daily,
        covariance=cov_daily,
        num_periods=num_periods,
        num_simulations=request.num_simulations,
        initial_value=request.initial_capital,
        seed=42,
    )

    step = max(1, num_periods // 40)
    traj_indices = list(range(0, num_periods, step))
    if (num_periods - 1) not in traj_indices:
        traj_indices.append(num_periods - 1)

    trajectories = [
        MonteCarloTrajectoryPoint(
            period=int(idx) + 1,
            p5=float(str(traj_df.loc[idx, "p5"])),
            p25=float(str(traj_df.loc[idx, "p25"])),
            p50=float(str(traj_df.loc[idx, "p50"])),
            p75=float(str(traj_df.loc[idx, "p75"])),
            p95=float(str(traj_df.loc[idx, "p95"])),
        )
        for idx in traj_indices
    ]

    # 3. Bootstrap Metric Confidence Distributions
    port_ret_series = returns.dot(weights_series[returns.columns])
    bootstrap_df = bootstrap_portfolio_metrics(
        port_ret_series,
        num_simulations=min(request.num_simulations, 1000),
        block_size=20,
        periods_per_year=PERIODS_PER_YEAR,
        seed=42,
    )

    bootstrap_metrics = [
        BootstrapMetricStats(
            metric=str(metric_name),
            mean=float(row["mean"]),
            std=float(row["std"]),
            p5=float(row["p5"]),
            p25=float(row["p25"]),
            p50=float(row["p50"]),
            p75=float(row["p75"]),
            p95=float(row["p95"]),
        )
        for metric_name, row in bootstrap_df.iterrows()
    ]

    # 4. Transaction Cost Sensitivity
    signals = studio_rebalance_signals(
        market_prices,
        {t: float(weights_series[t]) for t in unique_tickers},
        "monthly",
    )
    cost_grid = (0.0, 5.0, 10.0, 20.0, 30.0, 50.0, 75.0, 100.0)
    cost_df = evaluate_cost_sensitivity(
        prices=market_prices,
        signals=signals,
        initial_cash=request.initial_capital,
        cost_bps_grid=cost_grid,
        total_return_prices=total_return_prices,
    )

    cost_sensitivities = [
        CostSensitivityPoint(
            cost_bps=float(str(cost_bps)),
            cagr=float(row["cagr"]),
            sharpe_ratio=float(row["sharpe_ratio"]),
            max_drawdown=float(row["max_drawdown"]),
            annual_volatility=float(row["annualized_volatility"]),
        )
        for cost_bps, row in cost_df.iterrows()
    ]

    return ValidationSimulationResponse(
        trajectories=trajectories,
        bootstrap_metrics=bootstrap_metrics,
        cost_sensitivities=cost_sensitivities,
        initial_capital=request.initial_capital,
        horizon_years=request.horizon_years,
    )


def compute_drawdown_episodes(
    nav: pd.Series[float], top_n: int = 5
) -> list[DrawdownEpisode]:
    """Calculate top historical drawdown episodes with durations and recovery dates."""
    if len(nav) < 2:
        return []

    running_peak = nav.cummax()
    dd = nav / running_peak - 1.0

    episodes: list[DrawdownEpisode] = []
    in_drawdown = False
    start_idx = 0
    trough_idx = 0
    min_dd = 0.0

    for i in range(len(nav)):
        current_dd = float(dd.iloc[i])
        current_date = nav.index[i]

        if current_dd < 0:
            if not in_drawdown:
                in_drawdown = True
                start_idx = max(0, i - 1)
                trough_idx = i
                min_dd = current_dd
            else:
                if current_dd < min_dd:
                    min_dd = current_dd
                    trough_idx = i
        else:
            if in_drawdown:
                start_date = nav.index[start_idx]
                trough_date = nav.index[trough_idx]
                recovery_date = current_date
                total_days = int((recovery_date - start_date).days)
                recovery_days = int((recovery_date - trough_date).days)

                episodes.append(
                    DrawdownEpisode(
                        start_date=pd.Timestamp(start_date).strftime("%Y-%m-%d"),
                        trough_date=pd.Timestamp(trough_date).strftime("%Y-%m-%d"),
                        recovery_date=pd.Timestamp(recovery_date).strftime("%Y-%m-%d"),
                        drawdown=float(min_dd),
                        total_days=total_days,
                        recovery_days=recovery_days,
                    )
                )
                in_drawdown = False
                min_dd = 0.0

    if in_drawdown:
        start_date = nav.index[start_idx]
        trough_date = nav.index[trough_idx]
        total_days = int((nav.index[-1] - start_date).days)
        episodes.append(
            DrawdownEpisode(
                start_date=pd.Timestamp(start_date).strftime("%Y-%m-%d"),
                trough_date=pd.Timestamp(trough_date).strftime("%Y-%m-%d"),
                recovery_date=None,
                drawdown=float(min_dd),
                total_days=total_days,
                recovery_days=None,
            )
        )

    episodes.sort(key=lambda ep: ep.drawdown)
    return episodes[:top_n]


def run_studio_analysis(request: BacktestRequest) -> BacktestResponse:
    """Calculate the current in-sample portfolio analysis and diagnostics.

    This service estimates optimizer inputs and evaluates the resulting allocation
    over the same requested window. It is not an out-of-sample backtest.
    """
    from portfolio_engine.data.factset_store import FACTSET_SYMBOLS

    risky_tickers = _risky_tickers(request)
    all_tickers = list(risky_tickers)
    if request.benchmark and request.benchmark not in all_tickers:
        all_tickers.append(request.benchmark)

    market_prices, total_return_prices = load_aligned_market_and_total_return_prices(
        all_tickers, request.start_date, request.end_date
    )
    uses_factset = bool(set(all_tickers) & FACTSET_SYMBOLS)
    factset_snapshot = None
    if uses_factset:
        from portfolio_engine.data.store import get_default_datastore
        factset_snapshot = get_default_datastore()._conn.execute(
            "SELECT snapshot_id FROM factset_snapshots"
        ).fetchone()[0]
    currency = "EUR" if uses_factset and "MS139003" not in all_tickers else "USD"
    evaluation_market_prices = market_prices
    evaluation_total_return_prices = total_return_prices
    train_end_date: str | None = None
    optimization_end_date = request.end_date

    if request.evaluation_mode == "out_of_sample":
        if request.train_end_date is None:
            raise ValueError("train_end_date is required for out_of_sample analysis")
        train_end = pd.Timestamp(request.train_end_date)
        if train_end not in market_prices.index:
            raise ValueError("train_end_date must be an available market observation")
        train_end_position = cast(int, market_prices.index.get_loc(train_end))
        if (
            train_end_position == 0
            or train_end_position >= len(market_prices.index) - 1
        ):
            raise ValueError(
                "train_end_date must leave at least one training and test observation"
            )
        evaluation_market_prices = market_prices.iloc[train_end_position:]
        evaluation_total_return_prices = total_return_prices.iloc[train_end_position:]
        train_end_date = train_end.strftime("%Y-%m-%d")
        optimization_end_date = market_prices.index[train_end_position + 1].strftime(
            "%Y-%m-%d"
        )

    asset_market_prices = evaluation_market_prices[risky_tickers]
    asset_total_return_prices = evaluation_total_return_prices[risky_tickers]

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
            assets=request.assets,
            strategy=cast(Any, chosen_strat),
            start_date=request.start_date,
            end_date=optimization_end_date,
            risk_free_rate=request.risk_free_rate,
            return_estimation=request.return_estimation,
            black_litterman_reference_weights=request.black_litterman_reference_weights,
            black_litterman_risk_aversion=request.black_litterman_risk_aversion,
            black_litterman_tau=request.black_litterman_tau,
            black_litterman_views=request.black_litterman_views,
        )
        opt_res = optimize_portfolio(opt_req)
        weights_dict = opt_res.weights
        weights_series = pd.Series(weights_dict)[request.tickers].astype(float)
        strategy_label = opt_res.strategy_label

    portfolio_result = run_backtest(
        prices=asset_market_prices,
        signals=studio_rebalance_signals(
            asset_market_prices, weights_dict, request.rebalance_frequency, currency
        ),
        initial_cash=request.initial_capital,
        execution_config=ExecutionConfig(
            transaction_cost_rate=request.transaction_cost_bps / 10_000.0,
            buy_cost_rate=(
                request.buy_cost_bps / 10_000.0
                if request.buy_cost_bps is not None
                else None
            ),
            sell_cost_rate=(
                request.sell_cost_bps / 10_000.0
                if request.sell_cost_bps is not None
                else None
            ),
            fixed_buy_cost=request.fixed_buy_cost,
            fixed_sell_cost=request.fixed_sell_cost,
            slippage_rate=request.slippage_bps / 10_000.0,
            annual_cash_rate=request.risk_free_rate,
        ),
        total_return_prices=asset_total_return_prices,
        base_currency=currency,
    )
    portfolio_nav = portfolio_result.nav
    final_weights = _portfolio_weights_at_last_mark(
        portfolio_result.holdings, asset_market_prices, portfolio_nav
    )

    port_kpis = compute_kpis(portfolio_nav, request.risk_free_rate)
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

    if request.benchmark in evaluation_market_prices.columns:
        benchmark_market_prices = evaluation_market_prices[[request.benchmark]]
        benchmark_total_return_prices = evaluation_total_return_prices[
            [request.benchmark]
        ]
        bench_nav = run_backtest(
            prices=benchmark_market_prices,
            signals=studio_rebalance_signals(
                benchmark_market_prices,
                {request.benchmark: 1.0},
                "none",
                currency,
            ),
            initial_cash=request.initial_capital,
            total_return_prices=benchmark_total_return_prices,
            base_currency=currency,
        ).nav
        bench_kpis = compute_kpis(bench_nav, request.risk_free_rate)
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

    portfolio_annual = port_returns.resample("YE").apply(
        lambda returns: float(np.prod(1.0 + returns) - 1.0)
    )
    benchmark_annual = (
        simple_returns(bench_nav)
        .dropna()
        .resample("YE")
        .apply(lambda returns: float(np.prod(1.0 + returns) - 1.0))
        if bench_nav is not None
        else pd.Series(dtype=float)
    )
    annual_returns: list[AnnualReturn] = []
    for timestamp_raw, portfolio_return in portfolio_annual.items():
        timestamp = pd.Timestamp(cast(Any, timestamp_raw))
        benchmark_return = (
            float(cast(Any, benchmark_annual.loc[timestamp]))
            if timestamp in benchmark_annual.index
            else None
        )
        annual_returns.append(
            AnnualReturn(
                year=int(timestamp.year),
                portfolio_return=float(portfolio_return),
                benchmark_return=benchmark_return,
                active_return=(
                    float(portfolio_return - benchmark_return)
                    if benchmark_return is not None
                    else None
                ),
            )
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

    risky_returns = pd.DataFrame(
        {
            symbol: simple_returns(asset_total_return_prices[symbol])
            for symbol in asset_total_return_prices.columns
        },
        index=asset_total_return_prices.index,
    ).dropna()
    _, _, covariance = _cash_aware_estimates(
        request, risky_returns, request.risk_free_rate
    )
    portfolio_variance = float(
        weights_series.to_numpy(dtype=float)
        @ covariance.to_numpy(dtype=float)
        @ weights_series.to_numpy(dtype=float)
    )
    if portfolio_variance > 0.0:
        risk_contrib_series = component_risk_contribution(weights_series, covariance)
        risk_shares = risk_contrib_series / float(risk_contrib_series.sum())
        marginal_risks = marginal_risk_contribution(weights_series, covariance)
    else:
        risk_shares = pd.Series(0.0, index=weights_series.index)
        marginal_risks = pd.Series(0.0, index=weights_series.index)

    assets_breakdown = [
        AssetWeight(
            ticker=ticker,
            name=_get_asset_name(ticker),
            weight=float(weights_series[ticker]),
            risk_contribution=float(risk_shares[ticker]),
            marginal_risk=float(marginal_risks[ticker]),
            final_weight=final_weights.get(ticker, 0.0),
            weight_drift=final_weights.get(ticker, 0.0) - float(weights_series[ticker]),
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
                adjusted_r_squared=float(reg.adj_r_squared),
                alpha_t_stat=float(reg.t_stats["ALPHA"]),
                alpha_p_value=float(reg.p_values["ALPHA"]),
                beta_t_stat=float(reg.t_stats["MKT"]),
                beta_p_value=float(reg.p_values["MKT"]),
                observations=len(common_idx),
                attribution_status=(
                    "Brinson indisponible : le benchmark sélectionné est un actif "
                    "unique sans composition par segment."
                ),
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
        target_weights=weights_dict,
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

    # Rebalance analytics
    fills_by_date: dict[str, list[Any]] = {}
    for f in portfolio_result.fills:
        d_str = str(f.timestamp.date())
        fills_by_date.setdefault(d_str, []).append(f)

    date_keys = sorted(fills_by_date.keys())
    is_buy_and_hold = request.rebalance_frequency in ("none", "never")
    rebalance_dates_list = (
        date_keys[1:] if not is_buy_and_hold and len(date_keys) > 1 else []
    )
    total_rebalances = len(rebalance_dates_list)
    years = (
        (portfolio_nav.index[-1] - portfolio_nav.index[0]).days / 365.25
        if len(portfolio_nav) > 1
        else 1.0
    )
    rebalances_per_year = round(total_rebalances / max(years, 1.0 / 12.0), 2)

    total_buys = sum(1 for f in portfolio_result.fills if f.fill.order.quantity > 0)
    total_sells = sum(1 for f in portfolio_result.fills if f.fill.order.quantity < 0)
    total_trades = total_buys + total_sells
    avg_trades_per_rebal = (
        round(total_trades / total_rebalances, 1) if total_rebalances > 0 else 0.0
    )

    rebalance_events: list[RebalanceEvent] = []
    for idx, d_str in enumerate(date_keys):
        day_fills = fills_by_date[d_str]
        b_cnt = sum(1 for f in day_fills if f.fill.order.quantity > 0)
        s_cnt = sum(1 for f in day_fills if f.fill.order.quantity < 0)
        day_cost = sum(f.fill.transaction_cost for f in day_fills)
        rebalance_events.append(
            RebalanceEvent(
                date=d_str,
                event_type="initial_allocation" if idx == 0 else "rebalance",
                buy_trades=b_cnt,
                sell_trades=s_cnt,
                total_trades=b_cnt + s_cnt,
                total_cost=round(day_cost, 2),
                traded_symbols=sorted(
                    list({f.fill.order.instrument.symbol for f in day_fills})
                ),
            )
        )

    rebalance_stats = RebalanceStats(
        is_buy_and_hold=is_buy_and_hold,
        rebalance_frequency=request.rebalance_frequency,
        total_rebalances=total_rebalances,
        rebalances_per_year=rebalances_per_year,
        total_trades=total_trades,
        buy_trades=total_buys,
        sell_trades=total_sells,
        avg_trades_per_rebalance=avg_trades_per_rebal,
        total_transaction_cost=round(total_transaction_cost(portfolio_result), 2),
        events=rebalance_events,
    )

    macro_attribution = None
    try:
        from portfolio_engine.attribution import (
            classify_historical_macro_regimes,
            compute_macro_regime_attribution,
        )

        regimes_df = classify_historical_macro_regimes(
            trading_dates=portfolio_nav.index,
            store=None,
            fetch_if_missing=False,
        )
        if not regimes_df.empty:
            bench_ret_series = (
                simple_returns(bench_nav).dropna()
                if bench_nav is not None
                else None
            )
            asset_ret_df = (
                simple_returns(asset_total_return_prices).dropna()
                if not asset_total_return_prices.empty
                else None
            )
            macro_attribution = compute_macro_regime_attribution(
                portfolio_returns=port_returns,
                benchmark_returns=bench_ret_series,
                asset_returns=asset_ret_df,
                weights=weights_dict,
                regimes=regimes_df,
                periods_per_year=int(PERIODS_PER_YEAR),
            )
    except Exception as err:
        logger.warning(
            "Could not compute Point-in-Time macro regime attribution: %s", err
        )

    # Correlation & diversification diagnostics
    correlation_analytics = None
    try:
        corr_returns = risky_returns.copy()
        corr_labels = {t: _get_asset_name(t) for t in risky_returns.columns}
        if bench_nav is not None and request.benchmark and request.benchmark not in corr_returns.columns:
            bench_ret_series = simple_returns(bench_nav).dropna()
            corr_returns[request.benchmark] = bench_ret_series
            corr_labels[request.benchmark] = f"{_get_asset_name(request.benchmark)} (Benchmark)"
        corr_data = compute_portfolio_correlation_analytics(
            returns_df=corr_returns,
            weights=weights_dict,
            portfolio_volatility_annual=port_kpis.annual_volatility,
            periods_per_year=PERIODS_PER_YEAR,
            labels=corr_labels,
        )
        correlation_analytics = PortfolioCorrelationAnalytics(**corr_data)
    except Exception as err:
        logger.warning("Could not compute portfolio correlation analytics: %s", err)

    run_id = uuid4().hex
    response = BacktestResponse(
        run_id=run_id,
        evaluation_mode=request.evaluation_mode,
        train_end_date=train_end_date,
        evaluation_start_date=portfolio_nav.index[0].strftime("%Y-%m-%d"),
        data_source=(
            f"FactSet {factset_snapshot} ({currency})"
            + ("; World x2: indice non négociable" if "MS139003" in all_tickers else "")
            if uses_factset
            else "Yahoo Finance (unversioned)"
        ),
        base_currency=currency,
        execution_price_convention=(
            (
                "Indice non négociable utilisé comme proxy; séance suivante"
                if "MS139003" in all_tickers
                else "FactSet proxy; volume positif, jours ouvrés; séance suivante; "
                     "calendrier et ajustements non validés"
            )
            if uses_factset
            else "Yahoo raw Close; next-observation execution"
        ),
        total_return_convention=(
            "FactSet Gross Total Return; réinvestissement"
            if uses_factset
            else "Yahoo adjusted Close proxy; distributions reinvested"
        ),
        data_start_date=market_prices.index[0].strftime("%Y-%m-%d"),
        data_end_date=market_prices.index[-1].strftime("%Y-%m-%d"),
        assumptions=AnalysisAssumptions(
            transaction_cost_bps=request.transaction_cost_bps,
            buy_cost_bps=request.buy_cost_bps,
            sell_cost_bps=request.sell_cost_bps,
            fixed_buy_cost=request.fixed_buy_cost,
            fixed_sell_cost=request.fixed_sell_cost,
            slippage_bps=request.slippage_bps,
            risk_free_rate=request.risk_free_rate,
            rebalance_frequency=request.rebalance_frequency,
            periods_per_year=PERIODS_PER_YEAR,
            return_estimation=request.return_estimation,
            black_litterman_risk_aversion=(
                request.black_litterman_risk_aversion
                if request.return_estimation == "black_litterman"
                else None
            ),
            black_litterman_tau=(
                request.black_litterman_tau
                if request.return_estimation == "black_litterman"
                else None
            ),
            black_litterman_view_count=len(request.black_litterman_views),
        ),
        trading_summary=TradingSummary(
            fill_count=len(portfolio_result.fills),
            total_transaction_cost=total_transaction_cost(portfolio_result),
            annualized_turnover=annualized_turnover(portfolio_result, PERIODS_PER_YEAR),
            rebalance_count=total_rebalances,
            rebalances_per_year=rebalances_per_year,
        ),
        rebalance_stats=rebalance_stats,
        strategy=request.strategy,
        strategy_label=strategy_label,
        tickers=request.tickers,
        weights=weights_dict,
        assets_breakdown=assets_breakdown,
        kpis=port_kpis,
        benchmark_kpis=bench_kpis,
        benchmark_comparison=bench_comparison,
        timeseries=timeseries,
        annual_returns=annual_returns,
        stress_scenarios=stress_scenarios,
        factor_decomposition=factor_decomp,
        monitoring_alerts=monitoring_results,
        monthly_returns=monthly_data,
        drawdown_episodes=compute_drawdown_episodes(portfolio_nav),
        macro_attribution=macro_attribution,
        correlation_analytics=correlation_analytics,
    )
    STUDIO_ANALYSIS_RUNS[run_id] = StudioAnalysisRun(portfolio_nav, bench_nav)
    return response


def generate_app_tearsheet(request: TearsheetRequest) -> dict[str, Any]:
    """Generate a tearsheet from the immutable result of one Studio run."""
    try:
        run = STUDIO_ANALYSIS_RUNS[request.run_id]
    except KeyError as error:
        raise ValueError(
            "analysis run was not found; run the analysis again"
        ) from error

    tearsheet = generate_tearsheet(
        nav_or_returns=run.portfolio_nav,
        benchmark_nav_or_returns=run.benchmark_nav,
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


def _derive_euro_aaa_yield_curve_slope(
    ten_year: pd.DataFrame, two_year: pd.DataFrame
) -> pd.DataFrame:
    """Derive the ECB AAA 10Y–2Y slope without persisting a synthetic series."""
    required_columns = {"observation_date", "publication_date", "value"}
    if ten_year.empty or two_year.empty:
        return pd.DataFrame(columns=["observation_date", "publication_date", "value"])
    if not required_columns.issubset(ten_year.columns) or not required_columns.issubset(
        two_year.columns
    ):
        return pd.DataFrame(columns=["observation_date", "publication_date", "value"])

    ten = ten_year.loc[:, ["observation_date", "publication_date", "value"]].copy()
    two = two_year.loc[:, ["observation_date", "publication_date", "value"]].copy()
    ten["observation_date"] = pd.to_datetime(ten["observation_date"]).dt.date
    two["observation_date"] = pd.to_datetime(two["observation_date"]).dt.date
    merged = ten.merge(two, on="observation_date", how="inner", suffixes=("_10y", "_2y"))
    if merged.empty:
        return pd.DataFrame(columns=["observation_date", "publication_date", "value"])

    publication_dates = pd.concat(
        [
            pd.to_datetime(merged["publication_date_10y"], utc=True),
            pd.to_datetime(merged["publication_date_2y"], utc=True),
        ],
        axis=1,
    )
    return pd.DataFrame(
        {
            "observation_date": merged["observation_date"],
            "publication_date": publication_dates.max(axis=1),
            "value": merged["value_10y"].astype(float) - merged["value_2y"].astype(float),
        }
    ).sort_values("observation_date").reset_index(drop=True)


def get_market_indicators_service(data_store: Any = None) -> dict[str, Any]:
    """Return read-only quantitative market indicators from locally stored data.

    The MSCI World USD Net Total Return index is the central World benchmark.
    The S&P 500 price index is loaded only for the VIX/RV20 context.
    """
    from portfolio_engine.analytics import (
        calculate_bce_market_indicators,
        calculate_price_indicators,
        calculate_vix_curve_indicators,
        calculate_vix_indicators,
    )
    from portfolio_engine.analytics.market_zones import classify_market_zone
    from portfolio_engine.data.providers import MsciProvider, YahooProvider
    from portfolio_engine.data.store import get_default_datastore

    store = data_store or get_default_datastore()
    today = date.today()
    refresh_end = today + timedelta(days=1)
    try:
        store.ensure_macro_series(
            ["VIX", "VIX3M", "VIX9D", "VVIX"],
            date(today.year - 4, 1, 1),
            refresh_end,
        )
    except Exception as err:
        logger.warning("Could not refresh direct Cboe VIX: %s", err)

    try:
        store.ensure_macro_series(
            ["ESTR", "EURUSD", "ECB_EUR_YC_2Y", "ECB_EUR_YC_10Y"],
            date(2004, 9, 6),
            refresh_end,
        )
    except Exception as err:
        logger.warning("Could not refresh BCE P1 market series: %s", err)

    def metric(
        key: str, label: str, value: float | None, unit: str, note: str
    ) -> dict[str, Any]:
        zone = classify_market_zone(key, value)
        return {
            "key": key,
            "label": label,
            "value": value,
            "unit": unit,
            "note": note,
            "zone": zone.to_dict() if zone is not None else None,
        }

    def macro_levels(series_id: str) -> pd.Series[float]:
        frame = store.get_macro_series(series_id)
        if frame.empty:
            return pd.Series(dtype=float)
        levels = frame.loc[:, ["observation_date", "publication_date", "value"]].copy()
        levels["observation_date"] = pd.to_datetime(
            levels["observation_date"], utc=True
        ).dt.normalize()
        levels["publication_date"] = pd.to_datetime(
            levels["publication_date"], utc=True
        )
        levels["value"] = pd.to_numeric(levels["value"], errors="coerce")
        levels = levels.dropna(subset=["value"]).sort_values("publication_date")
        return levels.groupby("observation_date")["value"].last().sort_index()

    vix_frame = store.get_macro_series("VIX")
    vix = pd.Series(dtype=float)
    vix_as_of: str | None = None
    if not vix_frame.empty:
        vix_index = pd.to_datetime(vix_frame["observation_date"], utc=True)
        vix = pd.Series(vix_frame["value"].to_numpy(dtype=float), index=vix_index)
        latest_publication = pd.to_datetime(
            vix_frame["publication_date"], utc=True
        ).max()
        vix_as_of = (
            latest_publication.isoformat()
            if pd.notna(latest_publication)
            else None
        )

    eur_usd = macro_levels("EURUSD")
    estr = macro_levels("ESTR")
    euro_curve_2y = macro_levels("ECB_EUR_YC_2Y")
    euro_curve_10y = macro_levels("ECB_EUR_YC_10Y")
    vix3m = macro_levels("VIX3M")
    vix9d = macro_levels("VIX9D")
    vvix = macro_levels("VVIX")

    world = pd.Series(dtype=float)
    spy_price = pd.Series(dtype=float)
    world_symbol = "MSCI:990100:NETR"
    sp500_symbol = "^GSPC"
    try:
        store.ensure_market_data(
            world_symbol, date(2000, 1, 1), refresh_end, provider=MsciProvider()
        )
        store.ensure_market_data(
            sp500_symbol, date(1969, 1, 1), refresh_end, provider=YahooProvider()
        )
        world_prices = store.get_prices(
            world_symbol, start=date(2000, 1, 1), end=refresh_end
        )
        sp500_prices = store.get_prices(
            sp500_symbol, start=date(1969, 1, 1), end=refresh_end
        )
        world = (
            world_prices
            if isinstance(world_prices, pd.Series)
            else world_prices[world_symbol]
        )
        spy_price = (
            sp500_prices
            if isinstance(sp500_prices, pd.Series)
            else sp500_prices[sp500_symbol]
        )
        world.index = pd.to_datetime(world.index, utc=True).normalize()
        spy_price.index = pd.to_datetime(spy_price.index, utc=True).normalize()
        world = world.groupby(level=0).last().sort_index()
        spy_price = spy_price.groupby(level=0).last().sort_index()
    except Exception as err:
        logger.warning("Could not refresh canonical market index series: %s", err)

    price_metrics: list[dict[str, Any]] = []
    p1_trend_metrics: list[dict[str, Any]] = []
    p1_risk_metrics: list[dict[str, Any]] = []
    p1_ohlc_metrics: list[dict[str, Any]] = []
    if len(world) >= 252:
        indicators = calculate_price_indicators(world, include_p1=True)
        latest = indicators.iloc[-1]
        price_metrics = [
            *[
                metric(
                    f"return_{window}d",
                    f"Rendement {window} séances",
                    _finite(latest.get(f"return_{window}d")),
                    "%",
                    "MSCI World USD Net Total Return · MSCI code 990100",
                )
                for window in (1, 5, 20, 60, 126, 252)
            ],
            *[
                metric(
                    f"sma_{window}d",
                    f"SMA {window}",
                    _finite(latest.get(f"sma_{window}d")),
                    "USD",
                    "MSCI World USD Net Total Return · MSCI code 990100",
                )
                for window in (20, 50, 100, 200)
            ],
            *[
                metric(
                    f"distance_sma_{window}d",
                    f"Distance SMA {window}",
                    _finite(latest.get(f"distance_sma_{window}d")),
                    "%",
                    "MSCI World USD Net Total Return · MSCI code 990100",
                )
                for window in (50, 200)
            ],
            *[
                metric(
                    f"absolute_momentum_{window}d",
                    f"Momentum {window} séances",
                    _finite(latest.get(f"absolute_momentum_{window}d")),
                    "%",
                    "MSCI World USD Net Total Return · MSCI code 990100",
                )
                for window in (21, 63, 126, 252)
            ],
            *[
                metric(
                    f"realized_volatility_{window}d",
                    f"Volatilité réalisée {window}",
                    _finite(latest.get(f"realized_volatility_{window}d")),
                    "% annualisé",
                    "252 séances · ddof=1",
                )
                for window in (10, 20, 60, 126)
            ],
            metric(
                "rsi_14d",
                "RSI 14 Wilder",
                _finite(latest.get("rsi_14d")),
                "points",
                "Wilder · sans remplissage",
            ),
            *[
                metric(
                    f"zscore_{window}d",
                    f"Z-score {window}",
                    _finite(latest.get(f"zscore_{window}d")),
                    "écarts-types",
                    "MSCI World USD Net Total Return · MSCI code 990100",
                )
                for window in (60, 120)
            ],
            metric(
                "drawdown_ath",
                "Drawdown ATH",
                _finite(latest.get("drawdown_ath")),
                "%",
                "Depuis le plus haut historique",
            ),
            metric(
                "drawdown_252d",
                "Drawdown 252 séances",
                _finite(latest.get("drawdown_252d")),
                "%",
                "Depuis le plus haut glissant",
            ),
        ]
        p1_trend_metrics = [
            *[
                metric(
                    f"ema_{window}d",
                    f"EMA {window}",
                    _finite(latest.get(f"ema_{window}d")),
                    "USD",
                    "MSCI World USD Net Total Return · MSCI code 990100",
                )
                for window in (12, 26, 50, 200)
            ],
            *[
                metric(
                    f"sma_200_slope_{window}d",
                    f"Pente SMA200 · {window} séances",
                    _finite(latest.get(f"sma_200_slope_{window}d")),
                    "%",
                    "Variation relative de la SMA200",
                )
                for window in (20, 60)
            ],
            metric(
                "momentum_12_1m",
                "Momentum 12–1 mois",
                _finite(latest.get("momentum_12_1m")),
                "%",
                "Les 21 dernières séances sont exclues",
            ),
            metric(
                "ma_cross_50_200",
                "Écart SMA50 / SMA200",
                _finite(latest.get("ma_cross_50_200")),
                "%",
                "Valeur continue, sans signal d'allocation",
            ),
            *[
                metric(
                    f"momentum_acceleration_{window}d",
                    f"Accélération momentum · {window}",
                    _finite(latest.get(f"momentum_acceleration_{window}d")),
                    "%",
                    "Variation du rendement 20 séances",
                )
                for window in (20, 60)
            ],
            metric(
                "bollinger_zscore_20d",
                "Z-score Bollinger 20",
                _finite(latest.get("bollinger_zscore_20d")),
                "écarts-types",
                "Niveau versus SMA20 · ddof=1",
            ),
            metric(
                "distance_high_252d",
                "Distance au plus haut 252",
                _finite(latest.get("distance_high_252d")),
                "%",
                "Même niveau que le drawdown 252j P0",
            ),
        ]
        p1_risk_metrics = [
            *[
                metric(
                    f"downside_volatility_{window}d",
                    f"Semi-volatilité baissière {window}",
                    _finite(latest.get(f"downside_volatility_{window}d")),
                    "% annualisé",
                    "Cible 0 · 252 séances",
                )
                for window in (20, 60)
            ],
            *[
                metric(
                    f"volatility_of_volatility_{window}d",
                    f"Vol-of-vol RV20 · {window}",
                    _finite(latest.get(f"volatility_of_volatility_{window}d")),
                    "points de volatilité",
                    "Écart-type échantillonnal de RV20",
                )
                for window in (20, 60)
            ],
            metric(
                "ewma_volatility_lambda_094",
                "Volatilité EWMA λ=.94",
                _finite(latest.get("ewma_volatility_lambda_094")),
                "% annualisé",
                "Initialisation après 20 rendements",
            ),
            *[
                metric(
                    f"risk_adjusted_momentum_{window}d",
                    f"Momentum ajusté du risque · {window}",
                    _finite(latest.get(f"risk_adjusted_momentum_{window}d")),
                    "ratio",
                    "Momentum annualisé / volatilité de même horizon",
                )
                for window in (63, 126)
            ],
        ]
    vix_metrics: list[dict[str, Any]] = []
    if not vix.empty:
        vix_metrics.append(
            metric(
                "vix",
                "VIX Cboe",
                _finite(vix.iloc[-1]),
                "points",
                "Clôture Cboe · disponible 16:15 ET",
            )
        )
        if len(spy_price) >= 20:
            vix_indicators = calculate_vix_indicators(vix, spy_price)
            latest_vix = vix_indicators.iloc[-1]
            vix_metrics.extend([
                metric(
                    "vix_percentile_252d",
                    "Percentile VIX 252",
                    _finite(latest_vix["vix_percentile_252d"]),
                    "%",
                    "Rang empirique rétrospectif",
                ),
                metric(
                    "vix_percentile_756d",
                    "Percentile VIX 756",
                    _finite(latest_vix["vix_percentile_756d"]),
                    "%",
                    "Rang empirique rétrospectif",
                ),
                metric(
                    "vix_to_sp500_rv20",
                    "VIX / RV20 S&P 500",
                    _finite(latest_vix["vix_to_sp500_rv20"]),
                    "x",
                    "VIX décimal / vol. réalisée annualisée",
                ),
            ])

    cboe_curve_metrics: list[dict[str, Any]] = []
    if not vix3m.empty:
        cboe_curve_metrics.append(
            metric(
                "vix3m",
                "VIX3M Cboe",
                _finite(vix3m.iloc[-1]),
                "points",
                "Clôture Cboe · disponible 16:15 ET",
            )
        )
    if not vix9d.empty:
        cboe_curve_metrics.append(
            metric(
                "vix9d",
                "VIX9D Cboe",
                _finite(vix9d.iloc[-1]),
                "points",
                "Clôture Cboe · disponible 16:15 ET",
            )
        )
    if not vvix.empty:
        cboe_curve_metrics.append(
            metric(
                "vvix",
                "VVIX Cboe",
                _finite(vvix.iloc[-1]),
                "points",
                "Clôture Cboe · disponible 16:15 ET",
            )
        )
    if not (vix.empty or vix9d.empty or vix3m.empty):
        vix_curve = calculate_vix_curve_indicators(vix, vix9d, vix3m)
        for key, label in (
            ("vix9d_to_vix", "VIX9D / VIX"),
            ("vix_to_vix3m", "VIX / VIX3M"),
        ):
            values = vix_curve[key].dropna()
            cboe_curve_metrics.append(
                metric(
                    key,
                    label,
                    _finite(values.iloc[-1]) if not values.empty else None,
                    "x",
                    "Calcul local · clôtures Cboe sur dates communes",
                )
            )

    fx_metrics: list[dict[str, Any]] = []
    estr_metrics: list[dict[str, Any]] = []
    curve_metrics: list[dict[str, Any]] = []
    if all(not series.empty for series in (eur_usd, estr, euro_curve_2y, euro_curve_10y)):
        bce_indicators = calculate_bce_market_indicators(
            eur_usd, estr, euro_curve_2y, euro_curve_10y
        )

        def latest_bce_value(column: str) -> float | None:
            values = bce_indicators[column].dropna()
            return _finite(values.iloc[-1]) if not values.empty else None

        fx_metrics = [
            *[
                metric(
                    f"eurusd_return_{window}d",
                    f"EUR/USD · rendement {window} séances",
                    latest_bce_value(f"eurusd_return_{window}d"),
                    "%",
                    "BCE · USD par EUR · disponibilité J+1 TARGET",
                )
                for window in (1, 5, 20, 60, 126, 252)
            ],
            *[
                metric(
                    f"eurusd_realized_volatility_{window}d",
                    f"EUR/USD · volatilité réalisée {window}",
                    latest_bce_value(f"eurusd_realized_volatility_{window}d"),
                    "% annualisé",
                    "252 séances · ddof=1",
                )
                for window in (20, 60, 126)
            ],
        ]
        estr_metrics = [
            metric(
                "estr_level",
                "€STR",
                latest_bce_value("estr_level"),
                "% annuel",
                "BCE · disponibilité J+1 TARGET après 09:00 CET",
            ),
            *[
                metric(
                    f"estr_change_{window}d_bps",
                    f"€STR · variation {window} séances",
                    latest_bce_value(f"estr_change_{window}d_bps"),
                    "pb",
                    "Variation de taux sans remplissage",
                )
                for window in (5, 20, 60)
            ],
        ]
        curve_metrics = [
            metric(
                "euro_curve_2y_level",
                "Courbe AAA EUR · 2Y",
                latest_bce_value("euro_curve_2y_level"),
                "% annuel",
                "BCE · spot Svensson · publication 12:00 CET",
            ),
            metric(
                "euro_curve_10y_level",
                "Courbe AAA EUR · 10Y",
                latest_bce_value("euro_curve_10y_level"),
                "% annuel",
                "BCE · spot Svensson · publication 12:00 CET",
            ),
            metric(
                "euro_curve_10y2y_level",
                "Pente AAA EUR · 10Y–2Y",
                latest_bce_value("euro_curve_10y2y_level"),
                "points de pourcentage",
                "Calcul local sur dates communes",
            ),
            *[
                metric(
                    f"euro_curve_{maturity}_change_{window}d_bps",
                    f"Courbe AAA EUR · {maturity.upper()} · variation {window}",
                    latest_bce_value(
                        f"euro_curve_{maturity}_change_{window}d_bps"
                    ),
                    "pb",
                    "Variation de taux sans remplissage",
                )
                for maturity in ("2y", "10y", "10y2y")
                for window in (5, 20, 60)
            ],
        ]

    groups = [
            {
                "id": "price",
                "title": "MSCI World · tendance, momentum & risque",
                "status": "research_only",
                "metrics": price_metrics,
                "empty_reason": (
                    "Historique MSCI World Net Total Return insuffisant."
                ),
            },
            {
                "id": "volatility",
                "title": "Volatilité & stress",
                "status": "pit_vix_research_sp500",
                "metrics": vix_metrics,
                "empty_reason": "VIX Cboe ou clôtures S&P 500 indisponibles.",
            },
            {
                "id": "cboe_curve",
                "title": "P1 · Volatilité implicite Cboe",
                "status": "pit_cboe",
                "metrics": cboe_curve_metrics,
                "empty_reason": "Historique Cboe VIX3M, VIX9D ou VVIX indisponible.",
            },
            {
                "id": "price_p1_trend",
                "title": "P1 · Tendance & sur-régime",
                "status": "research_only",
                "metrics": p1_trend_metrics,
                "empty_reason": (
                    "Historique MSCI World Net Total Return insuffisant."
                ),
            },
            {
                "id": "price_p1_risk",
                "title": "P1 · Risque MSCI World",
                "status": "research_only",
                "metrics": p1_risk_metrics,
                "empty_reason": (
                    "Historique MSCI World Net Total Return insuffisant."
                ),
            },
            {
                "id": "price_p1_ohlc",
                "title": "P1 · Amplitude & tendance OHLC",
                "status": "research_only",
                "metrics": p1_ohlc_metrics,
                "empty_reason": "L'API MSCI fournit des niveaux de clôture, pas des OHLC.",
            },
            {
                "id": "fx",
                "title": "Change EUR/USD",
                "status": "pit_bce",
                "metrics": fx_metrics,
                "empty_reason": "Historique EUR/USD BCE insuffisant.",
            },
            {
                "id": "estr",
                "title": "Monétaire EUR",
                "status": "pit_bce",
                "metrics": estr_metrics,
                "empty_reason": "Historique €STR BCE insuffisant.",
            },
            {
                "id": "euro_curve",
                "title": "Courbe souveraine EUR",
                "status": "pit_bce",
                "metrics": curve_metrics,
                "empty_reason": "Historique de courbe BCE insuffisant.",
            },
    ]

    metrics_by_key = {
        item["key"]: item
        for group in groups
        for item in group["metrics"]
    }

    def summary_section(
        section_id: str,
        title: str,
        description: str,
        keys: tuple[str, ...],
        source: str,
        as_of: str | None,
    ) -> dict[str, Any]:
        return {
            "id": section_id,
            "title": title,
            "description": description,
            "metrics": [metrics_by_key[key] for key in keys if key in metrics_by_key],
            "source": source,
            "as_of": as_of,
            "status": "research_only",
        }

    world_as_of = world.index[-1].isoformat() if not world.empty else None
    bce_as_of = min(
        (series.index[-1].isoformat() for series in (estr, euro_curve_2y, euro_curve_10y) if not series.empty),
        default=None,
    )
    leverage_as_of = min(
        (timestamp for timestamp in (vix_as_of, world_as_of) if timestamp is not None),
        default=None,
    )
    summary = [
        summary_section(
            "world_equity",
            "Exposition actions monde",
            "Tendance, momentum et risque du proxy World ; aucune règle d'allocation.",
            (
                "distance_sma_200d",
                "sma_200_slope_60d",
                "momentum_12_1m",
                "drawdown_252d",
                "realized_volatility_20d",
            ),
            "MSCI · World USD Net Total Return · code 990100",
            world_as_of,
        ),
        summary_section(
            "leverage_context",
            "Contexte de volatilité pour le levier",
            "Lecture du risque systémique ; aucun ETF x2 ni recommandation n'est inféré.",
            ("vix", "vix_percentile_252d", "vix_to_sp500_rv20", "vix9d_to_vix", "adx_14d"),
            "Cboe VIX et Yahoo Finance ^GSPC",
            leverage_as_of,
        ),
        summary_section(
            "fixed_income_context",
            "Obligations et monétaire EUR",
            "Contexte de taux et de courbe ; aucune allocation obligataire n'est produite.",
            ("estr_level", "euro_curve_2y_level", "euro_curve_10y_level", "euro_curve_10y2y_level"),
            "BCE Data Portal",
            bce_as_of,
        ),
    ]

    catalog = [
        "Rendements 1/5/20/60/126/252",
        "SMA 20/50/100/200 et distances",
        "Momentum absolu MSCI World",
        "Volatilité réalisée 10/20/60/126",
        "RSI Wilder 14, z-scores 60/120, drawdowns ATH/252",
        "VIX Cboe, percentiles 252/756, VIX/RV20",
        "P1 Cboe : VIX3M, VIX9D, VVIX, VIX9D/VIX et VIX/VIX3M",
        "P1 prix : EMA, pente SMA200, momentum 12–1 et écart SMA50/SMA200",
        "P1 risque : semi-volatilité, vol-of-vol et EWMA",
        "P1 OHLC : ATR relatif et ADX Wilder 14",
        "EUR/USD : rendements et volatilités réalisées",
        "€STR : niveau et variations en points de base",
        "Courbe AAA EUR : 2Y, 10Y, pente et variations",
    ]
    source_note = (
        "MSCI World code 990100 : niveaux quotidiens Net Total Return USD depuis "
        "MSCI, mis en cache pour la recherche. ^GSPC est utilisé seulement pour VIX/RV20. "
        "VIX : Cboe direct PIT "
        "à 16:15 ET. EUR/USD, "
        "€STR et courbe AAA EUR : BCE PIT."
    )
    return {
        "status": "available" if price_metrics or vix_metrics else "partial",
        "as_of": vix_as_of,
        "summary": summary,
        "groups": groups,
        "details": {"groups": groups, "catalog": catalog, "source_note": source_note},
        "catalog": catalog,
        "source_note": source_note,
    }


def materialize_market_features_service(
    data_store: Any = None, *, force: bool = False, refresh_inputs: bool = True
) -> dict[str, object]:
    """Refresh historical market features from qualified cached source series."""
    from portfolio_engine.analytics.market_feature_store import materialize_market_features
    from portfolio_engine.data.store import get_default_datastore

    store = data_store or get_default_datastore()
    if refresh_inputs:
        get_market_indicators_service(data_store=store)
    return materialize_market_features(store, force=force)


def _finite(value: Any) -> float | None:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    return numeric if np.isfinite(numeric) else None


def compute_macro_regimes(data_store: Any = None) -> MacroRegimeAnalysis:
    """Analyze macroeconomic indicators, yield curves and Dalio 4-regime quadrant."""
    from portfolio_engine.data.store import get_default_datastore

    today = date.today()
    start_dt = date(1960, 1, 1)
    store = data_store or get_default_datastore()

    series_meta = [
        # Famille 1 : Taux & Courbe
        {
            "id": "T10Y2Y",
            "name": "Écart 10Y - 2Y (Pente de la Courbe)",
            "category": "Taux & Courbe",
            "unit": "%",
            "frequency": "Journalier",
        },
        {
            "id": "T10Y3M",
            "name": "Écart 10Y - 3M (Pente Court Terme)",
            "category": "Taux & Courbe",
            "unit": "%",
            "frequency": "Journalier",
        },
        {
            "id": "DGS10",
            "name": "Rendement du Trésor US 10 Ans",
            "category": "Taux & Courbe",
            "unit": "%",
            "frequency": "Journalier",
        },
        {
            "id": "DGS2",
            "name": "Rendement du Trésor US 2 Ans",
            "category": "Taux & Courbe",
            "unit": "%",
            "frequency": "Journalier",
        },
        {
            "id": "DFII10",
            "name": "Taux Réel US 10 Ans (TIPS 10Y)",
            "category": "Taux & Courbe",
            "unit": "%",
            "frequency": "Journalier",
        },
        {
            "id": "FEDFUNDS",
            "name": "Taux Directeur FED (Federal Funds Rate)",
            "category": "Politique Monétaire",
            "unit": "%",
            "frequency": "Journalier",
        },
        {
            "id": "ESTR",
            "name": "Taux à Court Terme Euro (€STR)",
            "category": "Monétaire EUR",
            "unit": "% annuel",
            "frequency": "Journalier TARGET",
            "source": "BCE (Data Portal)",
            "availability_note": (
                "Observation t disponible à J+1 TARGET après 09:00 CET (publication finale)."
            ),
        },
        {
            "id": "EURUSD",
            "name": "EUR/USD — Référence BCE",
            "category": "Change & EUR",
            "unit": "USD par EUR",
            "frequency": "Journalier",
            "source": "BCE (Data Portal)",
            "availability_note": (
                "Publiée vers 16:00 CET ; disponible en backtest au J+1 TARGET par prudence PIT."
            ),
        },
        {
            "id": "ECB_EUR_YC_2Y",
            "name": "Courbe souveraine euro AAA — Spot 2 ans",
            "category": "Taux & Courbe",
            "unit": "% annuel",
            "frequency": "Journalier ouvré",
            "source": "BCE (Data Portal)",
            "availability_note": "Publication BCE à 12:00 CET ; filtre PIT à partir de cette heure.",
        },
        {
            "id": "ECB_EUR_YC_10Y",
            "name": "Courbe souveraine euro AAA — Spot 10 ans",
            "category": "Taux & Courbe",
            "unit": "% annuel",
            "frequency": "Journalier ouvré",
            "source": "BCE (Data Portal)",
            "availability_note": "Publication BCE à 12:00 CET ; filtre PIT à partir de cette heure.",
        },
        {
            "id": "ECB_EUR_YC_10Y2Y",
            "name": "Pente souveraine euro AAA — 10Y moins 2Y",
            "category": "Taux & Courbe",
            "unit": "points de pourcentage",
            "frequency": "Journalier ouvré",
            "source": "Calcul local à partir de BCE (YC)",
            "availability_note": (
                "Calcul en mémoire sur les dates communes ; disponible après la plus tardive des deux publications BCE."
            ),
            "derived_from": ("ECB_EUR_YC_10Y", "ECB_EUR_YC_2Y"),
        },
        # Famille 2 : Inflation & Anticipations
        {
            "id": "CPIAUCSL",
            "name": "Indice des Prix à la Consommation (CPI Headline)",
            "category": "Inflation",
            "unit": "Indice",
            "frequency": "Mensuel",
        },
        {
            "id": "CPILFESL",
            "name": "Core CPI (Inflation Sous-Jacente)",
            "category": "Inflation",
            "unit": "Indice",
            "frequency": "Mensuel",
        },
        {
            "id": "PCEPILFE",
            "name": "Core PCE Price Index (Jauge Préférée FED)",
            "category": "Inflation",
            "unit": "Indice",
            "frequency": "Mensuel",
        },
        {
            "id": "T5YIE",
            "name": "Anticipations d'Inflation à 5 Ans (Breakeven 5Y)",
            "category": "Inflation",
            "unit": "%",
            "frequency": "Journalier",
        },
        # Famille 3 : Crédit & Liquidité
        {
            "id": "BAMLH0A0HYM2",
            "name": "Spread High Yield US (ICE BofA OAS)",
            "category": "Crédit & Liquidité",
            "unit": "%",
            "frequency": "Journalier",
        },
        {
            "id": "BAMLC0A0CM",
            "name": "Spread Investment Grade US (ICE BofA OAS)",
            "category": "Crédit & Liquidité",
            "unit": "%",
            "frequency": "Journalier",
        },
        {
            "id": "WALCL",
            "name": "Bilan Total de la Réserve Fédérale",
            "category": "Crédit & Liquidité",
            "unit": "M$ ",
            "frequency": "Hebdomadaire",
        },
        {
            "id": "WM2NS",
            "name": "Masse Monétaire M2",
            "category": "Crédit & Liquidité",
            "unit": "Mds $",
            "frequency": "Mensuel",
        },
        # Famille 4 : Croissance & Activité Économique
        {
            "id": "INDPRO",
            "name": "Indice de la Production Industrielle US",
            "category": "Croissance & Activité",
            "unit": "Indice",
            "frequency": "Mensuel",
        },
        {
            "id": "UNRATE",
            "name": "Taux de Chômage Civil US",
            "category": "Croissance & Activité",
            "unit": "%",
            "frequency": "Mensuel",
        },
        {
            "id": "SAHMREALTIME",
            "name": "Règle de Sahm (Indicateur Récession)",
            "category": "Croissance & Activité",
            "unit": "Pts",
            "frequency": "Mensuel",
        },
        # Famille 5 : Risque & Sentiment
        {
            "id": "VIXCLS",
            "name": "Indice de Volatilité CBOE (VIX)",
            "category": "Volatilité & Sentiment",
            "unit": "Pts",
            "frequency": "Journalier",
        },
    ]

    # Ensure series are cached in DuckDB
    try:
        store.ensure_macro_series(
            [meta["id"] for meta in series_meta if "derived_from" not in meta], start_dt, today
        )
    except Exception as err:
        logger.warning("Failed to refresh macro series from external provider: %s", err)

    indicators: list[MacroIndicatorSeries] = []
    series_data_map: dict[str, pd.DataFrame] = {}

    for meta in series_meta:
        sid = str(meta["id"])
        derived_from = meta.get("derived_from")
        if derived_from:
            ten_year_id, two_year_id = derived_from
            df_pts = _derive_euro_aaa_yield_curve_slope(
                series_data_map.get(ten_year_id, pd.DataFrame()),
                series_data_map.get(two_year_id, pd.DataFrame()),
            )
        else:
            df_pts = store.get_macro_series(sid)
        series_data_map[sid] = df_pts

        freq = str(meta.get("frequency", "Journalier"))
        source = str(meta.get("source", "St. Louis Fed (FRED)"))
        availability_note = meta.get("availability_note")

        if df_pts.empty:
            indicators.append(
                MacroIndicatorSeries(
                    series_id=sid,
                    name=str(meta["name"]),
                    category=str(meta["category"]),
                    unit=str(meta["unit"]),
                    latest_value=None,
                    latest_date=None,
                    change_1y=None,
                    change_1m=None,
                    status_label="Données indisponibles (erreur source)",
                    status_color="#94A3B8",
                    frequency=freq,
                    source=source,
                    availability_note=availability_note,
                    data_freshness_days=None,
                    data_status="unavailable",
                    unavailability_reason=(
                        "Aucune observation n'est disponible dans le cache local."
                    ),
                    timeseries=[],
                )
            )
            continue

        df_pts["dt"] = pd.to_datetime(df_pts["observation_date"])
        df_monthly = df_pts.groupby(df_pts["dt"].dt.to_period("M")).last()
        dto_list = [
            MacroPointDto(date=str(row["observation_date"]), value=float(row["value"]))
            for _, row in df_monthly.iterrows()
        ]

        latest_obs = df_pts.iloc[-1]
        latest_val = float(latest_obs["value"])
        latest_date_str = str(latest_obs["observation_date"])[:10]
        latest_dt = pd.to_datetime(latest_date_str).date()
        freshness_days = max(0, (today - latest_dt).days)

        val_1y_ago = float(dto_list[-13].value) if len(dto_list) >= 13 else latest_val
        change_1y = latest_val - val_1y_ago

        # 1-month change
        val_1m_ago = float(dto_list[-2].value) if len(dto_list) >= 2 else latest_val
        change_1m = latest_val - val_1m_ago

        # Qualitative status labels and colors
        if sid == "T10Y2Y":
            if latest_val < 0.0:
                status_label = "Courbe Inversée (Alerte Récession)"
                status_color = "#DC2626"
            elif latest_val < 0.6:
                status_label = "Pente Faible / Neutre"
                status_color = "#D97706"
            else:
                status_label = "Pente Positive Saine"
                status_color = "#059669"
        elif sid == "T10Y3M":
            if latest_val < 0.0:
                status_label = "Inversion Court Terme"
                status_color = "#DC2626"
            else:
                status_label = "Pente Positive"
                status_color = "#059669"
        elif sid == "DFII10":
            if latest_val > 2.0:
                status_label = "Taux Réel Restrictif (>2%)"
                status_color = "#D97706"
            elif latest_val > 0.0:
                status_label = "Taux Réel Modéré"
                status_color = "#059669"
            else:
                status_label = "Taux Réel Négatif"
                status_color = "#2563EB"
        elif sid == "BAMLH0A0HYM2":
            if latest_val > 5.5:
                status_label = "Stress Crédit Sévère (>5.5%)"
                status_color = "#DC2626"
            elif latest_val > 4.0:
                status_label = "Tensions Crédit Modérées"
                status_color = "#D97706"
            else:
                status_label = "Crédit Résilient (<4.0%)"
                status_color = "#059669"
        elif sid == "FEDFUNDS":
            if latest_val > 4.5:
                status_label = "Plateau Restrictif"
                status_color = "#2563EB"
            elif latest_val > 2.5:
                status_label = "Politique Neutre"
                status_color = "#059669"
            else:
                status_label = "Politique Accommodante"
                status_color = "#10B981"
        elif sid == "ESTR":
            status_label = "Publication finale J+1 TARGET (09:00 CET)"
            status_color = "#2563EB"
        elif sid == "EURUSD":
            status_label = "Référence BCE (J+1 TARGET en backtest)"
            status_color = "#2563EB"
        elif sid in {"ECB_EUR_YC_2Y", "ECB_EUR_YC_10Y"}:
            status_label = "Courbe BCE (publication 12:00 CET)"
            status_color = "#2563EB"
        elif sid == "ECB_EUR_YC_10Y2Y":
            if latest_val < 0.0:
                status_label = "Courbe euro inversée"
                status_color = "#DC2626"
            else:
                status_label = "Pente euro positive"
                status_color = "#059669"
        elif sid == "VIXCLS":
            if latest_val < 16.0:
                status_label = "Marché Complaisant (<16)"
                status_color = "#059669"
            elif latest_val < 25.0:
                status_label = "Volatilité Normale (16-25)"
                status_color = "#D97706"
            else:
                status_label = "Zone de Panique (>25)"
                status_color = "#DC2626"
        elif sid == "SAHMREALTIME":
            if latest_val >= 0.50:
                status_label = "Alerte Récession Sahm (>=0.50)"
                status_color = "#DC2626"
            else:
                status_label = "Hors Alerte Récession"
                status_color = "#059669"
        elif sid in ("CPIAUCSL", "CPILFESL", "PCEPILFE"):
            status_label = f"Variation 1 an : {change_1y:+.1f} pts"
            status_color = "#059669" if change_1m <= 0.2 else "#D97706"
        else:
            status_label = "Tendance Stable"
            status_color = "#059669"

        indicators.append(
            MacroIndicatorSeries(
                series_id=sid,
                name=str(meta["name"]),
                category=str(meta["category"]),
                unit=str(meta["unit"]),
                latest_value=latest_val,
                latest_date=latest_date_str,
                change_1y=change_1y,
                change_1m=change_1m,
                status_label=status_label,
                status_color=status_color,
                frequency=freq,
                source=source,
                availability_note=availability_note,
                data_freshness_days=freshness_days,
                timeseries=dto_list,
            )
        )

    # A regime is only meaningful if all inputs used by the classifier are observed.
    indicator_by_id = {indicator.series_id: indicator for indicator in indicators}
    required_for_regime = {
        "T10Y2Y",
        "T10Y3M",
        "CPIAUCSL",
        "T5YIE",
        "INDPRO",
        "UNRATE",
    }
    missing_for_regime = sorted(
        series_id
        for series_id in required_for_regime
        if indicator_by_id[series_id].latest_value is None
    )
    history_requirements = {
        "CPIAUCSL": 13,
        "T5YIE": 7,
        "INDPRO": 13,
        "UNRATE": 4,
    }
    insufficient_history = sorted(
        series_id
        for series_id, minimum_observations in history_requirements.items()
        if len(indicator_by_id[series_id].timeseries) < minimum_observations
    )
    if missing_for_regime or insufficient_history:
        missing_inputs = missing_for_regime + insufficient_history
        return MacroRegimeAnalysis(
            growth_status="Indisponible",
            inflation_status="Indisponible",
            active_quadrant="unavailable",
            quadrant_label="Régime macro indisponible",
            quadrant_description=(
                "Le régime ne peut pas être calculé sans observations réelles pour : "
                + ", ".join(missing_inputs)
                + "."
            ),
            favorable_assets=[],
            unfavorable_assets=[],
            indicators=indicators,
            data_status="unavailable",
            unavailability_reason=(
                "Les données nécessaires au calcul du régime sont absentes ou trop courtes."
            ),
        )

    # Key metric extractions. Required values were checked immediately above.
    t10y2y_val = cast(float, indicator_by_id["T10Y2Y"].latest_value)
    t10y3m_val = cast(float, indicator_by_id["T10Y3M"].latest_value)
    fedfunds_val = indicator_by_id["FEDFUNDS"].latest_value
    vix_val = indicator_by_id["VIXCLS"].latest_value
    hy_spread_val = indicator_by_id["BAMLH0A0HYM2"].latest_value
    real_yield_val = indicator_by_id["DFII10"].latest_value
    sahm_val = indicator_by_id["SAHMREALTIME"].latest_value

    cpi_ind = next((i for i in indicators if i.series_id == "CPIAUCSL"), None)
    if cpi_ind and len(cpi_ind.timeseries) >= 13:
        cpi_now = cpi_ind.timeseries[-1].value
        cpi_prev = cpi_ind.timeseries[-13].value
        cpi_yoy = float((cpi_now / cpi_prev) - 1.0) * 100.0 if cpi_prev > 0 else None
    else:
        cpi_yoy = None

    # Dynamic composite growth momentum
    growth_score = 0.0
    indpro_ind = next((i for i in indicators if i.series_id == "INDPRO"), None)
    if indpro_ind and len(indpro_ind.timeseries) >= 13:
        p_now = indpro_ind.timeseries[-1].value
        p_3m = indpro_ind.timeseries[-4].value if len(indpro_ind.timeseries) >= 4 else p_now
        p_12m = indpro_ind.timeseries[-13].value
        accel_indpro = ((p_now / p_3m - 1.0) * 4.0) - (p_now / p_12m - 1.0)
        growth_score += float(np.clip(accel_indpro * 10.0, -0.6, 0.6))

    unrate_ind = next((i for i in indicators if i.series_id == "UNRATE"), None)
    if unrate_ind and len(unrate_ind.timeseries) >= 4:
        u_now = unrate_ind.timeseries[-1].value
        u_3m = unrate_ind.timeseries[-4].value
        delta_u = u_now - u_3m
        growth_score -= float(np.clip(delta_u * 0.8, -0.4, 0.4))

    # Curve slope contribution to growth
    growth_score += 0.2 if t10y2y_val > 0.3 else (-0.3 if t10y2y_val < 0.0 else 0.0)
    growth_score = float(np.clip(growth_score, -1.0, 1.0))

    # Dynamic composite inflation momentum
    inflation_score = 0.0
    if cpi_ind and len(cpi_ind.timeseries) >= 13:
        c_now = cpi_ind.timeseries[-1].value
        c_3m = cpi_ind.timeseries[-4].value if len(cpi_ind.timeseries) >= 4 else c_now
        c_12m = cpi_ind.timeseries[-13].value
        accel_cpi = ((c_now / c_3m - 1.0) * 4.0) - (c_now / c_12m - 1.0)
        inflation_score += float(np.clip(accel_cpi * 12.0, -0.7, 0.7))

    t5yie_ind = next((i for i in indicators if i.series_id == "T5YIE"), None)
    if t5yie_ind and len(t5yie_ind.timeseries) >= 7:
        b_now = t5yie_ind.timeseries[-1].value
        b_6m = t5yie_ind.timeseries[-7].value
        delta_b = b_now - b_6m
        inflation_score += float(np.clip(delta_b * 0.4, -0.3, 0.3))

    inflation_score = float(np.clip(inflation_score, -1.0, 1.0))

    is_inverted = t10y2y_val < 0.0 or t10y3m_val < 0.0
    growth_status = "Expansion (Accélération)" if growth_score >= 0.0 else "Ralentissement (Décélération)"
    inflation_status = "Inflation en Hausse" if inflation_score >= 0.0 else "Désinflation / Modérée"

    # Bridgewater All-Weather Quadrants
    if growth_score >= 0.0 and inflation_score < 0.0:
        active_quad = "goldilocks"
        quad_lbl = "Régime 1 : Goldilocks & Expansion"
        quad_desc = (
            "Croissance en accélération et désinflation. Contexte macroéconomique historiquement "
            "le plus porteur pour les actifs risqués (actions larges, tech, crédit d'entreprise)."
        )
        fav = [
            "Actions US Large Cap (SPY/QQQ)",
            "Actions Internationales (VEA)",
            "Obligations Crédit IG (LQD)",
        ]
        unfav = ["Cash / T-Bills (SHY)", "Matières Premières Énergétiques"]
    elif growth_score >= 0.0 and inflation_score >= 0.0:
        active_quad = "overheating"
        quad_lbl = "Régime 2 : Surchauffe & Reflation"
        quad_desc = (
            "Activité économique soutenue conjuguée à des pressions inflationnistes en hausse. "
            "Hausse des taux réels et surperformance des actifs tangibles et value."
        )
        fav = [
            "Matières Premières (DBC)",
            "Or & Métaux Précieux (GLD)",
            "Obligations Indexées Inflation (TIPS)",
            "Actions Value & Énergie",
        ]
        unfav = [
            "Obligations Souveraines Longues (TLT)",
            "Actions de Croissance à Forte Duration",
        ]
    elif growth_score < 0.0 and inflation_score >= 0.0:
        active_quad = "stagflation"
        quad_lbl = "Régime 3 : Stagflation"
        quad_desc = (
            "Ralentissement économique conjugué à une inflation persistante. Contexte le plus "
            "exigeant pour les portefeuilles équilibrés classiques 60/40."
        )
        fav = [
            "Or & Valeurs Refuges (GLD)",
            "Cash & Monétaire Court Terme (SHY)",
            "Matières Premières Sélectives",
            "TIPS Court Terme",
        ]
        unfav = [
            "Actions Cycliques & Petites Capitalisations",
            "Crédit High Yield",
            "Tech non-rentable",
        ]
    else:
        active_quad = "deflation"
        quad_lbl = "Régime 4 : Contraction / Déflation"
        quad_desc = (
            "Ralentissement de l'activité économique et chute des anticipations d'inflation. "
            "Fuite vers la sécurité souveraine et recherche de duration obligataire."
        )
        fav = [
            "Obligations Souveraines Longues (TLT)",
            "Cash & Monétaire USD (BIL/SHY)",
            "Actions Défensives (Santé/Conso de base)",
        ]
        unfav = [
            "Matières Premières",
            "Actions Cycliques",
            "Obligations High Yield",
        ]

    stress_alert = (
        hy_spread_val is not None
        and hy_spread_val > 5.5
        or vix_val is not None
        and vix_val > 25.0
        or sahm_val is not None
        and sahm_val >= 0.50
    )

    return MacroRegimeAnalysis(
        growth_status=growth_status,
        inflation_status=inflation_status,
        growth_score=round(growth_score, 3),
        inflation_score=round(inflation_score, 3),
        active_quadrant=active_quad,
        quadrant_label=quad_lbl,
        quadrant_description=quad_desc,
        favorable_assets=fav,
        unfavorable_assets=unfav,
        yield_curve_spread_10y_2y=round(t10y2y_val, 3),
        yield_curve_inverted=is_inverted,
        fed_funds_rate=round(fedfunds_val, 2) if fedfunds_val is not None else None,
        cpi_inflation_yoy=round(cpi_yoy, 2) if cpi_yoy is not None else None,
        vix_index=round(vix_val, 2) if vix_val is not None else None,
        credit_spread_hy=round(hy_spread_val, 2) if hy_spread_val is not None else None,
        real_yield_10y=round(real_yield_val, 2) if real_yield_val is not None else None,
        financial_stress_alert=stress_alert,
        indicators=indicators,
    )


def refresh_macro_history_service(
    start_year: int = 1960, data_store: Any = None
) -> dict[str, Any]:
    """Reject an ambiguous historical refresh that would otherwise add revisions."""
    del data_store
    return {
        "status": "REQUIRES_EXPLICIT_VINTAGES",
        "earliest_requested_year": start_year,
        "message": (
            "Un rafraîchissement ALFRED historique nécessite un calendrier explicite "
            "de millésimes. Aucun point n'a été chargé afin d'éviter les révisions "
            "et le biais de regard."
        ),
    }


def get_vix_history_service(
    period: str = "1Y", data_store: Any = None
) -> VixHistoryResponse:
    """Retrieve historical VIX time series and volatility regime metrics."""
    from portfolio_engine.data.store import get_default_datastore

    store = data_store or get_default_datastore()
    df_pts = store.get_macro_series("VIXCLS")

    if df_pts.empty:
        today = date.today()
        try:
            store.ensure_macro_series(["VIXCLS"], date(1990, 1, 1), today)
            df_pts = store.get_macro_series("VIXCLS")
        except Exception:
            pass

    if df_pts.empty:
        return VixHistoryResponse(
            period=period.strip().upper(),
            regime_label="Données indisponibles",
            regime_color="#94A3B8",
            observations_count=0,
            timeseries=[],
            data_status="unavailable",
            unavailability_reason="Aucune observation VIX réelle n'est disponible.",
        )

    df_pts["dt"] = pd.to_datetime(df_pts["observation_date"])
    df_pts = df_pts.dropna(subset=["value"])
    df_pts = df_pts[df_pts["value"].notna() & (df_pts["value"] > 0)]
    df_pts = df_pts.sort_values("dt").reset_index(drop=True)

    today = pd.Timestamp.now().normalize()
    period_upper = period.strip().upper()

    if period_upper == "1M":
        start_filter = today - pd.DateOffset(months=1)
    elif period_upper == "6M":
        start_filter = today - pd.DateOffset(months=6)
    elif period_upper == "1Y":
        start_filter = today - pd.DateOffset(years=1)
    elif period_upper == "3Y":
        start_filter = today - pd.DateOffset(years=3)
    elif period_upper == "5Y":
        start_filter = today - pd.DateOffset(years=5)
    elif period_upper == "10Y":
        start_filter = today - pd.DateOffset(years=10)
    elif period_upper == "MAX":
        start_filter = pd.Timestamp("1990-01-01")
    else:
        start_filter = today - pd.DateOffset(years=1)

    sliced = df_pts[df_pts["dt"] >= start_filter].copy()
    if sliced.empty:
        sliced = df_pts.tail(30).copy()

    current_val = float(sliced.iloc[-1]["value"])
    current_dt = str(sliced.iloc[-1]["observation_date"])
    period_avg = float(sliced["value"].mean())
    period_min = float(sliced["value"].min())
    period_max = float(sliced["value"].max())

    change_1m: float | None = None
    change_1y: float | None = None
    change_1m = _calendar_change(
        df_pts, "value", pd.Timestamp(current_dt), pd.DateOffset(months=1)
    )
    change_1y = _calendar_change(
        df_pts, "value", pd.Timestamp(current_dt), pd.DateOffset(years=1)
    )
    change_1m = round(change_1m, 2) if change_1m is not None else None
    change_1y = round(change_1y, 2) if change_1y is not None else None

    if current_val < 15.0:
        reg_lbl = "Complaisance (<15)"
        reg_col = "#10B981"
    elif current_val <= 20.0:
        reg_lbl = "Volatilité Normale (15-20)"
        reg_col = "#3B82F6"
    elif current_val <= 30.0:
        reg_lbl = "Tension / Nervosité (20-30)"
        reg_col = "#F59E0B"
    else:
        reg_lbl = "Panique / Stress Extrême (>30)"
        reg_col = "#EF4444"

    step = max(1, len(sliced) // 1000)
    sampled = sliced.iloc[::step]
    if str(sampled.iloc[-1]["observation_date"]) != str(sliced.iloc[-1]["observation_date"]):
        sampled = pd.concat([sampled, sliced.iloc[[-1]]])

    timeseries = [
        VixTimeseriesPoint(
            date=str(row["observation_date"]),
            value=round(float(row["value"]), 2),
        )
        for _, row in sampled.iterrows()
    ]

    return VixHistoryResponse(
        current_value=round(current_val, 2),
        current_date=current_dt,
        period=period_upper,
        period_avg=round(period_avg, 2),
        period_min=round(period_min, 2),
        period_max=round(period_max, 2),
        change_1m=change_1m,
        change_1y=change_1y,
        regime_label=reg_lbl,
        regime_color=reg_col,
        observations_count=len(sliced),
        timeseries=timeseries,
    )


def _calendar_change(
    observations: pd.DataFrame,
    value_column: str,
    current_date: pd.Timestamp,
    offset: pd.DateOffset,
) -> float | None:
    """Return the change versus the latest observation available before a calendar date."""
    prior = observations[observations["dt"] <= current_date - offset]
    if prior.empty:
        return None
    return float(observations.iloc[-1][value_column]) - float(prior.iloc[-1][value_column])


def get_fear_and_greed_service(
    period: str = "1Y", data_store: Any = None
) -> FearAndGreedResponse:
    """Retrieve CNN-style Fear & Greed Index with historical series and multi-horizon averages."""
    import json
    import urllib.request

    period_upper = period.strip().upper()
    today = pd.Timestamp.now().normalize()

    if period_upper in {"1M", "3M", "6M", "1Y"}:
        cnn_start = (today - pd.DateOffset(years=1)).strftime("%Y-%m-%d")
    else:
        cnn_start = "2021-01-01"

    url = f"https://production.dataviz.cnn.io/index/fearandgreed/graphdata/{cnn_start}"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.cnn.com/markets/fear-and-greed",
    }

    cnn_data = None
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=8) as resp:
            cnn_data = json.loads(resp.read().decode("utf-8"))
    except Exception as err:
        logger.warning("CNN Fear and Greed API request failed: %s", err)

    if cnn_data and "fear_and_greed" in cnn_data:
        fg_meta = cnn_data.get("fear_and_greed", {})
        raw_score = float(fg_meta.get("score", 50.0))
        raw_rating = str(fg_meta.get("rating", "neutral")).lower().replace(" ", "_")
        prev_close = float(fg_meta.get("previous_close", raw_score))
        prev_1w = float(fg_meta.get("previous_1_week", raw_score))
        prev_1m = float(fg_meta.get("previous_1_month", raw_score))
        prev_1y = (
            float(fg_meta.get("previous_1_year", raw_score))
            if fg_meta.get("previous_1_year") is not None
            else None
        )
        updated_at = str(fg_meta.get("timestamp", str(today.date())))

        raw_hist = cnn_data.get("fear_and_greed_historical", {}).get("data", [])
        hist_points: list[FearAndGreedHistoricalPoint] = []

        if period_upper == "1M":
            cutoff_ms = (today - pd.DateOffset(months=1)).timestamp() * 1000.0
        elif period_upper == "3M":
            cutoff_ms = (today - pd.DateOffset(months=3)).timestamp() * 1000.0
        elif period_upper == "6M":
            cutoff_ms = (today - pd.DateOffset(months=6)).timestamp() * 1000.0
        elif period_upper == "1Y":
            cutoff_ms = (today - pd.DateOffset(years=1)).timestamp() * 1000.0
        elif period_upper == "3Y":
            cutoff_ms = (today - pd.DateOffset(years=3)).timestamp() * 1000.0
        else:
            cutoff_ms = 0.0

        for pt in raw_hist:
            x_ms = float(pt.get("x", 0))
            if x_ms >= cutoff_ms:
                dt_str = pd.to_datetime(x_ms, unit="ms", utc=True).strftime("%Y-%m-%d")
                sc = float(pt.get("y", 50.0))
                rt = str(pt.get("rating", "neutral")).lower().replace(" ", "_")
                hist_points.append(
                    FearAndGreedHistoricalPoint(
                        date=dt_str,
                        score=round(sc, 1),
                        rating=rt,
                    )
                )

        if len(raw_hist) >= 5:
            last_7d_scores = [float(p.get("y", 50.0)) for p in raw_hist[-5:]]
            avg_7d = round(float(np.mean(last_7d_scores)), 1)
        else:
            avg_7d = round(prev_1w, 1)

        if len(raw_hist) >= 21:
            last_30d_scores = [float(p.get("y", 50.0)) for p in raw_hist[-21:]]
            avg_30d = round(float(np.mean(last_30d_scores)), 1)
        else:
            avg_30d = round(prev_1m, 1)

        pillar_labels = [
            (
                "market_momentum_sp500",
                "Momentum S&P 500 (vs 125j)",
                "Écart du S&P 500 par rapport à sa moyenne mobile à 125 séances.",
            ),
            (
                "stock_price_strength",
                "Force des Prix (52W Highs/Lows)",
                "Nombre d'actions sur leurs plus hauts vs plus bas de 52 semaines.",
            ),
            (
                "stock_price_breadth",
                "Largeur du Marché (McClellan)",
                "Volume cumulé des actions en hausse vs en baisse (NYSE).",
            ),
            (
                "put_call_options",
                "Ratio Put / Call CBOE",
                "Volume d'options de couverture Put vs options d'achat Call.",
            ),
            (
                "market_volatility_vix",
                "Volatilité du Marché (VIX vs 50j)",
                "Indice de volatilité VIX comparé à sa moyenne mobile 50 jours.",
            ),
            (
                "junk_bond_demand",
                "Demande Obligations Junk (HY)",
                "Écart de rendement (spread OAS) entre crédit High Yield et Investment Grade.",
            ),
            (
                "safe_haven_demand",
                "Demande Valeurs Refuges",
                "Surperformance relative des actions vs obligations du Trésor US sur 20 jours.",
            ),
        ]

        components: list[FearAndGreedComponent] = []
        for key, name, desc in pillar_labels:
            p_data = cnn_data.get(key, {})
            if p_data:
                sc = float(p_data.get("score", 50.0))
                rt = str(p_data.get("rating", "neutral")).lower().replace(" ", "_")
                components.append(
                    FearAndGreedComponent(
                        name=name,
                        score=round(sc, 1),
                        rating=rt,
                        description=desc,
                    )
                )

    else:
        return FearAndGreedResponse(
            current_rating="unavailable",
            current_rating_label="Données indisponibles",
            rating_color="#94A3B8",
            period=period_upper,
            observations_count=0,
            data_status="unavailable",
            unavailability_reason="La source CNN Fear & Greed ne répond pas.",
        )

    if raw_score <= 25:
        lbl = "Extreme Fear"
        col = "#EF4444"
    elif raw_score <= 45:
        lbl = "Fear"
        col = "#F97316"
    elif raw_score <= 55:
        lbl = "Neutral"
        col = "#EAB308"
    elif raw_score <= 75:
        lbl = "Greed"
        col = "#84CC16"
    else:
        lbl = "Extreme Greed"
        col = "#10B981"

    return FearAndGreedResponse(
        current_score=round(raw_score, 1),
        current_rating=raw_rating,
        current_rating_label=lbl,
        rating_color=col,
        previous_close=round(prev_close, 1),
        avg_7d=round(avg_7d, 1),
        avg_30d=round(avg_30d, 1),
        previous_1_year=prev_1y,
        updated_at=updated_at,
        period=period_upper,
        observations_count=len(hist_points),
        components=components,
        history=hist_points,
    )


def get_yield_curve_history_service(
    period: str = "1Y", data_store: Any = None
) -> YieldCurveHistoryResponse:
    """Retrieve historical yield curve spreads (10Y-2Y, 10Y-3M) and inversion metrics."""
    from portfolio_engine.data.store import get_default_datastore

    store = data_store or get_default_datastore()
    series_ids = ["T10Y2Y", "T10Y3M", "DGS10", "DGS2"]

    dfs: dict[str, pd.DataFrame] = {}
    for sid in series_ids:
        try:
            df = store.get_macro_series(sid)
            if not df.empty and "value" in df.columns:
                df = df.dropna(subset=["value"])
                df["dt"] = pd.to_datetime(df["observation_date"])
                dfs[sid] = df[["dt", "value"]].rename(columns={"value": sid})
        except Exception:
            pass

    if "T10Y2Y" not in dfs or dfs["T10Y2Y"].empty:
        return YieldCurveHistoryResponse(
            period=period.strip().upper(),
            status_label="Données indisponibles",
            status_color="#94A3B8",
            banking_impact_label="Indisponible",
            banking_impact_color="#94A3B8",
            observations_count=0,
            timeseries=[],
            data_status="unavailable",
            unavailability_reason="Aucune observation réelle de l'écart 10 ans - 2 ans n'est disponible.",
        )

    merged = dfs["T10Y2Y"]
    for sid in ["T10Y3M", "DGS10", "DGS2"]:
        if sid in dfs and not dfs[sid].empty:
            merged = pd.merge(merged, dfs[sid], on="dt", how="outer")

    merged = merged.sort_values("dt").reset_index(drop=True)
    merged["date_str"] = merged["dt"].dt.strftime("%Y-%m-%d")

    today = pd.Timestamp.now().normalize()
    period_upper = period.strip().upper()
    if period_upper == "1M":
        start_filter = today - pd.DateOffset(months=1)
    elif period_upper == "6M":
        start_filter = today - pd.DateOffset(months=6)
    elif period_upper == "1Y":
        start_filter = today - pd.DateOffset(years=1)
    elif period_upper == "3Y":
        start_filter = today - pd.DateOffset(years=3)
    elif period_upper == "5Y":
        start_filter = today - pd.DateOffset(years=5)
    elif period_upper == "10Y":
        start_filter = today - pd.DateOffset(years=10)
    elif period_upper == "MAX":
        start_filter = pd.Timestamp("1960-01-01")
    else:
        start_filter = today - pd.DateOffset(years=1)

    sliced = merged[merged["dt"] >= start_filter].copy()
    if sliced.empty:
        sliced = merged.tail(30).copy()

    sliced = sliced.ffill()

    latest_t10 = sliced.dropna(subset=["T10Y2Y"])
    if not latest_t10.empty:
        last_row = latest_t10.iloc[-1]
        current_t10y2y = float(last_row["T10Y2Y"])
        current_dt = str(last_row["date_str"])
    else:
        current_t10y2y = 0.0
        current_dt = str(today.date())

    current_t10y3m = (
        float(sliced["T10Y3M"].dropna().iloc[-1])
        if "T10Y3M" in sliced.columns and not sliced["T10Y3M"].dropna().empty
        else None
    )
    current_dgs10 = (
        float(sliced["DGS10"].dropna().iloc[-1])
        if "DGS10" in sliced.columns and not sliced["DGS10"].dropna().empty
        else None
    )
    current_dgs2 = (
        float(sliced["DGS2"].dropna().iloc[-1])
        if "DGS2" in sliced.columns and not sliced["DGS2"].dropna().empty
        else None
    )

    is_inv = current_t10y2y < 0.0
    if is_inv:
        status_lbl = "Courbe Inversée (Alerte Récession)"
        status_col = "#EF4444"
        bank_lbl = "Défavorable (Compression Marges NIM)"
        bank_col = "#EF4444"
    elif current_t10y2y <= 0.40:
        status_lbl = "Courbe Plate (Ralentissement / Transition)"
        status_col = "#F59E0B"
        bank_lbl = "Neutre / Sous Pression"
        bank_col = "#F59E0B"
    else:
        status_lbl = "Courbe Pentifiée (Expansion Normale)"
        status_col = "#10B981"
        bank_lbl = "Favorable (Marges d'Intermédiation Supérieures)"
        bank_col = "#10B981"

    t10_valid = sliced["T10Y2Y"].dropna()
    period_avg = float(t10_valid.mean()) if not t10_valid.empty else current_t10y2y
    period_min = float(t10_valid.min()) if not t10_valid.empty else current_t10y2y
    period_max = float(t10_valid.max()) if not t10_valid.empty else current_t10y2y

    all_t10 = merged.dropna(subset=["T10Y2Y"])
    change_1m: float | None = None
    change_1y: float | None = None
    change_1m = _calendar_change(
        all_t10, "T10Y2Y", pd.Timestamp(current_dt), pd.DateOffset(months=1)
    )
    change_1y = _calendar_change(
        all_t10, "T10Y2Y", pd.Timestamp(current_dt), pd.DateOffset(years=1)
    )
    change_1m = round(change_1m, 2) if change_1m is not None else None
    change_1y = round(change_1y, 2) if change_1y is not None else None

    step = max(1, len(sliced) // 1000)
    sampled = sliced.iloc[::step]
    if not sampled.empty and str(sampled.iloc[-1]["date_str"]) != str(sliced.iloc[-1]["date_str"]):
        sampled = pd.concat([sampled, sliced.iloc[[-1]]])

    timeseries = [
        YieldCurvePoint(
            date=str(row["date_str"]),
            t10y2y=round(float(row["T10Y2Y"]), 2) if pd.notna(row.get("T10Y2Y")) else None,
            t10y3m=round(float(row["T10Y3M"]), 2) if pd.notna(row.get("T10Y3M")) else None,
            dgs10=round(float(row["DGS10"]), 2) if pd.notna(row.get("DGS10")) else None,
            dgs2=round(float(row["DGS2"]), 2) if pd.notna(row.get("DGS2")) else None,
        )
        for _, row in sampled.iterrows()
    ]

    return YieldCurveHistoryResponse(
        period=period_upper,
        current_date=current_dt,
        current_t10y2y=round(current_t10y2y, 2),
        current_t10y3m=round(current_t10y3m, 2) if current_t10y3m is not None else None,
        current_dgs10=round(current_dgs10, 2) if current_dgs10 is not None else None,
        current_dgs2=round(current_dgs2, 2) if current_dgs2 is not None else None,
        is_inverted=is_inv,
        status_label=status_lbl,
        status_color=status_col,
        banking_impact_label=bank_lbl,
        banking_impact_color=bank_col,
        period_avg_t10y2y=round(period_avg, 2),
        period_min_t10y2y=round(period_min, 2),
        period_max_t10y2y=round(period_max, 2),
        change_1m=change_1m,
        change_1y=change_1y,
        observations_count=len(sliced),
        timeseries=timeseries,
    )


def get_monetary_policy_history_service(
    period: str = "1Y", data_store: Any = None
) -> MonetaryPolicyHistoryResponse:
    """Retrieve historical central bank rate (FEDFUNDS), real yield (DFII10), and policy stance."""
    from portfolio_engine.data.store import get_default_datastore

    store = data_store or get_default_datastore()
    series_ids = ["FEDFUNDS", "DFII10", "DGS10"]

    dfs: dict[str, pd.DataFrame] = {}
    for sid in series_ids:
        try:
            df = store.get_macro_series(sid)
            if not df.empty and "value" in df.columns:
                df = df.dropna(subset=["value"])
                df["dt"] = pd.to_datetime(df["observation_date"])
                dfs[sid] = df[["dt", "value"]].rename(columns={"value": sid})
        except Exception:
            pass

    if "FEDFUNDS" not in dfs or dfs["FEDFUNDS"].empty:
        return MonetaryPolicyHistoryResponse(
            period=period.strip().upper(),
            policy_stance_label="Données indisponibles",
            policy_stance_color="#94A3B8",
            observations_count=0,
            timeseries=[],
            data_status="unavailable",
            unavailability_reason="Aucune observation réelle du taux des Fed Funds n'est disponible.",
        )

    merged = dfs["FEDFUNDS"]
    for sid in ["DFII10", "DGS10"]:
        if sid in dfs and not dfs[sid].empty:
            merged = pd.merge(merged, dfs[sid], on="dt", how="outer")

    merged = merged.sort_values("dt").reset_index(drop=True)
    merged["date_str"] = merged["dt"].dt.strftime("%Y-%m-%d")

    today = pd.Timestamp.now().normalize()
    period_upper = period.strip().upper()
    if period_upper == "1M":
        start_filter = today - pd.DateOffset(months=1)
    elif period_upper == "6M":
        start_filter = today - pd.DateOffset(months=6)
    elif period_upper == "1Y":
        start_filter = today - pd.DateOffset(years=1)
    elif period_upper == "3Y":
        start_filter = today - pd.DateOffset(years=3)
    elif period_upper == "5Y":
        start_filter = today - pd.DateOffset(years=5)
    elif period_upper == "10Y":
        start_filter = today - pd.DateOffset(years=10)
    elif period_upper == "MAX":
        start_filter = pd.Timestamp("1960-01-01")
    else:
        start_filter = today - pd.DateOffset(years=1)

    sliced = merged[merged["dt"] >= start_filter].copy()
    if sliced.empty:
        sliced = merged.tail(30).copy()

    sliced = sliced.ffill()

    fed_valid = sliced.dropna(subset=["FEDFUNDS"])
    if not fed_valid.empty:
        last_row = fed_valid.iloc[-1]
        current_fed = float(last_row["FEDFUNDS"])
        current_dt = str(last_row["date_str"])
    else:
        raise RuntimeError("FEDFUNDS est absent après validation de la série.")

    current_real = (
        float(sliced["DFII10"].dropna().iloc[-1])
        if "DFII10" in sliced.columns and not sliced["DFII10"].dropna().empty
        else None
    )
    current_dgs10 = (
        float(sliced["DGS10"].dropna().iloc[-1])
        if "DGS10" in sliced.columns and not sliced["DGS10"].dropna().empty
        else None
    )

    if current_real is None:
        stance_lbl = "Indisponible (taux réel 10 ans absent)"
        stance_col = "#94A3B8"
    elif current_real > 1.75:
        stance_lbl = "Fortement Restrictive (Coût Élevé du Capital)"
        stance_col = "#EF4444"
    elif current_real >= 0.75:
        stance_lbl = "Modérément Restrictive (Désinflation)"
        stance_col = "#F59E0B"
    elif current_real >= 0.0:
        stance_lbl = "Neutre (Taux d'Équilibre Neutre R*)"
        stance_col = "#3B82F6"
    else:
        stance_lbl = "Accommodante / Stimulative (Taux Réels Négatifs)"
        stance_col = "#10B981"

    ff_vals = sliced["FEDFUNDS"].dropna()
    period_avg = float(ff_vals.mean()) if not ff_vals.empty else current_fed
    period_min = float(ff_vals.min()) if not ff_vals.empty else current_fed
    period_max = float(ff_vals.max()) if not ff_vals.empty else current_fed

    all_ff = merged.dropna(subset=["FEDFUNDS"])
    change_1m: float | None = None
    change_1y: float | None = None
    change_1m = _calendar_change(
        all_ff, "FEDFUNDS", pd.Timestamp(current_dt), pd.DateOffset(months=1)
    )
    change_1y = _calendar_change(
        all_ff, "FEDFUNDS", pd.Timestamp(current_dt), pd.DateOffset(years=1)
    )
    change_1m = round(change_1m, 2) if change_1m is not None else None
    change_1y = round(change_1y, 2) if change_1y is not None else None

    step = max(1, len(sliced) // 1000)
    sampled = sliced.iloc[::step]
    if not sampled.empty and str(sampled.iloc[-1]["date_str"]) != str(sliced.iloc[-1]["date_str"]):
        sampled = pd.concat([sampled, sliced.iloc[[-1]]])

    timeseries_mp = [
        MonetaryPolicyPoint(
            date=str(row["date_str"]),
            fedfunds=round(float(row["FEDFUNDS"]), 2) if pd.notna(row.get("FEDFUNDS")) else None,
            real_rate_10y=round(float(row["DFII10"]), 2) if pd.notna(row.get("DFII10")) else None,
            dgs10=round(float(row["DGS10"]), 2) if pd.notna(row.get("DGS10")) else None,
        )
        for _, row in sampled.iterrows()
    ]

    return MonetaryPolicyHistoryResponse(
        period=period_upper,
        current_date=current_dt,
        current_fedfunds=round(current_fed, 2),
        current_real_rate_10y=round(current_real, 2) if current_real is not None else None,
        current_dgs10=round(current_dgs10, 2) if current_dgs10 is not None else None,
        policy_stance_label=stance_lbl,
        policy_stance_color=stance_col,
        period_avg_fedfunds=round(period_avg, 2),
        period_min_fedfunds=round(period_min, 2),
        period_max_fedfunds=round(period_max, 2),
        change_1m=change_1m,
        change_1y=change_1y,
        observations_count=len(sliced),
        timeseries=timeseries_mp,
    )


def _candidate_record_to_dto(c: CandidateRecord) -> CandidateDto:
    return CandidateDto(
        candidate_id=c.candidate_id,
        name=c.name,
        method=c.method,
        parameters=c.parameters,
        train_metrics=c.train_metrics,
        val_metrics=c.val_metrics,
        oos_metrics=c.oos_metrics,
        holdout_metrics=c.holdout_metrics,
        is_pareto=c.is_pareto,
        pareto_rank=c.pareto_rank,
        status=c.status,
    )


def _experiment_record_to_response(exp: ExperimentRecord) -> TournamentResponse:
    return TournamentResponse(
        experiment_id=exp.experiment_id,
        name=exp.name,
        created_at=exp.created_at.isoformat(),
        universe=exp.universe,
        benchmark=exp.benchmark,
        train_start=exp.train_start,
        train_end=exp.train_end,
        val_start=exp.val_start,
        val_end=exp.val_end,
        oos_start=exp.oos_start,
        oos_end=exp.oos_end,
        holdout_start=exp.holdout_start,
        holdout_end=exp.holdout_end,
        holdout_revealed=exp.holdout_revealed,
        candidates=[_candidate_record_to_dto(c) for c in exp.candidates],
    )


def run_tournament_service(request: TournamentRequest) -> TournamentResponse:
    """Run research tournament candidate evaluation and Pareto ranking."""
    unique_tickers = list(dict.fromkeys(request.universe))
    if len(unique_tickers) < 2:
        raise ValueError("Tournament universe requires at least 2 distinct tickers")

    all_tickers = list(unique_tickers)
    if request.benchmark and request.benchmark not in all_tickers:
        all_tickers.append(request.benchmark)

    end_date = (
        request.holdout_end or request.oos_end or request.val_end or request.train_end
    )
    market_prices, total_return_prices = load_aligned_market_and_total_return_prices(
        all_tickers, request.train_start, end_date
    )

    cfg = TournamentConfig(
        universe=unique_tickers,
        benchmark=request.benchmark,
        train_start=request.train_start,
        train_end=request.train_end,
        val_start=request.val_start,
        val_end=request.val_end,
        oos_start=request.oos_start,
        oos_end=request.oos_end,
        holdout_start=request.holdout_start,
        holdout_end=request.holdout_end,
        initial_cash=request.initial_cash,
        rebalance_frequency=request.rebalance_frequency,
        transaction_cost_rate=request.transaction_cost_bps / 10_000.0,
        slippage_rate=request.slippage_bps / 10_000.0,
        risk_free_rate=request.risk_free_rate,
        min_weight=request.min_weight,
        max_weight=request.max_weight,
        baseline_weights=request.baseline_weights,
    )

    tournament = ResearchTournament(cfg)
    exp_record = tournament.run_tournament(
        market_prices[unique_tickers],
        total_return_prices=total_return_prices[unique_tickers],
    )
    return _experiment_record_to_response(exp_record)


def reveal_holdout_service(request: RevealHoldoutRequest) -> TournamentResponse:
    """Reveal and evaluate quarantined holdout performance for an experiment."""
    registry = ExperimentRegistry()
    exp = registry.get_experiment(request.experiment_id)
    if exp is None:
        raise ValueError(f"Experiment {request.experiment_id} not found")

    if not exp.holdout_start or not exp.holdout_end:
        raise ValueError("Experiment does not have a holdout period defined")

    market_prices, total_return_prices = load_aligned_market_and_total_return_prices(
        exp.universe, exp.holdout_start, exp.holdout_end
    )

    cfg = TournamentConfig(
        universe=exp.universe,
        benchmark=exp.benchmark,
        train_start=exp.train_start,
        train_end=exp.train_end,
        holdout_start=exp.holdout_start,
        holdout_end=exp.holdout_end,
    )
    tournament = ResearchTournament(cfg, registry=registry)
    updated_exp = tournament.reveal_holdout(
        exp.experiment_id,
        market_prices[exp.universe],
        total_return_prices=total_return_prices[exp.universe],
    )
    return _experiment_record_to_response(updated_exp)


def list_experiments_service(limit: int = 50) -> list[TournamentResponse]:
    """List recent research experiments."""
    registry = ExperimentRegistry()
    exps = registry.list_experiments(limit=limit)
    return [_experiment_record_to_response(e) for e in exps]


def get_experiment_service(experiment_id: str) -> TournamentResponse:
    """Get single experiment by ID."""
    registry = ExperimentRegistry()
    exp = registry.get_experiment(experiment_id)
    if exp is None:
        raise ValueError(f"Experiment {experiment_id} not found")
    return _experiment_record_to_response(exp)


def _hub_metadata(
    isin: str | None,
    geo_region: str,
    sector_type: str,
    exchange: str,
) -> dict[str, Any]:
    return {
        "isin": isin,
        "geo_region": geo_region,
        "sector_type": sector_type,
        "currency": "USD",
        "exchange": exchange,
    }


ASSET_METADATA_REGISTRY: dict[str, dict[str, Any]] = {
    "SPY": _hub_metadata(
        "US78462F1030", "États-Unis", "Actions US Large Cap", "NYSE Arca"
    ),
    "QQQ": _hub_metadata("US46090E1038", "États-Unis", "Actions US Tech", "NASDAQ"),
    "IWM": _hub_metadata(
        "US4642876555", "États-Unis", "Actions US Small Cap", "NYSE Arca"
    ),
    "VTI": _hub_metadata(
        "US9229087690", "États-Unis", "Actions US Large/Mid/Small", "NYSE Arca"
    ),
    "VGK": _hub_metadata("US9220428745", "Europe", "Actions Europe", "NYSE Arca"),
    "EEM": _hub_metadata(
        "US4642872349", "Marchés Émergents", "Actions Émergentes", "NYSE Arca"
    ),
    "TLT": _hub_metadata(
        "US4642874329", "États-Unis", "Obligations US Long Terme", "NASDAQ"
    ),
    "IEF": _hub_metadata(
        "US4642874402", "États-Unis", "Obligations US Moyen Terme", "NASDAQ"
    ),
    "SHY": _hub_metadata(
        "US4642874576", "États-Unis", "Obligations US Court Terme", "NASDAQ"
    ),
    "AGG": _hub_metadata(
        "US4642872265", "États-Unis", "Obligations US Globales", "NYSE Arca"
    ),
    "BND": _hub_metadata(
        "US9219378356", "États-Unis", "Obligations Marché Total", "NASDAQ"
    ),
    "TIP": _hub_metadata(
        "US4642871762", "États-Unis", "Obligations US Inflation", "NYSE Arca"
    ),
    "LQD": _hub_metadata(
        "US4642872422", "États-Unis", "Obligations Crédit IG", "NYSE Arca"
    ),
    "HYG": _hub_metadata(
        "US4642885135", "États-Unis", "Obligations Haut Rendement", "NYSE Arca"
    ),
    "GLD": _hub_metadata(
        "US78463V1070", "Global", "Matières Premières (Or)", "NYSE Arca"
    ),
    "DBC": _hub_metadata(
        "US46142X1063", "Global", "Matières Premières Diversifiées", "NYSE Arca"
    ),
    "VNQ": _hub_metadata(
        "US9229085538", "États-Unis", "Immobilier US (REITs)", "NYSE Arca"
    ),
    "AAPL": _hub_metadata(
        "US0378331005", "États-Unis", "Tech / Matériel & Services", "NASDAQ"
    ),
    "MSFT": _hub_metadata(
        "US5949181045", "États-Unis", "Tech / Logiciel & Cloud", "NASDAQ"
    ),
    "NVDA": _hub_metadata(
        "US67066G1040", "États-Unis", "Tech / Semiconducteurs", "NASDAQ"
    ),
    "AMZN": _hub_metadata(
        "US0231351067", "États-Unis", "Consommation / Cloud", "NASDAQ"
    ),
    "GOOGL": _hub_metadata(
        "US02079K3059", "États-Unis", "Tech / Médias Numériques", "NASDAQ"
    ),
    "META": _hub_metadata(
        "US30303M1027", "États-Unis", "Tech / Réseaux Sociaux", "NASDAQ"
    ),
    "BRK-B": _hub_metadata("US0846707026", "États-Unis", "Finance / Assurance", "NYSE"),
    "BTC-USD": _hub_metadata(None, "Global", "Crypto-actifs", "CCXT / Crypto"),
    "ETH-USD": _hub_metadata(None, "Global", "Crypto-actifs", "CCXT / Crypto"),
}


def list_hub_assets_service(data_store: Any | None = None) -> list[HubAssetItem]:
    """Retrieve all instruments in database enriched with recent price and 1Y return."""
    from portfolio_engine.data.store import get_default_datastore

    store = data_store or get_default_datastore()

    # 1. Seed initial instruments only when instruments table is completely empty
    existing_symbols_rows = store._conn.execute(
        "SELECT symbol FROM instruments"
    ).fetchall()
    if not existing_symbols_rows:
        from portfolio_engine.data.factset_store import FACTSET_SYMBOLS

        records_to_insert = []
        for item in ASSET_DATABASE:
            sym = item.ticker.upper()
            if sym in FACTSET_SYMBOLS:
                continue
            meta = ASSET_METADATA_REGISTRY.get(sym, {})
            records_to_insert.append(
                InstrumentRecord(
                    symbol=sym,
                    name=item.name,
                    asset_class="equity" if "Actions" in item.asset_class else "etf",
                    currency=meta.get("currency", "USD"),
                    exchange=meta.get("exchange", "UNKNOWN"),
                    isin=meta.get("isin"),
                )
            )
        if records_to_insert:
            store.insert_instruments(records_to_insert)

    # 2. Query all instruments and their bar statistics
    query = """
        SELECT
            i.symbol,
            i.name,
            i.asset_class,
            i.currency,
            i.exchange,
            i.isin,
            COUNT(b.timestamp) AS bar_count,
            MIN(b.timestamp) AS min_ts,
            MAX(b.timestamp) AS max_ts
        FROM instruments i
        LEFT JOIN market_bars b ON UPPER(i.symbol) = UPPER(b.symbol)
        GROUP BY i.symbol, i.name, i.asset_class, i.currency, i.exchange, i.isin
        ORDER BY i.symbol ASC
    """
    rows = store._conn.execute(query).fetchall()

    results: list[HubAssetItem] = []
    for r in rows:
        sym, name, a_class, curr, exch, isin_val, count, min_ts, max_ts = r
        sym_str = str(sym).upper()
        meta = ASSET_METADATA_REGISTRY.get(sym_str, {})

        current_price: float | None = None
        return_1y: float | None = None
        last_date_str: str | None = None

        if count and count > 0 and max_ts:
            last_date_str = str(pd.to_datetime(max_ts).date())
            # Fetch last bar
            price_row = store._conn.execute(
                """
                SELECT close
                FROM market_bars
                WHERE UPPER(symbol) = ?
                ORDER BY timestamp DESC
                LIMIT 1
                """,
                [sym_str],
            ).fetchone()
            if price_row and price_row[0] is not None:
                current_price = round(float(price_row[0]), 2)

            # 1Y return (comparing latest close with close ~252 rows ago)
            bars_for_perf = store._conn.execute(
                """
                SELECT close
                FROM market_bars
                WHERE UPPER(symbol) = ?
                ORDER BY timestamp DESC
                LIMIT 260
                """,
                [sym_str],
            ).fetchall()
            if bars_for_perf and len(bars_for_perf) >= 2:
                latest_p = float(bars_for_perf[0][0])
                idx = min(len(bars_for_perf) - 1, 251)
                past_p = float(bars_for_perf[idx][0])
                if past_p > 0:
                    return_1y = round(((latest_p - past_p) / past_p) * 100.0, 2)

        geo_val = meta.get("geo_region")
        if not geo_val:
            if any(suf in sym_str for suf in [".PA", ".DE", ".L", ".AS", ".MI", ".MC"]):
                geo_val = "Europe"
            else:
                geo_val = "États-Unis"

        results.append(
            HubAssetItem(
                symbol=sym_str,
                name=name or _get_asset_name(sym_str),
                isin=isin_val or meta.get("isin"),
                current_price=current_price,
                return_1y=return_1y,
                currency=curr or meta.get("currency", "USD"),
                geo_region=geo_val,
                sector_type=meta.get("sector_type") or a_class or "Actions",
                asset_class=a_class or "equity",
                exchange=exch or meta.get("exchange", "UNKNOWN"),
                observations=int(count) if count else 0,
                last_date=last_date_str,
            )
        )

    return results


def add_hub_asset_service(
    request: AddHubAssetRequest,
    data_store: Any | None = None,
) -> HubAssetItem:
    """Add and fetch data for a new asset via Ticker or ISIN."""
    import re
    from datetime import timedelta

    from portfolio_engine.data.resolver import InstrumentResolver
    from portfolio_engine.data.store import get_default_datastore

    store = data_store or get_default_datastore()
    raw_id = request.identifier.strip()
    is_isin = bool(re.match(r"^[A-Z]{2}[A-Z0-9]{9}\d$", raw_id.upper()))

    if is_isin:
        clean_isin = raw_id.upper()
        resolver = InstrumentResolver()
        listing = resolver.resolve_isin(
            clean_isin,
            preferred_currency=request.preferred_currency,
            preferred_exchange=request.preferred_exchange,
        )
        symbol = listing.symbol.upper()
        name = listing.name
        asset_class = listing.asset_class
        currency = listing.currency
        exchange = listing.exchange
        isin_val = clean_isin
    else:
        symbol = raw_id.upper()
        name = _get_asset_name(symbol)
        currency = request.preferred_currency or "USD"
        exchange = request.preferred_exchange or "UNKNOWN"
        asset_class = "equity"
        isin_val = None
        try:
            import yfinance as yf  # type: ignore[import-untyped]

            t = yf.Ticker(symbol)
            info = t.info or {}
            name = info.get("longName") or info.get("shortName") or name
            currency = info.get("currency") or currency
            exchange = info.get("exchange") or exchange
            isin_val = info.get("isin")
            if not isin_val or isin_val == "-":
                try:
                    isin_val = getattr(t, "isin", None)
                except Exception:
                    isin_val = None
            if not isin_val or isin_val == "-":
                isin_val = ASSET_METADATA_REGISTRY.get(symbol, {}).get("isin")
            quote_type = (info.get("quoteType") or "").lower()
            if "etf" in quote_type:
                asset_class = "etf"
            elif "crypto" in quote_type:
                asset_class = "crypto"
        except Exception:
            pass

    # Insert instrument record
    store.insert_instruments(
        [
            InstrumentRecord(
                symbol=symbol,
                name=name,
                asset_class=asset_class,
                currency=currency,
                exchange=exchange,
                isin=isin_val,
            )
        ]
    )

    # Ingest 5 years of history
    end_d = datetime.now(UTC).date()
    start_d = end_d - timedelta(days=5 * 365)
    try:
        store.ensure_market_data([symbol], start=start_d, end=end_d)
    except Exception:
        pass

    # Return refreshed item
    all_items = list_hub_assets_service(data_store=store)
    for item in all_items:
        if item.symbol.upper() == symbol.upper():
            return item

    return HubAssetItem(
        symbol=symbol,
        name=name,
        isin=isin_val,
        currency=currency,
        exchange=exchange,
        asset_class=asset_class,
    )


def refresh_hub_asset_service(
    request: RefreshHubAssetRequest | None = None,
    data_store: Any | None = None,
) -> dict[str, Any]:
    """Refresh recent market bars for one or all cached assets."""
    from datetime import timedelta

    from portfolio_engine.data.store import get_default_datastore

    store = data_store or get_default_datastore()
    target_sym = request.symbol.strip().upper() if request and request.symbol else None

    if target_sym:
        symbols = [target_sym]
    else:
        rows = store._conn.execute("SELECT symbol FROM instruments").fetchall()
        symbols = [r[0].upper() for r in rows]

    end_d = datetime.now(UTC).date()
    start_d = end_d - timedelta(days=365 * 5)
    refreshed_count = 0

    for sym in symbols:
        try:
            store.ensure_market_data([sym], start=start_d, end=end_d)
            refreshed_count += 1
        except Exception:
            pass

    return {
        "status": "ok",
        "refreshed_count": refreshed_count,
        "target_symbol": target_sym or "ALL",
    }


def delete_hub_asset_service(
    symbol: str,
    data_store: Any | None = None,
) -> DeleteHubAssetResponse:
    """Delete an instrument and its historical bars from DuckDB."""
    from portfolio_engine.data.store import get_default_datastore

    store = data_store or get_default_datastore()
    clean_sym = symbol.strip().upper()
    success = store.remove_instrument(clean_sym)
    if not success:
        raise ValueError(f"Instrument '{clean_sym}' not found in database.")

    return DeleteHubAssetResponse(
        status="success",
        symbol=clean_sym,
        message=f"Instrument '{clean_sym}' and its market history were deleted.",
    )


def lookup_hub_asset_service(
    query: str,
    data_store: Any | None = None,
) -> AssetLookupResponse:
    """Resolve an asset's full name, ISIN, exchange, and provider by ticker or ISIN."""
    import difflib
    import re

    from portfolio_engine.data.resolver import InstrumentResolver
    from portfolio_engine.data.store import get_default_datastore

    clean = query.strip()
    if not clean:
        return AssetLookupResponse(
            found=False,
            query="",
            message="Veuillez saisir un symbole ticker ou un code ISIN.",
        )

    store = data_store or get_default_datastore()
    is_isin = bool(re.match(r"^[A-Z]{2}[A-Z0-9]{9}\d$", clean.upper()))

    if is_isin:
        clean_isin = clean.upper()
        # 1. Check local DuckDB instruments table
        try:
            row = store._conn.execute(
                "SELECT symbol, name, asset_class, currency, exchange "
                "FROM instruments WHERE UPPER(isin) = ?",
                [clean_isin],
            ).fetchone()
            if row:
                return AssetLookupResponse(
                    found=True,
                    query=clean,
                    symbol=row[0].upper(),
                    name=row[1] or _get_asset_name(row[0]),
                    isin=clean_isin,
                    currency=row[3] or "USD",
                    exchange=row[4] or "UNKNOWN",
                    asset_class=row[2] or "equity",
                    data_source="Yahoo Finance",
                )
        except Exception:
            pass

        # 2. Check local ASSET_METADATA_REGISTRY
        for sym, meta in ASSET_METADATA_REGISTRY.items():
            if meta.get("isin") == clean_isin:
                return AssetLookupResponse(
                    found=True,
                    query=clean,
                    symbol=sym,
                    name=_get_asset_name(sym),
                    isin=clean_isin,
                    currency=meta.get("currency", "USD"),
                    exchange=meta.get("exchange", "UNKNOWN"),
                    asset_class=(
                        "etf"
                        if "Obligations" in meta.get("sector_type", "")
                        or "ETF" in meta.get("sector_type", "")
                        else "equity"
                    ),
                    data_source="Yahoo Finance",
                )

        # 3. Resolve via InstrumentResolver (yfinance Search/ISIN resolution)
        try:
            resolver = InstrumentResolver()
            listing = resolver.resolve_isin(clean_isin)
            return AssetLookupResponse(
                found=True,
                query=clean,
                symbol=listing.symbol.upper(),
                name=listing.name,
                isin=clean_isin,
                currency=listing.currency,
                exchange=listing.exchange,
                asset_class=listing.asset_class,
                data_source="Yahoo Finance",
            )
        except Exception as exc:
            return AssetLookupResponse(
                found=False,
                query=clean,
                message=f"Le code ISIN '{clean_isin}' n'a pas pu être résolu : {exc}",
            )

    # It's a ticker or symbol text
    symbol = clean.upper()

    # 1. Check DuckDB instruments table
    try:
        row = store._conn.execute(
            "SELECT symbol, name, asset_class, currency, exchange, isin "
            "FROM instruments WHERE UPPER(symbol) = ?",
            [symbol],
        ).fetchone()
        if row and row[1]:
            isin_val = row[5] or ASSET_METADATA_REGISTRY.get(symbol, {}).get("isin")
            return AssetLookupResponse(
                found=True,
                query=clean,
                symbol=row[0].upper(),
                name=row[1],
                isin=isin_val,
                currency=row[3] or "USD",
                exchange=row[4] or "UNKNOWN",
                asset_class=row[2] or "equity",
                data_source="Yahoo Finance",
            )
    except Exception:
        pass

    # 2. Check ASSET_METADATA_REGISTRY & ASSET_DATABASE
    if symbol in ASSET_METADATA_REGISTRY:
        meta = ASSET_METADATA_REGISTRY[symbol]
        return AssetLookupResponse(
            found=True,
            query=clean,
            symbol=symbol,
            name=_get_asset_name(symbol),
            isin=meta.get("isin"),
            currency=meta.get("currency", "USD"),
            exchange=meta.get("exchange", "UNKNOWN"),
            asset_class="equity" if meta.get("isin") else "etf",
            data_source="Yahoo Finance",
        )

    # 3. Query yfinance for live info
    try:
        import yfinance as yf

        t = yf.Ticker(symbol)
        info = t.info or {}
        long_name = info.get("longName") or info.get("shortName")
        if long_name:
            curr = info.get("currency", "USD")
            exch = info.get("exchange", "UNKNOWN")
            isin_val = info.get("isin")
            if not isin_val or isin_val == "-":
                try:
                    isin_val = getattr(t, "isin", None)
                except Exception:
                    isin_val = None
            if not isin_val or isin_val == "-":
                isin_val = ASSET_METADATA_REGISTRY.get(symbol, {}).get("isin")
            quote_type = (info.get("quoteType") or "").lower()
            asset_class = (
                "etf"
                if "etf" in quote_type
                else "crypto"
                if "crypto" in quote_type
                else "equity"
            )
            return AssetLookupResponse(
                found=True,
                query=clean,
                symbol=symbol,
                name=str(long_name).strip(),
                isin=isin_val,
                currency=str(curr).upper(),
                exchange=str(exch).upper(),
                asset_class=asset_class,
                data_source="Yahoo Finance",
            )
    except Exception:
        pass

    # 4. If not found, look for typo suggestions (e.g. MFST -> MSFT)
    known_symbols = list(ASSET_METADATA_REGISTRY.keys())
    try:
        db_symbols = [
            r[0].upper()
            for r in store._conn.execute(
                "SELECT symbol FROM instruments"
            ).fetchall()
        ]
        known_symbols = list(dict.fromkeys(known_symbols + db_symbols))
    except Exception:
        pass

    matches = difflib.get_close_matches(symbol, known_symbols, n=1, cutoff=0.55)
    suggestion = matches[0] if matches else None
    suggestion_name = _get_asset_name(suggestion) if suggestion else None

    # Check yfinance Search as well
    if not suggestion:
        try:
            import yfinance as yf

            s = yf.Search(clean)
            quotes = getattr(s, "quotes", [])
            if quotes and isinstance(quotes, list):
                top_q = quotes[0]
                top_sym = (top_q.get("symbol") or "").upper()
                top_name = top_q.get("longname") or top_q.get("shortname")
                if top_sym and top_sym != symbol:
                    suggestion = top_sym
                    suggestion_name = top_name
        except Exception:
            pass

    if suggestion and suggestion_name:
        msg = (
            f"Actif '{symbol}' introuvable. "
            f"Vouliez-vous dire {suggestion} ({suggestion_name}) ?"
        )
    elif suggestion:
        msg = f"Actif '{symbol}' introuvable. Suggestion : {suggestion}."
    else:
        msg = f"Aucun actif boursier trouvé pour '{clean}'."

    return AssetLookupResponse(
        found=False,
        query=clean,
        message=msg,
        suggestion=suggestion,
    )


def compare_hub_assets_service(
    request: AssetComparisonRequest, data_store: Any | None = None
) -> AssetComparisonResponse:
    """Compare multiple financial assets over a selected historical horizon.

    Calculates normalized performance trajectory (base 100), key return and risk
    indicators (CAGR, volatility, Max Drawdown, Sharpe, Calmar), and pairwise
    correlation matrix of daily returns.
    """
    from portfolio_engine.data.store import get_default_datastore

    store = data_store or get_default_datastore()
    symbols = [s.strip().upper() for s in request.symbols if s.strip()]
    symbols = list(dict.fromkeys(symbols))  # deduplicate
    if len(symbols) < 2:
        raise ValueError("Au moins 2 actifs distincts sont nécessaires pour la comparaison.")

    today = pd.Timestamp.now().normalize()
    end_dt = (
        pd.Timestamp(request.end_date).normalize()
        if request.end_date
        else today
    )

    period_str = request.period.upper()
    if request.start_date:
        start_dt = pd.Timestamp(request.start_date).normalize()
    elif period_str == "YTD":
        start_dt = pd.Timestamp(f"{end_dt.year}-01-01")
    elif period_str == "1Y":
        start_dt = end_dt - pd.DateOffset(years=1)
    elif period_str == "2Y":
        start_dt = end_dt - pd.DateOffset(years=2)
    elif period_str == "3Y":
        start_dt = end_dt - pd.DateOffset(years=3)
    elif period_str == "5Y":
        start_dt = end_dt - pd.DateOffset(years=5)
    elif period_str == "10Y":
        start_dt = end_dt - pd.DateOffset(years=10)
    elif period_str == "20Y":
        start_dt = end_dt - pd.DateOffset(years=20)
    elif period_str == "MAX":
        start_dt = pd.Timestamp("1990-01-01")
    else:
        start_dt = end_dt - pd.DateOffset(years=1)

    start_str = start_dt.strftime("%Y-%m-%d")
    end_str = end_dt.strftime("%Y-%m-%d")

    market_prices, tr_prices = store.get_aligned_prices(
        symbols, start=start_str, end=end_str
    )

    if tr_prices.empty or len(tr_prices) < 2:
        raise ValueError(
            f"Données historiques insuffisantes pour comparer ces actifs sur la période {period_str}."
        )

    prices = tr_prices
    effective_start = prices.index[0]
    effective_end = prices.index[-1]
    days_elapsed = (effective_end - effective_start).days
    calendar_years = max(days_elapsed / 365.25, 1.0 / 252.0)

    returns_df = prices.pct_change().dropna()
    corr_df = returns_df.corr()

    items: list[AssetComparisonItem] = []
    for sym in symbols:
        if sym not in prices.columns:
            continue
        series = prices[sym].dropna()
        if len(series) < 2:
            continue
        start_p = float(series.iloc[0])
        end_p = float(series.iloc[-1])
        tot_ret = float(end_p / start_p - 1.0)
        cagr_val = (
            float((end_p / start_p) ** (1.0 / calendar_years) - 1.0)
            if calendar_years >= 0.2
            else tot_ret
        )
        s_rets = series.pct_change().dropna()
        vol_val = (
            float(s_rets.std(ddof=1) * np.sqrt(252.0))
            if len(s_rets) > 1
            else 0.0
        )
        peak = series.cummax()
        dd = series / peak - 1.0
        max_dd = float(dd.min())
        sharpe = (
            float((cagr_val - request.risk_free_rate) / vol_val)
            if vol_val > 0.0
            else 0.0
        )
        calmar = (
            float(cagr_val / abs(max_dd))
            if abs(max_dd) > 0.0001
            else 0.0
        )

        meta = ASSET_METADATA_REGISTRY.get(sym, {})
        name = meta.get("name") or _get_asset_name(sym)
        curr = meta.get("currency") or "USD"

        items.append(
            AssetComparisonItem(
                symbol=sym,
                name=name,
                currency=curr,
                total_return=round(tot_ret, 4),
                cagr=round(cagr_val, 4),
                annual_volatility=round(vol_val, 4),
                max_drawdown=round(max_dd, 4),
                sharpe_ratio=round(sharpe, 2),
                calmar_ratio=round(calmar, 2),
                start_price=round(start_p, 2),
                end_price=round(end_p, 2),
                observations=len(series),
            )
        )

    # Normalized timeseries (base 100 on start date)
    norm_df = prices.divide(prices.iloc[0]).multiply(100.0)
    step = max(1, len(norm_df) // 300)
    sampled_indices = list(range(0, len(norm_df), step))
    if len(norm_df) - 1 not in sampled_indices:
        sampled_indices.append(len(norm_df) - 1)

    timeseries: list[AssetComparisonTimeseriesPoint] = []
    for idx in sampled_indices:
        dt = norm_df.index[idx]
        row_dict = {
            s: round(float(norm_df.loc[dt, s]), 2)
            for s in symbols
            if s in norm_df.columns
        }
        timeseries.append(
            AssetComparisonTimeseriesPoint(
                date=dt.strftime("%Y-%m-%d"),
                normalized_prices=row_dict,
            )
        )

    corr_matrix_values = [
        [
            round(float(corr_df.loc[r, c]), 4)
            if r in corr_df.index and c in corr_df.columns and not np.isnan(corr_df.loc[r, c])
            else 1.0 if r == c else 0.0
            for c in symbols
        ]
        for r in symbols
    ]

    return AssetComparisonResponse(
        symbols=symbols,
        period=period_str,
        start_date=effective_start.strftime("%Y-%m-%d"),
        end_date=effective_end.strftime("%Y-%m-%d"),
        calendar_years=round(calendar_years, 2),
        assets=items,
        timeseries=timeseries,
        correlation_matrix=AssetComparisonCorrelationMatrix(
            symbols=symbols,
            matrix=corr_matrix_values,
        ),
    )


def get_correlation_service(
    request: PortfolioCorrelationRequest, data_store: Any | None = None
) -> PortfolioCorrelationResponse:
    """Compute pairwise correlation matrix and institutional diversification diagnostics for assets.

    Evaluates daily return Pearson correlation matrix, Choueifaty Diversification Ratio (DR),
    volatility reduction percentage, Meucci's effective number of bets (ENB / PCA entropy),
    and extreme pairs (strongest diversifier and redundancy).
    """
    from portfolio_engine.data.store import get_default_datastore

    store = data_store or get_default_datastore()
    symbols = [s.strip().upper() for s in request.symbols if s.strip()]
    symbols = list(dict.fromkeys(symbols))
    if len(symbols) < 2:
        raise ValueError("Au moins 2 actifs distincts sont nécessaires pour calculer les corrélations.")

    all_symbols = list(symbols)
    if request.benchmark:
        bench_sym = request.benchmark.strip().upper()
        if bench_sym not in all_symbols:
            all_symbols.append(bench_sym)

    today = pd.Timestamp.now().normalize()
    end_dt = (
        pd.Timestamp(request.end_date).normalize()
        if request.end_date
        else today
    )

    period_str = request.period.upper()
    if request.start_date:
        start_dt = pd.Timestamp(request.start_date).normalize()
    elif period_str == "YTD":
        start_dt = pd.Timestamp(f"{end_dt.year}-01-01")
    elif period_str == "1Y":
        start_dt = end_dt - pd.DateOffset(years=1)
    elif period_str == "2Y":
        start_dt = end_dt - pd.DateOffset(years=2)
    elif period_str == "3Y":
        start_dt = end_dt - pd.DateOffset(years=3)
    elif period_str == "5Y":
        start_dt = end_dt - pd.DateOffset(years=5)
    elif period_str == "10Y":
        start_dt = end_dt - pd.DateOffset(years=10)
    elif period_str == "20Y":
        start_dt = end_dt - pd.DateOffset(years=20)
    elif period_str == "MAX":
        start_dt = pd.Timestamp("1990-01-01")
    else:
        start_dt = end_dt - pd.DateOffset(years=1)

    start_str = start_dt.strftime("%Y-%m-%d")
    end_str = end_dt.strftime("%Y-%m-%d")

    market_prices, tr_prices = store.get_aligned_prices(
        all_symbols, start=start_str, end=end_str
    )

    if tr_prices.empty or len(tr_prices) < 2:
        raise ValueError(f"Historique de prix insuffisant pour la période {start_str} à {end_str}.")

    # Calculate simple returns on total return prices (dividends/splits included per Quant rules)
    returns_df = tr_prices.pct_change().dropna()
    if returns_df.empty or len(returns_df) < 2:
        raise ValueError("Données de rendements insuffisantes pour calculer les corrélations.")

    # Labels
    labels = {s: _get_asset_name(s) for s in all_symbols}
    if request.benchmark and request.benchmark.upper() in labels:
        labels[request.benchmark.upper()] = f"{labels[request.benchmark.upper()]} (Benchmark)"

    # Portfolio weights for diversification analytics
    if request.weights:
        raw_weights = {s.upper(): float(request.weights[s]) for s in request.weights if s.upper() in symbols}
        tot_w = sum(raw_weights.values()) or 1.0
        norm_weights = {s: raw_weights.get(s, 0.0) / tot_w for s in symbols}
    else:
        eq_w = 1.0 / len(symbols)
        norm_weights = {s: eq_w for s in symbols}

    analytics_dict = compute_portfolio_correlation_analytics(
        returns_df=returns_df,
        weights=norm_weights,
        periods_per_year=PERIODS_PER_YEAR,
        labels=labels,
    )

    min_pair_obj = (
        CorrelationPair(**analytics_dict["min_correlation_pair"])
        if analytics_dict.get("min_correlation_pair")
        else None
    )
    max_pair_obj = (
        CorrelationPair(**analytics_dict["max_correlation_pair"])
        if analytics_dict.get("max_correlation_pair")
        else None
    )

    return PortfolioCorrelationResponse(
        status="SUCCESS",
        start_date=tr_prices.index[0].strftime("%Y-%m-%d"),
        end_date=tr_prices.index[-1].strftime("%Y-%m-%d"),
        observations=len(returns_df),
        symbols=analytics_dict["symbols"],
        matrix=analytics_dict["matrix"],
        labels=analytics_dict["labels"],
        asset_volatilities=analytics_dict["asset_volatilities"],
        portfolio_weights=norm_weights,
        average_correlation=analytics_dict["average_correlation"],
        diversification_ratio=analytics_dict["diversification_ratio"],
        volatility_reduction_pct=analytics_dict["volatility_reduction_pct"],
        effective_number_of_bets=analytics_dict["effective_number_of_bets"],
        min_correlation_pair=min_pair_obj,
        max_correlation_pair=max_pair_obj,
    )


_ECONOMIC_CALENDAR_CACHE: dict[str, tuple[float, EconomicCalendarResponse]] = {}
_ECONOMIC_CALENDAR_CACHE_TTL = 900.0  # 15 minutes

ECONOMIC_INDICATOR_RULES = [
    (
        r"core (?:cpi|inflation rate).*(?:yy|yoy)",
        "Inflation Sous-Jacente Core CPI (US)",
        "inflation",
        "Inflation",
        "%",
        False,
        "Exclut l'alimentation et l'énergie pour isoler la tendance structurelle de l'inflation. Indicateur prioritaire pour calibrer les taux directeurs de la Fed.",
    ),
    (
        r"(?:cpi|inflation rate|consumer price index).*(?:yy|yoy)",
        "Inflation CPI Annuelle (US)",
        "inflation",
        "Inflation",
        "%",
        False,
        "Mesure l'évolution sur un an des prix du panier de consommation américain. Un chiffre inférieur aux prévisions favorise l'assouplissement de la Fed et soutient les marchés d'actions.",
    ),
    (
        r"core (?:cpi|inflation rate).*(?:mm|mom)",
        "Core CPI Mensuel (US)",
        "inflation",
        "Inflation",
        "%",
        False,
        "Variation mensuelle de l'inflation sous-jacente américaine hors postes volatils (énergie et alimentation).",
    ),
    (
        r"(?:cpi|inflation rate).*(?:mm|mom)",
        "Inflation CPI Mensuelle (US)",
        "inflation",
        "Inflation",
        "%",
        False,
        "Mesure la dynamique séquentielle des prix d'un mois sur l'autre aux États-Unis. Permet de détecter les retournements d'inflation à très court terme.",
    ),
    (
        r"(?:hicp|harmonised inflation rate).*(?:yy|yoy)",
        "Inflation Harmonisée IPCH (Zone Euro)",
        "inflation",
        "Inflation",
        "%",
        False,
        "Indice des prix à la consommation harmonisé publié par Eurostat. Détermine directement la politique de taux d'intérêt de la Banque Centrale Européenne (BCE).",
    ),
    (
        r"(?:producer price index|ppi).*(?:yy|yoy)",
        "Prix à la Production PPI Annuel (US)",
        "inflation",
        "Inflation",
        "%",
        False,
        "Mesure les prix de vente en sortie d'usine. Constitue un indicateur avancé majeur des pressions sur les marges des entreprises et de l'inflation finale au détail.",
    ),
    (
        r"(?:producer price index|ppi).*(?:mm|mom)",
        "Prix à la Production PPI Mensuel (US)",
        "inflation",
        "Inflation",
        "%",
        False,
        "Variation mensuelle des prix de production industrielle aux États-Unis.",
    ),
    (
        r"cont(?:inuing)? jobless|continuing claims",
        "Inscriptions Continues au Chômage (US)",
        "employment",
        "Emploi",
        "M",
        False,
        "Nombre total de chômeurs indemnisés. Une hausse durable reflète un allongement du temps nécessaire pour retrouver un emploi.",
    ),
    (
        r"initial jobless|jobless claims",
        "Inscriptions Hebdomadaires au Chômage (US)",
        "employment",
        "Emploi",
        "k",
        False,
        "Nombre hebdomadaire de nouvelles demandes d'allocations chômage. Une augmentation au-delà des attentes signale une dégradation du marché de l'emploi et un risque de récession.",
    ),
    (
        r"non[ -]?farm payrolls|change in nonfarm",
        "Créations d'Emplois NFP (US)",
        "employment",
        "Emploi",
        "k",
        True,
        "Créations nettes d'emplois non-agricoles mensuelles aux USA. Indicateur baromètre par excellence de la vitalité économique américaine.",
    ),
    (
        r"unemployment rate",
        "Taux de Chômage (US)",
        "employment",
        "Emploi",
        "%",
        False,
        "Part de la population active sans emploi. Une hausse rapide déclenche la règle de Sahm et signale l'entrée imminente en récession.",
    ),
    (
        r"ism (?:n-mfg|services) pmi",
        "Indice ISM Services PMI (US)",
        "activity_pmi",
        "Activité / Services",
        "pts",
        True,
        "Enquête auprès des directeurs d'achats dans les services (>75% de l'économie US). Un niveau supérieur à 50 signale une expansion de l'activité économique.",
    ),
    (
        r"ism (?:mfg|manufacturing) pmi",
        "Indice ISM Manufacturier (US)",
        "activity_pmi",
        "Activité / Industrie",
        "pts",
        True,
        "Activité dans le secteur manufacturier américain. Très corrélé aux bénéfices des entreprises industrielles et aux cycles d'investissement.",
    ),
    (
        r"retail sales ex[- ]autos",
        "Ventes au Détail Hors Autos (US)",
        "consumer",
        "Consommation",
        "%",
        True,
        "Consommation des ménages hors achats de véhicules. Mesure plus fidèlement les dépenses courantes discrétionnaires.",
    ),
    (
        r"retail sales.*(?:mm|mom)",
        "Ventes au Détail Mensuelles (US)",
        "consumer",
        "Consommation",
        "%",
        True,
        "Dépenses de consommation des ménages américains aux détails, moteur essentiel représentant plus de 68% du PIB des États-Unis.",
    ),
    (
        r"u mich sentiment|michigan.*sentiment",
        "Confiance des Ménages Michigan (US)",
        "consumer",
        "Consommation",
        "pts",
        True,
        "Indice mesurant l'optimisme, la situation financière et les intentions d'achat des ménages américains.",
    ),
    (
        r"(?:industrial production|industrial output).*(?:mm|mom)",
        "Production Industrielle Mensuelle (US)",
        "activity_pmi",
        "Activité / Industrie",
        "%",
        True,
        "Volume de production des usines, mines et services publics. Mesure l'activité économique réelle sans l'effet des prix.",
    ),
    (
        r"philly fed",
        "Indice d'Activité Philly Fed (US)",
        "activity_pmi",
        "Activité / Régional",
        "pts",
        True,
        "Enquête mensuelle de la Réserve Fédérale de Philadelphie sur les conditions industrielles de la région Mid-Atlantic.",
    ),
    (
        r"fed funds|fomc|fed interest rate",
        "Décision de Taux de la Fed (FOMC)",
        "central_bank",
        "Banque Centrale",
        "%",
        False,
        "Fourchette cible des Fed Funds fixée par le FOMC. Une baisse des taux détend le loyer de l'argent et stimule les valorisations des actifs risqués.",
    ),
    (
        r"ecb deposit|ecb interest rate|refinancing rate",
        "Décision de Taux de la BCE",
        "central_bank",
        "Banque Centrale",
        "%",
        False,
        "Taux directeurs de la Banque Centrale Européenne. Détermine le loyer de l'argent et les coûts de financement bancaire en zone euro.",
    ),
    (
        r"gdp (?:annualized|qoq|mom|growth rate)|gross domestic product",
        "Croissance du PIB Réel (US)",
        "growth",
        "Croissance (PIB)",
        "%",
        True,
        "Taux de croissance trimestriel de la production économique nationale. Mesure suprême du rythme d'expansion ou de contraction.",
    ),
]

REGION_METADATA: dict[str, tuple[str, str]] = {
    "US": ("États-Unis", "🇺🇸"),
    "EU": ("Zone Euro", "🇪🇺"),
    "DE": ("Allemagne", "🇩🇪"),
    "FR": ("France", "🇫🇷"),
    "GB": ("Royaume-Uni", "🇬🇧"),
    "JP": ("Japon", "🇯🇵"),
}

FRENCH_DAYS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]
FRENCH_MONTHS = [
    "Janvier",
    "Février",
    "Mars",
    "Avril",
    "Mai",
    "Juin",
    "Juillet",
    "Août",
    "Septembre",
    "Octobre",
    "Novembre",
    "Décembre",
]


def _format_french_day_label(d: date) -> tuple[str, str]:
    day_name = FRENCH_DAYS[d.weekday()]
    month_name = FRENCH_MONTHS[d.month - 1]
    return day_name, f"{day_name} {d.day} {month_name}"


def _calc_market_impact(
    actual: float | None,
    forecast: float | None,
    higher_is_good: bool,
    is_published: bool,
) -> tuple[str, str, float | None]:
    if not is_published or actual is None:
        return "pending", "En attente", None
    if forecast is None:
        return "neutral", "Publié", None

    surprise = round(actual - forecast, 2)
    eps = 0.005 if abs(forecast) < 1.0 else 0.05

    if abs(surprise) <= eps:
        return "neutral", "Conforme", surprise

    if higher_is_good:
        if surprise > 0:
            return "positive", "Favorable", surprise
        else:
            return "negative", "Défavorable", surprise
    else:
        if surprise < 0:
            return "positive", "Favorable", surprise
        else:
            return "negative", "Défavorable", surprise


def get_economic_calendar_service(
    data_store=None,
    force_refresh: bool = False,
) -> EconomicCalendarResponse:
    """Retrieve and normalize a 15-day major economic calendar window (J-7 to J+7).

    Queries live economic calendar events, filters for high-impact releases
    (Fed, ECB, Inflation, Employment, PMIs), calculates market-impact vs consensus,
    and formats pedagogical tooltips and day groupings.
    """
    now_ts = time.time()
    cache_key = "default_calendar"
    if (
        not force_refresh
        and cache_key in _ECONOMIC_CALENDAR_CACHE
        and (now_ts - _ECONOMIC_CALENDAR_CACHE[cache_key][0])
        < _ECONOMIC_CALENDAR_CACHE_TTL
    ):
        return _ECONOMIC_CALENDAR_CACHE[cache_key][1]

    today = date.today()
    past_date = today - timedelta(days=7)
    future_date = today + timedelta(days=7)

    past_str = past_date.strftime("%Y-%m-%d")
    today_str = today.strftime("%Y-%m-%d")
    future_str = future_date.strftime("%Y-%m-%d")

    items: list[EconomicEventItem] = []
    seen_keys: set[str] = set()

    # 1. Primary provider: TradingViewCalendarProvider (real consensus, actual prints, prior revisions)
    try:
        from portfolio_engine.data.providers import TradingViewCalendarProvider

        tv_provider = TradingViewCalendarProvider()
        tv_events = tv_provider.fetch_economic_calendar(past_date, future_date)

        for ev_dict in tv_events:
            ev_raw = str(ev_dict.get("title", "")).strip()
            if not ev_raw:
                continue
            ev_lower = ev_raw.lower()
            region = str(ev_dict.get("country", "US")).upper().strip()
            if region not in REGION_METADATA:
                continue

            # Ignore non-headline sub-indices to avoid clutter
            if "4-week" in ev_lower or "control group" in ev_lower:
                continue

            matched_rule = None
            for (
                pattern,
                name_fr,
                cat_id,
                cat_lbl,
                unit_def,
                higher_good,
                explanation,
            ) in ECONOMIC_INDICATOR_RULES:
                if re.search(pattern, ev_lower):
                    matched_rule = (
                        name_fr,
                        cat_id,
                        cat_lbl,
                        unit_def,
                        higher_good,
                        explanation,
                    )
                    break

            if matched_rule is None:
                continue

            (
                clean_name,
                cat_id,
                cat_lbl,
                unit_def,
                higher_good,
                explanation,
            ) = matched_rule

            country_name, flag_emoji = REGION_METADATA.get(
                region, ("États-Unis", "🇺🇸")
            )

            if region != "US" and "(US)" in clean_name:
                clean_name = clean_name.replace("(US)", f"({country_name})")
            elif "(Zone Euro)" in clean_name and region != "EU":
                clean_name = clean_name.replace("(Zone Euro)", f"({country_name})")

            raw_time = ev_dict.get("date")
            try:
                dt_obj = pd.to_datetime(raw_time, utc=True)
                date_str = dt_obj.strftime("%Y-%m-%d")
                time_str = dt_obj.strftime("%H:%M")
                iso_ts = dt_obj.isoformat()
            except Exception:
                date_str = today_str
                time_str = "14:30"
                iso_ts = f"{today_str}T14:30:00Z"

            dedup_key = f"{date_str}_{clean_name}_{region}"
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)

            actual_val = (
                float(ev_dict["actual"])
                if ev_dict.get("actual") is not None and pd.notna(ev_dict["actual"])
                else None
            )
            forecast_val = (
                float(ev_dict["forecast"])
                if ev_dict.get("forecast") is not None and pd.notna(ev_dict["forecast"])
                else None
            )
            prev_val = (
                float(ev_dict["previous"])
                if ev_dict.get("previous") is not None and pd.notna(ev_dict["previous"])
                else None
            )

            is_published = actual_val is not None
            impact, impact_lbl, surprise = _calc_market_impact(
                actual_val, forecast_val, higher_good, is_published
            )

            imp_raw = ev_dict.get("importance", 0)
            importance_score = 3 if imp_raw == 1 else (2 if imp_raw == 0 else 1)
            unit_str = str(ev_dict.get("unit") or unit_def)

            item_id = f"evt_{len(items)+1}_{date_str}_{region}"
            items.append(
                EconomicEventItem(
                    id=item_id,
                    date=date_str,
                    time=time_str,
                    timestamp=iso_ts,
                    region=region,
                    country_name=country_name,
                    flag=flag_emoji,
                    event_name=clean_name,
                    raw_event=ev_raw,
                    category=cat_id,
                    category_label=cat_lbl,
                    importance=importance_score,
                    actual=round(actual_val, 2) if actual_val is not None else None,
                    forecast=round(forecast_val, 2) if forecast_val is not None else None,
                    previous=round(prev_val, 2) if prev_val is not None else None,
                    unit=unit_str,
                    is_published=is_published,
                    market_impact=impact,
                    market_impact_label=impact_lbl,
                    explanation=explanation,
                    surprise=surprise,
                )
            )
    except Exception as exc:
        logger.warning("TradingView economic calendar retrieval error: %s", exc)

    # 2. Secondary fallback: yfinance if TradingView is unavailable or empty
    if not items:
        raw_dfs: list[pd.DataFrame] = []
        try:
            import yfinance as yf

            cal_past = yf.Calendars(start=past_str, end=today_str)
            for offset in (0, 100, 200):
                try:
                    dp = cal_past.get_economic_events_calendar(limit=100, offset=offset)
                    if dp is not None and not dp.empty:
                        raw_dfs.append(dp)
                    else:
                        break
                except Exception:
                    break

            cal_fut = yf.Calendars(start=today_str, end=future_str)
            for offset in (0, 100, 200):
                try:
                    df = cal_fut.get_economic_events_calendar(limit=100, offset=offset)
                    if df is not None and not df.empty:
                        raw_dfs.append(df)
                    else:
                        break
                except Exception:
                    break

        except Exception as exc:
            logger.warning(
                "Economic calendar retrieval via yfinance encountered an error: %s",
                exc,
            )

        all_raw_df = (
            pd.concat(raw_dfs).reset_index() if raw_dfs else pd.DataFrame()
        )

        if not all_raw_df.empty:
            for _, row in all_raw_df.iterrows():
                ev_raw = str(row.get("Event", "")).strip()
                if not ev_raw:
                    continue
                ev_lower = ev_raw.lower()
                region = str(row.get("Region", "US")).upper().strip()
                if region not in REGION_METADATA:
                    continue

                matched_rule = None
                for (
                    pattern,
                    name_fr,
                    cat_id,
                    cat_lbl,
                    unit_def,
                    higher_good,
                    explanation,
                ) in ECONOMIC_INDICATOR_RULES:
                    if re.search(pattern, ev_lower):
                        matched_rule = (
                            name_fr,
                            cat_id,
                            cat_lbl,
                            unit_def,
                            higher_good,
                            explanation,
                        )
                        break

                if matched_rule is None:
                    continue

                (
                    clean_name,
                    cat_id,
                    cat_lbl,
                    unit_def,
                    higher_good,
                    explanation,
                ) = matched_rule

                country_name, flag_emoji = REGION_METADATA.get(
                    region, ("États-Unis", "🇺🇸")
                )

                if region != "US" and "(US)" in clean_name:
                    clean_name = clean_name.replace("(US)", f"({country_name})")
                elif "(Zone Euro)" in clean_name and region != "EU":
                    clean_name = clean_name.replace("(Zone Euro)", f"({country_name})")
                raw_time = row.get("Event Time")
                try:
                    dt_obj = pd.to_datetime(raw_time, utc=True)
                    date_str = dt_obj.strftime("%Y-%m-%d")
                    time_str = dt_obj.strftime("%H:%M")
                    iso_ts = dt_obj.isoformat()
                except Exception:
                    date_str = today_str
                    time_str = "14:30"
                    iso_ts = f"{today_str}T14:30:00Z"

                dedup_key = f"{date_str}_{clean_name}_{region}"
                if dedup_key in seen_keys:
                    continue
                seen_keys.add(dedup_key)

                actual_val = (
                    float(row["Actual"])
                    if pd.notna(row.get("Actual"))
                    else None
                )
                forecast_val = (
                    float(row["Expected"])
                    if pd.notna(row.get("Expected"))
                    else None
                )
                prev_val = (
                    float(row["Last"])
                    if pd.notna(row.get("Last"))
                    else None
                )

                is_published = actual_val is not None
                impact, impact_lbl, surprise = _calc_market_impact(
                    actual_val, forecast_val, higher_good, is_published
                )

                item_id = f"evt_{len(items)+1}_{date_str}_{region}"
                items.append(
                    EconomicEventItem(
                        id=item_id,
                        date=date_str,
                        time=time_str,
                        timestamp=iso_ts,
                        region=region,
                        country_name=country_name,
                        flag=flag_emoji,
                        event_name=clean_name,
                        raw_event=ev_raw,
                        category=cat_id,
                        category_label=cat_lbl,
                        importance=3,
                        actual=round(actual_val, 2) if actual_val is not None else None,
                        forecast=round(forecast_val, 2) if forecast_val is not None else None,
                        previous=round(prev_val, 2) if prev_val is not None else None,
                        unit=unit_def,
                        is_published=is_published,
                        market_impact=impact,
                        market_impact_label=impact_lbl,
                        explanation=explanation,
                        surprise=surprise,
                    )
                )

    # Sort items chronologically
    items.sort(key=lambda x: (x.date, x.time or "00:00"))

    # Group into daily buckets covering the entire 15-day window
    days_dict: dict[str, list[EconomicEventItem]] = {}
    curr_d = past_date
    while curr_d <= future_date:
        d_key = curr_d.strftime("%Y-%m-%d")
        days_dict[d_key] = []
        curr_d += timedelta(days=1)

    for item in items:
        if item.date in days_dict:
            days_dict[item.date].append(item)

    day_objects: list[EconomicCalendarDay] = []
    for d_str, ev_list in sorted(days_dict.items()):
        d_obj = date.fromisoformat(d_str)
        day_name, day_label = _format_french_day_label(d_obj)
        day_objects.append(
            EconomicCalendarDay(
                date=d_str,
                day_name=day_name,
                day_label=day_label,
                is_today=(d_str == today_str),
                is_past=(d_str < today_str),
                is_future=(d_str > today_str),
                events_count=len(ev_list),
                events=ev_list,
            )
        )

    pub_count = sum(1 for it in items if it.is_published)
    upc_count = sum(1 for it in items if not it.is_published)
    pos_count = sum(1 for it in items if it.market_impact == "positive")
    neg_count = sum(1 for it in items if it.market_impact == "negative")
    neu_count = sum(1 for it in items if it.market_impact == "neutral")

    # Next key event
    next_event = next((it for it in items if not it.is_published and it.date >= today_str), None)

    response = EconomicCalendarResponse(
        start_date=past_str,
        end_date=future_str,
        today_date=today_str,
        total_events=len(items),
        published_count=pub_count,
        upcoming_count=upc_count,
        positive_count=pos_count,
        negative_count=neg_count,
        neutral_count=neu_count,
        next_key_event=next_event,
        days=day_objects,
        all_events=items,
        data_status="available" if items else "unavailable",
        unavailability_reason=(
            None
            if items
            else "Aucun événement économique vérifié n'a été fourni par la source."
        ),
    )

    _ECONOMIC_CALENDAR_CACHE[cache_key] = (now_ts, response)
    return response


# ============================================================================
# REGIONAL EQUITY MONITOR SERVICE
# ============================================================================

_REGIONAL_EQUITY_CACHE: dict[str, tuple[float, RegionalEquityMonitorResponse]] = {}
_REGIONAL_EQUITY_CACHE_TTL = 300.0  # 5 minutes cache TTL


def get_regional_equity_monitor_service(
    data_store: Any = None,
    as_of: str | None = None,
    force_refresh: bool = False,
) -> RegionalEquityMonitorResponse:
    """Compute and format multi-regional Equity Market Monitor (US, Europe, Japan, EM)."""
    from portfolio_engine.analytics.regional_equity import (
        compute_regional_equity_monitor,
    )
    from portfolio_engine.data.store import get_default_datastore

    cache_key = f"{as_of or 'latest'}"
    now_ts = time.time()
    if (
        not force_refresh
        and cache_key in _REGIONAL_EQUITY_CACHE
        and (now_ts - _REGIONAL_EQUITY_CACHE[cache_key][0]) < _REGIONAL_EQUITY_CACHE_TTL
    ):
        return _REGIONAL_EQUITY_CACHE[cache_key][1]

    store = data_store or get_default_datastore()
    result = compute_regional_equity_monitor(store, as_of=as_of)

    # Convert dataclasses to Pydantic models
    regions_dict: dict[str, RegionalEquityProfileItem] = {}
    for rid, prof in result.regions.items():
        regions_dict[rid] = RegionalEquityProfileItem(
            region_id=prof.region_id,
            region_name=prof.region_name,
            benchmark_symbol=prof.benchmark_symbol,
            valuation=RegionalValuationItem(**prof.valuation.__dict__),
            fundamentals=RegionalFundamentalsItem(**prof.fundamentals.__dict__),
            macro_cycle=RegionalMacroCycleItem(**prof.macro_cycle.__dict__),
            monetary_rates=RegionalMonetaryRatesItem(**prof.monetary_rates.__dict__),
            credit=RegionalCreditItem(**prof.credit.__dict__),
            momentum=RegionalMomentumItem(**prof.momentum.__dict__),
            currency=RegionalCurrencyItem(**prof.currency.__dict__),
        )

    spread_items = [
        RegionalRelativeSpreadItem(**sp.__dict__)
        for sp in result.relative_spreads_vs_us
    ]
    insight_items = [
        CrossVariableInsightItem(**ins)
        for ins in result.cross_variable_insights
    ]

    response = RegionalEquityMonitorResponse(
        as_of_date=result.as_of_date,
        regions=regions_dict,
        relative_spreads_vs_us=spread_items,
        cross_variable_insights=insight_items,
        methodology_notes=result.methodology_notes,
    )

    _REGIONAL_EQUITY_CACHE[cache_key] = (now_ts, response)
    return response


# ============================================================================
# COMMODITY MARKET MONITOR SERVICE
# ============================================================================

_COMMODITY_MONITOR_CACHE: dict[str, tuple[float, CommodityMarketMonitorResponse]] = {}
_COMMODITY_MONITOR_CACHE_TTL = 300.0  # 5 minutes TTL


def get_commodity_market_monitor_service(
    data_store: Any = None,
    as_of: str | None = None,
    force_refresh: bool = False,
) -> CommodityMarketMonitorResponse:
    """Compute and format institutional Commodity Market Monitor across Gold, Oil, Copper."""
    from portfolio_engine.analytics.commodity_monitor import (
        compute_commodity_market_monitor,
    )
    from portfolio_engine.data.store import get_default_datastore

    cache_key = f"{as_of or 'latest'}"
    now_ts = time.time()
    if (
        not force_refresh
        and cache_key in _COMMODITY_MONITOR_CACHE
        and (now_ts - _COMMODITY_MONITOR_CACHE[cache_key][0]) < _COMMODITY_MONITOR_CACHE_TTL
    ):
        return _COMMODITY_MONITOR_CACHE[cache_key][1]

    store = data_store or get_default_datastore()
    result = compute_commodity_market_monitor(store, as_of=as_of)

    # Convert dataclasses to Pydantic models
    commodities_dict: dict[str, CommodityProfileItem] = {}
    for cid, prof in result.commodities.items():
        commodities_dict[cid] = CommodityProfileItem(
            commodity_id=prof.commodity_id,
            commodity_name=prof.commodity_name,
            futures_symbol=prof.futures_symbol,
            etf_proxy_symbol=prof.etf_proxy_symbol,
            currency=prof.currency,
            valuation=CommodityValuationItem(**prof.valuation.__dict__),
            macro_drivers=CommodityMacroDriversItem(**prof.macro_drivers.__dict__),
            physical_fundamentals=CommodityPhysicalFundamentalsItem(
                **prof.physical_fundamentals.__dict__
            ),
            positioning=CommodityPositioningItem(**prof.positioning.__dict__),
            composite_score=prof.composite_score,
            regime_label=prof.regime_label,
        )

    ratios_list = [
        CommodityRelativeRatioItemSchema(**r.__dict__)
        for r in result.relative_ratios
    ]
    insights_list = [
        CommodityInsightItemSchema(**ins.__dict__)
        for ins in result.insights
    ]

    response = CommodityMarketMonitorResponse(
        as_of_date=result.as_of_date,
        commodities=commodities_dict,
        relative_ratios=ratios_list,
        insights=insights_list,
        methodology_notes=result.methodology_notes,
    )

    _COMMODITY_MONITOR_CACHE[cache_key] = (now_ts, response)
    return response


# ============================================================================
# FIXED INCOME, CREDIT & INFLATION MONITOR SERVICE
# ============================================================================

_FIXED_INCOME_MONITOR_CACHE: dict[str, tuple[float, FixedIncomeMonitorResponse]] = {}
_FIXED_INCOME_MONITOR_CACHE_TTL = 300.0  # 5 minutes TTL


def get_fixed_income_monitor_service(
    data_store: Any = None,
    as_of: str | None = None,
    force_refresh: bool = False,
) -> FixedIncomeMonitorResponse:
    """Compute and format institutional Fixed Income, Credit & Inflation Market Monitor."""
    from portfolio_engine.analytics.fixed_income_monitor import (
        compute_fixed_income_monitor,
    )
    from portfolio_engine.data.store import get_default_datastore

    cache_key = f"{as_of or 'latest'}"
    now_ts = time.time()
    if (
        not force_refresh
        and cache_key in _FIXED_INCOME_MONITOR_CACHE
        and (now_ts - _FIXED_INCOME_MONITOR_CACHE[cache_key][0]) < _FIXED_INCOME_MONITOR_CACHE_TTL
    ):
        return _FIXED_INCOME_MONITOR_CACHE[cache_key][1]

    store = data_store or get_default_datastore()
    result = compute_fixed_income_monitor(store, as_of=as_of)

    # Convert dataclasses to Pydantic models
    rates_schema = FixedIncomeRatesPillarSchema(
        us_fed_funds=result.rates.us_fed_funds,
        us_yields={
            k: FixedIncomeYieldCurvePointSchema(**v.__dict__)
            for k, v in result.rates.us_yields.items()
        },
        us_10y_real_yield=result.rates.us_10y_real_yield,
        us_10y_nominal_yield=result.rates.us_10y_nominal_yield,
        acm_term_premium_10y=result.rates.acm_term_premium_10y,
        acm_expected_short_rates_10y=result.rates.acm_expected_short_rates_10y,
        acm_narrative=result.rates.acm_narrative,
        europe_ecb_deposit_rate=result.rates.europe_ecb_deposit_rate,
        europe_ecb_refi_rate=result.rates.europe_ecb_refi_rate,
        europe_bund_10y=result.rates.europe_bund_10y,
        europe_oat_10y=result.rates.europe_oat_10y,
        europe_btp_10y=result.rates.europe_btp_10y,
        europe_oat_bund_spread_bps=result.rates.europe_oat_bund_spread_bps,
        europe_btp_bund_spread_bps=result.rates.europe_btp_bund_spread_bps,
        key_takeaway=result.rates.key_takeaway,
    )

    curve_schema = FixedIncomeCurveDynamicsPillarSchema(**result.curve.__dict__)

    credit_schema = FixedIncomeCreditSpreadsPillarSchema(
        ratings={
            k: FixedIncomeCreditRatingPointSchema(**v.__dict__)
            for k, v in result.credit.ratings.items()
        },
        composite_credit_regime=result.credit.composite_credit_regime,
        hy_spread_bps=result.credit.hy_spread_bps,
        ig_spread_bps=result.credit.ig_spread_bps,
        quality_spread_hy_ig_bps=result.credit.quality_spread_hy_ig_bps,
        narrative=result.credit.narrative,
    )

    inflation_schema = FixedIncomeInflationPillarSchema(**result.inflation.__dict__)

    credit_cond_schema = FixedIncomeCreditConditionsPillarSchema(
        **result.credit_conditions.__dict__
    )

    rv_list = [
        FixedIncomeRelativeValueItemSchema(**rv.__dict__)
        for rv in result.relative_value
    ]

    insights_list = [
        FixedIncomeInsightItemSchema(**ins.__dict__)
        for ins in result.insights
    ]

    response = FixedIncomeMonitorResponse(
        as_of_date=result.as_of_date,
        rates=rates_schema,
        curve=curve_schema,
        credit=credit_schema,
        inflation=inflation_schema,
        credit_conditions=credit_cond_schema,
        relative_value=rv_list,
        insights=insights_list,
        methodology_notes=result.methodology_notes,
    )

    _FIXED_INCOME_MONITOR_CACHE[cache_key] = (now_ts, response)
    return response


