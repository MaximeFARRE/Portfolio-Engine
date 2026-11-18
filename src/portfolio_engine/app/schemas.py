"""Pydantic schemas for the Portfolio Engine Application API."""

from __future__ import annotations

from math import isclose, isfinite
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class AssetInfo(BaseModel):
    """Metadata for an asset available in the curated database catalogue."""

    ticker: str
    name: str
    asset_class: str


class AssetWeight(BaseModel):
    """Asset ticker with allocated weight, descriptive name, and risk metrics."""

    ticker: str
    name: str | None = None
    weight: float = Field(..., description="Portfolio weight between 0 and 1")
    risk_contribution: float = Field(
        default=0.0, description="Percentage contribution to total portfolio risk"
    )
    marginal_risk: float = Field(
        default=0.0, description="Marginal contribution to total risk"
    )
    final_weight: float | None = Field(
        default=None, description="Final marked portfolio weight after market moves"
    )
    weight_drift: float | None = Field(
        default=None, description="Final weight minus target portfolio weight"
    )


class PortfolioAssetConfig(BaseModel):
    """One long-only portfolio row with optional target and weight bounds."""

    ticker: str = Field(..., min_length=1)
    target_weight: float | None = Field(default=None, ge=0.0, le=1.0)
    min_weight: float = Field(default=0.0, ge=0.0, le=1.0)
    max_weight: float = Field(default=1.0, ge=0.0, le=1.0)

    @field_validator("ticker")
    @classmethod
    def normalize_ticker(cls, value: str) -> str:
        """Use one canonical symbol for validation and downstream alignment."""
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("ticker must not be blank")
        return normalized

    @model_validator(mode="after")
    def validate_weights(self) -> PortfolioAssetConfig:
        """Validate the row interval and an optional manual target."""
        if self.min_weight > self.max_weight:
            raise ValueError("min_weight must not exceed max_weight")
        if self.target_weight is not None and not (
            self.min_weight <= self.target_weight <= self.max_weight
        ):
            raise ValueError("target_weight must respect its weight bounds")
        return self


class BlackLittermanView(BaseModel):
    """One annual excess-return view used by Black-Litterman estimation."""

    ticker: str = Field(..., min_length=1)
    relative_to: str | None = Field(default=None, min_length=1)
    expected_excess_return: float = Field(..., ge=-1.0, le=1.0)
    confidence: float = Field(..., gt=0.0, lt=1.0)

    @field_validator("ticker", "relative_to")
    @classmethod
    def normalize_view_ticker(cls, value: str | None) -> str | None:
        """Normalize optional asset symbols while retaining an omitted comparison."""
        return value.strip().upper() if value is not None else None

    @model_validator(mode="after")
    def validate_view(self) -> BlackLittermanView:
        """Keep synthetic Cash and degenerate relative views out of the model."""
        if self.ticker == "CASH" or self.relative_to == "CASH":
            raise ValueError("Black-Litterman views cannot include CASH")
        if self.ticker == self.relative_to:
            raise ValueError("a relative Black-Litterman view requires two assets")
        return self


class AssetUniverseRequest(BaseModel):
    """Backward-compatible request base normalized to portfolio asset rows."""

    tickers: list[str] = Field(default_factory=list)
    assets: list[PortfolioAssetConfig] | None = None
    return_estimation: Literal["historical", "black_litterman"] = "historical"
    black_litterman_reference_weights: dict[str, float] | None = None
    black_litterman_risk_aversion: float = Field(default=2.5, gt=0.0, le=20.0)
    black_litterman_tau: float = Field(default=0.05, gt=0.0, le=1.0)
    black_litterman_views: list[BlackLittermanView] = Field(default_factory=list)

    @model_validator(mode="after")
    def normalize_asset_universe(self) -> AssetUniverseRequest:
        """Normalize legacy tickers and reject infeasible long-only bounds."""
        legacy_assets = [PortfolioAssetConfig(ticker=ticker) for ticker in self.tickers]
        configs = self.assets if self.assets is not None else legacy_assets
        symbols = [asset.ticker for asset in configs]

        if self.assets is not None and self.tickers:
            if [asset.ticker for asset in legacy_assets] != symbols:
                raise ValueError("tickers and assets must describe the same universe")
        if len(symbols) != len(set(symbols)):
            raise ValueError("portfolio asset tickers must be unique")
        risky_assets = [symbol for symbol in symbols if symbol != "CASH"]
        if len(risky_assets) < 2 and not (
            len(risky_assets) == 1
            and risky_assets[0] in {"MS139003", "LQQ-FR", "DBPG-DE"}
        ):
            raise ValueError("portfolio requires at least two distinct risky assets")
        if sum(asset.min_weight for asset in configs) > 1.0 + 1e-12:
            raise ValueError("sum of minimum weights must not exceed one")
        if sum(asset.max_weight for asset in configs) < 1.0 - 1e-12:
            raise ValueError("sum of maximum weights must reach at least one")

        targets = [asset.target_weight for asset in configs]
        if any(target is not None for target in targets):
            if any(target is None for target in targets):
                raise ValueError("target weights must be provided for every asset")
            target_total = sum(target for target in targets if target is not None)
            if not isclose(target_total, 1.0):
                raise ValueError("target weights must sum to one")

        self.tickers = symbols
        self.assets = configs
        if self.return_estimation == "black_litterman":
            reference = self.black_litterman_reference_weights
            if reference is None:
                self.black_litterman_reference_weights = {
                    ticker: 1.0 / len(risky_assets) for ticker in risky_assets
                }
            else:
                normalized_reference = {
                    ticker.strip().upper(): weight
                    for ticker, weight in reference.items()
                }
                if set(normalized_reference) != set(risky_assets):
                    raise ValueError(
                        "Black-Litterman reference weights must cover "
                        "risky assets exactly"
                    )
                if any(
                    not isfinite(weight) or weight < 0.0
                    for weight in normalized_reference.values()
                ) or not isclose(
                    sum(normalized_reference.values()), 1.0, abs_tol=1e-12
                ):
                    raise ValueError(
                        "Black-Litterman reference weights must be non-negative "
                        "and sum to one"
                    )
                self.black_litterman_reference_weights = normalized_reference
            if any(
                view.ticker not in risky_assets
                or (
                    view.relative_to is not None
                    and view.relative_to not in risky_assets
                )
                for view in self.black_litterman_views
            ):
                raise ValueError(
                    "Black-Litterman views must use configured risky assets"
                )
        return self

    def configured_target_weights(self) -> dict[str, float] | None:
        """Return complete manual targets when the request provides them."""
        targets = {
            asset.ticker: asset.target_weight
            for asset in self.assets or []
            if asset.target_weight is not None
        }
        return targets or None


