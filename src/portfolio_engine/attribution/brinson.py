"""Brinson-Fachler, Brinson-Hood-Beebower, and multi-period attribution."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd


@dataclass(frozen=True, slots=True)
class BrinsonAttributionResult:
    """Breakdown of active return into Allocation, Selection, and Interaction."""

    portfolio_return: float
    benchmark_return: float
    excess_return: float
    allocation_effect: pd.Series[float]
    selection_effect: pd.Series[float]
    interaction_effect: pd.Series[float]
    total_allocation: float
    total_selection: float
    total_interaction: float
    summary: pd.DataFrame


def brinson_fachler_attribution(
    portfolio_weights: pd.Series[float] | Mapping[str, float],
    benchmark_weights: pd.Series[float] | Mapping[str, float],
    portfolio_returns: pd.Series[float] | Mapping[str, float],
    benchmark_returns: pd.Series[float] | Mapping[str, float],
) -> BrinsonAttributionResult:
    """Compute single-period Brinson-Fachler performance attribution.

    Formulas:
        R_B = sum_i (w_b,i * r_b,i)
        R_P = sum_i (w_p,i * r_p,i)
        Allocation_i = (w_p,i - w_b,i) * (r_b,i - R_B)
        Selection_i = w_b,i * (r_p,i - r_b,i)
        Interaction_i = (w_p,i - w_b,i) * (r_p,i - r_b,i)
        Excess Return = R_P - R_B = sum_i (Allocation + Selection + Interaction)

    Args:
        portfolio_weights: Weight per segment/sector in the portfolio.
        benchmark_weights: Weight per segment/sector in the benchmark.
        portfolio_returns: Return of each segment in the portfolio.
        benchmark_returns: Return of each segment in the benchmark.

    Returns:
        BrinsonAttributionResult containing detailed active return decomposition.
    """
    return _compute_brinson(
        portfolio_weights,
        benchmark_weights,
        portfolio_returns,
        benchmark_returns,
        method="fachler",
    )


def brinson_hood_beebower_attribution(
    portfolio_weights: pd.Series[float] | Mapping[str, float],
    benchmark_weights: pd.Series[float] | Mapping[str, float],
    portfolio_returns: pd.Series[float] | Mapping[str, float],
    benchmark_returns: pd.Series[float] | Mapping[str, float],
) -> BrinsonAttributionResult:
    """Compute single-period Brinson-Hood-Beebower (BHB) performance attribution.

    Formulas:
        Allocation_i = (w_p,i - w_b,i) * r_b,i
        Selection_i = w_b,i * (r_p,i - r_b,i)
        Interaction_i = (w_p,i - w_b,i) * (r_p,i - r_b,i)
    """
    return _compute_brinson(
        portfolio_weights,
        benchmark_weights,
        portfolio_returns,
        benchmark_returns,
        method="bhb",
    )


def multi_period_brinson_attribution(
    period_attributions: Sequence[BrinsonAttributionResult],
) -> pd.DataFrame:
    """Link multiple single-period Brinson attributions using Cariño smoothing.

    Ensures the multi-period sum of allocation, selection, and interaction
    effects exactly equals the cumulative compound excess return:
        R_P_cum - R_B_cum = sum_t (A_t* + S_t* + I_t*)

    Args:
        period_attributions: Sequence of BrinsonAttributionResult objects.

    Returns:
        pd.DataFrame with linked cumulative effects per segment and totals.
    """
    if not period_attributions:
        raise ValueError("period_attributions must not be empty")

    n_periods = len(period_attributions)
    if n_periods == 1:
        return period_attributions[0].summary

    r_p_list = [att.portfolio_return for att in period_attributions]
    r_b_list = [att.benchmark_return for att in period_attributions]

    r_p_cum = float(np.prod([1.0 + r for r in r_p_list]) - 1.0)
    r_b_cum = float(np.prod([1.0 + r for r in r_b_list]) - 1.0)
    excess_cum = r_p_cum - r_b_cum

    # Cariño smoothing factor k_t
    if abs(excess_cum) < 1e-12:
        k_global = 1.0 / (1.0 + r_b_cum) if (1.0 + r_b_cum) > 0 else 1.0
    else:
        k_global = (np.log(1.0 + r_p_cum) - np.log(1.0 + r_b_cum)) / excess_cum

    scaled_allocations: list[pd.Series[float]] = []
    scaled_selections: list[pd.Series[float]] = []
    scaled_interactions: list[pd.Series[float]] = []

    for att in period_attributions:
        r_p = att.portfolio_return
        r_b = att.benchmark_return
        diff = r_p - r_b

        if abs(diff) < 1e-12:
            k_t = 1.0 / (1.0 + r_b) if (1.0 + r_b) > 0 else 1.0
        else:
            k_t = (np.log(1.0 + r_p) - np.log(1.0 + r_b)) / diff

        scale = k_t / k_global

        scaled_allocations.append(att.allocation_effect * scale)
        scaled_selections.append(att.selection_effect * scale)
        scaled_interactions.append(att.interaction_effect * scale)

    cum_alloc = pd.concat(scaled_allocations, axis=1).sum(axis=1)
    cum_select = pd.concat(scaled_selections, axis=1).sum(axis=1)
    cum_inter = pd.concat(scaled_interactions, axis=1).sum(axis=1)
    cum_total = cum_alloc + cum_select + cum_inter

    df = pd.DataFrame(
        {
            "allocation_effect": cum_alloc,
            "selection_effect": cum_select,
            "interaction_effect": cum_inter,
            "total_active_effect": cum_total,
        }
    )

    total_row = pd.DataFrame(
        {
            "allocation_effect": [cum_alloc.sum()],
            "selection_effect": [cum_select.sum()],
            "interaction_effect": [cum_inter.sum()],
            "total_active_effect": [cum_total.sum()],
        },
        index=["TOTAL"],
    )

    return pd.concat([df, total_row])


def _compute_brinson(
    portfolio_weights: pd.Series[float] | Mapping[str, float],
    benchmark_weights: pd.Series[float] | Mapping[str, float],
    portfolio_returns: pd.Series[float] | Mapping[str, float],
    benchmark_returns: pd.Series[float] | Mapping[str, float],
    *,
    method: Literal["fachler", "bhb"],
) -> BrinsonAttributionResult:
    wp = _to_series(portfolio_weights, "portfolio_weights")
    wb = _to_series(benchmark_weights, "benchmark_weights")
    rp = _to_series(portfolio_returns, "portfolio_returns")
    rb = _to_series(benchmark_returns, "benchmark_returns")

    all_segments = sorted(set(wp.index) | set(wb.index) | set(rp.index) | set(rb.index))

    wp_aligned = wp.reindex(all_segments, fill_value=0.0)
    wb_aligned = wb.reindex(all_segments, fill_value=0.0)
    rp_aligned = rp.reindex(all_segments, fill_value=0.0)
    rb_aligned = rb.reindex(all_segments, fill_value=0.0)

    r_p_total = float(np.sum(wp_aligned * rp_aligned))
    r_b_total = float(np.sum(wb_aligned * rb_aligned))
    excess_ret = r_p_total - r_b_total

    delta_w = wp_aligned - wb_aligned
    delta_r = rp_aligned - rb_aligned

    if method == "fachler":
        alloc = delta_w * (rb_aligned - r_b_total)
    else:  # BHB
        alloc = delta_w * rb_aligned

    select = wb_aligned * delta_r
    inter = delta_w * delta_r
    total_active = alloc + select + inter

    summary_df = pd.DataFrame(
        {
            "portfolio_weight": wp_aligned,
            "benchmark_weight": wb_aligned,
            "portfolio_return": rp_aligned,
            "benchmark_return": rb_aligned,
            "allocation_effect": alloc,
            "selection_effect": select,
            "interaction_effect": inter,
            "total_active_effect": total_active,
        }
    )

    tot_alloc = float(alloc.sum())
    tot_select = float(select.sum())
    tot_inter = float(inter.sum())

    return BrinsonAttributionResult(
        portfolio_return=r_p_total,
        benchmark_return=r_b_total,
        excess_return=excess_ret,
        allocation_effect=alloc,
        selection_effect=select,
        interaction_effect=inter,
        total_allocation=tot_alloc,
        total_selection=tot_select,
        total_interaction=tot_inter,
        summary=summary_df,
    )


def _to_series(
    data: pd.Series[float] | Mapping[str, float], name: str
) -> pd.Series[float]:
    if isinstance(data, pd.Series):
        s = data.astype(float)
    elif isinstance(data, Mapping):
        s = pd.Series(dict(data), dtype=float)
    else:
        raise TypeError(f"{name} must be a pandas Series or Mapping")

    if not np.isfinite(s.to_numpy(dtype=float)).all():
        raise ValueError(f"{name} contains non-finite values")
    return s
