"""Systematic strategy pipeline combining signals, allocation, and risk overlays."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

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
from portfolio_engine.strategies.regimes import (
    apply_regime_overlay,
    detect_drawdown_regime,
    detect_volatility_regime,
)
from portfolio_engine.strategies.signals import evaluate_signal_point_in_time
from portfolio_engine.strategies.strategy import CovarianceMethod, StrategyMethod
from portfolio_engine.strategies.volatility_targeting import apply_volatility_targeting


@dataclass(frozen=True, slots=True)
class SystematicStrategy:
    """Systematic strategy with signals, mathematical allocation, and overlays."""

    name: str
    method: StrategyMethod = "equal_weight"
    lookback_periods: int = 252
    lower_bounds: float = 0.0
    upper_bounds: float = 1.0
    risk_aversion: float = 3.0
    risk_free_rate: float = 0.0
    cvar_confidence: float = 0.95
    target_return: float | None = None
    fixed_weights: dict[str, float] | None = None
    covariance_estimator: CovarianceMethod = "ledoit_wolf"
    # Alpha & Trend Signal
    signal_type: str = "none"
    signal_parameters: dict[str, Any] | None = None
    # Volatility Targeting Overlay
    target_volatility: float | None = None
    volatility_lookback: int = 21
    max_leverage: float = 1.0
    # Regime Switching Overlay
    regime_type: str = "none"
    regime_parameters: dict[str, Any] | None = None
    regime_deleveraging: float = 0.50

    def __post_init__(self) -> None:
        if not self.name or not isinstance(self.name, str):
            raise ValueError("strategy name must be a non-empty string")
        if self.lookback_periods < 5:
            raise ValueError("lookback_periods must be at least 5 observations")
        if self.method == "fixed_allocation" and not self.fixed_weights:
            raise ValueError("fixed_allocation method requires non-empty fixed_weights")
        if self.target_volatility is not None and self.target_volatility <= 0.0:
            raise ValueError("target_volatility must be strictly positive")

    def generate_signals(
        self,
        prices: pd.DataFrame,
        rebalance_dates: Sequence[pd.Timestamp] | pd.DatetimeIndex,
    ) -> dict[pd.Timestamp, Allocation]:
        """Generate point-in-time target allocations at scheduled rebalance dates.

        Enforces zero look-ahead bias: At each timestamp t, only prices <= t
        are observed.
        """
        if not isinstance(prices, pd.DataFrame):
            raise TypeError("prices must be a pandas DataFrame")
        if not isinstance(prices.index, pd.DatetimeIndex):
            raise TypeError("prices must have a DatetimeIndex")
        if prices.empty:
            raise ValueError("prices DataFrame must not be empty")

        signals: dict[pd.Timestamp, Allocation] = {}
        all_assets = list(prices.columns)
        instruments = {sym: Instrument(sym) for sym in all_assets}

        for raw_date in rebalance_dates:
            t = pd.Timestamp(raw_date)
            if t not in prices.index:
                valid_idx = prices.index[prices.index <= t]
                if valid_idx.empty:
                    continue
                t = valid_idx[-1]

            history = prices.loc[:t].tail(max(self.lookback_periods + 5, 260))
            if len(history) < 5:
                continue

            # Step 1: Signal filter
            active_assets = list(all_assets)
            if self.signal_type and self.signal_type.lower() != "none":
                sig_series = evaluate_signal_point_in_time(
                    self.signal_type, history, self.signal_parameters
                )
                active_assets = [
                    sym for sym in all_assets if float(sig_series.get(sym, 0.0)) > 0.5
                ]

            if not active_assets:
                # All assets filtered out by trend/momentum signal -> 100% Cash
                signals[t] = Allocation({}, cash_weight=1.0)
                continue

            # Step 2: Base Mathematical Allocation on active assets
            active_history = history[active_assets].tail(self.lookback_periods)
            base_weights_s = self._compute_weights(active_history, active_assets)
            weights_dict = {
                sym: float(base_weights_s.get(sym, 0.0))
                for sym in active_assets
                if float(base_weights_s.get(sym, 0.0)) > 0.0
            }

            # Step 3: Regime switching risk overlay
            if self.regime_type and self.regime_type.lower() != "none":
                r_params = self.regime_parameters or {}
                is_defensive = False
                if self.regime_type == "drawdown_filter":
                    thresh = float(r_params.get("drawdown_threshold", -0.10))
                    is_defensive = detect_drawdown_regime(
                        history, drawdown_threshold=thresh
                    )
                elif self.regime_type == "volatility_filter":
                    lb = int(r_params.get("lookback_window", 21))
                    vol_th = float(r_params.get("annualized_vol_threshold", 0.25))
                    is_defensive = detect_volatility_regime(
                        history,
                        lookback_window=lb,
                        annualized_vol_threshold=vol_th,
                    )

                weights_dict = apply_regime_overlay(
                    weights_dict,
                    is_defensive_regime=is_defensive,
                    defensive_deleveraging_factor=self.regime_deleveraging,
                )

            # Step 4: Volatility targeting overlay
            if self.target_volatility is not None and weights_dict:
                weights_dict, _ = apply_volatility_targeting(
                    target_weights=weights_dict,
                    prices_history=history[list(weights_dict.keys())],
                    target_volatility=self.target_volatility,
                    lookback_periods=self.volatility_lookback,
                    max_leverage=self.max_leverage,
                )

            # Step 5: Construct valid Allocation
            alloc_dict = {
                instruments[sym]: float(w)
                for sym, w in weights_dict.items()
                if float(w) > 0.0 and sym in instruments
            }

            # Ensure sum <= max_leverage
            tot_alloc = sum(alloc_dict.values())
            if tot_alloc > self.max_leverage + 1e-6 and tot_alloc > 0:
                alloc_dict = {
                    inst: (w / tot_alloc) * self.max_leverage
                    for inst, w in alloc_dict.items()
                }
                tot_alloc = sum(alloc_dict.values())

            cash_w = max(0.0, 1.0 - tot_alloc)
            signals[t] = Allocation(alloc_dict, cash_weight=cash_w)

        return signals

    def _compute_weights(
        self, history: pd.DataFrame, assets: list[str]
    ) -> pd.Series[float]:
        if self.method == "fixed_allocation" and self.fixed_weights:
            weights = pd.Series(self.fixed_weights).reindex(assets, fill_value=0.0)
            tot = float(weights.sum())
            return (
                weights / tot
                if tot > 0
                else pd.Series(1.0 / len(assets), index=assets, dtype=float)
            )

        returns = pd.DataFrame(
            {col: simple_returns(history[col]) for col in history.columns},
            index=history.index,
        ).dropna()
        if len(returns) < 2 or len(assets) == 1:
            return pd.Series(1.0 / len(assets), index=assets, dtype=float)

        n_assets = len(assets)
        eff_ub = max(self.upper_bounds, 1.0 / n_assets)
        eff_lb = min(self.lower_bounds, 1.0 / n_assets)

        if self.method == "equal_weight":
            return equal_weight(returns.columns)

        if self.method == "minimum_cvar":
            return minimum_cvar(
                returns,
                confidence_level=self.cvar_confidence,
                lower_bounds=eff_lb,
                upper_bounds=eff_ub,
                target_return=self.target_return,
            )

        cov: pd.DataFrame
        if self.covariance_estimator == "ledoit_wolf":
            cov = ledoit_wolf_covariance(returns)
        elif self.covariance_estimator == "ewma":
            cov = ewma_covariance(returns)
        else:
            cov = sample_covariance(returns)

        if self.method == "minimum_variance":
            return minimum_variance(cov, lower_bounds=eff_lb, upper_bounds=eff_ub)

        if self.method == "mean_variance":
            mu = returns.mean()
            return mean_variance(
                mu,
                cov,
                risk_aversion=self.risk_aversion,
                lower_bounds=eff_lb,
                upper_bounds=eff_ub,
                target_return=self.target_return,
            )

        if self.method == "maximum_sharpe":
            mu = returns.mean()
            return maximum_sharpe(
                mu,
                cov,
                risk_free_rate=self.risk_free_rate,
                lower_bounds=eff_lb,
                upper_bounds=eff_ub,
            )

        if self.method == "equal_risk_contribution":
            return equal_risk_contribution(
                cov, lower_bounds=eff_lb, upper_bounds=eff_ub
            )

        if self.method == "maximum_diversification":
            return maximum_diversification(
                cov, lower_bounds=eff_lb, upper_bounds=eff_ub
            )

        if self.method == "hierarchical_risk_parity":
            return hierarchical_risk_parity(cov)

        raise ValueError(f"unsupported optimization method: {self.method}")
