"""Parameter estimation and prior-view blending models."""

from portfolio_engine.estimation.black_litterman import (
    BlackLittermanResult,
    black_litterman_posterior,
    equilibrium_returns,
    view_uncertainty_from_confidences,
)

__all__ = [
    "BlackLittermanResult",
    "black_litterman_posterior",
    "equilibrium_returns",
    "view_uncertainty_from_confidences",
]
