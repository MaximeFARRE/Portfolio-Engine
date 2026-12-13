"""Lot 9: Unbounded Sector Weighting Methods (Methods A through F, Section 8 of Research Plan).

Strictly enforces ONLY the mathematical long-only fully-invested simplex:
    w_i >= 0   and   sum_i w_i = 1
Zero artificial caps, zero floors, zero active-weight limits, zero minimum sector count.
If a conditional threshold excludes every sector, falls back cleanly to the base weights `b`
and reports `fallback=True`.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def _normalize_or_fallback(raw: np.ndarray, base: np.ndarray) -> tuple[np.ndarray, bool]:
    clean = np.where(np.isfinite(raw) & (raw > 0.0), raw, 0.0)
    total = float(clean.sum())
    if total <= 1e-12:
        b = np.where(np.isfinite(base) & (base > 0.0), base, 0.0)
        bsum = float(b.sum())
        if bsum <= 1e-12:
            return np.full(len(base), 1.0 / len(base), dtype=float), True
        return b / bsum, True
    return clean / total, False


def weight_method_a_bottom_k(base: np.ndarray, score: np.ndarray, k_exclude: int) -> tuple[np.ndarray, bool]:
    """Method A: Exclude the `k_exclude` lowest-scoring sectors; redistribute proportionally to `base`."""
    n = len(score)
    if k_exclude <= 0 or k_exclude >= n:
        return _normalize_or_fallback(base, base)
    order = np.argsort(score, kind="mergesort")
    mask = np.ones(n, dtype=float)
    mask[order[:k_exclude]] = 0.0
    return _normalize_or_fallback(base * mask, base)


def weight_method_b_conditional(base: np.ndarray, score: np.ndarray, theta: float) -> tuple[np.ndarray, bool]:
    """Method B: Exclude sectors with `score <= theta` (0 to N exclusions dynamically); fallback to `base` if all excluded."""
    mask = (score > theta).astype(float)
    return _normalize_or_fallback(base * mask, base)


def weight_method_c_linear(base: np.ndarray, score: np.ndarray, lam: float) -> tuple[np.ndarray, bool]:
    """Method C: Continuous unbounded linear tilt `b_i * max(0, 1 + lam * S_i)` normalized to 1."""
    mult = np.maximum(0.0, 1.0 + lam * score)
    return _normalize_or_fallback(base * mult, base)


def weight_method_d_exp_conditional(
    base: np.ndarray, score: np.ndarray, theta: float, lam: float
) -> tuple[np.ndarray, bool]:
    """Method D: Conditional exclusion (`score > theta`) + unbounded exponential tilt `exp(lam * S_i)`."""
    mask = (score > theta).astype(float)
    # Shift exponent safely by max among eligible to prevent overflow without altering ratios
    eligible = mask > 0.5
    if not eligible.any():
        return _normalize_or_fallback(np.zeros_like(base), base)
    shifted = np.where(eligible, np.clip(lam * (score - float(np.max(score[eligible]))), -50.0, 0.0), -50.0)
    raw = np.where(eligible, base * np.exp(shifted), 0.0)
    return _normalize_or_fallback(raw, base)


def weight_method_e_probabilistic(
    base: np.ndarray, prob_bot3: np.ndarray, gamma: float, p_max: float
) -> tuple[np.ndarray, bool]:
    """Method E: Probability-based weighting `b_i * (1 - p_i)^gamma * 1_{p_i < p_max}`."""
    p = np.clip(prob_bot3, 0.0, 1.0)
    mask = (p < p_max).astype(float)
    raw = base * np.power(np.maximum(0.0, 1.0 - p), gamma) * mask
    return _normalize_or_fallback(raw, base)


def weight_method_f_dual_decision(
    base: np.ndarray,
    danger_score: np.ndarray,
    attract_score: np.ndarray,
    *,
    mode: str = "conditional",
    theta: float = -0.5,
    k_exclude: int = 3,
    lam: float = 0.5,
) -> tuple[np.ndarray, bool]:
    """Method F: Two-stage Dual Decision.

    Stage 1 (Danger): Exclude sectors via conditional threshold (`danger_score <= theta`) or Bottom-K (`k_exclude`).
    Stage 2 (Attractiveness): Tilt surviving sectors unboundedly via `exp(lam * attract_score)` and normalize to 1.
    """
    n = len(danger_score)
    if mode == "conditional":
        eligible = danger_score > theta
    elif mode == "bottom_k":
        order = np.argsort(danger_score, kind="mergesort")
        eligible = np.ones(n, dtype=bool)
        eligible[order[:k_exclude]] = False
    else:
        raise ValueError(f"Unsupported Method F mode: {mode}")

    if not eligible.any():
        return _normalize_or_fallback(np.zeros_like(base), base)

    if abs(lam) <= 1e-12:
        raw = np.where(eligible, base, 0.0)
    else:
        max_a = float(np.max(attract_score[eligible]))
        shifted = np.where(eligible, np.clip(lam * (attract_score - max_a), -50.0, 0.0), -50.0)
        raw = np.where(eligible, base * np.exp(shifted), 0.0)
    return _normalize_or_fallback(raw, base)


def compute_portfolio_behavior_metrics(
    weights_df: pd.DataFrame,
    base_weights_df: pd.DataFrame,
    fallbacks: int,
) -> dict[str, float | int]:
    """Measure concentration, exclusions, active bets, HHI, and effective sector count (never capped)."""
    W = weights_df.to_numpy(dtype=float)
    B = base_weights_df.reindex(weights_df.index).to_numpy(dtype=float)
    n_sec = W.shape[1]

    held_counts = (W > 1e-6).sum(axis=1)
    excl_counts = n_sec - held_counts
    hhi = (W ** 2).sum(axis=1)
    eff_n = np.where(hhi > 1e-12, 1.0 / hhi, 0.0)
    active_diff = np.abs(W - B)
    active_share = 0.5 * active_diff.sum(axis=1)

    return {
        "n_rebal": int(len(W)),
        "fallback_count": int(fallbacks),
        "avg_held": round(float(np.mean(held_counts)), 2),
        "min_held": int(np.min(held_counts)),
        "avg_excluded": round(float(np.mean(excl_counts)), 2),
        "max_weight_pct": round(float(np.max(W)) * 100.0, 1),
        "avg_max_weight_pct": round(float(np.mean(np.max(W, axis=1))) * 100.0, 1),
        "max_active_gap_pct": round(float(np.max(active_diff)) * 100.0, 1),
        "avg_active_share_pct": round(float(np.mean(active_share)) * 100.0, 1),
        "avg_hhi": round(float(np.mean(hhi)), 4),
        "avg_eff_n": round(float(np.mean(eff_n)), 2),
    }
