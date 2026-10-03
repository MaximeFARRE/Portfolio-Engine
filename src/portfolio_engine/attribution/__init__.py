"""Performance and risk attribution engine (Brinson-Fachler, BHB)."""

from portfolio_engine.attribution.brinson import (
    BrinsonAttributionResult,
    brinson_fachler_attribution,
    brinson_hood_beebower_attribution,
    multi_period_brinson_attribution,
)

__all__ = [
    "BrinsonAttributionResult",
    "brinson_fachler_attribution",
    "brinson_hood_beebower_attribution",
    "multi_period_brinson_attribution",
]
