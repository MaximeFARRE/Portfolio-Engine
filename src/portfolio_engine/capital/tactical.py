"""Tactical market valuation indicators and opportunistic cash deployment policies."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Mapping, Protocol

import numpy as np
import pandas as pd


class ValuationIndicator(Protocol):
    """Protocol for optimizable market valuation indicators."""

    def compute_signal(self, prices: pd.Series) -> pd.Series:
        """Compute point-in-time valuation signal in [-1.0, 1.0].

        Convention:
            +1.0 = Severely overvalued / overbought / too high (hold back capital)
             0.0 = Fairly valued / neutral
            -1.0 = Severely undervalued / oversold / deep dip (accelerate buying)
        """
        ...


@dataclass(frozen=True, slots=True)
class TrendExtensionIndicator:
    """Detects overextended markets relative to a moving average.

    Parameters
    ----------
    window : int
        Moving average window in trading days (e.g. 200 for 200-day SMA).
    overheated_threshold : float
        Percentage above SMA considered overbought (e.g. 0.10 for +10%).
    dip_threshold : float
        Percentage below SMA considered a buying opportunity (e.g. -0.05 for -5%).
    """

    window: int = 200
    overheated_threshold: float = 0.10
    dip_threshold: float = -0.05

    def __post_init__(self) -> None:
        if self.window < 5:
            raise ValueError("window must be at least 5 trading days")
        if self.overheated_threshold <= self.dip_threshold:
            raise ValueError("overheated_threshold must be strictly greater than dip_threshold")

    def compute_signal(self, prices: pd.Series) -> pd.Series:
        """Return valuation signal in [-1.0, 1.0]."""
        if len(prices) < self.window:
            return pd.Series(0.0, index=prices.index, name="signal")

        sma = prices.rolling(window=self.window, min_periods=self.window // 2).mean()
        extension = (prices - sma) / sma

        signals = pd.Series(0.0, index=prices.index, dtype=float, name="signal")
        # Overheated zone: scales from 0 to +1
        overheated_mask = extension >= self.overheated_threshold
        signals[overheated_mask] = 1.0

        # Partial overheated transition
        transition_up = (extension > 0.0) & (extension < self.overheated_threshold)
        signals[transition_up] = extension[transition_up] / self.overheated_threshold

        # Dip zone: scales from 0 to -1
        dip_mask = extension <= self.dip_threshold
        signals[dip_mask] = -1.0

        transition_down = (extension < 0.0) & (extension > self.dip_threshold)
        signals[transition_down] = extension[transition_down] / abs(self.dip_threshold)

        return signals.fillna(0.0)


@dataclass(frozen=True, slots=True)
class DrawdownDipIndicator:
    """Detects pullbacks and drawdowns from recent rolling peaks.

    Parameters
    ----------
    lookback_window : int
        Window to identify peak price (e.g. 252 for 1-year high).
    mild_dip_threshold : float
        Pullback threshold for mild buying boost (e.g. -0.05 for -5%).
    deep_dip_threshold : float
        Drawdown threshold for maximum opportunistic deployment (e.g. -0.15 for -15%).
    """

    lookback_window: int = 252
    mild_dip_threshold: float = -0.05
    deep_dip_threshold: float = -0.15

    def __post_init__(self) -> None:
        if self.lookback_window < 5:
            raise ValueError("lookback_window must be at least 5")
        if self.mild_dip_threshold <= self.deep_dip_threshold:
            raise ValueError("mild_dip_threshold must be closer to zero than deep_dip_threshold")

    def compute_signal(self, prices: pd.Series) -> pd.Series:
        """Signal: 0.0 near peak, -0.5 on mild dip, -1.0 on deep dip."""
        if prices.empty:
            return pd.Series(dtype=float)

        rolling_peak = prices.rolling(window=self.lookback_window, min_periods=1).max()
        dd = (prices - rolling_peak) / rolling_peak

        signals = pd.Series(0.0, index=prices.index, dtype=float, name="signal")
        # Near all-time high: neutral or slightly cautious
        near_high = dd > -0.02
        signals[near_high] = 0.2  # Slightly cautious at absolute peaks

        # Mild dip
        mild = (dd <= self.mild_dip_threshold) & (dd > self.deep_dip_threshold)
        signals[mild] = -0.5

        # Deep dip
        deep = dd <= self.deep_dip_threshold
        signals[deep] = -1.0

        return signals.fillna(0.0)


@dataclass(frozen=True, slots=True)
class TacticalDeploymentPolicy:
    """Controls how cash contributions or staged tranches are deployed into risk assets.

    Parameters
    ----------
    indicator : ValuationIndicator
        Indicator measuring overextension/dips.
    reference_asset : str
        Ticker symbol of the risk asset or benchmark to monitor (e.g. 'SPY' or 'URTH').
    min_deployment_rate : float
        Minimum fraction deployed when market is heavily overvalued (default: 0.20 = 20%).
    max_deployment_rate : float
        Maximum fraction deployed when market is deeply discounted (default: 2.0 = 200%, using dry powder).
    staging_asset : str
        Asset receiving deferred/cushion cash (default: 'CASH').
    """

    indicator: ValuationIndicator
    reference_asset: str
    min_deployment_rate: float = 0.25
    max_deployment_rate: float = 2.0
    staging_asset: str = "CASH"

    def __post_init__(self) -> None:
        if not (0.0 <= self.min_deployment_rate <= 1.0):
            raise ValueError("min_deployment_rate must be between 0.0 and 1.0")
        if self.max_deployment_rate < 1.0:
            raise ValueError("max_deployment_rate must be at least 1.0")

    def deployment_multiplier(self, prices: pd.Series) -> pd.Series:
        """Compute the dynamic deployment multiplier alpha_t in [min_rate, max_rate].

        - If signal == +1.0 (overheated) -> alpha_t = min_deployment_rate (e.g. 0.25).
        - If signal == 0.0 (fair value) -> alpha_t = 1.0 (standard monthly tranche).
        - If signal == -1.0 (deep dip) -> alpha_t = max_deployment_rate (e.g. 2.0).
        """
        raw_signal = self.indicator.compute_signal(prices)

        multipliers = pd.Series(1.0, index=prices.index, dtype=float, name="multiplier")
        # Signal in [-1, 0]: interpolate between 1.0 and max_deployment_rate
        dip_mask = raw_signal < 0.0
        multipliers[dip_mask] = 1.0 + (-raw_signal[dip_mask]) * (self.max_deployment_rate - 1.0)

        # Signal in [0, 1]: interpolate between 1.0 and min_deployment_rate
        hot_mask = raw_signal > 0.0
        multipliers[hot_mask] = 1.0 - raw_signal[hot_mask] * (1.0 - self.min_deployment_rate)

        return multipliers.clip(self.min_deployment_rate, self.max_deployment_rate)

    def adjust_target_weights(
        self,
        target_weights: Mapping[str, float],
        multiplier: float,
        equity_symbols: Sequence[str] | None = None,
    ) -> dict[str, float]:
        """Adjust target weights at time t based on the tactical multiplier.

        When multiplier < 1.0 (market overvalued), risk weight is reduced and
        the remainder goes into staging_asset (dry powder).
        When multiplier > 1.0 (market discounted), risk weight is boosted and
        staging asset is reduced.
        """
        clean_targets = {k: float(v) for k, v in target_weights.items()}
        total_w = sum(clean_targets.values())
        if total_w <= 0.0:
            return clean_targets

        norm_targets = {k: v / total_w for k, v in clean_targets.items()}
        result = dict(norm_targets)

        # Identify assets to modulate
        modulated = list(equity_symbols) if equity_symbols else [self.reference_asset]
        present_modulated = [s for s in modulated if s in result]
        if not present_modulated:
            return result

        total_risk_w = sum(result[s] for s in present_modulated)
        target_new_risk = total_risk_w * multiplier

        # Risk weight cannot exceed 100% unless leverage is enabled
        target_new_risk = min(max(target_new_risk, 0.0), 1.0)
        delta_risk = target_new_risk - total_risk_w

        # Opportunistic deployment can only consume available dry powder from staging asset
        current_staging = result.get(self.staging_asset, 0.0)
        if delta_risk > 0:
            delta_risk = min(delta_risk, current_staging)
            target_new_risk = total_risk_w + delta_risk

        # Proportionally adjust risk assets
        for s in present_modulated:
            ratio = result[s] / total_risk_w if total_risk_w > 0 else (1.0 / len(present_modulated))
            result[s] = result[s] + delta_risk * ratio

        # Counterbalance in staging asset
        new_staging = max(current_staging - delta_risk, 0.0)
        result[self.staging_asset] = new_staging

        # Re-normalize to 1.0
        final_sum = sum(result.values())
        if final_sum > 0:
            result = {k: v / final_sum for k, v in result.items()}

        return result
