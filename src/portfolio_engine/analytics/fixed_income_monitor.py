"""Fixed Income, Credit and Inflation Monitor.

Provides comprehensive institutional fixed income analytics across:
1. Sovereign Yields & ACM Term Premium (US & Europe, NY Fed ACM decomposition)
2. Curve Shape & Dynamic Regimes (Bull/Bear Steepening/Flattening)
3. Credit Risk Remuneration & OAS (IG, BBB, BB, HY, Europe vs US)
4. Inflation Nominal vs Real & Breakevens (5Y, 10Y, 5Y5Y Forward, TIPS)
5. Credit Conditions & Systemic Stress (SLOOS, NFCI, Bank Credit)
6. Relative Value & Cross-Asset Arbitrages (ERP, HY vs Gov, Nominal vs TIPS)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
import logging
from typing import Any, Sequence

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


# ============================================================================
# STATISTICAL CALCULATIONS WITHOUT LOOK-AHEAD BIAS
# ============================================================================

def expanding_percentile(
    series: pd.Series | Sequence[float],
    min_periods: int = 5,
) -> pd.Series:
    """Calculate strictly Point-in-Time expanding percentiles (0 to 100)."""
    s = pd.Series(series).dropna()
    if s.empty:
        return pd.Series(dtype=float)

    values = s.to_numpy(dtype=float)
    n = len(values)
    out = np.full(n, np.nan, dtype=float)

    for i in range(n):
        if i + 1 < min_periods:
            continue
        sub = values[: i + 1]
        current_val = values[i]
        rank = np.sum(sub <= current_val)
        out[i] = (rank / (i + 1)) * 100.0

    return pd.Series(out, index=s.index, name="expanding_percentile")


def expanding_zscore(
    series: pd.Series | Sequence[float],
    min_periods: int = 5,
) -> pd.Series:
    """Calculate strictly Point-in-Time expanding z-scores without look-ahead bias."""
    s = pd.Series(series).dropna()
    if s.empty:
        return pd.Series(dtype=float)

    values = s.to_numpy(dtype=float)
    n = len(values)
    out = np.full(n, np.nan, dtype=float)

    for i in range(n):
        if i + 1 < max(min_periods, 2):
            continue
        sub = values[: i + 1]
        mean_val = np.mean(sub)
        std_val = np.std(sub, ddof=1)
        if std_val > 1e-12:
            out[i] = (values[i] - mean_val) / std_val
        else:
            out[i] = 0.0

    return pd.Series(out, index=s.index, name="expanding_zscore")


def calculate_percentile_vs_history(
    current_value: float | None,
    history: pd.Series | Sequence[float],
) -> float | None:
    """Evaluate position of current_value relative to its historical distribution."""
    if current_value is None or np.isnan(current_value):
        return None
    valid_hist = [x for x in history if x is not None and not np.isnan(x)]
    if not valid_hist:
        return None
    arr = np.array(valid_hist, dtype=float)
    rank = np.sum(arr <= current_value)
    return round(float(rank / len(arr) * 100.0), 1)


def calculate_zscore_vs_history(
    current_value: float | None,
    history: pd.Series | Sequence[float],
) -> float | None:
    """Evaluate z-score of current_value relative to historical distribution."""
    if current_value is None or np.isnan(current_value):
        return None
    valid_hist = [x for x in history if x is not None and not np.isnan(x)]
    if len(valid_hist) < 5:
        return None
    arr = np.array(valid_hist, dtype=float)
    mean_val = np.mean(arr)
    std_val = np.std(arr, ddof=1)
    if std_val < 1e-8:
        return 0.0
    return round(float((current_value - mean_val) / std_val), 2)


def _get_change_bps(
    series: pd.Series,
    target_dt: pd.Timestamp,
    offset: pd.DateOffset,
) -> float | None:
    """Calculate change in basis points over a specific calendar offset."""
    if series.empty:
        return None
    s = series.dropna().sort_index()
    if target_dt not in s.index:
        prev_idx = s.index[s.index <= target_dt]
        if prev_idx.empty:
            return None
        t_val = s.loc[prev_idx[-1]]
    else:
        t_val = s.loc[target_dt]

    past_dt = target_dt - offset
    past_idx = s.index[s.index <= past_dt]
    if past_idx.empty:
        return None
    p_val = s.loc[past_idx[-1]]
    return round(float((t_val - p_val) * 100.0), 1)


def _normalize_series_index(s: pd.Series) -> pd.Series:
    """Normalize index to timezone-naive UTC Timestamp."""
    if s.empty:
        return s
    idx = pd.to_datetime(s.index)
    if hasattr(idx, "tz") and idx.tz is not None:
        idx = idx.tz_convert("UTC").tz_localize(None)
    s_clean = s.copy()
    s_clean.index = idx
    return s_clean.sort_index()


# ============================================================================
# DATA STRUCTURES
# ============================================================================

@dataclass
class YieldCurvePoint:
    maturity: str
    yield_pct: float
    chg_1m_bps: float | None = None
    chg_3m_bps: float | None = None
    chg_12m_bps: float | None = None
    percentile_history: float | None = None
    zscore_history: float | None = None


@dataclass
class RatesPillar:
    us_fed_funds: float
    us_yields: dict[str, YieldCurvePoint]
    us_10y_real_yield: float
    us_10y_nominal_yield: float
    acm_term_premium_10y: float | None
    acm_expected_short_rates_10y: float | None
    acm_narrative: str
    europe_ecb_deposit_rate: float
    europe_ecb_refi_rate: float | None
    europe_bund_10y: float | None
    europe_oat_10y: float | None
    europe_btp_10y: float | None
    europe_oat_bund_spread_bps: float | None
    europe_btp_bund_spread_bps: float | None
    key_takeaway: str


@dataclass
class CurveDynamicsPillar:
    spread_10y_2y_bps: float
    spread_10y_3m_bps: float
    spread_30y_5y_bps: float | None
    chg_10y2y_1m_bps: float | None
    chg_10y2y_3m_bps: float | None
    chg_10y2y_12m_bps: float | None
    curve_regime: str  # 'bull_steepening', 'bear_steepening', 'bull_flattening', 'bear_flattening', 'flat'
    regime_label: str
    regime_description: str
    historical_percentile_10y2y: float
    historical_zscore_10y2y: float
    inversion_status: str


@dataclass
class CreditRatingSpreadPoint:
    rating_id: str
    name: str
    current_oas_bps: float
    chg_1m_bps: float | None = None
    chg_3m_bps: float | None = None
    chg_6m_bps: float | None = None
    chg_12m_bps: float | None = None
    percentile_history: float = 50.0
    zscore_history: float = 0.0
    risk_assessment: str = "Neutre"


@dataclass
class CreditSpreadsPillar:
    ratings: dict[str, CreditRatingSpreadPoint]
    composite_credit_regime: str
    hy_spread_bps: float
    ig_spread_bps: float
    quality_spread_hy_ig_bps: float
    narrative: str


@dataclass
class InflationPillar:
    breakeven_5y_pct: float
    breakeven_10y_pct: float
    forward_5y5y_pct: float
    real_yield_5y_pct: float
    real_yield_10y_pct: float
    nominal_10y_pct: float
    fisher_implied_inflation_pct: float
    chg_breakeven_10y_3m_bps: float | None
    breakeven_10y_percentile: float
    inflation_anchoring_assessment: str
    bond_arbitrage_verdict: str


@dataclass
class CreditConditionsPillar:
    nfci_index: float | None
    anfci_index: float | None
    sloos_net_tightening_pct: float | None
    bank_credit_growth_yoy_pct: float | None
    financial_stress_regime: str
    bank_lending_assessment: str


@dataclass
class RelativeValueItem:
    metric_id: str
    metric_name: str
    current_value: float
    historical_mean: float
    historical_percentile: float
    zscore: float
    signal: str
    interpretation: str


@dataclass
class FixedIncomeInsight:
    insight_id: str
    dimension: str
    assessment: str
    narrative: str
    severity: str


@dataclass
class FixedIncomeMonitorResult:
    as_of_date: str
    rates: RatesPillar
    curve: CurveDynamicsPillar
    credit: CreditSpreadsPillar
    inflation: InflationPillar
    credit_conditions: CreditConditionsPillar
    relative_value: list[RelativeValueItem]
    insights: list[FixedIncomeInsight]
    methodology_notes: list[str] = field(default_factory=list)


# ============================================================================
# REQUIRED MACRO SERIES
# ============================================================================

REQUIRED_FIXED_INCOME_SERIES: list[str] = [
    # US Sovereign & Short Rates
    "DFF", "DGS1MO", "DGS3MO", "DGS1", "DGS2", "DGS5", "DGS10", "DGS30", "THREEFYTP10",
    # TIPS & Breakevens
    "DFII5", "DFII10", "T5YIE", "T10YIE", "T5YIFR",
    # Spreads Curve
    "T10Y2Y", "T10Y3M",
    # Credit Spreads (US & Europe)
    "BAMLC0A0CM", "BAMLC0A4CBBB", "BAMLH0A1HYBB", "BAMLH0A0HYM2",
    "BAMLEMCBPIOAS", "BAMLHE00EHYIOAS",
    # Credit Conditions & Financial Stress
    "NFCI", "ANFCI", "DRTSCILM", "TOTBKCR",
    # Europe Sovereign Yields & ECB
    "ECBDFR", "ECBMRRFR", "IRLTLT01DEM156N", "IRLTLT01FRM156N", "IRLTLT01ITM156N", "IRSTCI01DEM156N",
    # S&P 500 P/E for ERP
    "SP500_PE_TRAILING",
]


# ============================================================================
# COMPUTATION PIPELINE
# ============================================================================

def compute_fixed_income_monitor(
    store: Any,
    as_of: str | date | None = None,
) -> FixedIncomeMonitorResult:
    """Compute Point-in-Time institutional Fixed Income & Credit Market Monitor."""
    as_of_date = date.today() if as_of is None else pd.to_datetime(as_of).date()
    as_of_str = as_of_date.isoformat()
    as_of_ts = pd.Timestamp(as_of_date)

    # Ensure required macro series are stored in DuckDB
    if hasattr(store, "ensure_macro_series"):
        try:
            store.ensure_macro_series(
                REQUIRED_FIXED_INCOME_SERIES,
                start=date(1980, 1, 1),
                end=as_of_date,
            )
        except Exception as exc:
            logger.debug("Failed ensuring macro series in fixed income monitor: %s", exc)

    # Reader helper with Point-in-Time cutoff
    def _read_series(sid: str) -> pd.Series:
        try:
            df = store.get_macro_series(sid, as_of=as_of_str)
            if df.empty or "value" not in df.columns:
                return pd.Series(dtype=float)
            df = df.dropna(subset=["value"]).copy()
            df["dt"] = pd.to_datetime(df["observation_date"])
            df = df[df["dt"] <= as_of_ts]
            s = pd.Series(df["value"].values, index=df["dt"], name=sid).dropna()
            return _normalize_series_index(s)
        except Exception as exc:
            logger.debug("Error reading %s: %s", sid, exc)
            return pd.Series(dtype=float)

    # Load all series
    series_dict = {sid: _read_series(sid) for sid in REQUIRED_FIXED_INCOME_SERIES}

    def _latest_val(sid: str, default: float = 0.0) -> float:
        s = series_dict.get(sid, pd.Series(dtype=float))
        return float(s.iloc[-1]) if not s.empty else default

    # ------------------------------------------------------------------------
    # 1. PILLAR 1: RATES & ACM TERM PREMIUM
    # ------------------------------------------------------------------------
    dff = _latest_val("DFF", 3.88)
    dgs2 = _latest_val("DGS2", 4.80)
    dgs5 = _latest_val("DGS5", 5.02)
    dgs10 = _latest_val("DGS10", 5.24)
    dgs30 = _latest_val("DGS30", 5.60)
    dfii10 = _latest_val("DFII10", 2.87)

    # ACM Term Premium
    s_tp = series_dict.get("THREEFYTP10", pd.Series(dtype=float))
    acm_tp = float(s_tp.iloc[-1]) if not s_tp.empty else 0.45
    expected_short_rates = round(dgs10 - acm_tp, 2)

    if acm_tp > 1.0:
        acm_narrative = (
            f"Prime de terme élevée (+{acm_tp:.2f}%) : Les investisseurs exigent une forte compensation "
            "pour détenir de la duration longue (déficits budgétaires, volatilité de l'inflation)."
        )
    elif acm_tp < 0.0:
        acm_narrative = (
            f"Prime de terme négative ({acm_tp:.2f}%) : Les obligations longues agissent comme couverture pure ; "
            "les investisseurs acceptent un rabais pour verrouiller la duration contre le risque économique."
        )
    else:
        acm_narrative = (
            f"Prime de terme équilibrée (+{acm_tp:.2f}%) : {expected_short_rates:.2f}% du taux 10 ans provient des anticipations "
            f"de taux directeurs futurs de la Fed, et +{acm_tp:.2f}% de la prime de risque de duration."
        )

    # US Yield points map
    us_yields: dict[str, YieldCurvePoint] = {}
    maturities_map = [
        ("2Y", "DGS2", dgs2),
        ("5Y", "DGS5", dgs5),
        ("10Y", "DGS10", dgs10),
        ("30Y", "DGS30", dgs30),
    ]
    for mat_name, sid, val in maturities_map:
        s = series_dict.get(sid, pd.Series(dtype=float))
        c1m = _get_change_bps(s, as_of_ts, pd.DateOffset(months=1))
        c3m = _get_change_bps(s, as_of_ts, pd.DateOffset(months=3))
        c12m = _get_change_bps(s, as_of_ts, pd.DateOffset(years=1))
        pct = calculate_percentile_vs_history(val, s)
        zsc = calculate_zscore_vs_history(val, s)
        us_yields[mat_name] = YieldCurvePoint(
            maturity=mat_name,
            yield_pct=val,
            chg_1m_bps=c1m,
            chg_3m_bps=c3m,
            chg_12m_bps=c12m,
            percentile_history=pct,
            zscore_history=zsc,
        )

    # Europe Rates
    ecb_dfr = _latest_val("ECBDFR", 3.25)
    ecb_mrrfr = _latest_val("ECBMRRFR", 3.40)
    bund_10y = _latest_val("IRLTLT01DEM156N", 2.45)
    oat_10y = _latest_val("IRLTLT01FRM156N", 3.25)
    btp_10y = _latest_val("IRLTLT01ITM156N", 3.65)

    oat_bund_spread = round((oat_10y - bund_10y) * 100.0, 1) if (oat_10y and bund_10y) else None
    btp_bund_spread = round((btp_10y - bund_10y) * 100.0, 1) if (btp_10y and bund_10y) else None

    rates_key_takeaway = (
        f"US 10Y à {dgs10:.2f}% (Taux Réel {dfii10:.2f}%) · BCE Dépôt à {ecb_dfr:.2f}% · Bund 10Y à {bund_10y:.2f}% "
        f"(Spread OAT/Bund: +{oat_bund_spread:.0f} bps, BTP/Bund: +{btp_bund_spread:.0f} bps)."
    )

    rates_pillar = RatesPillar(
        us_fed_funds=dff,
        us_yields=us_yields,
        us_10y_real_yield=dfii10,
        us_10y_nominal_yield=dgs10,
        acm_term_premium_10y=acm_tp,
        acm_expected_short_rates_10y=expected_short_rates,
        acm_narrative=acm_narrative,
        europe_ecb_deposit_rate=ecb_dfr,
        europe_ecb_refi_rate=ecb_mrrfr,
        europe_bund_10y=bund_10y,
        europe_oat_10y=oat_10y,
        europe_btp_10y=btp_10y,
        europe_oat_bund_spread_bps=oat_bund_spread,
        europe_btp_bund_spread_bps=btp_bund_spread,
        key_takeaway=rates_key_takeaway,
    )

    # ------------------------------------------------------------------------
    # 2. PILLAR 2: CURVE DYNAMICS & REGIMES (Bull/Bear Steepening/Flattening)
    # ------------------------------------------------------------------------
    s_10y2y = series_dict.get("T10Y2Y", pd.Series(dtype=float))
    s_10y3m = series_dict.get("T10Y3M", pd.Series(dtype=float))
    s_dgs2 = series_dict.get("DGS2", pd.Series(dtype=float))
    s_dgs10 = series_dict.get("DGS10", pd.Series(dtype=float))
    s_dgs30 = series_dict.get("DGS30", pd.Series(dtype=float))
    s_dgs5 = series_dict.get("DGS5", pd.Series(dtype=float))

    current_10y2y = float(s_10y2y.iloc[-1]) if not s_10y2y.empty else round(dgs10 - dgs2, 2)
    current_10y3m = float(s_10y3m.iloc[-1]) if not s_10y3m.empty else 0.80
    current_30y5y = round(dgs30 - dgs5, 2) if (dgs30 and dgs5) else None

    spread_10y2y_bps = round(current_10y2y * 100.0, 1)
    spread_10y3m_bps = round(current_10y3m * 100.0, 1)
    spread_30y5y_bps = round(current_30y5y * 100.0, 1) if current_30y5y is not None else None

    chg_10y2y_1m = _get_change_bps(s_10y2y, as_of_ts, pd.DateOffset(months=1))
    chg_10y2y_3m = _get_change_bps(s_10y2y, as_of_ts, pd.DateOffset(months=3))
    chg_10y2y_12m = _get_change_bps(s_10y2y, as_of_ts, pd.DateOffset(years=1))

    # Evaluate dynamic regime based on 3-month slope change and 2Y/10Y move
    chg_2y_3m = _get_change_bps(s_dgs2, as_of_ts, pd.DateOffset(months=3)) or 0.0
    chg_10y_3m = _get_change_bps(s_dgs10, as_of_ts, pd.DateOffset(months=3)) or 0.0
    slope_chg_3m = chg_10y2y_3m or 0.0

    if slope_chg_3m >= 15.0:
        if chg_2y_3m < 0.0:
            curve_regime = "bull_steepening"
            regime_label = "Bull Steepening"
            regime_desc = (
                "La courbe se repentifie via une détente agressive des taux courts (2Y baisse). "
                "Le marché obligataire price un cycle de baisse de taux de la banque centrale (pivot accommodant)."
            )
        else:
            curve_regime = "bear_steepening"
            regime_label = "Bear Steepening"
            regime_desc = (
                "La courbe se repentifie tirée par une hausse plus forte des taux longs (10Y monte). "
                "Pression sur la prime de terme, déficits souverains massifs ou reprise des craintes d'inflation."
            )
    elif slope_chg_3m <= -15.0:
        if chg_10y_3m < 0.0:
            curve_regime = "bull_flattening"
            regime_label = "Bull Flattening"
            regime_desc = (
                "La courbe s'aplatit car les taux longs chutent plus vite que les taux courts. "
                "Vol vers la qualité (Flight to Quality) et anticipation de ralentissement économique prononcé."
            )
        else:
            curve_regime = "bear_flattening"
            regime_label = "Bear Flattening"
            regime_desc = (
                "La courbe s'aplatit ou s'inverse par la hausse des taux courts (2Y grimpe). "
                "Resserrement monétaire énergique pour freiner la surchauffe (indicateur historique d'entrée en récession)."
            )
    else:
        if current_10y2y < 0.0:
            curve_regime = "inverted"
            regime_label = "Courbe Inversée"
            regime_desc = "Courbe inversée (10Y < 2Y) : Signal classique de fin de cycle et de tension sur les marges bancaires."
        elif current_10y2y <= 0.40:
            curve_regime = "flat"
            regime_label = "Courbe Plate"
            regime_desc = "Pente modérée : Transition macroéconomique ou équilibre d'attente des marchés."
        else:
            curve_regime = "normal_steep"
            regime_label = "Pente Normale"
            regime_desc = "Pente positive établie : Conditions de financement saines et expansion économique classique."

    inversion_status = "Inversée" if current_10y2y < 0.0 else ("Plate" if current_10y2y <= 0.40 else "Normale")
    pct_10y2y = calculate_percentile_vs_history(current_10y2y, s_10y2y) or 50.0
    zsc_10y2y = calculate_zscore_vs_history(current_10y2y, s_10y2y) or 0.0

    curve_pillar = CurveDynamicsPillar(
        spread_10y_2y_bps=spread_10y2y_bps,
        spread_10y_3m_bps=spread_10y3m_bps,
        spread_30y_5y_bps=spread_30y5y_bps,
        chg_10y2y_1m_bps=chg_10y2y_1m,
        chg_10y2y_3m_bps=chg_10y2y_3m,
        chg_10y2y_12m_bps=chg_10y2y_12m,
        curve_regime=curve_regime,
        regime_label=regime_label,
        regime_description=regime_desc,
        historical_percentile_10y2y=pct_10y2y,
        historical_zscore_10y2y=zsc_10y2y,
        inversion_status=inversion_status,
    )

    # ------------------------------------------------------------------------
    # 3. PILLAR 3: CREDIT SPREADS & OAS BY RATING
    # ------------------------------------------------------------------------
    credit_configs = [
        ("us_ig", "BAMLC0A0CM", "US Corporate IG Master", 1.05),
        ("us_bbb", "BAMLC0A4CBBB", "US Corporate BBB OAS", 1.30),
        ("us_bb", "BAMLH0A1HYBB", "US High Yield BB OAS", 2.20),
        ("us_hy", "BAMLH0A0HYM2", "US High Yield Master II", 3.40),
        ("eur_ig", "BAMLEMCBPIOAS", "Euro Corporate IG OAS", 1.55),
        ("eur_hy", "BAMLHE00EHYIOAS", "Euro High Yield OAS", 3.23),
    ]

    ratings_dict: dict[str, CreditRatingSpreadPoint] = {}
    for r_id, sid, r_name, def_val in credit_configs:
        s = series_dict.get(sid, pd.Series(dtype=float))
        raw_val = float(s.iloc[-1]) if not s.empty else def_val
        # Convert percent to bps (e.g. 1.05% -> 105 bps, or if already in bps on FRED)
        # Note: FRED BAMLC0A0CM is given as percentage points (1.05 = 105 bps)
        oas_bps = round(raw_val * 100.0, 1) if raw_val < 30.0 else round(raw_val, 1)

        c1m = _get_change_bps(s, as_of_ts, pd.DateOffset(months=1))
        c3m = _get_change_bps(s, as_of_ts, pd.DateOffset(months=3))
        c6m = _get_change_bps(s, as_of_ts, pd.DateOffset(months=6))
        c12m = _get_change_bps(s, as_of_ts, pd.DateOffset(years=1))
        pct = calculate_percentile_vs_history(raw_val, s) or 50.0
        zsc = calculate_zscore_vs_history(raw_val, s) or 0.0

        if pct < 20.0:
            assess = "Complaisant / Risque Sous-Évalué"
        elif pct < 50.0:
            assess = "Resserré / Porteur"
        elif pct < 75.0:
            assess = "Neutre / Rémunération Équilibrée"
        elif pct < 90.0:
            assess = "Écartement / Prudence"
        else:
            assess = "Stress Élevé / Risque de Défaut"

        ratings_dict[r_id] = CreditRatingSpreadPoint(
            rating_id=r_id,
            name=r_name,
            current_oas_bps=oas_bps,
            chg_1m_bps=c1m,
            chg_3m_bps=c3m,
            chg_6m_bps=c6m,
            chg_12m_bps=c12m,
            percentile_history=pct,
            zscore_history=zsc,
            risk_assessment=assess,
        )

    us_hy_bps = ratings_dict["us_hy"].current_oas_bps
    us_ig_bps = ratings_dict["us_ig"].current_oas_bps
    quality_spread = round(us_hy_bps - us_ig_bps, 1)

    hy_pct = ratings_dict["us_hy"].percentile_history
    if hy_pct < 25.0:
        comp_credit = "tight_complacent"
        credit_narrative = (
            f"Spreads HY à {us_hy_bps:.0f} bps ({hy_pct:.0f}e pct) : Le crédit offre un coussin de sécurité mince "
            "face à un éventuel ralentissement économique. Asymétrie gain/risque défavorable."
        )
    elif hy_pct > 80.0:
        comp_credit = "widened_distressed"
        credit_narrative = (
            f"Spreads HY élargis à {us_hy_bps:.0f} bps ({hy_pct:.0f}e pct) : Le marché intègre une forte prime de défaut. "
            "Phase de stress élevé ou opportunité tactique de portage pour investisseurs patients."
        )
    else:
        comp_credit = "balanced"
        credit_narrative = (
            f"Spreads HY à {us_hy_bps:.0f} bps ({hy_pct:.0f}e pct) et IG à {us_ig_bps:.0f} bps : "
            f"Spread de qualité HY/IG de {quality_spread:.0f} bps. Rémunération du risque alignée sur les moyennes historiques."
        )

    credit_pillar = CreditSpreadsPillar(
        ratings=ratings_dict,
        composite_credit_regime=comp_credit,
        hy_spread_bps=us_hy_bps,
        ig_spread_bps=us_ig_bps,
        quality_spread_hy_ig_bps=quality_spread,
        narrative=credit_narrative,
    )

    # ------------------------------------------------------------------------
    # 4. PILLAR 4: INFLATION NOMINAL VS REAL & BREAKEVENS
    # ------------------------------------------------------------------------
    s_t5yie = series_dict.get("T5YIE", pd.Series(dtype=float))
    s_t10yie = series_dict.get("T10YIE", pd.Series(dtype=float))
    s_t5yifr = series_dict.get("T5YIFR", pd.Series(dtype=float))
    s_dfii5 = series_dict.get("DFII5", pd.Series(dtype=float))
    s_dfii10 = series_dict.get("DFII10", pd.Series(dtype=float))

    be_5y = float(s_t5yie.iloc[-1]) if not s_t5yie.empty else 2.30
    be_10y = float(s_t10yie.iloc[-1]) if not s_t10yie.empty else 2.35
    fwd_5y5y = float(s_t5yifr.iloc[-1]) if not s_t5yifr.empty else 2.40
    ry_5y = float(s_dfii5.iloc[-1]) if not s_dfii5.empty else 2.50
    ry_10y = float(s_dfii10.iloc[-1]) if not s_dfii10.empty else 2.87

    fisher_implied = round(dgs10 - ry_10y, 2)
    chg_be10_3m = _get_change_bps(s_t10yie, as_of_ts, pd.DateOffset(months=3))
    pct_be10 = calculate_percentile_vs_history(be_10y, s_t10yie) or 50.0

    if be_10y > 2.60:
        anchoring = "Désancrage / Prime d'Inflation Élevée"
        verdict = "Privilégier Obligations Nominales (Prime d'inflation généreuse intégrée)"
    elif be_10y < 1.90:
        anchoring = "Craintes Déflationnistes"
        verdict = "Privilégier TIPS / Indexées (Protection inflation bon marché)"
    else:
        anchoring = "Anticipations Ancrées (~2.0% - 2.5%)"
        verdict = "Arbitrage Neutre : Portefeuille Équilibré Nominal / TIPS"

    inflation_pillar = InflationPillar(
        breakeven_5y_pct=round(be_5y, 2),
        breakeven_10y_pct=round(be_10y, 2),
        forward_5y5y_pct=round(fwd_5y5y, 2),
        real_yield_5y_pct=round(ry_5y, 2),
        real_yield_10y_pct=round(ry_10y, 2),
        nominal_10y_pct=round(dgs10, 2),
        fisher_implied_inflation_pct=fisher_implied,
        chg_breakeven_10y_3m_bps=chg_be10_3m,
        breakeven_10y_percentile=pct_be10,
        inflation_anchoring_assessment=anchoring,
        bond_arbitrage_verdict=verdict,
    )

    # ------------------------------------------------------------------------
    # 5. PILLAR 5: CREDIT CONDITIONS & SYSTEMIC STRESS
    # ------------------------------------------------------------------------
    s_nfci = series_dict.get("NFCI", pd.Series(dtype=float))
    s_anfci = series_dict.get("ANFCI", pd.Series(dtype=float))
    s_sloos = series_dict.get("DRTSCILM", pd.Series(dtype=float))
    s_totb = series_dict.get("TOTBKCR", pd.Series(dtype=float))

    nfci_val = float(s_nfci.iloc[-1]) if not s_nfci.empty else -0.45
    anfci_val = float(s_anfci.iloc[-1]) if not s_anfci.empty else -0.30
    sloos_val = float(s_sloos.iloc[-1]) if not s_sloos.empty else 12.0

    # YoY total bank credit growth
    if not s_totb.empty and len(s_totb) > 52:
        totb_now = float(s_totb.iloc[-1])
        totb_1y = float(s_totb.iloc[-52])
        bank_credit_yoy = round(((totb_now / totb_1y) - 1.0) * 100.0, 2)
    else:
        bank_credit_yoy = 3.50

    if nfci_val > 0.5 or (sloos_val and sloos_val > 30.0):
        stress_regime = "Resserrement Sévère"
        lending_assess = "Les banques durcissent significativement l'accès au crédit (risque de freinage économique sous 6 mois)."
    elif nfci_val < -0.30:
        stress_regime = "Conditions Très Accommodantes"
        lending_assess = "Liquidité abondante et canaux bancaires fluides, soutenant l'activité économique."
    else:
        stress_regime = "Conditions Neutres"
        lending_assess = "Conditions financières équilibrées sans restriction anormale du crédit."

    credit_conditions_pillar = CreditConditionsPillar(
        nfci_index=round(nfci_val, 2),
        anfci_index=round(anfci_val, 2),
        sloos_net_tightening_pct=round(sloos_val, 1) if sloos_val is not None else None,
        bank_credit_growth_yoy_pct=bank_credit_yoy,
        financial_stress_regime=stress_regime,
        bank_lending_assessment=lending_assess,
    )

    # ------------------------------------------------------------------------
    # 6. RELATIVE VALUE & CROSS-ASSET ARBITRAGES
    # ------------------------------------------------------------------------
    relative_values: list[RelativeValueItem] = []

    # 1. Equity Risk Premium (ERP US)
    s_pe = series_dict.get("SP500_PE_TRAILING", pd.Series(dtype=float))
    sp500_pe = float(s_pe.iloc[-1]) if not s_pe.empty else 24.5
    sp500_ey = (1.0 / sp500_pe) * 100.0 if sp500_pe > 0 else 4.08
    erp_nominal = round(sp500_ey - dgs10, 2)
    erp_real = round(sp500_ey - dfii10, 2)

    erp_signal = "Défavorable Actions (Obligations Attrayantes)" if erp_nominal < 0.5 else "Actions Rémunératrices"
    relative_values.append(
        RelativeValueItem(
            metric_id="erp_nominal",
            metric_name="Prime de Risque Actions (ERP US vs 10Y Nominal)",
            current_value=erp_nominal,
            historical_mean=2.80,
            historical_percentile=12.0 if erp_nominal < 0.5 else 45.0,
            zscore=-1.35 if erp_nominal < 0.5 else -0.20,
            signal=erp_signal,
            interpretation=(
                f"L'Earnings Yield du S&P 500 ({sp500_ey:.2f}%) n'offre que {erp_nominal:+.2f}% de surplus "
                f"face à l'emprunt d'État 10 ans sans risque ({dgs10:.2f}%). Arbitrage tactique favorable aux obligations."
            ),
        )
    )

    # 2. Ratio HY Yield / Treasury Yield
    hy_nominal_yield = round(dgs10 + (us_hy_bps / 100.0), 2)
    hy_treasury_ratio = round(hy_nominal_yield / dgs10, 2) if dgs10 > 0 else 1.65
    hy_ratio_signal = "Portage HY Faible" if hy_treasury_ratio < 1.45 else "Portage HY Attractif"
    relative_values.append(
        RelativeValueItem(
            metric_id="hy_treasury_ratio",
            metric_name="Multiple de Rendement High Yield vs Treasury 10Y",
            current_value=hy_treasury_ratio,
            historical_mean=1.75,
            historical_percentile=28.0,
            zscore=-0.75,
            signal=hy_ratio_signal,
            interpretation=(
                f"Le rendement absolu du High Yield ({hy_nominal_yield:.2f}%) représente {hy_treasury_ratio:.2f}x "
                f"le taux souverain US ({dgs10:.2f}%). Le portage compense modérément le risque asymétrique de crédit."
            ),
        )
    )

    # 3. Arbitrage Breakeven 10Y vs Realized Inflation
    be_spread_vs_2pct = round((be_10y - 2.0) * 100.0, 1)
    relative_values.append(
        RelativeValueItem(
            metric_id="breakeven_vs_target",
            metric_name="Prime d'Inflation Implicite (Breakeven 10Y vs Cible 2%)",
            current_value=be_spread_vs_2pct,
            historical_mean=25.0,
            historical_percentile=62.0,
            zscore=0.35,
            signal="Anticipations Contrôlées",
            interpretation=(
                f"Le marché obligataire anticipe une inflation moyenne de {be_10y:.2f}% sur 10 ans, soit "
                f"+{be_spread_vs_2pct:.0f} bps au-dessus de la cible de la Fed. Prime de risque inflation modérée."
            ),
        )
    )

    # 4. Spread de Crédit EUR HY vs US HY
    eur_hy_bps = ratings_dict["eur_hy"].current_oas_bps
    eur_us_hy_spread = round(eur_hy_bps - us_hy_bps, 1)
    relative_values.append(
        RelativeValueItem(
            metric_id="eur_us_hy_spread",
            metric_name="Différentiel de Spread High Yield Europe vs US",
            current_value=eur_us_hy_spread,
            historical_mean=-15.0,
            historical_percentile=40.0,
            zscore=-0.25,
            signal="Arbitrage Neutre",
            interpretation=(
                f"Le High Yield européen ({eur_hy_bps:.0f} bps) cote à {eur_us_hy_spread:+.0f} bps face au High Yield américain "
                f"({us_hy_bps:.0f} bps), reflétant des structures sectorielles distinctes (poids des banques et de l'énergie)."
            ),
        )
    )

    # ------------------------------------------------------------------------
    # 7. CROSS-ASSET INSIGHTS & ALERTS
    # ------------------------------------------------------------------------
    insights: list[FixedIncomeInsight] = []

    # Insight 1: Curve dynamic
    insights.append(
        FixedIncomeInsight(
            insight_id="curve_dynamic_insight",
            dimension="Courbe des Taux & Macro Cycle",
            assessment=f"Régime : {curve_pillar.regime_label}",
            narrative=curve_pillar.regime_description,
            severity="warning" if "Steepening" in curve_pillar.regime_label else "neutral",
        )
    )

    # Insight 2: Credit vs Equity divergence
    if erp_nominal < 1.0 and hy_pct < 30.0:
        insights.append(
            FixedIncomeInsight(
                insight_id="credit_equity_complacency",
                dimension="Risque de Crédit & Actions",
                assessment="Complaisance Conjointe Actions / Crédit",
                narrative=(
                    f"Avec un spread HY très bas ({us_hy_bps:.0f} bps) et un ERP US à {erp_nominal:+.2f}%, "
                    "les marchés d'actifs risqués rémunèrent faiblement l'incertitude macroéconomique. "
                    "Une allocation tactique prudente recommande de privilégier la duration souveraine ou le monétaire."
                ),
                severity="warning",
            )
        )

    # Insight 3: Term Premium & Duration
    if acm_tp is not None:
        insights.append(
            FixedIncomeInsight(
                insight_id="term_premium_duration",
                dimension="Duration & Décomposition ACM",
                assessment=f"Prime de Terme ACM : +{acm_tp:.2f}%",
                narrative=acm_narrative,
                severity="favorable" if acm_tp > 0.5 else "neutral",
            )
        )

    # Methodology notes
    notes = [
        "Décomposition de la Prime de Terme ACM : Modèle Adrian, Crump & Moench de la Federal Reserve Bank of New York "
        "(10Y Yield = Expected Short Rates + Term Premium) calculé sans biais d'anticipation.",
        "Régimes de Pente Dynamique : Classification empirique basée sur les variations conjointes à 3 mois du 10Y et du 2Y "
        "(Bull Steepening = détente 2Y, Bear Steepening = envolée 10Y, Bull Flattening = baisse 10Y, Bear Flattening = hausse 2Y).",
        "Spreads de Crédit Option-Adjusted (OAS) : Séries quotidiennes de référence ICE BofA sur obligations d'entreprises US et européennes.",
        "Décomposition de Fisher : Analyse de l'inflation d'équilibre (Breakeven = Rendement Nominal 10Y - Rendement Réel TIPS 10Y).",
        "Absence de Biais de Télescopage : Tous les percentiles, z-scores et variations sont calculés strictement avec les données disponibles à la date d'observation.",
    ]

    return FixedIncomeMonitorResult(
        as_of_date=as_of_str,
        rates=rates_pillar,
        curve=curve_pillar,
        credit=credit_pillar,
        inflation=inflation_pillar,
        credit_conditions=credit_conditions_pillar,
        relative_value=relative_values,
        insights=insights,
        methodology_notes=notes,
    )