class PresetPortfolio(BaseModel):
    """Preconfigured portfolio strategy template."""

    id: str
    name: str
    description: str
    tickers: list[str]
    default_strategy: str
    custom_weights: dict[str, float] | None = None
    tags: list[str] = Field(default_factory=list)


class OptimizationRequest(AssetUniverseRequest):
    """Request payload to optimize portfolio weights."""

    strategy: Literal[
        "equal_weight",
        "minimum_variance",
        "equal_risk_contribution",
        "maximum_diversification",
        "maximum_sharpe",
        "hierarchical_risk_parity",
        "minimum_cvar",
        "mean_variance",
    ] = "equal_risk_contribution"
    start_date: str = "2015-01-01"
    end_date: str = "2025-01-01"
    risk_aversion: float = Field(default=3.0, ge=0.1, le=20.0)
    risk_free_rate: float = Field(default=0.0, ge=0.0, le=0.20)
    cvar_confidence: float = Field(default=0.95, ge=0.80, le=0.99)

    @model_validator(mode="after")
    def reject_manual_targets(self) -> OptimizationRequest:
        if self.configured_target_weights() is not None:
            raise ValueError("target weights are not valid for an optimization request")
        if self.return_estimation == "black_litterman" and self.strategy not in {
            "maximum_sharpe",
            "mean_variance",
        }:
            raise ValueError(
                "Black-Litterman return estimates require maximum_sharpe "
                "or mean_variance"
            )
        return self


class OptimizationResponse(BaseModel):
    """Response payload for portfolio optimization."""

    strategy: str
    strategy_label: str
    tickers: list[str]
    weights: dict[str, float]
    risk_contributions: dict[str, float]
    expected_annual_return: float
    annual_volatility: float
    sharpe_ratio: float
    assets_breakdown: list[AssetWeight]


class FrontierPoint(BaseModel):
    """Single point on the Markowitz Efficient Frontier curve."""

    annual_volatility: float
    expected_annual_return: float
    sharpe_ratio: float
    weights: dict[str, float]


class FrontierAssetPoint(BaseModel):
    """Individual asset location in the risk-return spectrum."""

    ticker: str
    name: str
    annual_volatility: float
    expected_annual_return: float
    sharpe_ratio: float


class OptimizationLabRequest(AssetUniverseRequest):
    """Request payload for Markowitz Frontier and multi-strategy comparison."""

    start_date: str = "2015-01-01"
    end_date: str = "2025-01-01"
    risk_free_rate: float = Field(default=0.0, ge=0.0, le=0.20)
    num_frontier_points: int = Field(default=30, ge=10, le=100)

    @model_validator(mode="after")
    def reject_manual_targets(self) -> OptimizationLabRequest:
        if self.configured_target_weights() is not None:
            raise ValueError("target weights are not valid for an optimization lab")
        return self


class OptimizationLabResponse(BaseModel):
    """Response payload containing efficient frontier curve and optimal portfolios."""

    frontier_curve: list[FrontierPoint]
    individual_assets: list[FrontierAssetPoint]
    portfolios: list[OptimizationResponse]
    risk_free_rate: float


class MonteCarloTrajectoryPoint(BaseModel):
    """Point along the forward simulated projection percentiles."""

    period: int
    p5: float
    p25: float
    p50: float
    p75: float
    p95: float


class BootstrapMetricStats(BaseModel):
    """Bootstrap confidence interval statistics for a single metric."""

    metric: str
    mean: float
    std: float
    p5: float
    p25: float
    p50: float
    p75: float
    p95: float


class CostSensitivityPoint(BaseModel):
    """Performance metrics under a specific transaction cost level."""

    cost_bps: float
    cagr: float
    sharpe_ratio: float
    max_drawdown: float
    annual_volatility: float


class ValidationSimulationRequest(AssetUniverseRequest):
    """Request payload for Monte Carlo fan chart and cost sensitivity validation."""

    weights: dict[str, float] | None = None
    strategy: str = "equal_risk_contribution"
    start_date: str = "2015-01-01"
    end_date: str = "2025-01-01"
    initial_capital: float = 10000.0
    horizon_years: int = Field(default=3, ge=1, le=10)
    num_simulations: int = Field(default=500, ge=100, le=2000)

    @model_validator(mode="after")
    def validate_weights(self) -> ValidationSimulationRequest:
        """Require fixed simulation weights to be complete and constrained."""
        if self.weights is None:
            return self
        if set(self.weights) != set(self.tickers):
            raise ValueError("weights must contain exactly the requested tickers")
        if any(
            not isfinite(weight) or weight < 0.0 for weight in self.weights.values()
        ):
            raise ValueError("weights must be finite and non-negative")
        if not isclose(sum(self.weights.values()), 1.0, abs_tol=1e-12):
            raise ValueError("weights must sum to one")
        constraints = {asset.ticker: asset for asset in self.assets or []}
        if any(
            not constraints[ticker].min_weight
            <= weight
            <= constraints[ticker].max_weight
            for ticker, weight in self.weights.items()
        ):
            raise ValueError("weights must respect asset weight bounds")
        return self


class ValidationSimulationResponse(BaseModel):
    """Response payload containing forward Monte Carlo paths and cost drag."""

    trajectories: list[MonteCarloTrajectoryPoint]
    bootstrap_metrics: list[BootstrapMetricStats]
    cost_sensitivities: list[CostSensitivityPoint]
    initial_capital: float
    horizon_years: int


class MacroPointDto(BaseModel):
    """Single macroeconomic historical observation point."""

    date: str
    value: float


