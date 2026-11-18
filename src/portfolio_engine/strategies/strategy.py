"""Systematic portfolio allocation strategy abstractions."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol, runtime_checkable

import pandas as pd

from portfolio_engine.analytics.returns import simple_returns
from portfolio_engine.core.instruments import Instrument
from portfolio_engine.optimization.weights import (
    equal_risk_contribution,
    equal_weight,
    hierarchical_risk_parity,
    maximum_diversification,
    maximum_sharpe,
    mean_variance,
    minimum_cvar,
    minimum_variance,
)
from portfolio_engine.portfolio.state import Allocation
from portfolio_engine.risk.covariance import (
    ewma_covariance,
    ledoit_wolf_covariance,
    sample_covariance,
)

StrategyMethod = Literal[
    "equal_weight",
    "minimum_variance",
    "mean_variance",
    "maximum_sharpe",
    "equal_risk_contribution",
    "maximum_diversification",
    "hierarchical_risk_parity",
    "minimum_cvar",
    "fixed_allocation",
]

CovarianceMethod = Literal["ledoit_wolf", "sample", "ewma"]


@runtime_checkable
class PortfolioStrategy(Protocol):
    """Protocol for systematic portfolio allocation rules."""

    @property
    def name(self) -> str:
        """Descriptive identifier of the strategy configuration."""
        ...

    def generate_signals(
        self,
        prices: pd.DataFrame,
        rebalance_dates: Sequence[pd.Timestamp] | pd.DatetimeIndex,
    ) -> dict[pd.Timestamp, Allocation]:
        """Generate point-in-time target allocations at scheduled rebalance dates.

        For each date t in rebalance_dates, the strategy may ONLY consume
        market observations where timestamp <= t. The resulting Allocation
        is dated t and is executed at t+1 by the backtest engine.
        """
        ...


@dataclass(frozen=True, slots=True)
class OptimizationStrategy:
    """Strategy that computes target allocations using existing portfolio optimizers."""

    name: str
    method: StrategyMethod
    lookback_periods: int = 252
    lower_bounds: float = 0.0
    upper_bounds: float = 1.0
    risk_aversion: float = 3.0
    risk_free_rate: float = 0.0
    cvar_confidence: float = 0.95
    target_return: float | None = None
    fixed_weights: dict[str, float] | None = None
    covariance_estimator: CovarianceMethod = "ledoit_wolf"

    def __post_init__(self) -> None:
        if not self.name or not isinstance(self.name, str):
            raise ValueError("strategy name must be a non-empty string")
        if self.lookback_periods < 5:
            raise ValueError("lookback_periods must be at least 5 observations")
        if self.method == "fixed_allocation" and not self.fixed_weights:
            raise ValueError("fixed_allocation method requires non-empty fixed_weights")

    def generate_signals(
        self,
        prices: pd.DataFrame,
        rebalance_dates: Sequence[pd.Timestamp] | pd.DatetimeIndex,
    ) -> dict[pd.Timestamp, Allocation]:
        """Generate target allocations strictly from data available at or before t."""
        if not isinstance(prices, pd.DataFrame):
            raise TypeError("prices must be a pandas DataFrame")
        if not isinstance(prices.index, pd.DatetimeIndex):
            raise TypeError("prices must have a DatetimeIndex")
        if prices.empty:
            raise ValueError("prices DataFrame must not be empty")

        signals: dict[pd.Timestamp, Allocation] = {}
        assets = list(prices.columns)
        instruments = {sym: Instrument(sym) for sym in assets}

        for raw_date in rebalance_dates:
            t = pd.Timestamp(raw_date)
            if t not in prices.index:
                # Find the latest available market observation on or before t
                valid_idx = prices.index[prices.index <= t]
                if valid_idx.empty:
                    continue
                t = valid_idx[-1]

            history = prices.loc[:t].tail(self.lookback_periods)
            if len(history) < 2 and self.method != "fixed_allocation":
                continue

            weights = self._compute_weights(history, assets)
            alloc_dict = {
                instruments[sym]: float(weights.get(sym, 0.0))
                for sym in assets
                if weights.get(sym, 0.0) > 0.0
            }
            # Normalize to ensure sum is exactly 1.0 within tolerance
            tot = sum(alloc_dict.values())
            if tot > 0.0:
                alloc_dict = {inst: w / tot for inst, w in alloc_dict.items()}
            signals[t] = Allocation(alloc_dict)

        return signals

    def _compute_weights(
        self, history: pd.DataFrame, assets: list[str]
    ) -> pd.Series[float]:
        if self.method == "fixed_allocation" and self.fixed_weights:
            weights = pd.Series(self.fixed_weights).reindex(assets, fill_value=0.0)
            return weights / float(weights.sum())

        returns = pd.DataFrame(
            {col: simple_returns(history[col]) for col in history.columns},
            index=history.index,
        ).dropna()
        if len(returns) < 2:
            return pd.Series(1.0 / len(assets), index=assets, dtype=float)

        if self.method == "equal_weight":
            return equal_weight(returns.columns)

        if self.method == "minimum_cvar":
            return minimum_cvar(
                returns,
                confidence_level=self.cvar_confidence,
                lower_bounds=self.lower_bounds,
                upper_bounds=self.upper_bounds,
                target_return=self.target_return,
            )

        # Estimate covariance matrix
        cov: pd.DataFrame
        if self.covariance_estimator == "ledoit_wolf":
            cov = ledoit_wolf_covariance(returns)
        elif self.covariance_estimator == "ewma":
            cov = ewma_covariance(returns)
        else:
            cov = sample_covariance(returns)

        if self.method == "minimum_variance":
            return minimum_variance(
                cov, lower_bounds=self.lower_bounds, upper_bounds=self.upper_bounds
            )

        if self.method == "mean_variance":
            mu = returns.mean()
            return mean_variance(
                mu,
                cov,
                risk_aversion=self.risk_aversion,
                lower_bounds=self.lower_bounds,
                upper_bounds=self.upper_bounds,
                target_return=self.target_return,
            )

        if self.method == "maximum_sharpe":
            mu = returns.mean()
            return maximum_sharpe(
                mu,
                cov,
                risk_free_rate=self.risk_free_rate,
                lower_bounds=self.lower_bounds,
                upper_bounds=self.upper_bounds,
            )

        if self.method == "equal_risk_contribution":
            return equal_risk_contribution(
                cov, lower_bounds=self.lower_bounds, upper_bounds=self.upper_bounds
            )

        if self.method == "maximum_diversification":
            return maximum_diversification(
                cov, lower_bounds=self.lower_bounds, upper_bounds=self.upper_bounds
            )

        if self.method == "hierarchical_risk_parity":
            return hierarchical_risk_parity(cov)

        raise ValueError(f"unsupported optimization method: {self.method}")
