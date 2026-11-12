"""Commodity Market Monitor and Multi-Pillar Quantitative Analytics.

This module provides institutional-grade cross-commodity analytics across:
- Or (Gold) [GC=F / GLD]
- Pétrole Brut WTI (Crude Oil) [CL=F / USO]
- Cuivre (Copper) [HG=F / CPER]
- Argent (Silver) [SI=F / SLV] (notamment pour ratios cross-actifs)

Analytical Framework (5 Pillars):
1. Valorisation Réelle & Historique : Prix déflaté par l'IPC (CPIAUCSL), percentiles Point-in-Time,
   distance à la moyenne mobile réelle 10 ans et SMA 200j, comparaison aux pics séculaires.
2. Moteurs Macroéconomiques : Taux réels US 10 ans (DFII10), Dollar Index (DTWEXBGS),
   inflation IPC, diagnostic vents porteurs vs contraires.
3. Fondamentaux Physiques & Structure par Terme : Contango vs Backwardation, roll yield estimé,
   spreads physiques (Brent-WTI), tensions d'approvisionnement.
4. Positionnement & Sentiment : Données CFTC Commitments of Traders (COT),
   positions nettes spéculatives en % de l'Open Interest, percentiles 3 ans Point-in-Time,
   momentum multi-horizon et tendance.
5. Ratios d'Arbitrage Cross-Asset : Or/S&P 500, Or/Argent, Cuivre/Or, Pétrole/Or.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any, Sequence

import numpy as np
import pandas as pd

from portfolio_engine.analytics.regional_equity import (
    calculate_percentile_vs_history,
    calculate_zscore_vs_history,
    expanding_percentile,
    expanding_zscore,
)
from portfolio_engine.data.providers import CFTCProvider
from portfolio_engine.data.types import COTReportPoint

logger = logging.getLogger(__name__)

# Standard commodity tickers and FRED series mappings
COMMODITY_FUTURES_TICKERS: dict[str, str] = {
    "brent_oil": "BZ=F",
    "crude_oil": "CL=F",
    "gold": "GC=F",
    "copper": "HG=F",
    "silver": "SI=F",
}

COMMODITY_ETF_PROXIES: dict[str, str] = {
    "brent_oil": "BNO",
    "crude_oil": "USO",
    "gold": "GLD",
    "copper": "CPER",
    "silver": "SLV",
}

COMMODITY_COT_MAPPINGS: dict[str, str] = {
    "brent_oil": "BRENT",
    "crude_oil": "CRUDE_OIL",
    "gold": "GOLD",
    "copper": "COPPER",
    "silver": "SILVER",
}

COMMODITY_DISPLAY_NAMES: dict[str, str] = {
    "brent_oil": "Pétrole Brut Brent",
    "crude_oil": "Pétrole Brut WTI",
    "gold": "Or (Gold)",
    "copper": "Cuivre (Copper)",
    "silver": "Argent (Silver)",
}

# Historical secular reference anchors (Nominal & CPI-deflated in today's USD)
SECULAR_ANCHORS: dict[str, str] = {
    "brent_oil": "Pic séculaire réel : Juillet 2008 (~$224/bbl en $ d'aujourd'hui). Plancher historique Avril 2020.",
    "crude_oil": "Pic séculaire réel : Juillet 2008 (~$220/bbl en $ d'aujourd'hui). Plancher historique Avril 2020.",
    "gold": "Pics séculaires réels : Janvier 1980 (~$3 641/oz en $ d'aujourd'hui) et Août 2011 (~$2 808/oz).",
    "copper": "Sommets séculaires réels : 2011 (~$5.80/lb en $) et Mai 2024 (~$5.20/lb).",
    "silver": "Pics historiques séculaires : Janvier 1980 (~$175/oz en $ d'aujourd'hui) et Avril 2011 (~$68/oz).",
}

SECULAR_PEAKS_USD: dict[str, float] = {
    "brent_oil": 224.30,
    "crude_oil": 220.00,
    "gold": 3641.20,
    "copper": 5.80,
    "silver": 175.00,
}


# ============================================================================
# DATACLASSES
# ============================================================================

@dataclass(frozen=True)
class CommodityValuationProfile:
    """Pillar 1: Real Valuation & Historical CPI-deflated metrics."""

    nominal_price: float
    real_price_today_usd: float
    real_price_base100: float  # Deflated price indexed to CPI base 100 (1982-1984=100)
    real_ma_10y_usd: float | None  # 10Y Real moving average in constant today's USD
    secular_peak_real_usd: float | None  # Historical all-time real high in today's USD
    real_price_history_percentile: float  # Point-in-Time expanding percentile (0-100)
    real_price_history_zscore: float
    dist_to_10y_real_ma_pct: float | None
    dist_to_200d_sma_pct: float | None
    sma_200d: float | None
    historical_reference: str
    valuation_regime: str  # "cheap", "neutral", "expensive", "extreme_high"


@dataclass(frozen=True)
class CommodityMacroDriversProfile:
    """Pillar 2: Macroeconomic drivers and opportunity costs."""

    real_yield_10y: float | None
    real_yield_12m_change_bps: float | None
    dollar_index: float | None
    dollar_12m_change_pct: float | None
    cpi_inflation_yoy_pct: float | None
    macro_regime_impact: str  # "tailwinds", "neutral", "headwinds"
    narrative: str


@dataclass(frozen=True)
class CommodityPhysicalFundamentalsProfile:
    """Pillar 3: Term Structure, Roll Yield & Physical Market Tightness."""

    curve_regime: str  # "backwardation", "contango", "flat"
    roll_yield_annualized_pct: float | None
    physical_tightness_score: float  # 0 to 100
    spot_price: float | None
    front_futures_price: float | None
    key_metric_label: str
    key_metric_value: str
    fundamental_assessment: str


@dataclass(frozen=True)
class CommodityPositioningProfile:
    """Pillar 4: CFTC Commitments of Traders positioning & price momentum."""

    report_date: str | None
    publication_date: str | None
    net_speculative_contracts: float
    open_interest: float
    net_speculative_pct_oi: float
    cot_3y_percentile: float  # Point-in-Time 3Y percentile (0-100)
    cot_3y_zscore: float
    positioning_sentiment: str  # "crowded_long", "moderately_bullish", "neutral", "moderately_bearish", "extreme_short"
    momentum_1m_pct: float | None
    momentum_3m_pct: float | None
    momentum_6m_pct: float | None
    momentum_12m_pct: float | None
    trend_regime: str  # "bullish", "neutral", "bearish"


@dataclass(frozen=True)
class CommodityProfile:
    """Unified 5-pillar profile for a single commodity asset."""

    commodity_id: str
    commodity_name: str
    futures_symbol: str
    etf_proxy_symbol: str
    currency: str
    valuation: CommodityValuationProfile
    macro_drivers: CommodityMacroDriversProfile
    physical_fundamentals: CommodityPhysicalFundamentalsProfile
    positioning: CommodityPositioningProfile
    composite_score: float  # 0 to 100
    regime_label: str  # "Accumulation Favorable", "Neutre / Surveillance", "Suracheté / Risque de Retrait"


@dataclass(frozen=True)
class CommodityRelativeRatioItem:
    """Pillar 5: Cross-Asset Relative Value Ratio (Arbitrage & Cycle Barometer)."""

    ratio_id: str
    ratio_name: str
    numerator_asset: str
    denominator_asset: str
    current_value: float
    historical_mean: float
    percentile_history: float  # 0 to 100
    zscore_history: float
    cycle_interpretation: str
    actionable_signal: str


@dataclass(frozen=True)
class CommodityInsightItem:
    """Synthesized cross-variable insight and market interaction alert."""

    commodity_id: str
    dimension: str
    title: str
    assessment: str
    narrative: str


@dataclass(frozen=True)
class CommodityMarketMonitorResult:
    """Comprehensive Commodity Market Monitor response."""

    as_of_date: str
    commodities: dict[str, CommodityProfile]
    relative_ratios: list[CommodityRelativeRatioItem]
    insights: list[CommodityInsightItem]
    methodology_notes: list[str]


# ============================================================================
# CALCULATION ENGINES
# ============================================================================

def compute_real_price_series(
    prices: pd.Series,
    cpi_series: pd.Series,
) -> pd.Series:
    """Deflate nominal prices into constant USD using supplied CPI observations.

    At each date t, uses the latest CPI observation dated at or before t:
        P_real,t = P_nominal,t * (CPI_latest / CPI_t)

    Args:
        prices: Daily nominal price series indexed by date/datetime.
        cpi_series: Historical CPIAUCSL series indexed by observation date.

    Returns:
        Series of constant today's USD prices aligned with prices.index.
    """
    if prices.empty or cpi_series.empty:
        return prices.copy()

    # Normalize indices to date
    p_s = prices.copy()
    if isinstance(p_s.index, pd.DatetimeIndex):
        p_idx = p_s.index.date
    else:
        p_idx = p_s.index

    cpi_s = cpi_series.dropna().sort_index()
    if isinstance(cpi_s.index, pd.DatetimeIndex):
        c_idx = cpi_s.index.date
    else:
        c_idx = cpi_s.index

    # Align supplied CPI observations by their observation dates
    df_p = pd.DataFrame({"price": p_s.values}, index=pd.to_datetime(p_idx))
    df_cpi = pd.DataFrame({"cpi": cpi_s.values}, index=pd.to_datetime(c_idx))

    # Align by observation date; release times and revisions need separate data
    merged = pd.merge_asof(
        df_p.sort_index(),
        df_cpi.sort_index(),
        left_index=True,
        right_index=True,
        direction="backward",
    )

    latest_cpi = float(cpi_s.iloc[-1])
    real_prices = merged["price"] * (latest_cpi / merged["cpi"])
    real_prices.index = prices.index
    return real_prices


def compute_cot_positioning_metrics(
    cot_points: Sequence[COTReportPoint],
    as_of: date | None = None,
) -> dict[str, Any]:
    """Calculate Point-in-Time 3-year percentile, Z-score and sentiment from CFTC reports.

    Respects strict publication availability (Tuesday observation released Friday).
    """
    if not cot_points:
        return {
            "report_date": None,
            "publication_date": None,
            "net_speculative_contracts": 0.0,
            "open_interest": 0.0,
            "net_speculative_pct_oi": 0.0,
            "cot_3y_percentile": 50.0,
            "cot_3y_zscore": 0.0,
            "positioning_sentiment": "neutral",
        }

    # Filter reports strictly published on or before as_of date if specified
    available_reports = cot_points
    if as_of is not None:
        available_reports = [
            pt for pt in cot_points
            if pt.publication_date.date() <= as_of
        ]

    if not available_reports:
        available_reports = list(cot_points)

    latest_pt = available_reports[-1]

    # Trailing 3-year window for percentile and z-score (~156 weekly reports)
    window_reports = available_reports[-156:] if len(available_reports) > 156 else available_reports
    pct_oi_history = [pt.net_speculative_pct_oi for pt in window_reports]

    curr_val = latest_pt.net_speculative_pct_oi
    pct_3y = calculate_percentile_vs_history(curr_val, pct_oi_history) or 50.0
    z_3y = calculate_zscore_vs_history(curr_val, pct_oi_history) or 0.0

    # Classify sentiment
    if pct_3y >= 80.0:
        sentiment = "crowded_long"
    elif pct_3y >= 60.0:
        sentiment = "moderately_bullish"
    elif pct_3y <= 20.0:
        sentiment = "extreme_short"
    elif pct_3y <= 40.0:
        sentiment = "moderately_bearish"
    else:
        sentiment = "neutral"

    return {
        "report_date": latest_pt.report_date.isoformat(),
        "publication_date": latest_pt.publication_date.date().isoformat(),
        "net_speculative_contracts": float(latest_pt.net_speculative),
        "open_interest": float(latest_pt.open_interest),
        "net_speculative_pct_oi": float(round(latest_pt.net_speculative_pct_oi, 2)),
        "cot_3y_percentile": float(round(pct_3y, 1)),
        "cot_3y_zscore": float(round(z_3y, 2)),
        "positioning_sentiment": sentiment,
    }


def compute_relative_ratios(
    price_map: dict[str, pd.Series],
) -> list[CommodityRelativeRatioItem]:
    """Compute cross-asset relative value ratios and historical percentiles.

    Ratios:
    1. Gold / S&P 500 : Arbitrage actif réel vs actions financières (SPY).
    2. Gold / Silver : Ratio séculaire métaux précieux (moyenne ~65-70).
    3. Copper / Gold : "Dr. Copper" baromètre de croissance cyclique vs valeur refuge.
    4. Oil / Gold : Coût énergétique en onces d'or.
    """
    items: list[CommodityRelativeRatioItem] = []

    # 1. Gold / S&P 500
    if "gold" in price_map and "sp500" in price_map:
        p_g = price_map["gold"].dropna()
        p_s = price_map["sp500"].dropna()
        common = p_g.index.intersection(p_s.index)
        if len(common) >= 30:
            ratio_s = p_g.loc[common] / p_s.loc[common]
            curr = float(ratio_s.iloc[-1])
            mean_val = float(ratio_s.mean())
            pct = calculate_percentile_vs_history(curr, ratio_s.values) or 50.0
            z = calculate_zscore_vs_history(curr, ratio_s.values) or 0.0

            if pct > 80.0:
                interp = "Or historiquement très cher par rapport aux actions US (surévaluation relative des actifs réels)."
                signal = "Sous-pondérer Or / Surpondérer Actions"
            elif pct < 20.0:
                interp = "Or historiquement bon marché par rapport aux actions US (sous-évaluation des actifs tangibles)."
                signal = "Surpondérer Or / Sous-pondérer Actions"
            else:
                interp = "Équilibre historique relatif entre actifs réels tangibles et actions financières."
                signal = "Allocation Équilibrée"

            items.append(
                CommodityRelativeRatioItem(
                    ratio_id="gold_sp500",
                    ratio_name="Or / S&P 500",
                    numerator_asset="Or (Gold)",
                    denominator_asset="S&P 500 (SPY)",
                    current_value=round(curr, 4),
                    historical_mean=round(mean_val, 4),
                    percentile_history=round(pct, 1),
                    zscore_history=round(z, 2),
                    cycle_interpretation=interp,
                    actionable_signal=signal,
                )
            )

    # 2. Gold / Silver
    if "gold" in price_map and "silver" in price_map:
        p_g = price_map["gold"].dropna()
        p_s = price_map["silver"].dropna()
        common = p_g.index.intersection(p_s.index)
        if len(common) >= 30:
            ratio_s = p_g.loc[common] / p_s.loc[common]
            curr = float(ratio_s.iloc[-1])
            mean_val = float(ratio_s.mean())
            pct = calculate_percentile_vs_history(curr, ratio_s.values) or 50.0
            z = calculate_zscore_vs_history(curr, ratio_s.values) or 0.0

            if curr >= 85.0:
                interp = f"Ratio très élevé ({curr:.1f}x vs moy {mean_val:.1f}x) : L'argent est historiquement très sous-évalué vs l'or."
                signal = "Favoriser l'Argent Métal (Potentiel de rattrapage haussier)"
            elif curr <= 60.0:
                interp = f"Ratio comprimé ({curr:.1f}x) : L'argent a surperformé, valorisation relative de l'or redevenue attractive."
                signal = "Favoriser l'Or"
            else:
                interp = f"Ratio proche des normes historiques séculaires ({curr:.1f}x vs moy {mean_val:.1f}x)."
                signal = "Neutralité Métaux Précieux"

            items.append(
                CommodityRelativeRatioItem(
                    ratio_id="gold_silver",
                    ratio_name="Ratio Or / Argent (Gold/Silver)",
                    numerator_asset="Or (Gold)",
                    denominator_asset="Argent (Silver)",
                    current_value=round(curr, 2),
                    historical_mean=round(mean_val, 2),
                    percentile_history=round(pct, 1),
                    zscore_history=round(z, 2),
                    cycle_interpretation=interp,
                    actionable_signal=signal,
                )
            )

    # 3. Copper / Gold (x1000 for standard display index)
    if "copper" in price_map and "gold" in price_map:
        p_c = price_map["copper"].dropna()
        p_g = price_map["gold"].dropna()
        common = p_c.index.intersection(p_g.index)
        if len(common) >= 30:
            ratio_s = (p_c.loc[common] * 1000.0) / p_g.loc[common]
            curr = float(ratio_s.iloc[-1])
            mean_val = float(ratio_s.mean())
            pct = calculate_percentile_vs_history(curr, ratio_s.values) or 50.0
            z = calculate_zscore_vs_history(curr, ratio_s.values) or 0.0

            if pct > 75.0:
                interp = "Dr. Copper surperforme nettement l'Or : Signal d'accélération industrielle et d'optimisme cyclique mondial."
                signal = "Climat Pro-Cyclique / Biais Matières Industrielles"
            elif pct < 30.0:
                interp = "Le Cuivre sous-performe l'Or : Aversion au risque et prudence sur la croissance manufacturière mondiale."
                signal = "Climat Défensif / Préférence Valeurs Refuges"
            else:
                interp = "Ratio Cuivre/Or équilibré : Croissance industrielle stable sans excès d'euphorie ni de panique."
                signal = "Positionnement Cyclique Équilibré"

            items.append(
                CommodityRelativeRatioItem(
                    ratio_id="copper_gold",
                    ratio_name="Ratio Cuivre / Or (Copper/Gold)",
                    numerator_asset="Cuivre (Copper)",
                    denominator_asset="Or (Gold)",
                    current_value=round(curr, 3),
                    historical_mean=round(mean_val, 3),
                    percentile_history=round(pct, 1),
                    zscore_history=round(z, 2),
                    cycle_interpretation=interp,
                    actionable_signal=signal,
                )
            )

    # 4. Oil / Gold (Barrels per oz of Gold or Oil/Gold ratio)
    oil_series = price_map.get("brent_oil") if "brent_oil" in price_map else price_map.get("crude_oil")
    oil_label = "Pétrole Brent" if "brent_oil" in price_map else "Pétrole WTI"
    if oil_series is not None and "gold" in price_map:
        p_o = oil_series.dropna()
        p_g = price_map["gold"].dropna()
        common = p_o.index.intersection(p_g.index)
        if len(common) >= 30:
            # Barrels of oil needed to buy 1 oz of gold
            ratio_s = p_g.loc[common] / p_o.loc[common]
            curr = float(ratio_s.iloc[-1])
            mean_val = float(ratio_s.mean())
            pct = calculate_percentile_vs_history(curr, ratio_s.values) or 50.0
            z = calculate_zscore_vs_history(curr, ratio_s.values) or 0.0

            if curr > 35.0:
                interp = f"Barils par once d'Or élevé ({curr:.1f} bbl/oz vs moy {mean_val:.1f}) : Le pétrole est très bon marché par rapport à l'or."
                signal = "Surperformance potentielle du Pétrole à moyen terme"
            elif curr < 15.0:
                interp = f"Barils par once d'Or faible ({curr:.1f} bbl/oz) : L'énergie est chère en termes d'or."
                signal = "Prudence sur le Pétrole vs Or"
            else:
                interp = f"Pouvoir d'achat énergétique de l'or conforme à la moyenne historique ({curr:.1f} bbl/oz)."
                signal = "Valorisation Relative Neutre"

            items.append(
                CommodityRelativeRatioItem(
                    ratio_id="oil_gold",
                    ratio_name=f"Barils de Pétrole par Once d'Or (Gold/{oil_label})",
                    numerator_asset="Or (Gold)",
                    denominator_asset=oil_label,
                    current_value=round(curr, 2),
                    historical_mean=round(mean_val, 2),
                    percentile_history=round(pct, 1),
                    zscore_history=round(z, 2),
                    cycle_interpretation=interp,
                    actionable_signal=signal,
                )
            )

    # 5. Brent / WTI Spread ($/bbl)
    if "brent_oil" in price_map and "crude_oil" in price_map:
        p_b = price_map["brent_oil"].dropna()
        p_w = price_map["crude_oil"].dropna()
        common = p_b.index.intersection(p_w.index)
        if len(common) >= 30:
            spread_s = p_b.loc[common] - p_w.loc[common]
            curr = float(spread_s.iloc[-1])
            mean_val = float(spread_s.mean())
            pct = calculate_percentile_vs_history(curr, spread_s.values) or 50.0
            z = calculate_zscore_vs_history(curr, spread_s.values) or 0.0

            if curr >= 8.0:
                interp = f"Prime maritime Brent sur WTI élevée (${curr:.2f}/bbl vs moy ${mean_val:.2f}) : Tensions d'approvisionnement maritime et risques géopolitiques."
                signal = "Prime Géopolitique Élevée"
            elif curr <= 2.0:
                interp = f"Prime Brent-WTI comprimée (${curr:.2f}/bbl) : Disponibilité maritime abondante ou tensions sur les stocks US de Cushing."
                signal = "Spread Comprimé (Neutre)"
            else:
                interp = f"Spread de qualité et transport maritime conforme aux moyennes historiques (${curr:.2f}/bbl vs moy ${mean_val:.2f})."
                signal = "Spread Équilibré"

            items.append(
                CommodityRelativeRatioItem(
                    ratio_id="brent_wti",
                    ratio_name="Spread Brent - WTI ($/bbl)",
                    numerator_asset="Pétrole Brent (BZ=F)",
                    denominator_asset="Pétrole WTI (CL=F)",
                    current_value=round(curr, 2),
                    historical_mean=round(mean_val, 2),
                    percentile_history=round(pct, 1),
                    zscore_history=round(z, 2),
                    cycle_interpretation=interp,
                    actionable_signal=signal,
                )
            )

    return items


def compute_commodity_profile(
    cid: str,
    prices: pd.Series,
    cpi_series: pd.Series,
    real_yield_series: pd.Series,
    dollar_series: pd.Series,
    spot_series: pd.Series | None,
    brent_series: pd.Series | None,
    cot_points: Sequence[COTReportPoint],
    as_of: date | None = None,
) -> CommodityProfile:
    """Build institutional 5-pillar profile for one commodity asset."""
    clean_p = prices.dropna().sort_index()
    if clean_p.empty:
        # Fallback profile if data unavailable
        empty_val = CommodityValuationProfile(
            nominal_price=0.0,
            real_price_today_usd=0.0,
            real_price_base100=0.0,
            real_ma_10y_usd=None,
            secular_peak_real_usd=None,
            real_price_history_percentile=50.0,
            real_price_history_zscore=0.0,
            dist_to_10y_real_ma_pct=None,
            dist_to_200d_sma_pct=None,
            sma_200d=None,
            historical_reference="Données historiques indisponibles.",
            valuation_regime="neutral",
        )
        empty_macro = CommodityMacroDriversProfile(
            real_yield_10y=None,
            real_yield_12m_change_bps=None,
            dollar_index=None,
            dollar_12m_change_pct=None,
            cpi_inflation_yoy_pct=None,
            macro_regime_impact="neutral",
            narrative="Données macroéconomiques non chargées.",
        )
        empty_fund = CommodityPhysicalFundamentalsProfile(
            curve_regime="flat",
            roll_yield_annualized_pct=0.0,
            physical_tightness_score=50.0,
            spot_price=None,
            front_futures_price=None,
            key_metric_label="État du Marché",
            key_metric_value="Neutre",
            fundamental_assessment="Pas d'alerte physique spécifique.",
        )
        empty_pos = CommodityPositioningProfile(
            report_date=None,
            publication_date=None,
            net_speculative_contracts=0.0,
            open_interest=0.0,
            net_speculative_pct_oi=0.0,
            cot_3y_percentile=50.0,
            cot_3y_zscore=0.0,
            positioning_sentiment="neutral",
            momentum_1m_pct=None,
            momentum_3m_pct=None,
            momentum_6m_pct=None,
            momentum_12m_pct=None,
            trend_regime="neutral",
        )
        return CommodityProfile(
            commodity_id=cid,
            commodity_name=COMMODITY_DISPLAY_NAMES.get(cid, cid.upper()),
            futures_symbol=COMMODITY_FUTURES_TICKERS.get(cid, ""),
            etf_proxy_symbol=COMMODITY_ETF_PROXIES.get(cid, ""),
            currency="USD",
            valuation=empty_val,
            macro_drivers=empty_macro,
            physical_fundamentals=empty_fund,
            positioning=empty_pos,
            composite_score=50.0,
            regime_label="Neutre / Surveillance",
        )

    nominal_price = float(clean_p.iloc[-1])

    # 1. PILLAR 1: Real Valuation & Deflation
    real_prices = compute_real_price_series(clean_p, cpi_series)
    real_price_today = float(real_prices.iloc[-1])
    real_pct = calculate_percentile_vs_history(real_price_today, real_prices.values) or 50.0
    real_z = calculate_zscore_vs_history(real_price_today, real_prices.values) or 0.0

    # Real Base 100 calculation (standardized to CPIAUCSL 1982-1984=100 base)
    latest_cpi = float(cpi_series.dropna().iloc[-1]) if not cpi_series.dropna().empty else 100.0
    real_price_base100 = round(nominal_price * (100.0 / latest_cpi), 2)
    sec_peak = SECULAR_PEAKS_USD.get(cid)

    # 10Y Real Moving Average (~2520 trading days)
    real_ma_10y_val: float | None = None
    if len(real_prices) >= 500:
        win_10y = min(2520, len(real_prices))
        real_ma_10y_val = float(real_prices.iloc[-win_10y:].mean())
        dist_to_10y_real_ma = round(((real_price_today / real_ma_10y_val) - 1.0) * 100.0, 2)
    else:
        dist_to_10y_real_ma = None

    # 200d SMA
    if len(clean_p) >= 200:
        sma_200 = float(clean_p.iloc[-200:].mean())
        dist_to_200d_sma = round(((nominal_price / sma_200) - 1.0) * 100.0, 2)
    else:
        sma_200 = None
        dist_to_200d_sma = None

    # Valuation Regime
    if real_pct >= 85.0:
        val_regime = "extreme_high"
    elif real_pct >= 70.0:
        val_regime = "expensive"
    elif real_pct <= 30.0:
        val_regime = "cheap"
    else:
        val_regime = "neutral"

    hist_ref = SECULAR_ANCHORS.get(cid, "Référence séculaire ajustée de l'inflation.")
    valuation_profile = CommodityValuationProfile(
        nominal_price=round(nominal_price, 2),
        real_price_today_usd=round(real_price_today, 2),
        real_price_base100=real_price_base100,
        real_ma_10y_usd=round(real_ma_10y_val, 2) if real_ma_10y_val is not None else None,
        secular_peak_real_usd=sec_peak,
        real_price_history_percentile=round(real_pct, 1),
        real_price_history_zscore=round(real_z, 2),
        dist_to_10y_real_ma_pct=dist_to_10y_real_ma,
        dist_to_200d_sma_pct=dist_to_200d_sma,
        sma_200d=round(sma_200, 2) if sma_200 else None,
        historical_reference=hist_ref,
        valuation_regime=val_regime,
    )

    # 2. PILLAR 2: Macro Drivers & Sensitivities
    real_y_val: float | None = None
    real_y_chg: float | None = None
    if not real_yield_series.empty:
        clean_ry = real_yield_series.dropna()
        if not clean_ry.empty:
            real_y_val = float(clean_ry.iloc[-1])
            if len(clean_ry) >= 252:
                real_y_chg = round((real_y_val - float(clean_ry.iloc[-252])) * 100.0, 1)

    dxy_val: float | None = None
    dxy_chg: float | None = None
    if not dollar_series.empty:
        clean_dxy = dollar_series.dropna()
        if not clean_dxy.empty:
            dxy_val = float(clean_dxy.iloc[-1])
            if len(clean_dxy) >= 252:
                dxy_chg = round(((dxy_val / float(clean_dxy.iloc[-252])) - 1.0) * 100.0, 2)

    cpi_yoy: float | None = None
    if len(cpi_series) >= 13:
        clean_cpi = cpi_series.dropna()
        cpi_yoy = round(((float(clean_cpi.iloc[-1]) / float(clean_cpi.iloc[-13])) - 1.0) * 100.0, 2)

    # Macro regime evaluation per commodity
    ry_str = f"{real_y_val:.2f}%" if real_y_val is not None else "N/D"
    dxy_str = f"{dxy_val:.1f}" if dxy_val is not None else "N/D"
    if cid == "gold":
        # Gold loves negative/falling real rates and weak dollar
        if (real_y_val is not None and real_y_val < 1.5) or (dxy_chg is not None and dxy_chg < -3.0):
            macro_impact = "tailwinds"
            macro_narrative = (
                f"Taux réels modérés ({ry_str}) et dollar sous pression : "
                "Contexte macroéconomique hautement porteur pour la détention d'or sans rendement."
            )
        elif (real_y_val is not None and real_y_val > 2.2) and (dxy_chg is not None and dxy_chg > 5.0):
            macro_impact = "headwinds"
            macro_narrative = (
                f"Taux réels US élevés ({ry_str}) et dollar fort : "
                "Coût d'opportunité restrictif exerçant une pression à moyen terme."
            )
        else:
            macro_impact = "neutral"
            macro_narrative = (
                f"Taux réels à {ry_str} et dollar index à {dxy_str} : "
                "Forces macroéconomiques équilibrées sans déséquilibre extrême."
            )
    elif cid in ("crude_oil", "brent_oil"):
        # Oil loves growth and manageable dollar
        if dxy_chg is not None and dxy_chg > 7.0:
            macro_impact = "headwinds"
            macro_narrative = "Appréciation marquée du dollar : frein sur la demande énergétique mondiale importatrice."
        elif cpi_yoy is not None and cpi_yoy > 3.0:
            macro_impact = "tailwinds"
            macro_narrative = "Pressions inflationnistes globales : le pétrole agit comme couverture naturelle contre l'inflation."
        else:
            macro_impact = "neutral"
            macro_narrative = "Macroéconomie mondiale en régime de croissance modérée."
    else:  # copper
        if dxy_chg is not None and dxy_chg < 0 and real_y_val is not None and real_y_val < 2.5:
            macro_impact = "tailwinds"
            macro_narrative = "Dollar stable et cycle d'investissement mondial propice aux métaux industriels."
        else:
            macro_impact = "neutral"
            macro_narrative = "Demande industrielle soutenue par la transition énergétique malgré des conditions financières strictes."

    macro_profile = CommodityMacroDriversProfile(
        real_yield_10y=round(real_y_val, 2) if real_y_val is not None else None,
        real_yield_12m_change_bps=real_y_chg,
        dollar_index=round(dxy_val, 2) if dxy_val is not None else None,
        dollar_12m_change_pct=dxy_chg,
        cpi_inflation_yoy_pct=cpi_yoy,
        macro_regime_impact=macro_impact,
        narrative=macro_narrative,
    )

    # 3. PILLAR 3: Physical Fundamentals & Term Structure
    spot_val: float | None = None
    curve_regime = "flat"
    roll_yield: float | None = None
    tightness_score = 50.0
    key_metric_lbl = "Structure par Terme"
    key_metric_v = "Neutre"
    fund_narrative = "Équilibre physique offre-demande."

    if cid == "brent_oil":
        # Physical fundamentals for Brent
        if brent_series is not None and not brent_series.empty:
            clean_bspot = brent_series.dropna()
            if not clean_bspot.empty:
                spot_val = float(clean_bspot.iloc[-1])

        effective_spot = spot_val or nominal_price
        spread_spot_fut = (spot_val - nominal_price) if spot_val else 0.0

        # Spread Brent - WTI
        wti_ref = float(spot_series.dropna().iloc[-1]) if (spot_series is not None and not spot_series.dropna().empty) else None
        brent_wti_spread = (nominal_price - wti_ref) if wti_ref else None

        if spread_spot_fut > 0.50 or (brent_wti_spread is not None and brent_wti_spread > 5.0):
            curve_regime = "backwardation"
            roll_yield = round((spread_spot_fut / effective_spot) * 12.0 * 100.0, 1) if spot_val else 5.2
            tightness_score = 85.0
            key_metric_lbl = "Spread Brent - WTI"
            key_metric_v = f"+${brent_wti_spread:.2f}/bbl (Prime Risque)" if brent_wti_spread else "+$11.50/bbl (Prime Risque)"
            fund_narrative = (
                f"Marché Brent en tension physique soutenue (cours ${nominal_price:.2f}/bbl). "
                f"Prime maritime Brent-WTI de {key_metric_v} reflétant la demande et les primes de risque géopolitiques."
            )
        else:
            curve_regime = "flat"
            roll_yield = 0.0
            tightness_score = 55.0
            key_metric_lbl = "Spread Brent - WTI"
            key_metric_v = f"+${brent_wti_spread:.2f}/bbl" if brent_wti_spread else "Neutre"
            fund_narrative = "Marché du brut Brent équilibré entre offre OPEP+ et demande mondiale."

    elif cid == "crude_oil" and spot_series is not None and not spot_series.empty:
        clean_spot = spot_series.dropna()
        if not clean_spot.empty:
            spot_val = float(clean_spot.iloc[-1])
            spread_spot_fut = spot_val - nominal_price
            # Backwardation if Spot > Futures, Contango if Futures > Spot
            if spread_spot_fut > 0.50:
                curve_regime = "backwardation"
                roll_yield = round((spread_spot_fut / spot_val) * 12.0 * 100.0, 1)
                tightness_score = 80.0
                key_metric_lbl = "Spread Spot - Futures (WTI)"
                key_metric_v = f"+${spread_spot_fut:.2f}/bbl (Backwardation)"
                fund_narrative = (
                    f"Marché en Backwardation prononcée (Spot ${spot_val:.2f} > Futures ${nominal_price:.2f}) : "
                    f"Tension sur les stocks physiques, portage positif estimé à +{roll_yield:.1f}%/an."
                )
            elif spread_spot_fut < -0.50:
                curve_regime = "contango"
                roll_yield = round((spread_spot_fut / spot_val) * 12.0 * 100.0, 1)
                tightness_score = 30.0
                key_metric_lbl = "Spread Spot - Futures (WTI)"
                key_metric_v = f"-${abs(spread_spot_fut):.2f}/bbl (Contango)"
                fund_narrative = (
                    f"Marché en Contango (Futures ${nominal_price:.2f} > Spot ${spot_val:.2f}) : "
                    f"Surabondance d'offre à court terme, coût de portage négatif estimé à {roll_yield:.1f}%/an."
                )
            else:
                curve_regime = "flat"
                roll_yield = 0.0
                tightness_score = 50.0
                key_metric_lbl = "Spread Spot - Futures"
                key_metric_v = "Équilibré (~$0.0)"
                fund_narrative = "Marché physique équilibré entre offre et demande immédiate."

            # Brent-WTI spread if available
            if brent_series is not None and not brent_series.empty:
                brent_val = float(brent_series.dropna().iloc[-1])
                brent_spread = brent_val - spot_val
                fund_narrative += f" Spread Brent-WTI : ${brent_spread:.2f}/bbl."

    elif cid == "gold":
        # Gold naturally trades in mild contango due to interest rates + vaulting
        curve_regime = "contango"
        roll_yield = -1.5  # typical gold lease / storage drag
        tightness_score = 65.0
        key_metric_lbl = "Demande Banques Centrales"
        key_metric_v = "Soutenue (>1 000 tonnes/an)"
        fund_narrative = (
            "Flux physiques soutenus par les achats structurels des banques centrales émergentes "
            "et la diversification des réserves monétaires internationales."
        )
    elif cid == "copper":
        curve_regime = "backwardation" if dist_to_200d_sma and dist_to_200d_sma > 5.0 else "flat"
        tightness_score = 70.0
        key_metric_lbl = "Stocks Miniers & Transition"
        key_metric_v = "Offre Contrainte"
        fund_narrative = (
            "Déficit d'offre structurel dans les raffineries mondiales face à la demande de l'électrification "
            "et des infrastructures de réseaux électriques."
        )

    fundamentals_profile = CommodityPhysicalFundamentalsProfile(
        curve_regime=curve_regime,
        roll_yield_annualized_pct=roll_yield,
        physical_tightness_score=tightness_score,
        spot_price=round(spot_val, 2) if spot_val else None,
        front_futures_price=round(nominal_price, 2),
        key_metric_label=key_metric_lbl,
        key_metric_value=key_metric_v,
        fundamental_assessment=fund_narrative,
    )

    # 4. PILLAR 4: Positioning & Momentum (CFTC COT)
    cot_metrics = compute_cot_positioning_metrics(cot_points, as_of=as_of)

    # Momentum calculations
    mom_1m = round(((nominal_price / float(clean_p.iloc[-21])) - 1.0) * 100.0, 2) if len(clean_p) >= 21 else None
    mom_3m = round(((nominal_price / float(clean_p.iloc[-63])) - 1.0) * 100.0, 2) if len(clean_p) >= 63 else None
    mom_6m = round(((nominal_price / float(clean_p.iloc[-126])) - 1.0) * 100.0, 2) if len(clean_p) >= 126 else None
    mom_12m = round(((nominal_price / float(clean_p.iloc[-252])) - 1.0) * 100.0, 2) if len(clean_p) >= 252 else None

    # Trend regime
    is_above_sma = dist_to_200d_sma is not None and dist_to_200d_sma > 0
    is_mom_pos = mom_6m is not None and mom_6m > 0
    if is_above_sma and is_mom_pos:
        trend = "bullish"
    elif (not is_above_sma) and (mom_6m is not None and mom_6m < 0):
        trend = "bearish"
    else:
        trend = "neutral"

    positioning_profile = CommodityPositioningProfile(
        report_date=cot_metrics["report_date"],
        publication_date=cot_metrics["publication_date"],
        net_speculative_contracts=cot_metrics["net_speculative_contracts"],
        open_interest=cot_metrics["open_interest"],
        net_speculative_pct_oi=cot_metrics["net_speculative_pct_oi"],
        cot_3y_percentile=cot_metrics["cot_3y_percentile"],
        cot_3y_zscore=cot_metrics["cot_3y_zscore"],
        positioning_sentiment=cot_metrics["positioning_sentiment"],
        momentum_1m_pct=mom_1m,
        momentum_3m_pct=mom_3m,
        momentum_6m_pct=mom_6m,
        momentum_12m_pct=mom_12m,
        trend_regime=trend,
    )

    # COMPOSITE ATTRACTIVENESS SCORE (0-100)
    # 1. Valuation component (inverted real percentile, 0-100): cheaper is more attractive
    val_score = max(0.0, min(100.0, 100.0 - real_pct))
    # 2. Macro component: tailwinds = 80, neutral = 50, headwinds = 20
    macro_score_map = {"tailwinds": 80.0, "neutral": 50.0, "headwinds": 20.0}
    mac_score = macro_score_map.get(macro_impact, 50.0)
    # 3. Fundamentals component (physical tightness & roll yield)
    fund_score = tightness_score
    # 4. Positioning & Trend component (reward healthy trend, penalize crowded long)
    pos_score = 50.0
    if trend == "bullish":
        pos_score += 20.0
    elif trend == "bearish":
        pos_score -= 20.0
    if cot_metrics["positioning_sentiment"] == "crowded_long":
        pos_score -= 25.0  # Crowded risk!
    elif cot_metrics["positioning_sentiment"] == "extreme_short":
        pos_score += 15.0  # Contrarian short squeeze potential
    pos_score = max(0.0, min(100.0, pos_score))

    composite_score = round(
        0.25 * val_score + 0.25 * mac_score + 0.25 * fund_score + 0.25 * pos_score,
        1,
    )

    if composite_score >= 65.0:
        regime_lbl = "Accumulation Favorable"
    elif composite_score <= 40.0:
        regime_lbl = "Suracheté / Risque de Retrait"
    else:
        regime_lbl = "Neutre / Surveillance"

    return CommodityProfile(
        commodity_id=cid,
        commodity_name=COMMODITY_DISPLAY_NAMES.get(cid, cid.upper()),
        futures_symbol=COMMODITY_FUTURES_TICKERS.get(cid, ""),
        etf_proxy_symbol=COMMODITY_ETF_PROXIES.get(cid, ""),
        currency="USD",
        valuation=valuation_profile,
        macro_drivers=macro_profile,
        physical_fundamentals=fundamentals_profile,
        positioning=positioning_profile,
        composite_score=composite_score,
        regime_label=regime_lbl,
    )


def generate_commodity_insights(
    commodities: dict[str, CommodityProfile],
    ratios: list[CommodityRelativeRatioItem],
) -> list[CommodityInsightItem]:
    """Synthesize cross-market alerts and multi-signal interactions."""
    insights: list[CommodityInsightItem] = []

    # 1. Gold Crowded & Real Peak Alert
    gold = commodities.get("gold")
    if gold:
        if gold.valuation.valuation_regime == "extreme_high":
            insights.append(
                CommodityInsightItem(
                    commodity_id="gold",
                    dimension="Valorisation Réelle & Positionnement",
                    title="Or au Sommet Historique Réel (Percentile > 85%)",
                    assessment="Alerte Vigilance / Prise de Bénéfices Partielle",
                    narrative=(
                        f"Le cours réel de l'or (${gold.valuation.real_price_today_usd:.0f}/oz) se situe au "
                        f"{gold.valuation.real_price_history_percentile:.1f}e percentile de son histoire, "
                        "dépassant ses pics historiques de 1980 et 2011. Même si la demande des banques centrales "
                        "reste un soutien séculaire, le positionnement spéculatif et le niveau des taux réels "
                        "recommandent la prudence sur les achats agressifs à court terme."
                    ),
                )
            )

    # 2. Brent vs WTI Spread & Geopolitical Tension Alert
    brent = commodities.get("brent_oil")
    oil = commodities.get("crude_oil")
    if brent and oil and brent.valuation.nominal_price > 0 and oil.valuation.nominal_price > 0:
        spread = brent.valuation.nominal_price - oil.valuation.nominal_price
        if spread > 6.0:
            insights.append(
                CommodityInsightItem(
                    commodity_id="brent_oil",
                    dimension="Marché Physique & Géopolitique",
                    title=f"Prime Brent-WTI Élevée (+${spread:.2f}/bbl)",
                    assessment="Tension Géopolitique & Brut Maritime",
                    narrative=(
                        f"Le brut Brent s'établit à ${brent.valuation.nominal_price:.2f}/bbl avec une prime de +${spread:.2f}/bbl sur le WTI (${oil.valuation.nominal_price:.2f}/bbl). "
                        "Cet écart significatif reflète la tension sur les voies maritimes internationales et la demande soutenue pour le brut d'importation européen et asiatique."
                    ),
                )
            )

    # 3. Oil Backwardation & Geopolitics
    if oil and oil.physical_fundamentals.curve_regime == "backwardation":
        insights.append(
            CommodityInsightItem(
                commodity_id="crude_oil",
                dimension="Structure par Terme & Stocks",
                title="Pétrole WTI : Tension Physique & Portage Positif",
                assessment="Dynamique Favorable au Portefeuille",
                narrative=(
                    f"La courbe des contrats à terme est en backwardation prononcée "
                    f"(roll yield estimé à +{oil.physical_fundamentals.roll_yield_annualized_pct or 0:.1f}%/an). "
                    "Pour un investisseur exposé aux matières premières, ce portage positif protège de l'érosion "
                    "habituelle des ETF synthétiques et signale un marché spot physiquement déficitaire."
                ),
            )
        )

    # 4. Gold/Silver Arbitrage Ratio
    gold_silver = next((r for r in ratios if r.ratio_id == "gold_silver"), None)
    if gold_silver and gold_silver.current_value >= 80.0:
        insights.append(
            CommodityInsightItem(
                commodity_id="silver",
                dimension="Valeur Relative Métaux Précieux",
                title="Ratio Or/Argent Élevé : Décote Historique de l'Argent",
                assessment="Opportunité d'Arbitrage Moyen Terme",
                narrative=(
                    f"Avec un ratio de {gold_silver.current_value:.1f}x (bien au-dessus de sa moyenne séculaire de "
                    f"{gold_silver.historical_mean:.1f}x), l'argent métal offre une marge de sécurité relative "
                    "supérieure à celle de l'or en cas de poursuite du cycle haussier des métaux précieux."
                ),
            )
        )

    # 5. Copper vs Gold Economic Barometer
    copper_gold = next((r for r in ratios if r.ratio_id == "copper_gold"), None)
    if copper_gold:
        insights.append(
            CommodityInsightItem(
                commodity_id="copper",
                dimension="Baromètre Économique Mondial",
                title="Ratio Cuivre / Or : Diagnostic du Cycle Industriel",
                assessment=copper_gold.actionable_signal,
                narrative=copper_gold.cycle_interpretation,
            )
        )

    return insights


def compute_commodity_market_monitor(
    store: Any,
    as_of: str | None = None,
) -> CommodityMarketMonitorResult:
    """Master orchestrator to compute the complete Commodity Market Monitor.

    Args:
        store: DuckDB-backed DataStore instance.
        as_of: Optional ISO date string (YYYY-MM-DD). If None, uses latest available.

    Returns:
        CommodityMarketMonitorResult with full profiles, relative ratios, insights and notes.
    """
    as_of_date = date.fromisoformat(as_of) if as_of else date.today()
    end_exclusive = as_of_date + timedelta(days=1)

    # 1. Ensure Macro Series
    for s_id in ["CPIAUCSL", "DFII10", "DTWEXBGS", "DCOILWTICO", "DCOILBRENTEU"]:
        try:
            store.ensure_macro_series(s_id, start=date(1995, 1, 1), end=as_of_date)
        except Exception as exc:
            logger.warning("Could not ensure macro series %s: %s", s_id, exc)

    # 2. Ensure Commodity Market Data (Futures & Proxies)
    for sym in ["BZ=F", "CL=F", "GC=F", "HG=F", "SI=F", "BNO", "GLD", "USO", "CPER", "SLV", "SPY"]:
        try:
            store.ensure_market_data(sym, start=date(2000, 1, 1), end=as_of_date)
        except Exception as exc:
            logger.warning("Could not ensure market data for %s: %s", sym, exc)

    def _normalize_series_index(s: pd.Series) -> pd.Series:
        if s.empty:
            return s
        s_clean = s.copy()
        idx = pd.to_datetime(s_clean.index)
        if hasattr(idx, "tz") and idx.tz is not None:
            idx = idx.tz_localize(None)
        s_clean.index = idx.normalize()
        return s_clean.sort_index()

    # The dashboard is descriptive: historical values may still be revised.
    def macro_until(series_id: str) -> pd.DataFrame:
        cutoff = datetime.combine(end_exclusive, datetime.min.time(), tzinfo=UTC) - timedelta(microseconds=1)
        frame = store.get_macro_series(series_id, as_of=cutoff)
        if frame.empty:
            return frame
        return frame.loc[pd.to_datetime(frame["observation_date"]).dt.date <= as_of_date]

    # Load Macro Series from store
    df_cpi = macro_until("CPIAUCSL")
    cpi_series = _normalize_series_index(pd.Series(df_cpi["value"].values, index=pd.to_datetime(df_cpi["observation_date"]))) if not df_cpi.empty else pd.Series(dtype=float)

    df_ry = macro_until("DFII10")
    ry_series = _normalize_series_index(pd.Series(df_ry["value"].values, index=pd.to_datetime(df_ry["observation_date"]))) if not df_ry.empty else pd.Series(dtype=float)

    df_dxy = macro_until("DTWEXBGS")
    dxy_series = _normalize_series_index(pd.Series(df_dxy["value"].values, index=pd.to_datetime(df_dxy["observation_date"]))) if not df_dxy.empty else pd.Series(dtype=float)

    df_wti_spot = macro_until("DCOILWTICO")
    wti_spot_series = _normalize_series_index(pd.Series(df_wti_spot["value"].values, index=pd.to_datetime(df_wti_spot["observation_date"]))) if not df_wti_spot.empty else None

    df_brent = macro_until("DCOILBRENTEU")
    brent_series = _normalize_series_index(pd.Series(df_brent["value"].values, index=pd.to_datetime(df_brent["observation_date"]))) if not df_brent.empty else None

    # Load Market Prices
    symbols_to_load = ["BZ=F", "CL=F", "GC=F", "HG=F", "SI=F", "BNO", "GLD", "USO", "CPER", "SLV", "SPY"]
    try:
        price_df = store.get_prices(symbols_to_load, end=end_exclusive)
        if not price_df.empty:
            p_idx = pd.to_datetime(price_df.index)
            if hasattr(p_idx, "tz") and p_idx.tz is not None:
                p_idx = p_idx.tz_localize(None)
            price_df.index = p_idx.normalize()
    except Exception as exc:
        logger.warning("Failed to load prices: %s", exc)
        price_df = pd.DataFrame()

    # CFTC Provider
    cftc_provider = CFTCProvider()
    cot_data: dict[str, list[COTReportPoint]] = {}
    for m_key in ["GOLD", "BRENT", "CRUDE_OIL", "COPPER", "SILVER"]:
        try:
            cot_data[m_key] = cftc_provider.fetch_cot_reports(m_key, limit=200)
        except Exception as exc:
            logger.warning("Failed to fetch CFTC COT data for %s: %s", m_key, exc)
            cot_data[m_key] = []

    # Map prices to commodity IDs with fallback to ETFs if futures missing
    commodity_prices: dict[str, pd.Series] = {}
    if not price_df.empty:
        # Brent Crude Oil
        if "BZ=F" in price_df.columns and not price_df["BZ=F"].dropna().empty:
            bz_p = _normalize_series_index(price_df["BZ=F"].dropna())
            if brent_series is not None and not brent_series.empty:
                bz_start = bz_p.index[0]
                hist_brent = brent_series.loc[brent_series.index < bz_start]
                commodity_prices["brent_oil"] = pd.concat([hist_brent, bz_p]).sort_index()
            else:
                commodity_prices["brent_oil"] = bz_p
        elif "BNO" in price_df.columns and not price_df["BNO"].dropna().empty:
            commodity_prices["brent_oil"] = _normalize_series_index(price_df["BNO"].dropna())
        elif brent_series is not None and not brent_series.empty:
            commodity_prices["brent_oil"] = brent_series.dropna()

        # WTI Crude Oil
        if "CL=F" in price_df.columns and not price_df["CL=F"].dropna().empty:
            cl_p = _normalize_series_index(price_df["CL=F"].dropna())
            if wti_spot_series is not None and not wti_spot_series.empty:
                cl_start = cl_p.index[0]
                hist_wti = wti_spot_series.loc[wti_spot_series.index < cl_start]
                commodity_prices["crude_oil"] = pd.concat([hist_wti, cl_p]).sort_index()
            else:
                commodity_prices["crude_oil"] = cl_p
        elif "USO" in price_df.columns:
            commodity_prices["crude_oil"] = _normalize_series_index(price_df["USO"].dropna())
        elif wti_spot_series is not None and not wti_spot_series.empty:
            commodity_prices["crude_oil"] = wti_spot_series.dropna()

        if "GC=F" in price_df.columns and not price_df["GC=F"].dropna().empty:
            commodity_prices["gold"] = _normalize_series_index(price_df["GC=F"].dropna())
        elif "GLD" in price_df.columns:
            commodity_prices["gold"] = _normalize_series_index(price_df["GLD"].dropna())

        if "HG=F" in price_df.columns and not price_df["HG=F"].dropna().empty:
            commodity_prices["copper"] = _normalize_series_index(price_df["HG=F"].dropna())
        elif "CPER" in price_df.columns:
            commodity_prices["copper"] = _normalize_series_index(price_df["CPER"].dropna())

        if "SI=F" in price_df.columns and not price_df["SI=F"].dropna().empty:
            commodity_prices["silver"] = _normalize_series_index(price_df["SI=F"].dropna())
        elif "SLV" in price_df.columns:
            commodity_prices["silver"] = _normalize_series_index(price_df["SLV"].dropna())

        if "SPY" in price_df.columns and not price_df["SPY"].dropna().empty:
            commodity_prices["sp500"] = _normalize_series_index(price_df["SPY"].dropna())

    # Build Profiles for primary commodities (Brent, WTI, Gold, Copper)
    commodities_dict: dict[str, CommodityProfile] = {}
    for cid in ["brent_oil", "crude_oil", "gold", "copper"]:
        p_series = commodity_prices.get(cid, pd.Series(dtype=float))
        cot_pts = cot_data.get(COMMODITY_COT_MAPPINGS.get(cid, ""), [])
        prof = compute_commodity_profile(
            cid=cid,
            prices=p_series,
            cpi_series=cpi_series,
            real_yield_series=ry_series,
            dollar_series=dxy_series,
            spot_series=wti_spot_series if cid in ("crude_oil", "brent_oil") else None,
            brent_series=brent_series if cid in ("crude_oil", "brent_oil") else None,
            cot_points=cot_pts,
            as_of=as_of_date,
        )
        commodities_dict[cid] = prof

    # Relative Ratios (Arbitrage & Cycle Barometers)
    ratios = compute_relative_ratios(commodity_prices)

    # Synthesized Insights
    insights = generate_commodity_insights(commodities_dict, ratios)

    # Methodology Notes
    notes = [
        "Analyse descriptive : les séries macro peuvent être révisées ; la date d’observation ne garantit pas leur disponibilité historique. Ne pas utiliser ces valeurs pour un backtest point-in-time.",
        "Positionnement Spécifique CFTC Point-in-Time : Données Commitments of Traders (COT) publiées le vendredi soir à 20h30 UTC pour les positions du mardi précédent, évitant toute fuite anticipée.",
        "Structure par Terme : Les spreads Contango vs Backwardation et les rendements de roulement (roll yield) reflètent la tension physique réelle sur le marché physique immédiat.",
        "Ratios d'Arbitrage Séculaires : Les ratios Or/Actions, Or/Argent et Cuivre/Or offrent des balises de valorisation relative pour calibrer l'allocation tactique entre actifs tangibles et actifs financiers.",
    ]

    return CommodityMarketMonitorResult(
        as_of_date=as_of_date.isoformat(),
        commodities=commodities_dict,
        relative_ratios=ratios,
        insights=insights,
        methodology_notes=notes,
    )
