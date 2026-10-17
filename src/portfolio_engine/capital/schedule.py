"""Models for capital flows, periodic savings plans, and staged market entry."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Literal, Mapping

import numpy as np
import pandas as pd


@dataclass(frozen=True, slots=True)
class SavingsPlanConfig:
    """Configuration for periodic savings contributions with annual indexation.

    Parameters
    ----------
    monthly_contribution : float
        Base monthly amount to contribute (must be strictly positive).
    annual_growth_rate : float
        Year-over-year growth rate of contributions (e.g. 0.10 for +10%/year).
        Can be 0.0 for static contributions.
    day_of_month : int
        Target calendar day for monthly contribution (1-28, default: 1).
        Contribution occurs on the first trading session on or after this day.
    start_date : pd.Timestamp | str | None
        Optional start date for contributions. If None, starts with the simulation.
    end_date : pd.Timestamp | str | None
        Optional end date for contributions.
    """

    monthly_contribution: float
    annual_growth_rate: float = 0.0
    day_of_month: int = 1
    start_date: pd.Timestamp | str | None = None
    end_date: pd.Timestamp | str | None = None

    def __post_init__(self) -> None:
        if not isfinite(self.monthly_contribution) or self.monthly_contribution <= 0.0:
            raise ValueError("monthly_contribution must be finite and strictly positive")
        if not isfinite(self.annual_growth_rate) or self.annual_growth_rate < -0.99:
            raise ValueError("annual_growth_rate must be finite and >= -0.99")
        if not 1 <= self.day_of_month <= 28:
            raise ValueError("day_of_month must be an integer between 1 and 28")


@dataclass(frozen=True, slots=True)
class StagedEntryConfig:
    """Configuration for staged market entry (phased deployment of lump-sum capital).

    Parameters
    ----------
    total_capital : float
        Total capital to be deployed over time (must be strictly positive).
    duration_months : int
        Number of calendar months over which the capital is deployed (>= 1).
    staging_asset : str
        Temporary parking asset (e.g., 'CASH', or a money-market/short-term bond ticker).
        Default is 'CASH'.
    deployment_profile : Literal['linear', 'front_loaded', 'back_loaded']
        Trajectory of target allocation transition. Default is 'linear'.
    """

    total_capital: float
    duration_months: int
    staging_asset: str = "CASH"
    deployment_profile: Literal["linear", "front_loaded", "back_loaded"] = "linear"

    def __post_init__(self) -> None:
        if not isfinite(self.total_capital) or self.total_capital <= 0.0:
            raise ValueError("total_capital must be finite and strictly positive")
        if self.duration_months < 1:
            raise ValueError("duration_months must be at least 1")
        if not self.staging_asset.strip():
            raise ValueError("staging_asset cannot be empty")


@dataclass(frozen=True, slots=True)
class CapitalFlowSchedule:
    """Manages cash deposits and staged allocation weights across a backtest calendar."""

    initial_lump_sum: float = 0.0
    staged_entry: StagedEntryConfig | None = None
    savings_plan: SavingsPlanConfig | None = None

    def __post_init__(self) -> None:
        if not isfinite(self.initial_lump_sum) or self.initial_lump_sum < 0.0:
            raise ValueError("initial_lump_sum must be finite and non-negative")
        if self.staged_entry is not None and self.initial_lump_sum > 0.0:
            if abs(self.staged_entry.total_capital - self.initial_lump_sum) > 1e-4:
                raise ValueError(
                    "staged_entry.total_capital must match initial_lump_sum when both are supplied"
                )

    def total_initial_capital(self) -> float:
        """Return the lump sum available at the beginning of the simulation."""
        if self.staged_entry is not None:
            return self.staged_entry.total_capital
        return self.initial_lump_sum

    def generate_cash_flows(self, calendar: pd.DatetimeIndex) -> pd.Series:
        """Generate a point-in-time Series of external cash contributions on trading days.

        Parameters
        ----------
        calendar : pd.DatetimeIndex
            The trading calendar (e.g. closing bar timestamps).

        Returns
        -------
        pd.Series
            Net external cash flow injected on each date. 0.0 on dates without contribution.
        """
        if calendar.empty:
            return pd.Series(dtype=float, name="cash_flow")

        flows = pd.Series(0.0, index=calendar, dtype=float, name="cash_flow")
        start_date = calendar[0]

        # Initial lump sum at t=0
        init_capital = self.total_initial_capital()
        if init_capital > 0.0:
            flows.iloc[0] += init_capital

        if self.savings_plan is None:
            return flows

        cfg = self.savings_plan
        plan_start = pd.Timestamp(cfg.start_date) if cfg.start_date is not None else start_date
        plan_end = pd.Timestamp(cfg.end_date) if cfg.end_date is not None else calendar[-1]

        # Group calendar by (year, month) to identify the first trading day on/after day_of_month
        monthly_groups = calendar.to_series().groupby([calendar.year, calendar.month])

        first_flow_year: int | None = None
        for (year, month), dates in monthly_groups:
            # Filter dates on or after target day_of_month
            eligible = dates[dates.dt.day >= cfg.day_of_month]
            if eligible.empty:
                # If target day is beyond all trading days in month, take the last trading day of the month
                target_date = dates.iloc[-1]
            else:
                target_date = eligible.iloc[0]

            if target_date < plan_start or target_date > plan_end:
                continue

            # First date of initial lump sum doesn't get duplicate monthly flow if it's the exact same bar and lump sum > 0
            # unless start_date is explicitly defined
            if target_date == calendar[0] and init_capital > 0.0 and cfg.start_date is None:
                continue

            if first_flow_year is None:
                first_flow_year = year

            # Years elapsed for annual growth indexation
            # Formula: (year - first_flow_year) or elapsed 12-month periods
            years_elapsed = max(0, year - first_flow_year)
            monthly_amount = cfg.monthly_contribution * ((1.0 + cfg.annual_growth_rate) ** years_elapsed)

            flows.loc[target_date] += monthly_amount

        return flows

    def calculate_staged_weights(
        self,
        calendar: pd.DatetimeIndex,
        target_weights: Mapping[str, float],
    ) -> pd.DataFrame:
        """Calculate time-varying asset weights during staged market entry.

        If no staged_entry is configured, returns target_weights constant across time.
        During staged entry, the portfolio allocation smoothly shifts from 100% staging_asset
        to target_weights over `duration_months`.
        """
        if calendar.empty:
            return pd.DataFrame()

        clean_targets = {k: float(v) for k, v in target_weights.items()}
        target_sum = sum(clean_targets.values())
        if target_sum <= 0.0:
            raise ValueError("target_weights sum must be positive")
        norm_targets = {k: v / target_sum for k, v in clean_targets.items()}

        all_assets = set(norm_targets.keys())
        staging = "CASH"
        if self.staged_entry is not None:
            staging = self.staged_entry.staging_asset
        all_assets.add(staging)

        df = pd.DataFrame(0.0, index=calendar, columns=sorted(all_assets), dtype=float)

        if self.staged_entry is None or self.staged_entry.duration_months <= 0:
            for k, v in norm_targets.items():
                df[k] = v
            return df

        # Staged transition over duration_months
        start_date = calendar[0]
        end_transition = start_date + pd.DateOffset(months=self.staged_entry.duration_months)
        total_days = max((end_transition - start_date).days, 1)

        profile = self.staged_entry.deployment_profile
        for date in calendar:
            if date >= end_transition:
                progress = 1.0
            else:
                elapsed_days = (date - start_date).days
                raw_ratio = min(max(elapsed_days / total_days, 0.0), 1.0)
                if profile == "linear":
                    progress = raw_ratio
                elif profile == "front_loaded":
                    progress = np.sqrt(raw_ratio)
                elif profile == "back_loaded":
                    progress = raw_ratio**2
                else:
                    progress = raw_ratio

            # progress in [0, 1]: 0 means 100% staging asset, 1 means 100% target allocation
            for k, v in norm_targets.items():
                df.loc[date, k] = v * progress

            staging_weight = 1.0 - progress
            df.loc[date, staging] = df.loc[date, staging] + staging_weight

        return df
