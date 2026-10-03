"""Historical and hypothetical stress testing for portfolios and return series."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import cast

import numpy as np
import pandas as pd

from portfolio_engine.analytics.returns import (
    annualized_volatility,
    cumulative_returns,
    maximum_drawdown,
)


@dataclass(frozen=True, slots=True)
class HistoricalScenario:
    """Definition of a canonical historical market crisis period."""

    name: str
    description: str
    start_date: str
    end_date: str


HISTORICAL_SCENARIOS: dict[str, HistoricalScenario] = {
    "2000_DOTCOM": HistoricalScenario(
        name="2000_DOTCOM",
        description="Dot-Com Tech Bubble Crash (2000-2002)",
        start_date="2000-03-24",
        end_date="2002-10-09",
    ),
    "2008_GFC": HistoricalScenario(
        name="2008_GFC",
        description="Global Financial Crisis / Lehman Brothers (2007-2009)",
        start_date="2007-10-09",
        end_date="2009-03-09",
    ),
    "2011_DEBT_CRISIS": HistoricalScenario(
        name="2011_DEBT_CRISIS",
        description="US Sovereign Downgrade & Eurozone Debt Crisis (2011)",
        start_date="2011-07-22",
        end_date="2011-10-04",
    ),
    "2018_Q4": HistoricalScenario(
        name="2018_Q4",
        description="Fed Rate Hikes & Volatility Spike (Q4 2018)",
        start_date="2018-10-01",
        end_date="2018-12-24",
    ),
    "2020_COVID": HistoricalScenario(
        name="2020_COVID",
        description="Covid-19 Global Liquidity Shock (Feb-Mar 2020)",
        start_date="2020-02-19",
        end_date="2020-03-23",
    ),
    "2022_RATES": HistoricalScenario(
        name="2022_RATES",
        description="Global Rate Shock & Inflation Spike (2022)",
        start_date="2022-01-03",
        end_date="2022-10-12",
    ),
}


def historical_stress_test(
    returns: pd.Series[float] | pd.DataFrame,
    *,
    scenarios: Sequence[str | HistoricalScenario] | None = None,
    periods_per_year: float = 252.0,
) -> pd.DataFrame:
    """Evaluate return series across historical market crisis scenarios.

    For each scenario window present in the data, computes:
    - Cumulative Return
    - Maximum Drawdown
    - Annualized Volatility
    - Worst Single-Day Return
    - Start and End dates
    - Number of Trading Days

    Args:
        returns: Simple return Series or DataFrame with DatetimeIndex.
        scenarios: Scenario names (e.g. ['2008_GFC', '2020_COVID']) or
            HistoricalScenario objects. If None, all canonical scenarios are tested.
        periods_per_year: Trading periods per year for volatility annualization.

    Returns:
        pd.DataFrame indexed by scenario name with summary crisis metrics.
    """
    _validate_return_input(returns)
    idx = cast(pd.DatetimeIndex, returns.index)

    scenario_list: list[HistoricalScenario] = []
    if scenarios is None:
        scenario_list = list(HISTORICAL_SCENARIOS.values())
    else:
        for item in scenarios:
            if isinstance(item, str):
                key = item.strip().upper()
                if key not in HISTORICAL_SCENARIOS:
                    supported = list(HISTORICAL_SCENARIOS.keys())
                    raise ValueError(
                        f"unknown scenario '{item}'; supported: {supported}"
                    )
                scenario_list.append(HISTORICAL_SCENARIOS[key])
            elif isinstance(item, HistoricalScenario):
                scenario_list.append(item)
            else:
                raise TypeError(
                    "scenarios must contain strings or HistoricalScenario objects"
                )

    is_single = isinstance(returns, pd.Series)
    df_returns: pd.DataFrame = (
        returns.to_frame() if isinstance(returns, pd.Series) else returns
    )

    results: list[dict[str, object]] = []

    for scen in scenario_list:
        start_ts = pd.Timestamp(scen.start_date, tz=idx.tz)
        end_ts = pd.Timestamp(scen.end_date, tz=idx.tz)

        # Slice scenario window
        mask = (df_returns.index >= start_ts) & (df_returns.index <= end_ts)
        sliced = df_returns.loc[mask]
        if sliced.empty:
            continue

        for col in list(sliced.columns):
            series = cast("pd.Series[float]", sliced[col].dropna())
            if series.empty:
                continue

            cum_ret = float(cumulative_returns(series).iloc[-1])
            max_dd = float(maximum_drawdown(series))
            vol = (
                float(annualized_volatility(series, periods_per_year=periods_per_year))
                if len(series) > 1
                else 0.0
            )
            worst_day = float(series.min())

            row: dict[str, object] = {
                "scenario": scen.name,
                "description": scen.description,
                "start": series.index[0].date().isoformat(),
                "end": series.index[-1].date().isoformat(),
                "observations": len(series),
                "cumulative_return": cum_ret,
                "max_drawdown": max_dd,
                "annualized_volatility": vol,
                "worst_day": worst_day,
            }
            if not is_single:
                row["asset"] = col
            results.append(row)

    if not results:
        cols = [
            "scenario",
            "description",
            "start",
            "end",
            "observations",
            "cumulative_return",
            "max_drawdown",
            "annualized_volatility",
            "worst_day",
        ]
        if not is_single:
            cols.insert(1, "asset")
        return pd.DataFrame(columns=cols)

    res_df = pd.DataFrame(results)
    return res_df


def hypothetical_stress_test(
    weights: pd.Series[float] | Mapping[str, float],
    shocks: Mapping[str, float],
) -> float:
    """Calculate instantaneous portfolio return under hypothetical asset shocks.

    Args:
        weights: Portfolio asset weights (e.g. {'SPY': 0.60, 'TLT': 0.40}).
        shocks: Hypothetical shocks per asset (e.g. {'SPY': -0.20, 'TLT': 0.05}).

    Returns:
        float: Instantaneous portfolio return under the shock (e.g. -0.10 for -10%).
    """
    w_dict: dict[str, float]
    if isinstance(weights, pd.Series):
        w_dict = {str(k): float(v) for k, v in weights.to_dict().items()}
    elif isinstance(weights, Mapping):
        w_dict = {str(k): float(v) for k, v in weights.items()}
    else:
        raise TypeError("weights must be a pandas Series or Mapping")

    if not w_dict:
        raise ValueError("weights must not be empty")

    total_shock = 0.0
    for asset, weight in w_dict.items():
        if not np.isfinite(weight):
            raise ValueError(f"weight for '{asset}' must be finite")
        if asset not in shocks:
            raise ValueError(f"shock missing for asset '{asset}'")
        shock_val = float(shocks[asset])
        if not np.isfinite(shock_val):
            raise ValueError(f"shock for '{asset}' must be finite")
        total_shock += float(weight) * shock_val

    return total_shock


def factor_stress_test(
    weights: pd.Series[float] | Mapping[str, float],
    factor_loadings: pd.DataFrame,
    factor_shocks: Mapping[str, float],
) -> float:
    """Calculate instantaneous portfolio shock propagated through factor exposures.

    Asset shock is computed as:
        Delta r_i = sum_k (beta_{i, k} * Delta f_k)
    Portfolio shock:
        Delta R_p = sum_i (w_i * Delta r_i)

    Args:
        weights: Portfolio asset weights.
        factor_loadings: DataFrame of factor betas (assets x factors).
        factor_shocks: Mapping of factor shocks (e.g. {'EQUITY': -0.25}).

    Returns:
        float: Expected instantaneous portfolio shock under factor shifts.
    """
    if not isinstance(factor_loadings, pd.DataFrame):
        raise TypeError("factor_loadings must be a pandas DataFrame")
    if factor_loadings.empty:
        raise ValueError("factor_loadings must not be empty")

    if isinstance(weights, pd.Series):
        w_series = weights
    elif isinstance(weights, Mapping):
        w_series = pd.Series(dict(weights), dtype=float)
    else:
        raise TypeError("weights must be a pandas Series or Mapping")

    if not w_series.index.isin(factor_loadings.index).all():
        missing = set(w_series.index) - set(factor_loadings.index)
        raise ValueError(f"missing factor loadings for assets: {missing}")

    # Compute asset shocks: factor_loadings @ factor_shocks
    factors = factor_loadings.columns
    f_shocks = np.array(
        [float(factor_shocks.get(str(f), 0.0)) for f in factors], dtype=float
    )
    if not np.isfinite(f_shocks).all():
        raise ValueError("factor shocks must be finite")

    betas = factor_loadings.loc[w_series.index].to_numpy(dtype=float)
    asset_shocks = betas @ f_shocks

    w_arr = w_series.to_numpy(dtype=float)
    if not np.isfinite(w_arr).all():
        raise ValueError("weights must be finite")

    return float(w_arr @ asset_shocks)


def _validate_return_input(returns: pd.Series[float] | pd.DataFrame) -> None:
    if not isinstance(returns, (pd.Series, pd.DataFrame)):
        raise TypeError("returns must be a pandas Series or DataFrame")
    if returns.empty:
        raise ValueError("returns must not be empty")
    if not isinstance(returns.index, pd.DatetimeIndex):
        raise ValueError("returns must have a DatetimeIndex")
    if returns.index.has_duplicates or not returns.index.is_monotonic_increasing:
        raise ValueError("returns index must be strictly increasing and unique")
    arr = returns.to_numpy(dtype=float)
    if not np.isfinite(arr).all():
        raise ValueError("returns must be finite")