class MacroIndicatorSeries(BaseModel):
    """Descriptive metadata and timeseries for a macroeconomic indicator."""

    series_id: str
    name: str
    category: str
    unit: str
    latest_value: float | None = None
    latest_date: str | None = None
    change_1y: float | None = None
    change_1m: float | None = None
    status_label: str
    status_color: str
    frequency: str = "Journalier"
    source: str = "St. Louis Fed (FRED)"
    availability_note: str | None = None
    data_freshness_days: int | None = None
    data_status: Literal["available", "partial", "unavailable"] = "available"
    unavailability_reason: str | None = None
    timeseries: list[MacroPointDto]


class MacroRegimeAnalysis(BaseModel):
    """Macroeconomic quadrant regime detection and cross-asset allocations."""

    growth_status: str
    inflation_status: str
    growth_score: float | None = None
    inflation_score: float | None = None
    active_quadrant: str
    quadrant_label: str
    quadrant_description: str
    favorable_assets: list[str]
    unfavorable_assets: list[str]
    yield_curve_spread_10y_2y: float | None = None
    yield_curve_inverted: bool | None = None
    fed_funds_rate: float | None = None
    cpi_inflation_yoy: float | None = None
    vix_index: float | None = None
    credit_spread_hy: float | None = None
    real_yield_10y: float | None = None
    financial_stress_alert: bool | None = None
    data_status: Literal["available", "partial", "unavailable"] = "available"
    unavailability_reason: str | None = None
    indicators: list[MacroIndicatorSeries]


class MacroRegimePerformanceItem(BaseModel):
    """Historical portfolio and benchmark performance in a specific macro regime."""

    regime_id: str
    name: str
    description: str
    days_count: int
    pct_of_time: float
    portfolio_cagr: float
    portfolio_volatility: float
    portfolio_sharpe: float
    portfolio_max_drawdown: float
    benchmark_cagr: float | None = None
    benchmark_sharpe: float | None = None
    active_return: float | None = None
    top_asset: str | None = None
    worst_asset: str | None = None
    asset_breakdown: list[dict[str, Any]] = Field(default_factory=list)


class MacroRegimeAttributionSummary(BaseModel):
    """Point-in-Time macroeconomic regime performance attribution summary."""

    regimes: list[MacroRegimePerformanceItem]
    methodology: str = "Régimes fournis : disponibilité et couverture à vérifier"
    source: str = "Selon les régimes fournis"


class BacktestRequest(AssetUniverseRequest):
    """Request payload for the current in-sample portfolio analysis."""

    evaluation_mode: Literal["in_sample", "out_of_sample"] = "in_sample"
    train_end_date: str | None = None
    strategy: str = "equal_risk_contribution"
    custom_weights: dict[str, float] | None = None
    benchmark: str = "SPY"
    start_date: str = "2015-01-01"
    end_date: str = "2025-01-01"
    initial_capital: float = 10_000.0
    rebalance_frequency: Literal[
        "none", "daily", "weekly", "monthly", "quarterly", "annual"
    ] = "monthly"
    transaction_cost_bps: float = Field(
        default=5.0, ge=0.0, description="Transaction fee in basis points"
    )
    buy_cost_bps: float | None = Field(
        default=None, ge=0.0, description="Optional buy fee in basis points"
    )
    sell_cost_bps: float | None = Field(
        default=None, ge=0.0, description="Optional sell fee in basis points"
    )
    fixed_buy_cost: float = Field(
        default=0.0, ge=0.0, description="Fixed buy fee per trade (in base currency)"
    )
    fixed_sell_cost: float = Field(
        default=0.0, ge=0.0, description="Fixed sell fee per trade (in base currency)"
    )
    slippage_bps: float = Field(
        default=2.0, ge=0.0, description="Slippage in basis points"
    )
    risk_free_rate: float = Field(default=0.0, ge=0.0, le=0.20)

    @model_validator(mode="after")
    def validate_custom_weights(self) -> BacktestRequest:
        """Require explicit custom allocations to be complete long-only weights."""
        configured_targets = self.configured_target_weights()
        if configured_targets is not None:
            if (
                self.custom_weights is not None
                and self.custom_weights != configured_targets
            ):
                raise ValueError("custom_weights and asset target weights must match")
            self.custom_weights = configured_targets
        if self.custom_weights is None:
            return self
        if self.return_estimation == "black_litterman":
            raise ValueError(
                "Black-Litterman return estimates require an optimized allocation"
            )
        if set(self.custom_weights) != set(self.tickers):
            raise ValueError(
                "custom_weights must contain exactly the requested tickers"
            )
        if any(
            not isfinite(weight) or weight < 0.0
            for weight in self.custom_weights.values()
        ):
            raise ValueError("custom_weights must be finite and non-negative")
        if not isclose(sum(self.custom_weights.values()), 1.0, abs_tol=1e-12):
            raise ValueError("custom_weights must sum to one")
        constraints = {asset.ticker: asset for asset in self.assets or []}
        if any(
            not constraints[ticker].min_weight
            <= weight
            <= constraints[ticker].max_weight
            for ticker, weight in self.custom_weights.items()
        ):
            raise ValueError("custom_weights must respect asset weight bounds")
        return self


class KeyPerformanceIndicators(BaseModel):
    """Core quantitative performance and tail-risk metrics from tearsheet."""

    total_return: float
    cagr: float
    annualized_arithmetic_return: float = 0.0
    annual_volatility: float
    sharpe_ratio: float
    sortino_ratio: float
    calmar_ratio: float
    max_drawdown: float
    win_rate_daily: float = 0.0
    best_day: float = 0.0
    worst_day: float = 0.0
    var_95_daily: float
    cvar_95_daily: float
    var_99_daily: float = 0.0
    cvar_99_daily: float = 0.0
    skewness: float = 0.0
    excess_kurtosis: float = 0.0
    total_observations: int = 0
    calendar_years: float = 0.0
    final_value: float


class BenchmarkComparisonResult(BaseModel):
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


class TimeseriesPoint(BaseModel):
    """Single date timeseries observation."""

    date: str
    portfolio_nav: float
    portfolio_drawdown: float
    portfolio_rolling_vol: float | None = None
    portfolio_rolling_sharpe: float | None = None
    benchmark_nav: float | None = None
    benchmark_drawdown: float | None = None


