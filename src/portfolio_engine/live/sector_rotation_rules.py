"""Live portfolio signal rules for the validated Lot 11 GICS Sector Rotation models (US & EU).

Delegates 100% of financial calculations to `portfolio_engine.terminal.sector_rotation`
(single source of truth; zero duplicated formulas; zero artificial weight caps/floors).
"""

from __future__ import annotations

from portfolio_engine.live.contracts import HoldingTarget
from portfolio_engine.live.signals import SignalContext, SignalRuleOutput, register_signal_rule
from portfolio_engine.terminal.contracts import SectorRotationBase, SectorRotationMethod, SectorRotationRegion
from portfolio_engine.terminal.sector_rotation import (
    build_sector_rotation_panels,
    compute_sector_rotation,
)


def _evaluate_sector_rotation_rule(
    ctx: SignalContext,
    *,
    region: SectorRotationRegion,
    method: SectorRotationMethod = "dual",
    base: SectorRotationBase = "capw",
) -> SignalRuleOutput:
    res = compute_sector_rotation(region=region, method=method, base=base)
    s = res.summary
    panels = build_sector_rotation_panels(region=region, method=method, base=base)

    # Convert active sectors (> 0%) into exact simplex HoldingTargets summing to 1.0
    held_rows = [r for r in res.rows if r.target_weight_pct > 0.0]
    raw_weights = [r.target_weight_pct / 100.0 for r in held_rows]
    total_w = sum(raw_weights)
    if total_w <= 1e-12:
        return SignalRuleOutput(
            status_badge="Erreur allocation",
            summary="Aucune allocation sectorielle positive calculée.",
            needs_rebalance=False,
            panels=panels,
        )

    proposed_map: dict[str, float] = {}
    for row, w in zip(held_rows, raw_weights):
        proposed_map[row.series_id] = round(w / total_w, 6)
    # Fix 1e-6 rounding residual on largest weight so sum == 1.0 cleanly
    residual = round(1.0 - sum(proposed_map.values()), 6)
    if abs(residual) > 0.0 and proposed_map:
        top_id = max(proposed_map, key=lambda k: proposed_map[k])
        proposed_map[top_id] = round(proposed_map[top_id] + residual, 6)

    proposed_holdings = [
        HoldingTarget(id=row.series_id, kind="fund", weight=proposed_map[row.series_id])
        for row in held_rows
    ]

    # Compare against current live portfolio target weights (or trigger initial allocation)
    threshold_bps = float(ctx.portfolio.get("drift_threshold_bps") or 200.0)
    if ctx.latest_rebalance is None or not ctx.latest_rebalance.get("holdings"):
        needs_reb = True
        max_shift_bps = 10_000.0
    else:
        curr_map = {
            str(h["id"]): float(h["weight"])
            for h in ctx.latest_rebalance["holdings"]
            if h.get("kind") == "fund"
        }
        all_ids = set(curr_map) | set(proposed_map)
        max_shift_bps = max(abs(proposed_map.get(sid, 0.0) - curr_map.get(sid, 0.0)) * 10_000.0 for sid in all_ids)
        needs_reb = max_shift_bps >= threshold_bps

    excl_str = ", ".join(s.excluded_sectors) if s.excluded_sectors else "aucun"
    badge = (
        f"Rééquilibrage ({s.n_excluded} exclu{'s' if s.n_excluded > 1 else ''})"
        if needs_reb
        else f"Aligné ({s.n_excluded} exclu{'s' if s.n_excluded > 1 else ''})"
    )
    summary = (
        f"[{s.region} · {s.as_of_cutoff} · hash {s.data_hash[:10]}] "
        f"{s.n_held}/{s.n_sectors} secteurs détenus, exclus : {excl_str}. "
        f"Écart max vs cible actuelle : {max_shift_bps:.0f} bps (seuil {threshold_bps:.0f} bps). "
        f"{s.changes_summary}"
    )
    return SignalRuleOutput(
        status_badge=badge,
        summary=summary,
        needs_rebalance=needs_reb,
        proposed_holdings=proposed_holdings if needs_reb else [],
        panels=panels,
    )


@register_signal_rule(
    "sector_rotation_us",
    name="Rotation Sectorielle GICS USA (M3 Dual)",
    description=(
        "Modèle validé Lot 11 (M3_Rmom_Intl_Macro + Score_Attractiveness, F_Dual_Cond_lam0.5) "
        "sur les 11 secteurs GICS MSCI USA en USD, sans bornage artificiel (w ≥ 0, ∑w = 1)."
    ),
)
def _sector_rotation_us_rule(ctx: SignalContext) -> SignalRuleOutput:
    return _evaluate_sector_rotation_rule(ctx, region="US", method="dual", base="capw")


@register_signal_rule(
    "sector_rotation_eu",
    name="Rotation Sectorielle GICS Europe (M3 Dual)",
    description=(
        "Modèle validé Lot 11 (M3_Rmom_Intl_Macro + Score_Attractiveness, F_Dual_Cond_lam0.5) "
        "sur les 11 secteurs GICS MSCI Europe en EUR, sans bornage artificiel (w ≥ 0, ∑w = 1)."
    ),
)
def _sector_rotation_eu_rule(ctx: SignalContext) -> SignalRuleOutput:
    return _evaluate_sector_rotation_rule(ctx, region="EU", method="dual", base="capw")
