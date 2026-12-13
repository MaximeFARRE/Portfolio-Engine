"""Investable 100% UCITS EUR aggressive multi-asset signal rules for Live Portfolio Management.

All rules are strictly non-crypto, use only real UCITS ETFs/ETCs available in Financial Data Engine,
and combine Terminal macro/risk indicators with causal price/volatility signals.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any

import numpy as np
import pandas as pd

from portfolio_engine import data
from portfolio_engine.live.contracts import HoldingTarget
from portfolio_engine.live.signals import SignalContext, SignalRuleOutput, register_signal_rule
from portfolio_engine.live.valuation import PriceLoader, fde_price_loader
from portfolio_engine.terminal.contracts import TableColumn, TableRow, TerminalPanel
from portfolio_engine.terminal.indicators import resolve_indicator

# ---------------------------------------------------------------------------
# 100% UCITS EUR investable universe (strictly zero cryptocurrency)
# ---------------------------------------------------------------------------
UCITS_LQQ = "AMUNDI_LQQ_ADJUSTED_NAV"             # Amundi Nasdaq-100 Daily (2x) UCITS ETF Acc (EUR, split-adjusted NAV)
UCITS_CL2 = "AMUNDI_CL2_ADJUSTED_NAV"             # Amundi MSCI USA Daily (2x) UCITS ETF Acc (EUR, split-adjusted NAV)
UCITS_NDX1X = "AMUNDI_LU1829221024_ADJUSTED_NAV"  # Amundi Core Nasdaq-100 UCITS ETF
UCITS_GOLD = "YAHOO_SGLD_L"                       # Invesco Physical Gold ETC
UCITS_BOND_LONG = "YAHOO_IBGL_AS"                 # iShares € Govt Bond 15-30yr UCITS ETF (EUR)
UCITS_INFL = "YAHOO_IBCI_DE"                      # iShares € Inflation Linked Govt Bond UCITS ETF (EUR)
UCITS_COMMO = "AMUNDI_LU1829218749_ADJUSTED_NAV"  # Amundi Bloomberg Equal-Weight Commodity UCITS (EUR)
UCITS_CASH = "YAHOO_XEON_DE"                      # Xtrackers II EUR Overnight Rate Swap UCITS ETF (EUR)

UCITS_LABELS: dict[str, str] = {
    UCITS_LQQ: "Amundi Nasdaq-100 2x (LQQ)",
    UCITS_CL2: "Amundi MSCI USA 2x (CL2)",
    UCITS_NDX1X: "Amundi Nasdaq-100 1x",
    UCITS_GOLD: "Invesco Physical Gold ETC (SGLD)",
    UCITS_BOND_LONG: "iShares € Govt 15-30Y (IBGL)",
    UCITS_INFL: "iShares € Inflation-Linked (IBCI)",
    UCITS_COMMO: "Amundi Commodities EW UCITS",
    UCITS_CASH: "Xtrackers EUR Overnight (XEON)",
}

UCITS_ALL_ASSETS: tuple[str, ...] = tuple(UCITS_LABELS.keys())

UCITS_LINKED_INDICATORS: dict[str, list[str]] = {
    "ucits_regime_barbell_2x": [
        "custom_equity_trend_usa",
        "equity_bond_corr_63d",
        "custom_bond_stress",
        "us_cpi_6m_ann",
    ],
    "ucits_multipillar_trend_rb": [
        "equity_bond_corr_63d",
        "custom_bond_stress",
        "ratio_gold_usa",
        "custom_equity_trend_usa",
    ],
    "ucits_meta_core4": [
        "custom_equity_trend_usa",
        "custom_market_risk",
        "vix_term_ratio",
        "variance_risk_premium",
        "equity_bond_corr_63d",
        "custom_bond_stress",
    ],
    "ucits_meta_hightorque": [
        "custom_equity_trend_usa",
        "vix",
        "custom_market_risk",
        "equity_bond_corr_63d",
        "custom_bond_stress",
    ],
}


@dataclass(frozen=True)
class AssetStats:
    """Strictly causal trailing price, moving averages, returns and volatility for one UCITS ETF."""

    price: float
    sma100: float | None = None
    sma150: float | None = None
    sma200: float | None = None
    ret63: float | None = None
    ret126: float | None = None
    vol21: float | None = None
    vol63: float | None = None


@dataclass(frozen=True)
class UcitsSignalSnapshot:
    """Point-in-time Terminal indicators and trailing UCITS price statistics."""

    as_of: str
    equity_trend_usa: float | None = None
    equity_bond_corr_63d: float | None = None
    bond_stress: float | None = None
    cpi_6m_ann: float | None = None
    market_risk: float | None = None
    vix: float | None = None
    vix_ma20: float | None = None
    vix_term_ratio: float | None = None
    vrp: float | None = None
    baa10y: float | None = None
    baa10y_ma63: float | None = None
    assets: dict[str, AssetStats] = field(default_factory=dict)
    currently_risk_on: bool = True


@dataclass(frozen=True)
class StrategyDecision:
    """Pure output of one UCITS strategy calculation."""

    weights: dict[str, float]
    status_badge: str
    summary: str
    diagnostics: list[dict[str, Any]]


def _is_valid(val: float | None) -> bool:
    return val is not None and math.isfinite(val)


def _normalize_weights(raw: dict[str, float], *, min_line: float = 0.005) -> dict[str, float]:
    """Filter tiny dust weights (<0.5%), allocate residual to XEON cash, and normalize to exact sum 1.0."""
    cleaned = {
        k: float(v)
        for k, v in raw.items()
        if k in UCITS_LABELS and _is_valid(v) and float(v) >= min_line
    }
    total = sum(cleaned.values())
    if total <= 1e-9:
        return {UCITS_CASH: 1.0}
    if total < 1.0 - 1e-6:
        cleaned[UCITS_CASH] = cleaned.get(UCITS_CASH, 0.0) + (1.0 - total)
        total = sum(cleaned.values())
    normalized = {k: round(v / total, 6) for k, v in cleaned.items()}
    # Ensure exact sum <= 1.0 after rounding
    diff = round(1.0 - sum(normalized.values()), 6)
    if diff != 0.0:
        largest = max(normalized, key=normalized.__getitem__)
        normalized[largest] = round(normalized[largest] + diff, 6)
    return {k: v for k, v in normalized.items() if v > 0.0}


def _bonds_are_hostile(snap: UcitsSignalSnapshot, *, check_price_trend: bool = True) -> bool:
    """Detect inflation / positive-correlation / bond-stress regime where long duration fails as a hedge."""
    if _is_valid(snap.equity_bond_corr_63d) and snap.equity_bond_corr_63d > 0.15:
        return True
    if _is_valid(snap.bond_stress) and snap.bond_stress > 70.0:
        return True
    if _is_valid(snap.cpi_6m_ann) and snap.cpi_6m_ann > 4.0:
        return True
    if check_price_trend:
        bd = snap.assets.get(UCITS_BOND_LONG)
        if bd is not None and _is_valid(bd.sma100) and bd.price <= bd.sma100:
            return True
    return False


def compute_smart_hedge_ucits(
    snap: UcitsSignalSnapshot,
    amount: float,
    *,
    check_bond_trend: bool = True,
) -> tuple[dict[str, float], str]:
    """Allocate defensive `amount` across Euro Long Govt Bonds vs Gold + Inflation-Linked + XEON Cash."""
    if amount <= 0.0:
        return {}, "Aucun"
    if _bonds_are_hostile(snap, check_price_trend=check_bond_trend):
        gold = snap.assets.get(UCITS_GOLD)
        gold_up = gold is None or not _is_valid(gold.sma150) or gold.price > gold.sma150
        if gold_up:
            return (
                {
                    UCITS_GOLD: amount * 0.55,
                    UCITS_CASH: amount * 0.30,
                    UCITS_INFL: amount * 0.15,
                },
                "Or / Monétaire / Linkers (taux hostiles)",
            )
        return (
            {
                UCITS_CASH: amount * 0.65,
                UCITS_GOLD: amount * 0.25,
                UCITS_INFL: amount * 0.10,
            },
            "Monétaire XEON / Or (taux & or sous tendance)",
        )
    return (
        {
            UCITS_BOND_LONG: amount * 0.60,
            UCITS_GOLD: amount * 0.40,
        },
        "Obligations Euro 15-30Y / Or (corrélation négative)",
    )


# ---------------------------------------------------------------------------
# Pure strategy calculators (100% deterministic, zero look-ahead)
# ---------------------------------------------------------------------------


def compute_regime_barbell_2x(snap: UcitsSignalSnapshot) -> StrategyDecision:
    """S3 UCITS: 68% 2x Equities in bull / 25% in bear + Terminal-gated hedge (IBGL vs SGLD/XEON/IBCI)."""
    tr = snap.equity_trend_usa
    if not _is_valid(tr):
        return StrategyDecision(
            weights={UCITS_CASH: 1.0},
            status_badge="Donnée manquante",
            summary="Indicateur custom_equity_trend_usa indisponible.",
            diagnostics=[],
        )

    bull = tr >= 50.0
    eq_w = 0.68 if bull else 0.25
    w: dict[str, float] = {
        UCITS_LQQ: eq_w * 0.65,
        UCITS_CL2: eq_w * 0.35,
    }
    hedge_w = 1.0 - eq_w
    hostile = _bonds_are_hostile(snap, check_price_trend=False)
    if hostile:
        w[UCITS_GOLD] = hedge_w * 0.50
        w[UCITS_CASH] = hedge_w * 0.35
        w[UCITS_INFL] = hedge_w * 0.15
        hedge_label = "Or / XEON / Inflation-Linked"
    else:
        w[UCITS_BOND_LONG] = hedge_w * 0.65
        w[UCITS_GOLD] = hedge_w * 0.35
        hedge_label = "Oblig. Euro 15-30Y / Or"

    badge = (
        f"Offensif 2x · {hedge_label}"
        if bull
        else f"Défensif (25 % 2x) · {hedge_label}"
    )
    summary = (
        f"Tendance Actions US = {tr:.1f}/100 ({'haussière >= 50' if bull else 'dégradée < 50'}) → "
        f"poche actions 2x à {eq_w * 100:.0f} %, poche défensive ({hedge_w * 100:.0f} %) en {hedge_label}."
    )
    diags = [
        {
            "id": "trend_usa",
            "signal": "Tendance Actions USA (Terminal)",
            "value": round(tr, 1),
            "threshold": ">= 50 / 100",
            "state": "Haussier (68 % 2x)" if bull else "Prudent (25 % 2x)",
        },
        {
            "id": "eq_bd_corr",
            "signal": "Corrélation Actions / Oblig. 63J",
            "value": round(snap.equity_bond_corr_63d, 2) if _is_valid(snap.equity_bond_corr_63d) else None,
            "threshold": "<= +0,15",
            "state": "Hostile (durée coupée)"
            if (_is_valid(snap.equity_bond_corr_63d) and snap.equity_bond_corr_63d > 0.15)
            else "Protectrice",
        },
        {
            "id": "bond_stress",
            "signal": "Stress Obligataire (Terminal)",
            "value": round(snap.bond_stress, 1) if _is_valid(snap.bond_stress) else None,
            "threshold": "<= 70 / 100",
            "state": "Stress élevé"
            if (_is_valid(snap.bond_stress) and snap.bond_stress > 70.0)
            else "Maîtrisé",
        },
        {
            "id": "cpi_6m",
            "signal": "Inflation US CPI 6M ann.",
            "value": round(snap.cpi_6m_ann, 2) if _is_valid(snap.cpi_6m_ann) else None,
            "threshold": "<= 4,0 %",
            "state": "Inflationniste"
            if (_is_valid(snap.cpi_6m_ann) and snap.cpi_6m_ann > 4.0)
            else "Modérée",
        },
    ]
    return StrategyDecision(_normalize_weights(w), badge, summary, diags)


def compute_voltarget_vrp_2x(snap: UcitsSignalSnapshot) -> StrategyDecision:
    """S2 UCITS: 24% target volatility on 60/40 LQQ/CL2 modulated by VIX Term Ratio, VRP and Market Risk."""
    lqq = snap.assets.get(UCITS_LQQ)
    cl2 = snap.assets.get(UCITS_CL2)
    tr = snap.equity_trend_usa
    if not (lqq and cl2 and _is_valid(lqq.vol21) and _is_valid(cl2.vol21) and _is_valid(tr)):
        return StrategyDecision(
            weights={UCITS_CASH: 1.0},
            status_badge="Donnée manquante",
            summary="Volatilité 21j LQQ/CL2 ou tendance Terminal indisponible.",
            diagnostics=[],
        )

    pvol = 0.60 * lqq.vol21 + 0.40 * cl2.vol21
    base_scale = min(1.0, 0.24 / max(pvol, 0.08))
    mult = 1.0
    if tr < 45.0:
        mult *= 0.35
    elif tr < 60.0:
        mult *= 0.75
    if _is_valid(snap.vix_term_ratio) and snap.vix_term_ratio > 1.0:
        mult *= max(0.30, 1.0 - 2.5 * (snap.vix_term_ratio - 1.0))
    if _is_valid(snap.vrp) and snap.vrp < -3.0:
        mult *= 0.60
    if _is_valid(snap.market_risk) and snap.market_risk > 80.0:
        mult *= 0.50

    eq_w = float(np.clip(base_scale * mult, 0.0, 1.0))
    w: dict[str, float] = {UCITS_LQQ: eq_w * 0.60, UCITS_CL2: eq_w * 0.40}
    hedge, hedge_lbl = compute_smart_hedge_ucits(snap, 1.0 - eq_w)
    for k, v in hedge.items():
        w[k] = w.get(k, 0.0) + v

    badge = (
        f"Vol-Target {eq_w * 100:.0f} % 2x"
        if mult >= 0.75
        else f"Frein Stress ({eq_w * 100:.0f} % 2x)"
    )
    summary = (
        f"Vol 21j panier 2x = {pvol * 100:.1f} % (cible 24 %), multiplicateur stress = {mult:.2f}x → "
        f"{eq_w * 100:.0f} % actions 2x, {(1.0 - eq_w) * 100:.0f} % {hedge_lbl}."
    )
    diags = [
        {
            "id": "pvol21",
            "signal": "Volatilité 21J LQQ/CL2",
            "value": round(pvol * 100.0, 1),
            "threshold": "Cible 24 %",
            "state": f"Scale base {base_scale * 100:.0f} %",
        },
        {
            "id": "vix_term",
            "signal": "Ratio VIX / VIX3M",
            "value": round(snap.vix_term_ratio, 2) if _is_valid(snap.vix_term_ratio) else None,
            "threshold": "<= 1,00 (contango)",
            "state": "Backwardation (frein)"
            if (_is_valid(snap.vix_term_ratio) and snap.vix_term_ratio > 1.0)
            else "Normal",
        },
        {
            "id": "vrp",
            "signal": "Variance Risk Premium",
            "value": round(snap.vrp, 1) if _is_valid(snap.vrp) else None,
            "threshold": ">= -3,0 pts",
            "state": "Choc vol réalisée"
            if (_is_valid(snap.vrp) and snap.vrp < -3.0)
            else "Normal",
        },
        {
            "id": "mkt_risk",
            "signal": "Baromètre Risque Marché",
            "value": round(snap.market_risk, 1) if _is_valid(snap.market_risk) else None,
            "threshold": "<= 80 / 100",
            "state": "Stress extrême"
            if (_is_valid(snap.market_risk) and snap.market_risk > 80.0)
            else "Normal",
        },
    ]
    return StrategyDecision(_normalize_weights(w), badge, summary, diags)


def compute_multipillar_trend_rb(snap: UcitsSignalSnapshot) -> StrategyDecision:
    """S17 UCITS: 4-pillar trend (LQQ, CL2, Gold, Euro 15-30Y, Commodities) weighted by budget/sqrt(vol63)."""
    cash = snap.assets.get(UCITS_CASH)
    xeon_6m = cash.ret126 if (cash and _is_valid(cash.ret126)) else 0.0
    budgets = {
        UCITS_LQQ: 2.5,
        UCITS_CL2: 1.8,
        UCITS_GOLD: 1.2,
        UCITS_BOND_LONG: 1.0,
        UCITS_COMMO: 0.8,
    }
    raw: dict[str, float] = {}
    diags: list[dict[str, Any]] = []

    for asset, b_mult in budgets.items():
        st = snap.assets.get(asset)
        if not (st and _is_valid(st.sma150) and _is_valid(st.ret63) and _is_valid(st.ret126) and _is_valid(st.vol63) and st.vol63 > 0):
            continue
        mom_blend = 0.5 * st.ret63 + 0.5 * st.ret126
        trend_ok = (st.price > st.sma150) or (mom_blend > xeon_6m)
        blocked_bond = asset == UCITS_BOND_LONG and (
            (_is_valid(snap.equity_bond_corr_63d) and snap.equity_bond_corr_63d > 0.25)
            or (_is_valid(snap.bond_stress) and snap.bond_stress > 75.0)
        )
        active = trend_ok and not blocked_bond
        if active:
            raw[asset] = b_mult / math.sqrt(st.vol63)
        diags.append(
            {
                "id": f"pillar_{asset}",
                "signal": UCITS_LABELS[asset],
                "value": round(mom_blend * 100.0, 1),
                "threshold": f"> SMA150 ou > {xeon_6m * 100:.1f} %",
                "state": "Actif" if active else ("Bloqué (stress/corr)" if blocked_bond else "Hors tendance"),
            }
        )

    if not raw:
        w = {UCITS_CASH: 0.75, UCITS_GOLD: 0.25}
        badge = "Cash / Or (aucun pilier haussier)"
        summary = "Aucun des 5 piliers n'est en tendance positive → refuge 75 % XEON / 25 % Or."
    else:
        tot = sum(raw.values())
        has_eq = UCITS_LQQ in raw or UCITS_CL2 in raw
        cap = 1.0 if has_eq else 0.85
        w = {a: cap * val / tot for a, val in raw.items()}
        eq_sum = w.get(UCITS_LQQ, 0.0) + w.get(UCITS_CL2, 0.0)
        if eq_sum > 0.80:
            sc = 0.80 / eq_sum
            w[UCITS_LQQ] = w.get(UCITS_LQQ, 0.0) * sc
            w[UCITS_CL2] = w.get(UCITS_CL2, 0.0) * sc
            rem = 1.0 - sum(w.values())
            hedge, _ = compute_smart_hedge_ucits(snap, rem)
            for k, v in hedge.items():
                w[k] = w.get(k, 0.0) + v
        active_names = ", ".join(UCITS_LABELS[a].split(" (")[0] for a in raw)
        badge = f"{len(raw)} piliers actifs" + (" (Actions ON)" if has_eq else " (Défensif)")
        summary = f"Piliers actifs ({len(raw)}/5) : {active_names} — pondérés par budget de risque / √vol63j."

    return StrategyDecision(_normalize_weights(w), badge, summary, diags)


def compute_lftlr_sma200_2x(snap: UcitsSignalSnapshot) -> StrategyDecision:
    """S21 UCITS: Structural SMA200 with ±1.5% hysteresis band on Nasdaq-100 1x + Smart Hedge."""
    ndx = snap.assets.get(UCITS_NDX1X)
    cl2 = snap.assets.get(UCITS_CL2)
    if not (ndx and cl2 and _is_valid(ndx.sma200) and _is_valid(cl2.sma200)):
        return StrategyDecision(
            weights={UCITS_CASH: 1.0},
            status_badge="Donnée manquante",
            summary="SMA200 Nasdaq-100 / CL2 indisponible.",
            diagnostics=[],
        )

    state_on = snap.currently_risk_on
    if state_on and ndx.price < ndx.sma200 * 0.985:
        state_on = False
    elif (not state_on) and ndx.price > ndx.sma200 * 1.015:
        state_on = True

    broad_on = cl2.price > cl2.sma200
    if state_on and broad_on:
        w = {UCITS_LQQ: 0.65, UCITS_CL2: 0.25, UCITS_GOLD: 0.10}
        badge = "Trend Long ON (90 % 2x)"
        summary = "Nasdaq-100 et MSCI USA 2x au-dessus de leur SMA200 → plein levier 65 % LQQ / 25 % CL2 / 10 % Or."
    elif state_on:
        w = {UCITS_LQQ: 0.55, UCITS_NDX1X: 0.15}
        hedge, h_lbl = compute_smart_hedge_ucits(snap, 0.30)
        for k, v in hedge.items():
            w[k] = w.get(k, 0.0) + v
        badge = "Trend Sélectif (Nasdaq ON)"
        summary = f"Nasdaq-100 > SMA200 mais CL2 < SMA200 → 55 % LQQ / 15 % Nasdaq 1x / 30 % {h_lbl}."
    else:
        w, h_lbl = compute_smart_hedge_ucits(snap, 1.0)
        badge = "Trend OFF · Refuge Adaptatif"
        summary = f"Nasdaq-100 sous sa SMA200 (bande -1,5 %) → 100 % refuge ({h_lbl})."

    diags = [
        {
            "id": "ndx_sma200",
            "signal": "Nasdaq-100 vs SMA200",
            "value": round((ndx.price / ndx.sma200 - 1.0) * 100.0, 2),
            "threshold": "Hystérésis ±1,5 %",
            "state": "ON" if state_on else "OFF",
        },
        {
            "id": "cl2_sma200",
            "signal": "MSCI USA 2x (CL2) vs SMA200",
            "value": round((cl2.price / cl2.sma200 - 1.0) * 100.0, 2),
            "threshold": "> 0,0 %",
            "state": "ON" if broad_on else "OFF",
        },
    ]
    return StrategyDecision(_normalize_weights(w), badge, summary, diags)


def compute_contrarian_fear_2x(snap: UcitsSignalSnapshot) -> StrategyDecision:
    """S14 UCITS: Buy VIX panic exhaustion in structural bull markets, protect capital below SMA200."""
    ndx = snap.assets.get(UCITS_NDX1X)
    if not (ndx and _is_valid(ndx.sma200) and _is_valid(snap.vix) and _is_valid(snap.vix_ma20)):
        return StrategyDecision(
            weights={UCITS_CASH: 1.0},
            status_badge="Donnée manquante",
            summary="Données SMA200 Nasdaq ou VIX indisponibles.",
            diagnostics=[],
        )

    bull = ndx.price > ndx.sma200
    vix_cool = snap.vix > 20.0 and snap.vix < snap.vix_ma20 * 0.96
    ext_fear = snap.vix > 28.0 and snap.vix < snap.vix_ma20
    credit_wide = _is_valid(snap.baa10y) and _is_valid(snap.baa10y_ma63) and snap.baa10y > snap.baa10y_ma63 * 1.10

    if bull:
        if vix_cool or (_is_valid(snap.market_risk) and snap.market_risk > 65.0 and snap.vix < snap.vix_ma20):
            w = {UCITS_LQQ: 0.70, UCITS_CL2: 0.25, UCITS_GOLD: 0.05}
            badge = "Rebond Contrariant (95 % 2x)"
            summary = f"Bull structurel + reflux du VIX ({snap.vix:.1f} < MM20 {snap.vix_ma20:.1f}) → levier maximal 95 % 2x."
        else:
            w = {UCITS_LQQ: 0.55, UCITS_CL2: 0.25}
            hedge, h_lbl = compute_smart_hedge_ucits(snap, 0.20)
            for k, v in hedge.items():
                w[k] = w.get(k, 0.0) + v
            badge = "Bull Calme (80 % 2x)"
            summary = f"Tendance haussière calme → 80 % actions 2x + 20 % {h_lbl}."
    else:
        if ext_fear and not credit_wide:
            w = {UCITS_LQQ: 0.45, UCITS_CL2: 0.20}
            hedge, h_lbl = compute_smart_hedge_ucits(snap, 0.35)
            for k, v in hedge.items():
                w[k] = w.get(k, 0.0) + v
            badge = "Capitulation · Reprise Tactique"
            summary = f"VIX élevé en reflux ({snap.vix:.1f}) sans écartement crédit → entrée tactique 65 % 2x + 35 % {h_lbl}."
        else:
            w = {UCITS_NDX1X: 0.15}
            hedge, h_lbl = compute_smart_hedge_ucits(snap, 0.85)
            for k, v in hedge.items():
                w[k] = w.get(k, 0.0) + v
            badge = "Bear Structurel · Protection"
            summary = f"Nasdaq sous SMA200 sans signal de capitulation → 15 % Nasdaq 1x + 85 % {h_lbl}."

    diags = [
        {
            "id": "vix_vs_ma20",
            "signal": "VIX vs MM20",
            "value": round(snap.vix, 1),
            "threshold": f"MM20 = {snap.vix_ma20:.1f}",
            "state": "Reflux panique" if vix_cool else ("Stress" if snap.vix > 25 else "Calme"),
        },
        {
            "id": "credit_baa",
            "signal": "Spread Crédit BAA-10Y",
            "value": round(snap.baa10y * 100.0, 0) if _is_valid(snap.baa10y) else None,
            "threshold": "vs MM63 (+10 %)",
            "state": "Écartement (danger)" if credit_wide else "Maîtrisé",
        },
    ]
    return StrategyDecision(_normalize_weights(w), badge, summary, diags)


def _blend_decisions(
    parts: list[tuple[str, float, StrategyDecision]],
    *,
    label: str,
) -> StrategyDecision:
    """Combine multiple orthogonal sub-strategies at the target weight level (automatic trade netting)."""
    blended: dict[str, float] = {}
    diags: list[dict[str, Any]] = []
    for name, w_part, dec in parts:
        for asset, aw in dec.weights.items():
            blended[asset] = blended.get(asset, 0.0) + w_part * aw
        eq_2x = (dec.weights.get(UCITS_LQQ, 0.0) + dec.weights.get(UCITS_CL2, 0.0)) * 100.0
        diags.append(
            {
                "id": f"engine_{name}",
                "signal": f"{name} ({w_part * 100:.0f} %)",
                "value": round(eq_2x, 1),
                "threshold": "% Actions 2x",
                "state": dec.status_badge,
            }
        )
    weights = _normalize_weights(blended)
    tot_2x = (weights.get(UCITS_LQQ, 0.0) + weights.get(UCITS_CL2, 0.0)) * 100.0
    tot_eq = tot_2x + weights.get(UCITS_NDX1X, 0.0) * 100.0
    eff_lev = 2.0 * tot_2x / 100.0 + weights.get(UCITS_NDX1X, 0.0)
    badge = (
        f"{label} · Offensif ({eff_lev:.2f}x)"
        if tot_eq >= 55.0
        else (f"{label} · Transition ({eff_lev:.2f}x)" if tot_eq >= 25.0 else f"{label} · Défensif ({eff_lev:.2f}x)")
    )
    summary = (
        f"Allocation consolidée de {len(parts)} moteurs orthogonaux : "
        f"{tot_2x:.1f} % actions 2x (exposition actions effective {eff_lev:.2f}x), "
        f"{(100.0 - tot_eq):.1f} % actifs réels / obligataires / monétaire."
    )
    return StrategyDecision(weights, badge, summary, diags)


def compute_meta_core4(snap: UcitsSignalSnapshot) -> StrategyDecision:
    """META_1 UCITS: 30% Barbell (S3) + 20% VolTarget/VRP (S2) + 25% MultiPillar (S17) + 25% SMA200 (S21)."""
    return _blend_decisions(
        [
            ("Barbell Régime (S3)", 0.30, compute_regime_barbell_2x(snap)),
            ("Vol-Target VRP (S2)", 0.20, compute_voltarget_vrp_2x(snap)),
            ("4 Piliers Trend (S17)", 0.25, compute_multipillar_trend_rb(snap)),
            ("SMA200 Hystérésis (S21)", 0.25, compute_lftlr_sma200_2x(snap)),
        ],
        label="Core 4",
    )


def compute_meta_hightorque(snap: UcitsSignalSnapshot) -> StrategyDecision:
    """META_3 UCITS: 40% Barbell (S3) + 25% Contrarian Fear (S14) + 35% SMA200 (S21)."""
    return _blend_decisions(
        [
            ("Barbell Régime (S3)", 0.40, compute_regime_barbell_2x(snap)),
            ("Contrarian Fear (S14)", 0.25, compute_contrarian_fear_2x(snap)),
            ("SMA200 Hystérésis (S21)", 0.35, compute_lftlr_sma200_2x(snap)),
        ],
        label="High-Torque",
    )


# ---------------------------------------------------------------------------
# Live data loader -> UcitsSignalSnapshot
# ---------------------------------------------------------------------------


def _latest_scalar(series: pd.Series | None) -> float | None:
    if series is None:
        return None
    clean = series.dropna()
    if clean.empty:
        return None
    val = float(clean.iloc[-1])
    return val if math.isfinite(val) else None


def _resolve_val(indicator_id: str) -> float | None:
    res = resolve_indicator(indicator_id)
    return _latest_scalar(res.values) if res is not None else None


def _compute_asset_stats(prices: pd.Series) -> AssetStats | None:
    clean = prices.dropna()
    if clean.empty:
        return None
    px = float(clean.iloc[-1])
    rets = clean.pct_change().dropna()
    return AssetStats(
        price=px,
        sma100=float(clean.tail(100).mean()) if len(clean) >= 100 else None,
        sma150=float(clean.tail(150).mean()) if len(clean) >= 150 else None,
        sma200=float(clean.tail(200).mean()) if len(clean) >= 200 else None,
        ret63=float(px / float(clean.iloc[-64]) - 1.0) if len(clean) >= 64 else None,
        ret126=float(px / float(clean.iloc[-127]) - 1.0) if len(clean) >= 127 else None,
        vol21=float(rets.tail(21).std(ddof=1) * math.sqrt(252.0)) if len(rets) >= 21 else None,
        vol63=float(rets.tail(63).std(ddof=1) * math.sqrt(252.0)) if len(rets) >= 63 else None,
    )


def load_live_ucits_snapshot(
    *,
    currently_risk_on: bool = True,
    price_loader: PriceLoader | None = None,
) -> UcitsSignalSnapshot:
    """Load the latest Terminal indicators and UCITS ETF price statistics in EUR."""
    loader = price_loader or fde_price_loader
    assets: dict[str, AssetStats] = {}
    last_dates: list[str] = []
    for sid in UCITS_ALL_ASSETS:
        try:
            ser, _ = loader(sid, "EUR")
            st = _compute_asset_stats(ser)
            if st is not None:
                assets[sid] = st
                last_dates.append(ser.index[-1].isoformat())
        except Exception:
            continue

    vix_res = resolve_indicator("vix")
    vix_val = _latest_scalar(vix_res.values) if vix_res is not None else None
    vix_ma20 = (
        float(vix_res.values.dropna().tail(20).mean())
        if (vix_res is not None and len(vix_res.values.dropna()) >= 20)
        else None
    )

    baa_val: float | None = None
    baa_ma63: float | None = None
    try:
        baa_ser = data.get("FRED_PUBLIC_BAA10Y").dropna()
        if not baa_ser.empty:
            baa_val = float(baa_ser.iloc[-1])
            if len(baa_ser) >= 63:
                baa_ma63 = float(baa_ser.tail(63).mean())
    except Exception:
        pass

    return UcitsSignalSnapshot(
        as_of=max(last_dates) if last_dates else pd.Timestamp.utcnow().date().isoformat(),
        equity_trend_usa=_resolve_val("custom_equity_trend_usa"),
        equity_bond_corr_63d=_resolve_val("equity_bond_corr_63d"),
        bond_stress=_resolve_val("custom_bond_stress"),
        cpi_6m_ann=_resolve_val("us_cpi_6m_ann"),
        market_risk=_resolve_val("custom_market_risk"),
        vix=vix_val,
        vix_ma20=vix_ma20,
        vix_term_ratio=_resolve_val("vix_term_ratio"),
        vrp=_resolve_val("variance_risk_premium"),
        baa10y=baa_val,
        baa10y_ma63=baa_ma63,
        assets=assets,
        currently_risk_on=currently_risk_on,
    )


def _infer_currently_risk_on(ctx: SignalContext) -> bool:
    """Infer whether the portfolio is currently positioned risk-on (for SMA200 hysteresis continuity)."""
    holdings = (ctx.latest_rebalance or {}).get("holdings") or []
    eq_w = sum(
        float(h["weight"])
        for h in holdings
        if h.get("id") in (UCITS_LQQ, UCITS_CL2, UCITS_NDX1X)
    )
    return eq_w >= 0.40


def _decision_to_signal_output(
    ctx: SignalContext,
    decision: StrategyDecision,
    *,
    panel_prefix: str,
    diag_title: str,
) -> SignalRuleOutput:
    """Compare target strategy weights with current live weights and build explanatory Terminal panels."""
    threshold_bps = float(ctx.portfolio.get("drift_threshold_bps") or 200.0)
    if ctx.last_valuation is not None:
        current = {
            p["id"]: float(p["weight"])
            for p in ctx.last_valuation["positions"]
            if p.get("kind") == "fund"
        }
    elif ctx.latest_rebalance is not None:
        current = {
            h["id"]: float(h["weight"])
            for h in ctx.latest_rebalance["holdings"]
            if h.get("kind") == "fund"
        }
    else:
        current = {}

    all_ids = sorted(
        set(current.keys()) | set(decision.weights.keys()),
        key=lambda sid: (decision.weights.get(sid, 0.0), current.get(sid, 0.0)),
        reverse=True,
    )
    max_shift_bps = 0.0
    alloc_rows: list[TableRow] = []
    for sid in all_ids:
        cur_w = current.get(sid, 0.0)
        tgt_w = decision.weights.get(sid, 0.0)
        shift_bps = (tgt_w - cur_w) * 10_000.0
        max_shift_bps = max(max_shift_bps, abs(shift_bps))
        alloc_rows.append(
            TableRow(
                id=sid,
                cells={
                    "asset": UCITS_LABELS.get(sid, sid),
                    "current": round(cur_w * 100.0, 2),
                    "target": round(tgt_w * 100.0, 2),
                    "delta_bps": round(shift_bps, 0),
                },
            )
        )

    needs_reb = max_shift_bps >= threshold_bps
    panels: list[TerminalPanel] = []
    if decision.diagnostics:
        panels.append(
            TerminalPanel(
                id=f"{panel_prefix}_diagnostics",
                title=diag_title,
                subtitle=decision.status_badge,
                kind="table",
                span=12,
                custom=True,
                columns=[
                    TableColumn(key="signal", label="Indicateur / Moteur", align="left", kind="text"),
                    TableColumn(key="value", label="Valeur", align="right", kind="number"),
                    TableColumn(key="threshold", label="Règle / Seuil", align="left", kind="text"),
                    TableColumn(key="state", label="État", align="left", kind="text"),
                ],
                rows=[
                    TableRow(
                        id=d["id"],
                        cells={
                            "signal": d["signal"],
                            "value": d["value"],
                            "threshold": d["threshold"],
                            "state": d["state"],
                        },
                    )
                    for d in decision.diagnostics
                ],
            )
        )

    panels.append(
        TerminalPanel(
            id=f"{panel_prefix}_allocation",
            title="Allocation Cible UCITS vs Actuelle",
            subtitle=f"Écart max : {max_shift_bps:.0f} bps · Seuil : {threshold_bps:.0f} bps",
            kind="table",
            span=12,
            custom=True,
            columns=[
                TableColumn(key="asset", label="ETF UCITS", align="left", kind="text"),
                TableColumn(key="current", label="Actuel (%)", align="right", kind="percent"),
                TableColumn(key="target", label="Cible (%)", align="right", kind="percent"),
                TableColumn(key="delta_bps", label="Écart (bps)", align="right", kind="delta_bps"),
            ],
            rows=alloc_rows,
        )
    )

    proposed = (
        [
            HoldingTarget(id=sid, kind="fund", weight=w)
            for sid, w in sorted(decision.weights.items(), key=lambda kv: kv[1], reverse=True)
        ]
        if needs_reb
        else []
    )
    return SignalRuleOutput(
        status_badge=decision.status_badge,
        summary=f"{decision.summary} (Écart max vs actuel : {max_shift_bps:.0f} bps).",
        needs_rebalance=needs_reb,
        proposed_holdings=proposed,
        panels=panels,
    )


# ---------------------------------------------------------------------------
# Registered Live Signal Rules (automatically exposed in UI / API / CLI)
# ---------------------------------------------------------------------------


@register_signal_rule(
    "ucits_regime_barbell_2x",
    name="UCITS Barbell 2x Régime-Adaptatif (S3)",
    description="Barbell agressif 100 % UCITS EUR (LQQ/CL2 2x + Or/Oblig 15-30Y/Linkers/XEON) piloté par custom_equity_trend_usa, equity_bond_corr_63d, custom_bond_stress et us_cpi_6m_ann.",
)
def _ucits_regime_barbell_rule(ctx: SignalContext) -> SignalRuleOutput:
    snap = load_live_ucits_snapshot(currently_risk_on=_infer_currently_risk_on(ctx))
    return _decision_to_signal_output(
        ctx,
        compute_regime_barbell_2x(snap),
        panel_prefix="ucits_barbell",
        diag_title="Signaux Terminal — Barbell 2x Régime-Adaptatif",
    )


@register_signal_rule(
    "ucits_multipillar_trend_rb",
    name="UCITS 4 Piliers Trend & Risk-Budget (S17)",
    description="Allocation multi-actifs 100 % UCITS (LQQ, CL2, Or, Oblig 15-30Y, Matières Premières, XEON) par tendance 150J/momentum > XEON, filtre stress/corrélation sur taux et budget de risque / √vol63J.",
)
def _ucits_multipillar_trend_rule(ctx: SignalContext) -> SignalRuleOutput:
    snap = load_live_ucits_snapshot(currently_risk_on=_infer_currently_risk_on(ctx))
    return _decision_to_signal_output(
        ctx,
        compute_multipillar_trend_rb(snap),
        panel_prefix="ucits_multipillar",
        diag_title="État des 5 Piliers UCITS — Trend & Risk-Budget",
    )


@register_signal_rule(
    "ucits_meta_core4",
    name="UCITS Méta-Portefeuille Core 4 Moteurs",
    description="Combinaison consolidée (netting des ordres) de 4 moteurs UCITS orthogonaux : 30 % Barbell Régime (S3), 20 % Vol-Target/VRP (S2), 25 % 4 Piliers Trend (S17) et 25 % SMA200 Hystérésis (S21).",
)
def _ucits_meta_core4_rule(ctx: SignalContext) -> SignalRuleOutput:
    snap = load_live_ucits_snapshot(currently_risk_on=_infer_currently_risk_on(ctx))
    return _decision_to_signal_output(
        ctx,
        compute_meta_core4(snap),
        panel_prefix="ucits_meta_core4",
        diag_title="Décomposition des 4 Moteurs — Méta-Portefeuille Core 4",
    )


@register_signal_rule(
    "ucits_meta_hightorque",
    name="UCITS Méta-Portefeuille High-Torque 3 Moteurs",
    description="Portefeuille agressif rendement max 100 % UCITS EUR combinant 40 % Barbell Régime (S3), 25 % Rebond Contrariant VIX/Crédit (S14) et 35 % SMA200 Hystérésis (S21).",
)
def _ucits_meta_hightorque_rule(ctx: SignalContext) -> SignalRuleOutput:
    snap = load_live_ucits_snapshot(currently_risk_on=_infer_currently_risk_on(ctx))
    return _decision_to_signal_output(
        ctx,
        compute_meta_hightorque(snap),
        panel_prefix="ucits_meta_ht",
        diag_title="Décomposition des 3 Moteurs — Méta-Portefeuille High-Torque",
    )
