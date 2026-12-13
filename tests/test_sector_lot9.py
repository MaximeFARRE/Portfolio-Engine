"""Independent mathematical and unbounded-simplex tests for Lot 9 weighting methods (Methods A–F)."""

from __future__ import annotations

from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

LOT9_DIR = Path(__file__).parents[1] / "docs/recherche/secteurs/lot9"
if str(LOT9_DIR) not in sys.path:
    sys.path.insert(0, str(LOT9_DIR))

from weighting_lot9 import (  # noqa: E402
    compute_portfolio_behavior_metrics,
    weight_method_a_bottom_k,
    weight_method_b_conditional,
    weight_method_c_linear,
    weight_method_d_exp_conditional,
    weight_method_e_probabilistic,
    weight_method_f_dual_decision,
)


def test_all_methods_respect_simplex_and_have_zero_artificial_caps():
    """Verify w_i >= 0, sum(w_i) == 1, exact 0% exclusion of a 35% sector, and exact 100% concentration if 1 survives."""
    base = np.array([0.35, 0.15, 0.10, 0.10, 0.08, 0.07, 0.05, 0.04, 0.03, 0.03], dtype=float)
    danger = np.array([-2.0, -1.2, -0.6, 0.1, 0.3, 0.5, 0.7, 0.9, 1.1, 1.5], dtype=float)
    attract = np.array([-1.5, -0.8, -0.4, 0.2, 0.1, 0.4, 0.8, 1.0, 1.2, 2.0], dtype=float)
    prob = np.array([0.55, 0.42, 0.36, 0.28, 0.27, 0.25, 0.24, 0.22, 0.20, 0.15], dtype=float)

    outputs = [
        weight_method_a_bottom_k(base, danger, k_exclude=3),
        weight_method_b_conditional(base, danger, theta=-0.5),
        weight_method_c_linear(base, danger, lam=1.0),
        weight_method_d_exp_conditional(base, danger, theta=-0.5, lam=1.0),
        weight_method_e_probabilistic(base, prob, gamma=2.0, p_max=0.35),
        weight_method_f_dual_decision(base, danger, attract, mode="conditional", theta=-0.5, lam=1.0),
        weight_method_f_dual_decision(base, danger, attract, mode="bottom_k", k_exclude=3, lam=1.0),
    ]
    for w, fb in outputs:
        assert fb is False
        assert np.all(w >= 0.0)
        assert float(w.sum()) == pytest.approx(1.0, abs=1e-12)
        # Tech (base 35%, score -2.0, prob 0.55) MUST be excluded completely to exact 0.0 (no floor / no active gap limit!)
        assert w[0] == 0.0

    # Single-survivor test: ZERO artificial concentration ceiling (must allow exact 100% weight!)
    single_score = np.array([-1.0, -1.0, -1.0, -1.0, -1.0, -1.0, -1.0, -1.0, -1.0, 2.0], dtype=float)
    w_single, fb_single = weight_method_b_conditional(base, single_score, theta=0.0)
    assert fb_single is False
    assert w_single[-1] == pytest.approx(1.0, abs=1e-12)
    assert np.all(w_single[:-1] == 0.0)


def test_all_excluded_triggers_clean_benchmark_fallback():
    """When every sector falls below threshold, fallback must return exact base weights and flag fallback=True."""
    base = np.array([0.30, 0.20, 0.15, 0.15, 0.20], dtype=float)
    all_bad = np.array([-2.0, -1.5, -1.2, -0.9, -0.6], dtype=float)
    for w, fb in (
        weight_method_b_conditional(base, all_bad, theta=-0.5),
        weight_method_d_exp_conditional(base, all_bad, theta=-0.5, lam=1.0),
        weight_method_f_dual_decision(base, all_bad, all_bad, mode="conditional", theta=-0.5, lam=1.0),
    ):
        assert fb is True
        np.testing.assert_allclose(w, base, rtol=1e-12, atol=1e-12)


def test_method_f_stage2_identity_and_monotonic_tilting():
    """At lambda=0, Method F matches Method A/B bit-for-bit; at lambda>0, relative tilt increases with Attractiveness."""
    base = np.full(10, 0.1, dtype=float)
    danger = np.linspace(-1.5, 1.5, 10)
    attract = np.linspace(-1.0, 2.0, 10)

    wb, _ = weight_method_b_conditional(base, danger, theta=-0.5)
    wf_b0, _ = weight_method_f_dual_decision(base, danger, attract, mode="conditional", theta=-0.5, lam=0.0)
    np.testing.assert_allclose(wf_b0, wb, rtol=1e-12, atol=1e-12)

    wa, _ = weight_method_a_bottom_k(base, danger, k_exclude=3)
    wf_a0, _ = weight_method_f_dual_decision(base, danger, attract, mode="bottom_k", k_exclude=3, lam=0.0)
    np.testing.assert_allclose(wf_a0, wa, rtol=1e-12, atol=1e-12)

    wf_pos, _ = weight_method_f_dual_decision(base, danger, attract, mode="bottom_k", k_exclude=3, lam=0.8)
    assert np.all(wf_pos[:3] == 0.0)
    # Surviving weights strictly increasing with attract score
    assert np.all(np.diff(wf_pos[3:]) > 0.0)

    # Behavior metrics sanity check
    idx = pd.date_range("2024-01-01", periods=2, freq="QE")
    wdf = pd.DataFrame([wf_pos, wf_pos], index=idx, columns=[f"S{i}" for i in range(10)])
    bdf = pd.DataFrame([base, base], index=idx, columns=[f"S{i}" for i in range(10)])
    beh = compute_portfolio_behavior_metrics(wdf, bdf, fallbacks=0)
    assert beh["avg_held"] == 7.0
    assert beh["avg_excluded"] == 3.0
    assert beh["avg_eff_n"] < 7.0
    assert beh["fallback_count"] == 0
