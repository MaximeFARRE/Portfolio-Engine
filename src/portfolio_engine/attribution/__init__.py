"""Performance and risk attribution engine (Brinson-Fachler, BHB, Macro Regimes)."""

from portfolio_engine.attribution.brinson import (
    BrinsonAttributionResult,
    brinson_fachler_attribution,
    brinson_hood_beebower_attribution,
    multi_period_brinson_attribution,
)
from portfolio_engine.attribution.macro_regimes import (
    MacroRegimeAttributionSummary,
    MacroRegimePerformanceItem,
    classify_historical_macro_regimes,
    compute_macro_regime_attribution,
)

__all__ = [
    "BrinsonAttributionResult",
    "MacroRegimeAttributionSummary",
    "MacroRegimePerformanceItem",
    "brinson_fachler_attribution",
    "brinson_hood_beebower_attribution",
    "classify_historical_macro_regimes",
    "compute_macro_regime_attribution",
    "multi_period_brinson_attribution",
]