class AnnualReturn(BaseModel):
    """One calendar-year return and active return against the benchmark."""

    year: int
    portfolio_return: float
    benchmark_return: float | None = None
    active_return: float | None = None


class StressScenarioResult(BaseModel):
    """Impact of historical or hypothetical stress shock."""

    name: str
    description: str
    start_date: str
    end_date: str
    portfolio_return: float
    benchmark_return: float | None = None
    max_drawdown: float


class FactorRiskResult(BaseModel):
    """CAPM decomposition and inference against the selected benchmark."""

    benchmark: str
    alpha_annualized: float
    beta: float
    r_squared: float
    systematic_risk: float
    idiosyncratic_risk: float
    total_risk: float
    adjusted_r_squared: float
    alpha_t_stat: float
    alpha_p_value: float
    beta_t_stat: float
    beta_p_value: float
    observations: int
    attribution_status: str


class MonitoringAlertResult(BaseModel):
    """Risk-limit check for the simulated portfolio."""

    rule: str
    severity: Literal["info", "warning", "critical"]
    message: str
    triggered: bool
    current_value: float
    threshold_value: float


class DrawdownEpisode(BaseModel):
    """Historical drawdown episode with start, valley, recovery, and duration."""

    start_date: str
    trough_date: str
    recovery_date: str | None = None
    drawdown: float
    total_days: int
    recovery_days: int | None = None


class AnalysisAssumptions(BaseModel):
    """Execution and statistical assumptions applied to one analysis run."""

    transaction_cost_bps: float
    buy_cost_bps: float | None = None
    sell_cost_bps: float | None = None
    fixed_buy_cost: float = 0.0
    fixed_sell_cost: float = 0.0
    slippage_bps: float
    risk_free_rate: float
    rebalance_frequency: Literal[
        "none", "daily", "weekly", "monthly", "quarterly", "annual"
    ]
    periods_per_year: float
    return_estimation: Literal["historical", "black_litterman"] = "historical"
    black_litterman_risk_aversion: float | None = None
    black_litterman_tau: float | None = None
    black_litterman_view_count: int = 0


class TradingSummary(BaseModel):
    """Executed trading activity for one analysis run."""

    fill_count: int
    total_transaction_cost: float
    annualized_turnover: float
    rebalance_count: int = 0
    rebalances_per_year: float = 0.0


class RebalanceEvent(BaseModel):
    """Execution event detail for one rebalance date."""

    date: str
    event_type: str = "rebalance"
    buy_trades: int
    sell_trades: int
    total_trades: int
    total_cost: float
    traded_symbols: list[str] = Field(default_factory=list)


class RebalanceStats(BaseModel):
    """Comprehensive analytics and audit of portfolio rebalancings."""

    is_buy_and_hold: bool
    rebalance_frequency: str
    total_rebalances: int
    rebalances_per_year: float
    total_trades: int
    buy_trades: int
    sell_trades: int
    avg_trades_per_rebalance: float
    total_transaction_cost: float
    events: list[RebalanceEvent] = Field(default_factory=list)


class CorrelationPair(BaseModel):
    """Pair of financial assets and their pairwise correlation."""

    asset_a: str
    asset_b: str
    correlation: float


class PortfolioCorrelationAnalytics(BaseModel):
    """Pairwise correlation matrix and diversification diagnostics for backtest assets."""

    symbols: list[str]
    matrix: list[list[float]]
    labels: dict[str, str] = Field(default_factory=dict)
    asset_volatilities: dict[str, float] = Field(default_factory=dict)
    average_correlation: float
    diversification_ratio: float
    volatility_reduction_pct: float
    effective_number_of_bets: float | None = None
    min_correlation_pair: CorrelationPair | None = None
    max_correlation_pair: CorrelationPair | None = None


class PortfolioCorrelationRequest(BaseModel):
    """Request payload to compute correlation matrix and diversification diagnostics."""

    symbols: list[str] = Field(..., min_length=2)
    weights: dict[str, float] | None = None
    period: Literal["YTD", "1Y", "2Y", "3Y", "5Y", "10Y", "20Y", "MAX"] = "1Y"
    start_date: str | None = None
    end_date: str | None = None
    benchmark: str | None = None


class PortfolioCorrelationResponse(BaseModel):
    """Response payload containing correlation matrix and institutional diversification analytics."""

    status: str = "SUCCESS"
    start_date: str
    end_date: str
    observations: int
    symbols: list[str]
    matrix: list[list[float]]
    labels: dict[str, str] = Field(default_factory=dict)
    asset_volatilities: dict[str, float] = Field(default_factory=dict)
    portfolio_weights: dict[str, float] = Field(default_factory=dict)
    average_correlation: float
    diversification_ratio: float
    volatility_reduction_pct: float
    effective_number_of_bets: float | None = None
    min_correlation_pair: CorrelationPair | None = None
    max_correlation_pair: CorrelationPair | None = None


class BacktestResponse(BaseModel):
    """Comprehensive in-sample analysis response for Portfolio Studio."""

    run_id: str
    evaluation_mode: Literal["in_sample", "out_of_sample"] = "in_sample"
    train_end_date: str | None = None
    evaluation_start_date: str
    data_source: str
    base_currency: str = "USD"
    execution_price_convention: str
    total_return_convention: str
    data_start_date: str
    data_end_date: str
    assumptions: AnalysisAssumptions
    trading_summary: TradingSummary
    rebalance_stats: RebalanceStats | None = None
    strategy: str
    strategy_label: str
    tickers: list[str]
    weights: dict[str, float]
    assets_breakdown: list[AssetWeight]
    kpis: KeyPerformanceIndicators
    benchmark_kpis: KeyPerformanceIndicators | None = None
    benchmark_comparison: BenchmarkComparisonResult | None = None
    timeseries: list[TimeseriesPoint]
    annual_returns: list[AnnualReturn] = Field(default_factory=list)
    stress_scenarios: list[StressScenarioResult]
    factor_decomposition: FactorRiskResult | None = None
    monitoring_alerts: list[MonitoringAlertResult]
    monthly_returns: dict[str, dict[str, float]]
    drawdown_episodes: list[DrawdownEpisode] = Field(default_factory=list)
    macro_attribution: MacroRegimeAttributionSummary | None = None
    correlation_analytics: PortfolioCorrelationAnalytics | None = None


