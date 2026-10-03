"""Tests for Brinson-Fachler, BHB, and multi-period performance attribution."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from portfolio_engine.attribution.brinson import (
    brinson_fachler_attribution,
    brinson_hood_beebower_attribution,
    multi_period_brinson_attribution,
)


@pytest.fixture
def sample_attribution_data() -> tuple[
    dict[str, float],
    dict[str, float],
    dict[str, float],
    dict[str, float],
]:
    # Sector weights and returns
    wp = {"Tech": 0.40, "Health": 0.30, "Energy": 0.30}
    wb = {"Tech": 0.30, "Health": 0.50, "Energy": 0.20}
    rp = {"Tech": 0.15, "Health": 0.08, "Energy": -0.05}
    rb = {"Tech": 0.12, "Health": 0.06, "Energy": -0.04}
    return wp, wb, rp, rb


def test_brinson_fachler_additivity(
    sample_attribution_data: tuple[
        dict[str, float],
        dict[str, float],
        dict[str, float],
        dict[str, float],
    ],
) -> None:
    wp, wb, rp, rb = sample_attribution_data

    res = brinson_fachler_attribution(wp, wb, rp, rb)

    # Portfolio return: 0.4*0.15 + 0.3*0.08 + 0.3*(-0.05) = 0.069
    assert np.isclose(res.portfolio_return, 0.069)
    # Benchmark return: 0.3*0.12 + 0.5*0.06 + 0.2*(-0.04) = 0.058
    assert np.isclose(res.benchmark_return, 0.058)
    # Excess return: 0.069 - 0.058 = 0.011
    assert np.isclose(res.excess_return, 0.011)

    # Exact additivity: Allocation + Selection + Interaction = Excess Return
    assert np.isclose(
        res.total_allocation + res.total_selection + res.total_interaction,
        res.excess_return,
    )
    assert np.isclose(
        float(res.summary["total_active_effect"].sum()), res.excess_return
    )


def test_brinson_hood_beebower_additivity(
    sample_attribution_data: tuple[
        dict[str, float],
        dict[str, float],
        dict[str, float],
        dict[str, float],
    ],
) -> None:
    wp, wb, rp, rb = sample_attribution_data

    res = brinson_hood_beebower_attribution(wp, wb, rp, rb)
    assert np.isclose(
        res.total_allocation + res.total_selection + res.total_interaction,
        res.excess_return,
    )


def test_multi_period_brinson_linking(
    sample_attribution_data: tuple[
        dict[str, float],
        dict[str, float],
        dict[str, float],
        dict[str, float],
    ],
) -> None:
    wp, wb, rp, rb = sample_attribution_data

    att1 = brinson_fachler_attribution(wp, wb, rp, rb)
    # Period 2 returns
    rp2 = {"Tech": -0.05, "Health": 0.03, "Energy": 0.10}
    rb2 = {"Tech": -0.04, "Health": 0.02, "Energy": 0.08}
    att2 = brinson_fachler_attribution(wp, wb, rp2, rb2)

    linked_df = multi_period_brinson_attribution([att1, att2])
    assert isinstance(linked_df, pd.DataFrame)
    assert "TOTAL" in linked_df.index

    # Verify cumulative excess return matches sum of linked effects
    cum_rp = (1.0 + att1.portfolio_return) * (1.0 + att2.portfolio_return) - 1.0
    cum_rb = (1.0 + att1.benchmark_return) * (1.0 + att2.benchmark_return) - 1.0
    expected_cum_excess = cum_rp - cum_rb

    total_active_effect = float(linked_df["total_active_effect"].iloc[-1])
    assert np.isclose(total_active_effect, expected_cum_excess, atol=1e-6)
