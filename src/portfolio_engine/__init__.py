"""Portfolio Research Engine package."""

from __future__ import annotations

# Defensive imports for lightweight cloud runtimes (e.g. Vercel Serverless Function)
# where heavy scientific libraries (numpy, scipy, scikit-learn, cvxpy, duckdb) are not bundled.

try:
    from portfolio_engine.analytics import (
        annualized_arithmetic_return,
        annualized_volatility,
        cagr,
        calmar_ratio,
        cumulative_returns,
        drawdown_series,
        log_returns,
        maximum_drawdown,
        sharpe_ratio,
        simple_returns,
        sortino_ratio,
    )
except (ImportError, ModuleNotFoundError):
    pass

try:
    from portfolio_engine.attribution import (
        BrinsonAttributionResult,
        brinson_fachler_attribution,
        brinson_hood_beebower_attribution,
        multi_period_brinson_attribution,
    )
except (ImportError, ModuleNotFoundError):
    pass

try:
    from portfolio_engine.backtest import (
        BacktestResult,
        ExecutedFill,
        ExecutionConfig,
        Fill,
        Order,
        apply_financing,
        execute_orders,
        orders_for_target,
        run_backtest,
    )
except (ImportError, ModuleNotFoundError):
    pass

from portfolio_engine.core import Instrument, configure_logging

try:
    from portfolio_engine.data import (
        AssetClass,
        BaseDataProvider,
        CorporateAction,
        CorporateActionType,
        DataStore,
        FredProvider,
        InstrumentRecord,
        MacroPoint,
        MarketBar,
        MsciProvider,
        StooqProvider,
        YahooProvider,
        compute_total_return_series,
        get_default_datastore,
        load_yahoo_adjusted_close,
        load_yahoo_close,
    )
except (ImportError, ModuleNotFoundError):
    pass

try:
    from portfolio_engine.estimation import (
        BlackLittermanResult,
        black_litterman_posterior,
        equilibrium_returns,
        view_uncertainty_from_confidences,
    )
except (ImportError, ModuleNotFoundError):
    pass

try:
    from portfolio_engine.factors import (
        FactorRegressionResult,
        FactorRiskDecomposition,
        capm_regression,
        factor_risk_decomposition,
        fit_factor_model,
    )
except (ImportError, ModuleNotFoundError):
    pass

try:
    from portfolio_engine.optimization import (
        equal_risk_contribution,
        equal_weight,
        feasible_return_range,
        hierarchical_risk_parity,
        maximum_diversification,
        maximum_sharpe,
        mean_variance,
        minimum_cvar,
        minimum_variance,
    )
except (ImportError, ModuleNotFoundError):
    pass

try:
    from portfolio_engine.portfolio import (
        Allocation,
        Portfolio,
        Position,
        portfolio_nav_series,
        rebalance,
    )
except (ImportError, ModuleNotFoundError):
    pass

try:
    from portfolio_engine.reporting import (
        AlertSeverity,
        AllocationDrift,
        BenchmarkComparisonSummary,
        MonitoringAlert,
        PerformanceSummary,
        PortfolioTearsheet,
        RiskLimits,
        TailRiskSummary,
        check_allocation_drift,
        check_portfolio_health,
        generate_tearsheet,
        tearsheet_to_html,
        tearsheet_to_json,
        tearsheet_to_markdown,
    )
except (ImportError, ModuleNotFoundError):
    pass

try:
    from portfolio_engine.research import (
        CandidateRecord,
        ExperimentRecord,
        ExperimentRegistry,
        ResearchTournament,
        TournamentConfig,
        non_dominated_sort,
    )
except (ImportError, ModuleNotFoundError):
    pass

try:
    from portfolio_engine.risk import (
        component_risk_contribution,
        compute_portfolio_correlation_analytics,
        diversification_ratio,
        effective_number_of_bets,
        ewma_covariance,
        historical_cvar,
        historical_var,
        ledoit_wolf_covariance,
        marginal_risk_contribution,
        portfolio_volatility,
        risk_contributions,
        sample_covariance,
    )
except (ImportError, ModuleNotFoundError):
    pass

try:
    from portfolio_engine.strategies import (
        OptimizationStrategy,
        PortfolioStrategy,
        StrategyDefinition,
        StrategyRegistry,
        SystematicStrategy,
        compile_strategy,
    )
except (ImportError, ModuleNotFoundError):
    pass