class TearsheetRequest(BaseModel):
    """Request payload to export one already-computed analysis run."""

    run_id: str
    format: Literal["html", "json", "markdown"] = "html"


class CandidateDto(BaseModel):
    """Evaluation record of a single portfolio candidate."""

    candidate_id: str
    name: str
    method: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    train_metrics: dict[str, float] = Field(default_factory=dict)
    val_metrics: dict[str, float] | None = None
    oos_metrics: dict[str, float] | None = None
    holdout_metrics: dict[str, float] | None = None
    is_pareto: bool = False
    pareto_rank: int = 1
    status: str = "QUALIFIED"


class TournamentRequest(BaseModel):
    """Request payload to run a research tournament across candidate strategies."""

    universe: list[str] = Field(..., min_length=2)
    benchmark: str | None = "SPY"
    train_start: str = "2015-01-01"
    train_end: str = "2019-12-31"
    val_start: str | None = "2020-01-01"
    val_end: str | None = "2021-12-31"
    oos_start: str | None = "2022-01-01"
    oos_end: str | None = "2023-12-31"
    holdout_start: str | None = "2024-01-01"
    holdout_end: str | None = "2024-12-31"
    initial_cash: float = 100_000.0
    rebalance_frequency: Literal["monthly", "quarterly", "annual"] = "monthly"
    transaction_cost_bps: float = 5.0
    slippage_bps: float = 5.0
    risk_free_rate: float = 0.02
    min_weight: float = 0.0
    max_weight: float = 1.0
    baseline_weights: dict[str, float] | None = None


class TournamentResponse(BaseModel):
    """Results of a research tournament with Pareto frontier and candidate rankings."""

    experiment_id: str
    name: str
    created_at: str
    universe: list[str]
    benchmark: str | None
    train_start: str
    train_end: str
    val_start: str | None = None
    val_end: str | None = None
    oos_start: str | None = None
    oos_end: str | None = None
    holdout_start: str | None = None
    holdout_end: str | None = None
    holdout_revealed: bool = False
    candidates: list[CandidateDto] = Field(default_factory=list)


class RevealHoldoutRequest(BaseModel):
    """Request to reveal quarantined holdout window performance."""

    experiment_id: str


class PromoteCandidateRequest(BaseModel):
    """Payload to promote a candidate into production strategy registry."""

    experiment_id: str
    candidate_id: str
    strategy_name: str | None = None
    description: str | None = None


class PromoteCandidateResponse(BaseModel):
    """Response after promoting a candidate to strategy registry."""

    status: str
    strategy_id: str
    name: str
    candidate_id: str
    experiment_id: str
    definition: dict[str, Any]


class McpInvokeRequest(BaseModel):
    """Payload to invoke a Portfolio Engine MCP tool via the FastAPI HTTP bridge."""

    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    role: str = "ADMIN"


class HubAssetItem(BaseModel):
    """Enriched asset representation for the Hub d'Actifs view."""

    symbol: str
    name: str
    isin: str | None = None
    current_price: float | None = None
    return_1y: float | None = None
    currency: str = "USD"
    geo_region: str | None = None
    sector_type: str | None = None
    asset_class: str = "equity"
    exchange: str | None = None
    observations: int = 0
    last_date: str | None = None


class AddHubAssetRequest(BaseModel):
    """Request payload to add/ingest an asset by ticker or ISIN."""

    identifier: str = Field(
        ..., min_length=1, description="Ticker symbol (e.g. 'SPY', 'AAPL') or ISIN"
    )
    preferred_currency: str | None = None
    preferred_exchange: str | None = None


class RefreshHubAssetRequest(BaseModel):
    """Request payload to refresh market data for one or all cached assets."""

    symbol: str | None = Field(
        default=None, description="Symbol to refresh, or None to refresh all"
    )


class DeleteHubAssetResponse(BaseModel):
    """Response after deleting an asset from DuckDB storage."""

    status: str
    symbol: str
    message: str


class AssetLookupResponse(BaseModel):
    """Result of looking up an asset's full metadata before adding it to the hub."""

    found: bool
    query: str
    symbol: str | None = None
    name: str | None = None
    isin: str | None = None
    currency: str = "USD"
    exchange: str | None = None
    asset_class: str = "equity"
    data_source: str = "Yahoo Finance"
    message: str | None = None
    suggestion: str | None = None


class AssetComparisonItem(BaseModel):
    """Calculated performance and risk metrics for a single compared asset."""

    symbol: str
    name: str
    currency: str
    total_return: float
    cagr: float
    annual_volatility: float
    max_drawdown: float
    sharpe_ratio: float
    calmar_ratio: float
    start_price: float
    end_price: float
    observations: int


class AssetComparisonTimeseriesPoint(BaseModel):
    """Point in time of normalized base 100 prices across compared assets."""

    date: str
    normalized_prices: dict[str, float]


class AssetComparisonCorrelationMatrix(BaseModel):
    """Pairwise correlation matrix for daily returns over the period."""

    symbols: list[str]
    matrix: list[list[float]]


class AssetComparisonRequest(BaseModel):
    """Request payload to compare multiple instruments over a calendar horizon."""

    symbols: list[str] = Field(..., min_length=2)
    period: Literal["YTD", "1Y", "2Y", "3Y", "5Y", "10Y", "20Y", "MAX"] = "1Y"
    start_date: str | None = None
    end_date: str | None = None
    risk_free_rate: float = 0.0


class AssetComparisonResponse(BaseModel):
    """Comparison results across assets including KPIs, normalized trajectories, and correlation."""

    symbols: list[str]
    period: str
    start_date: str
    end_date: str
    calendar_years: float
    assets: list[AssetComparisonItem]
    timeseries: list[AssetComparisonTimeseriesPoint]
    correlation_matrix: AssetComparisonCorrelationMatrix


class VixTimeseriesPoint(BaseModel):
    """Daily VIX observation point."""

    date: str
    value: float


