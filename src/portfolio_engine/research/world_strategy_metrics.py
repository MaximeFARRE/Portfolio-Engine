"""Performance summary for World state-strategy research."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from portfolio_engine.analytics.returns import (
    annualized_volatility,
    cagr,
    maximum_drawdown,
)


@dataclass(frozen=True, slots=True)
class WorldStrategyMetrics:
    cagr: float
    volatility: float
    max_drawdown: float


def world_strategy_metrics(nav: pd.Series[float]) -> WorldStrategyMetrics:
    """Summarize a NAV using calendar CAGR and 252-session risk conventions."""
    returns = nav.pct_change().dropna()
    return WorldStrategyMetrics(
        cagr=float(cagr(nav, days_per_year=365.25)),
        volatility=float(annualized_volatility(returns)),
        max_drawdown=float(maximum_drawdown(returns)),
    )
