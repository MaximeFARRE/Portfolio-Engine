"""Financial returns, risk-adjusted performance, and regional equity analytics."""

from portfolio_engine.analytics.commodity_monitor import (
    CommodityInsightItem,
    CommodityMarketMonitorResult,
    CommodityProfile,
    CommodityRelativeRatioItem,
    compute_commodity_market_monitor,
    compute_commodity_profile,
    compute_cot_positioning_metrics,
    compute_real_price_series,
    compute_relative_ratios,
)
from portfolio_engine.analytics.price_indicators import calculate_price_indicators
from portfolio_engine.analytics.ohlc_indicators import calculate_adjusted_ohlc_indicators
from portfolio_engine.analytics.bce_market_indicators import (
    calculate_bce_market_indicators,
)
from portfolio_engine.analytics.market_feature_store import load_market_feature_panel
from portfolio_engine.analytics.market_features import MARKET_FEATURE_VERSION
from portfolio_engine.analytics.regional_equity import (
    RegionalEquityMonitorResult,
    RegionalEquityProfile,
    RegionalRelativeSpread,
    calculate_percentile_vs_history,
    calculate_zscore_vs_history,
    classify_cli_cycle_phase,
    compute_cli_dynamics,
    compute_regional_equity_monitor,
    compute_relative_spreads,
    expanding_percentile,
    expanding_zscore,
)
from portfolio_engine.analytics.returns import (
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
from portfolio_engine.analytics.vix_indicators import (
    calculate_vix_curve_indicators,
    calculate_vix_indicators,
)

__all__ = [
    "CommodityInsightItem",
    "CommodityMarketMonitorResult",
    "CommodityProfile",
    "CommodityRelativeRatioItem",
    "RegionalEquityMonitorResult",
    "RegionalEquityProfile",
    "RegionalRelativeSpread",
    "annualized_arithmetic_return",
    "annualized_volatility",
    "calculate_bce_market_indicators",
    "load_market_feature_panel",
    "MARKET_FEATURE_VERSION",
    "calculate_adjusted_ohlc_indicators",
    "calculate_vix_curve_indicators",
    "cagr",
    "calculate_price_indicators",
    "calculate_vix_indicators",
    "calculate_percentile_vs_history",
    "calculate_zscore_vs_history",
    "calmar_ratio",
    "classify_cli_cycle_phase",
    "compute_cli_dynamics",
    "compute_commodity_market_monitor",
    "compute_commodity_profile",
    "compute_cot_positioning_metrics",
    "compute_real_price_series",
    "compute_regional_equity_monitor",
    "compute_relative_ratios",
    "compute_relative_spreads",
    "cumulative_returns",
    "drawdown_series",
    "expanding_percentile",
    "expanding_zscore",
    "log_returns",
    "maximum_drawdown",
    "sharpe_ratio",
    "simple_returns",
    "sortino_ratio",
]