class VixHistoryResponse(BaseModel):
    """Historical VIX time series and volatility regime metrics."""

    current_value: float | None = None
    current_date: str | None = None
    period: str
    period_avg: float | None = None
    period_min: float | None = None
    period_max: float | None = None
    change_1m: float | None = None
    change_1y: float | None = None
    regime_label: str
    regime_color: str
    observations_count: int
    timeseries: list[VixTimeseriesPoint]
    data_status: Literal["available", "unavailable"] = "available"
    unavailability_reason: str | None = None


class FearAndGreedHistoricalPoint(BaseModel):
    """Historical Fear & Greed index point."""

    date: str
    score: float
    rating: str


class FearAndGreedComponent(BaseModel):
    """Individual pillar component of the Fear & Greed index."""

    name: str
    score: float
    rating: str
    description: str


class FearAndGreedResponse(BaseModel):
    """CNN-style Fear & Greed Index with multi-horizon averages and historical evolution."""

    current_score: float | None = None
    current_rating: str
    current_rating_label: str
    rating_color: str
    previous_close: float | None = None
    avg_7d: float | None = None
    avg_30d: float | None = None
    previous_1_year: float | None = None
    updated_at: str | None = None
    period: str
    observations_count: int
    components: list[FearAndGreedComponent] = Field(default_factory=list)
    history: list[FearAndGreedHistoricalPoint] = Field(default_factory=list)
    data_status: Literal["available", "unavailable"] = "available"
    unavailability_reason: str | None = None


class YieldCurvePoint(BaseModel):
    """Daily yield curve slope and benchmark yields observation point."""

    date: str
    t10y2y: float | None = None
    t10y3m: float | None = None
    dgs10: float | None = None
    dgs2: float | None = None


class YieldCurveHistoryResponse(BaseModel):
    """Historical yield curve spread observations, inversion metrics, and banking sector impact."""

    period: str
    current_date: str | None = None
    current_t10y2y: float | None = None
    current_t10y3m: float | None = None
    current_dgs10: float | None = None
    current_dgs2: float | None = None
    is_inverted: bool | None = None
    status_label: str
    status_color: str
    banking_impact_label: str
    banking_impact_color: str
    period_avg_t10y2y: float | None = None
    period_min_t10y2y: float | None = None
    period_max_t10y2y: float | None = None
    change_1m: float | None = None
    change_1y: float | None = None
    observations_count: int
    timeseries: list[YieldCurvePoint]
    data_status: Literal["available", "unavailable"] = "available"
    unavailability_reason: str | None = None


class MonetaryPolicyPoint(BaseModel):
    """Observation point for central bank policy rate, 10Y real rate and 10Y nominal yield."""

    date: str
    fedfunds: float | None = None
    real_rate_10y: float | None = None
    dgs10: float | None = None


class MonetaryPolicyHistoryResponse(BaseModel):
    """Monetary policy stance, policy rate, real interest rate, and financial conditions."""

    period: str
    current_date: str | None = None
    current_fedfunds: float | None = None
    current_real_rate_10y: float | None = None
    current_dgs10: float | None = None
    policy_stance_label: str
    policy_stance_color: str
    period_avg_fedfunds: float | None = None
    period_min_fedfunds: float | None = None
    period_max_fedfunds: float | None = None
    change_1m: float | None = None
    change_1y: float | None = None
    observations_count: int
    timeseries: list[MonetaryPolicyPoint]
    data_status: Literal["available", "unavailable"] = "available"
    unavailability_reason: str | None = None


class EconomicEventItem(BaseModel):
    """An individual major economic release or central bank announcement."""

    id: str
    date: str  # YYYY-MM-DD
    time: str | None = None
    timestamp: str
    region: str  # 'US', 'EU', 'DE', 'FR', 'GB', 'JP'
    country_name: str
    flag: str
    event_name: str
    raw_event: str
    category: str  # 'inflation', 'employment', 'central_bank', 'activity_pmi', 'consumer', 'growth'
    category_label: str
    importance: int = 3
    actual: float | None = None
    forecast: float | None = None
    previous: float | None = None
    unit: str = "%"
    is_published: bool
    market_impact: str  # 'positive', 'negative', 'neutral', 'pending'
    market_impact_label: str
    explanation: str
    surprise: float | None = None


class EconomicCalendarDay(BaseModel):
    """Grouping of economic events by calendar date."""

    date: str
    day_name: str
    day_label: str
    is_today: bool
    is_past: bool
    is_future: bool
    events_count: int
    events: list[EconomicEventItem]


class EconomicCalendarResponse(BaseModel):
    """Economic calendar response covering ~15 days (J-7 to J+7)."""

    start_date: str
    end_date: str
    today_date: str
    total_events: int
    published_count: int
    upcoming_count: int
    positive_count: int
    negative_count: int
    neutral_count: int
    next_key_event: EconomicEventItem | None = None
    days: list[EconomicCalendarDay]
    all_events: list[EconomicEventItem]
    data_status: Literal["available", "partial", "unavailable"] = "available"
    unavailability_reason: str | None = None


# ============================================================================
# REGIONAL EQUITY MONITOR SCHEMAS (US, EUROPE, JAPAN, EMERGING MARKETS)
# ============================================================================


class RegionalValuationItem(BaseModel):
    """Valuation metrics, historical percentiles, and relative valuation."""

    trailing_pe: float | None = None
    forward_pe: float | None = None
    price_to_book: float | None = None
    dividend_yield_pct: float | None = None
    earnings_yield_pct: float | None = None
    equity_risk_premium_pct: float | None = None
    pe_percentile_vs_history: float | None = None
    pe_zscore_vs_history: float | None = None
    dy_percentile_vs_history: float | None = None
    distribution_yield_12m_pct: float | None = None
    distribution_yield_percentile_vs_history: float | None = None
    relative_pe_vs_us: float | None = None
    valuation_status: str
    status_summary: str


class RegionalFundamentalsItem(BaseModel):
    """Realized earnings growth, fundamentals and consensus transparency."""

    trailing_eps_growth_yoy: float | None = None
    trailing_eps_growth_3y_cagr: float | None = None
    roe_pct: float | None = None
    has_pit_forward_consensus: bool = False
    consensus_note: str