try:
    from portfolio_engine.validation import (
        HISTORICAL_SCENARIOS,
        BenchmarkComparison,
        HistoricalScenario,
        RobustnessReport,
        TimeSplit,
        WalkForwardResult,
        block_bootstrap_returns,
        bootstrap_portfolio_metrics,
        compare_to_benchmark,
        evaluate_cost_sensitivity,
        factor_stress_test,
        find_breakeven_cost,
        historical_stress_test,
        hypothetical_stress_test,
        monte_carlo_multivariate_returns,
        monte_carlo_portfolio_trajectories,
        parameter_sensitivity,
        robustness_report,
        rolling_oos_splits,
        train_test_split,
        walk_forward_backtest,
        walk_forward_evaluate,
        walk_forward_splits,
    )
except (ImportError, ModuleNotFoundError):
    pass

__all__ = [
    "AlertSeverity",
    "Allocation",
    "AllocationDrift",
    "annualized_arithmetic_return",
    "annualized_volatility",
    "apply_financing",
    "AssetClass",
    "BacktestResult",
    "BaseDataProvider",
    "BenchmarkComparison",
    "BenchmarkComparisonSummary",
    "black_litterman_posterior",
    "BlackLittermanResult",
    "block_bootstrap_returns",
    "bootstrap_portfolio_metrics",
    "BrinsonAttributionResult",
    "brinson_fachler_attribution",
    "brinson_hood_beebower_attribution",
    "cagr",
    "calmar_ratio",
    "CandidateRecord",
    "capm_regression",
    "check_allocation_drift",
    "check_portfolio_health",
    "compare_to_benchmark",
    "compile_strategy",
    "component_risk_contribution",
    "compute_portfolio_correlation_analytics",
    "compute_total_return_series",
    "configure_logging",
    "CorporateAction",
    "CorporateActionType",
    "cumulative_returns",
    "DataStore",
    "diversification_ratio",
    "drawdown_series",
    "effective_number_of_bets",
    "equal_risk_contribution",
    "equal_weight",
    "feasible_return_range",
    "equilibrium_returns",
    "evaluate_cost_sensitivity",
    "ewma_covariance",
    "ExecutedFill",
    "execute_orders",
    "ExecutionConfig",
    "ExperimentRecord",
    "ExperimentRegistry",
    "FactorRegressionResult",
    "FactorRiskDecomposition",
    "factor_risk_decomposition",
    "factor_stress_test",
    "Fill",
    "find_breakeven_cost",
    "fit_factor_model",
    "FredProvider",
    "generate_tearsheet",
    "get_default_datastore",
    "hierarchical_risk_parity",
    "historical_cvar",
    "HISTORICAL_SCENARIOS",
    "HistoricalScenario",
    "historical_stress_test",
    "historical_var",
    "hypothetical_stress_test",
    "Instrument",
    "InstrumentRecord",
    "ledoit_wolf_covariance",
    "load_yahoo_adjusted_close",
    "load_yahoo_close",
    "log_returns",
    "MacroPoint",
    "marginal_risk_contribution",
    "MarketBar",
    "MsciProvider",
    "maximum_drawdown",
    "maximum_diversification",
    "maximum_sharpe",
    "mean_variance",
    "minimum_cvar",
    "minimum_variance",
    "MonitoringAlert",
    "monte_carlo_multivariate_returns",
    "monte_carlo_portfolio_trajectories",
    "multi_period_brinson_attribution",
    "non_dominated_sort",
    "OptimizationStrategy",
    "Order",
    "orders_for_target",
    "parameter_sensitivity",
    "PerformanceSummary",
    "Portfolio",
    "portfolio_nav_series",
    "PortfolioStrategy",
    "PortfolioTearsheet",
    "portfolio_volatility",
    "Position",
    "rebalance",
    "ResearchTournament",
    "risk_contributions",
    "RiskLimits",
    "RobustnessReport",
    "robustness_report",
    "rolling_oos_splits",
    "run_backtest",
    "sample_covariance",
    "sharpe_ratio",
    "simple_returns",
    "sortino_ratio",
    "StooqProvider",
    "StrategyDefinition",
    "StrategyRegistry",
    "SystematicStrategy",
    "TailRiskSummary",
    "tearsheet_to_html",
    "tearsheet_to_json",
    "tearsheet_to_markdown",
    "TimeSplit",
    "TournamentConfig",
    "train_test_split",
    "view_uncertainty_from_confidences",
    "walk_forward_backtest",
    "walk_forward_evaluate",
    "WalkForwardResult",
    "walk_forward_splits",
    "YahooProvider",
]