class RegionalMacroCycleItem(BaseModel):
    """OECD CLI amplitude-adjusted leading indicator dynamics and cycle phase."""

    cli_level: float | None = None
    cli_direction_3m: float | None = None
    cli_direction_12m: float | None = None
    cli_acceleration_6m: float | None = None
    cycle_phase: str
    cycle_phase_label: str
    relative_cli_accel_vs_us: float | None = None
    latest_cli_date: str | None = None


class RegionalMonetaryRatesItem(BaseModel):
    """Central bank policy rates, sovereign yields, real yields and curve slope."""

    policy_rate_pct: float | None = None
    sovereign_10y_yield_pct: float | None = None
    curve_slope_10y_2y_pct: float | None = None
    real_rate_10y_pct: float | None = None
    monetary_stance: str


class RegionalCreditItem(BaseModel):
    """Credit spreads, stress indicators, and data limitation disclosures."""

    hy_spread_bps: float | None = None
    hy_spread_zscore: float | None = None
    credit_stress_level: str
    data_source_limitation_note: str | None = None


class RegionalMomentumItem(BaseModel):
    """Price trend filters, performance and realized volatility."""

    return_1m_pct: float | None = None
    return_3m_pct: float | None = None
    return_6m_pct: float | None = None
    return_12m_pct: float | None = None
    price_vs_sma200_pct: float | None = None
    price_vs_sma50_pct: float | None = None
    realized_vol_60d_pct: float | None = None
    relative_return_12m_vs_us_pct: float | None = None
    trend_regime: str


class RegionalCurrencyItem(BaseModel):
    """FX spot and total return translation for an EUR-based investor."""

    currency_code: str
    fx_pair: str | None = None
    fx_spot: float | None = None
    fx_change_12m_pct: float | None = None
    total_return_in_eur_12m_pct: float | None = None
    local_vs_eur_differential_pct: float | None = None


class RegionalEquityProfileItem(BaseModel):
    """Comprehensive 6-pillar profile for one geographic equity market."""

    region_id: str
    region_name: str
    benchmark_symbol: str
    valuation: RegionalValuationItem
    fundamentals: RegionalFundamentalsItem
    macro_cycle: RegionalMacroCycleItem
    monetary_rates: RegionalMonetaryRatesItem
    credit: RegionalCreditItem
    momentum: RegionalMomentumItem
    currency: RegionalCurrencyItem


class RegionalRelativeSpreadItem(BaseModel):
    """Pairwise valuation and macro spread relative to the US anchor market."""

    region_id: str
    region_name: str
    relative_pe_ratio: float | None = None
    pe_discount_vs_us_pct: float | None = None
    relative_pe_percentile_history: float | None = None
    earnings_yield_spread_pct: float | None = None
    macro_acceleration_spread: float | None = None
    relative_return_12m_pct: float | None = None
    equity_risk_premium_spread: float | None = None
    attractive_valuation_signal: bool
    macro_accelerating_signal: bool


class CrossVariableInsightItem(BaseModel):
    """Synthesized qualitative-quantitative analytical interaction."""

    region_id: str
    dimension: str
    title: str
    assessment: str
    narrative: str


class RegionalEquityMonitorResponse(BaseModel):
    """Multi-regional Equity Market Monitor response across US, Europe, Japan, and EM."""

    as_of_date: str
    regions: dict[str, RegionalEquityProfileItem]
    relative_spreads_vs_us: list[RegionalRelativeSpreadItem]
    cross_variable_insights: list[CrossVariableInsightItem]
    methodology_notes: list[str]


# ============================================================================
# COMMODITY MARKET MONITOR SCHEMAS
# ============================================================================

class CommodityValuationItem(BaseModel):
    """Pillar 1: Real Valuation & CPI-deflated metrics."""

    nominal_price: float
    real_price_today_usd: float
    real_price_base100: float = 0.0
    real_ma_10y_usd: float | None = None
    secular_peak_real_usd: float | None = None
    real_price_history_percentile: float
    real_price_history_zscore: float
    dist_to_10y_real_ma_pct: float | None = None
    dist_to_200d_sma_pct: float | None = None
    sma_200d: float | None = None
    historical_reference: str
    valuation_regime: str


class CommodityMacroDriversItem(BaseModel):
    """Pillar 2: Macroeconomic drivers and opportunity costs."""

    real_yield_10y: float | None = None
    real_yield_12m_change_bps: float | None = None
    dollar_index: float | None = None
    dollar_12m_change_pct: float | None = None
    cpi_inflation_yoy_pct: float | None = None
    macro_regime_impact: str
    narrative: str


class CommodityPhysicalFundamentalsItem(BaseModel):
    """Pillar 3: Term structure, roll yield, and physical tightness."""

    curve_regime: str
    roll_yield_annualized_pct: float | None = None
    physical_tightness_score: float
    spot_price: float | None = None
    front_futures_price: float | None = None
    key_metric_label: str
    key_metric_value: str
    fundamental_assessment: str


class CommodityPositioningItem(BaseModel):
    """Pillar 4: CFTC COT speculative positioning and price momentum."""

    report_date: str | None = None
    publication_date: str | None = None
    net_speculative_contracts: float
    open_interest: float
    net_speculative_pct_oi: float
    cot_3y_percentile: float
    cot_3y_zscore: float
    positioning_sentiment: str
    momentum_1m_pct: float | None = None
    momentum_3m_pct: float | None = None
    momentum_6m_pct: float | None = None
    momentum_12m_pct: float | None = None
    trend_regime: str


class CommodityProfileItem(BaseModel):
    """Institutional 5-pillar profile for one commodity."""

    commodity_id: str
    commodity_name: str
    futures_symbol: str
    etf_proxy_symbol: str
    currency: str
    valuation: CommodityValuationItem
    macro_drivers: CommodityMacroDriversItem
    physical_fundamentals: CommodityPhysicalFundamentalsItem
    positioning: CommodityPositioningItem
    composite_score: float
    regime_label: str


class CommodityRelativeRatioItemSchema(BaseModel):
    """Cross-asset relative value ratio."""

    ratio_id: str
    ratio_name: str
    numerator_asset: str
    denominator_asset: str
    current_value: float
    historical_mean: float
    percentile_history: float
    zscore_history: float
    cycle_interpretation: str
    actionable_signal: str


class CommodityInsightItemSchema(BaseModel):
    """Synthesized cross-variable insight and market interaction alert."""

    commodity_id: str
    dimension: str
    title: str
    assessment: str
    narrative: str


class CommodityMarketMonitorResponse(BaseModel):
    """Multi-Pillar Commodity Market Monitor response."""

    as_of_date: str
    commodities: dict[str, CommodityProfileItem]
    relative_ratios: list[CommodityRelativeRatioItemSchema]
    insights: list[CommodityInsightItemSchema]
    methodology_notes: list[str]


# ============================================================================
# FIXED INCOME & CREDIT MARKET MONITOR SCHEMAS
# ============================================================================

class FixedIncomeYieldCurvePointSchema(BaseModel):
    maturity: str
    yield_pct: float
    chg_1m_bps: float | None = None
    chg_3m_bps: float | None = None
    chg_12m_bps: float | None = None
    percentile_history: float | None = None
    zscore_history: float | None = None


class FixedIncomeRatesPillarSchema(BaseModel):
    us_fed_funds: float
    us_yields: dict[str, FixedIncomeYieldCurvePointSchema]
    us_10y_real_yield: float
    us_10y_nominal_yield: float
    acm_term_premium_10y: float | None = None
    acm_expected_short_rates_10y: float | None = None
    acm_narrative: str
    europe_ecb_deposit_rate: float
    europe_ecb_refi_rate: float | None = None
    europe_bund_10y: float | None = None
    europe_oat_10y: float | None = None
    europe_btp_10y: float | None = None
    europe_oat_bund_spread_bps: float | None = None
    europe_btp_bund_spread_bps: float | None = None
    key_takeaway: str


class FixedIncomeCurveDynamicsPillarSchema(BaseModel):
    spread_10y_2y_bps: float
    spread_10y_3m_bps: float
    spread_30y_5y_bps: float | None = None
    chg_10y2y_1m_bps: float | None = None
    chg_10y2y_3m_bps: float | None = None
    chg_10y2y_12m_bps: float | None = None
    curve_regime: str
    regime_label: str
    regime_description: str
    historical_percentile_10y2y: float
    historical_zscore_10y2y: float
    inversion_status: str


class FixedIncomeCreditRatingPointSchema(BaseModel):
    rating_id: str
    name: str
    current_oas_bps: float
    chg_1m_bps: float | None = None
    chg_3m_bps: float | None = None
    chg_6m_bps: float | None = None
    chg_12m_bps: float | None = None
    percentile_history: float = 50.0
    zscore_history: float = 0.0
    risk_assessment: str = "Neutre"


class FixedIncomeCreditSpreadsPillarSchema(BaseModel):
    ratings: dict[str, FixedIncomeCreditRatingPointSchema]
    composite_credit_regime: str
    hy_spread_bps: float
    ig_spread_bps: float
    quality_spread_hy_ig_bps: float
    narrative: str


class FixedIncomeInflationPillarSchema(BaseModel):
    breakeven_5y_pct: float
    breakeven_10y_pct: float
    forward_5y5y_pct: float
    real_yield_5y_pct: float
    real_yield_10y_pct: float
    nominal_10y_pct: float
    fisher_implied_inflation_pct: float
    chg_breakeven_10y_3m_bps: float | None = None
    breakeven_10y_percentile: float
    inflation_anchoring_assessment: str
    bond_arbitrage_verdict: str


class FixedIncomeCreditConditionsPillarSchema(BaseModel):
    nfci_index: float | None = None
    anfci_index: float | None = None
    sloos_net_tightening_pct: float | None = None
    bank_credit_growth_yoy_pct: float | None = None
    financial_stress_regime: str
    bank_lending_assessment: str


class FixedIncomeRelativeValueItemSchema(BaseModel):
    metric_id: str
    metric_name: str
    current_value: float
    historical_mean: float
    historical_percentile: float
    zscore: float
    signal: str
    interpretation: str


class FixedIncomeInsightItemSchema(BaseModel):
    insight_id: str
    dimension: str
    assessment: str
    narrative: str
    severity: str


class FixedIncomeMonitorResponse(BaseModel):
    """Institutional Multi-Pillar Fixed Income, Credit and Inflation Monitor Response."""

    as_of_date: str
    rates: FixedIncomeRatesPillarSchema
    curve: FixedIncomeCurveDynamicsPillarSchema
    credit: FixedIncomeCreditSpreadsPillarSchema
    inflation: FixedIncomeInflationPillarSchema
    credit_conditions: FixedIncomeCreditConditionsPillarSchema
    relative_value: list[FixedIncomeRelativeValueItemSchema]
    insights: list[FixedIncomeInsightItemSchema]
    methodology_notes: list[str]


class CreateFundRequest(BaseModel):
    name: str
    strategy_type: str = "semi_active"
    base_currency: str = "EUR"
    initial_cash: float = 100_000.0
    target_weights: dict[str, float]
    benchmark: dict[str, Any] | str | None = None
    ucits_mode: str = "etf_cis"
    max_cash_pct: float = 0.50
    min_cash_pct: float = 0.02
    max_equity_pct: float | None = None
    min_equity_pct: float | None = None
    portfolio_id: str | None = None
    execute_initial_allocation: bool = True


class RebalanceFundRequest(BaseModel):
    target_weights: dict[str, float]
    rationale: str
    trigger_type: str = "ai_discretionary"
    trigger_details: dict[str, Any] | None = None
    macro_context: dict[str, Any] | None = None
    author: str = "manager"


class ExecuteTradeRequest(BaseModel):
    symbol: str
    side: Literal["BUY", "SELL"]
    amount: float | None = None
    quantity: float | None = None
    rationale: str
    trigger_type: str = "ai_discretionary"
    trigger_details: dict[str, Any] | None = None
    author: str = "manager"
    fee_bps: float = 5.0


class AdjustCashRequest(BaseModel):
    amount: float
    rationale: str
    author: str = "user"


class RunEodPipelineRequest(BaseModel):
    as_of_date: str | None = None
    auto_rebalance: bool = False
    update_market_data: bool = False
    provider: Literal["stooq", "yahoo"] = "stooq"
    archive_factsheets: bool = True
    reports_dir: str = "reports/factsheets"


class FundFixingRequest(BaseModel):
    as_of_date: str | None = None

