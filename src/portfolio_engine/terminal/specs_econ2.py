"""Wave 4 indicator specs: Monetary & Liquidity, Debt & Fiscal, and Economic Cycles."""

from __future__ import annotations

import pandas as pd

from portfolio_engine.terminal import calc
from portfolio_engine.terminal.contracts import IndicatorComponent
from portfolio_engine.terminal.indicators import IndicatorSpec, ResolvedIndicator, _loaded


def _build_m_yoy(spec: IndicatorSpec, series_id: str, currency: str) -> ResolvedIndicator | None:
    src = _loaded(series_id, currency)
    if src is None:
        return None
    m = src.values.resample("ME").last().dropna()
    yoy = calc.yoy_change(m, 12).dropna()
    if yoy.empty:
        return None
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=spec.custom,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=yoy,
        currency=currency,
        unit="%",
        format_kind="signed_percent",
        y_suffix="%",
        frequency="M",
        provider=src.provider,
        source_series=(src.series_id,),
        health_warnings=src.health_warnings,
    )


def _build_global_liquidity(spec: IndicatorSpec) -> ResolvedIndicator | None:
    m2 = _loaded("FRED_PUBLIC_M2SL", "USD")
    m3 = _loaded("ECB_BSI_M_U2_Y_V_M30_X_1_U2_2300_Z01_E", "EUR")
    walcl = _loaded("FRED_PUBLIC_WALCL", "USD")
    dff = _loaded("FRED_PUBLIC_DFF", "USD")
    cpi = _loaded("FRED_PUBLIC_CPIAUCSL", "USD")
    if not (m2 and m3 and walcl and dff and cpi):
        return None

    m2_yoy = calc.yoy_change(m2.values.resample("ME").last().dropna(), 12).dropna()
    m3_yoy = calc.yoy_change(m3.values.resample("ME").last().dropna(), 12).dropna()
    fed_yoy = calc.yoy_change(walcl.values.resample("ME").last().dropna(), 12).dropna()
    cpi_yoy = calc.yoy_change(cpi.values.resample("ME").last().dropna(), 12).dropna()
    real_pol = calc.compute_real_policy_rate(dff.values, cpi_yoy)

    # Higher oriented value = more abundant liquidity / accommodative policy
    score, pct_map = calc.compute_composite_score(
        [
            ("m2_yoy", m2_yoy, 1.0),
            ("m3_yoy", m3_yoy, 1.0),
            ("fed_yoy", fed_yoy, 1.0),
            ("inv_real_pol", -real_pol, 1.0),
        ],
        min_periods=36,
    )
    if score.empty:
        return None
    components = (
        IndicatorComponent(
            id="us_m2_yoy",
            label="US M2 (Croissance YoY)",
            series_id=m2.series_id,
            value=round(float(m2_yoy.iloc[-1]), 2),
            formatted=calc.format_value(float(m2_yoy.iloc[-1]), "signed_percent"),
            percentile=round(float(pct_map["m2_yoy"].iloc[-1]), 1) if "m2_yoy" in pct_map else None,
            weight=25.0,
            date=m2_yoy.index[-1].date().isoformat(),
            currency="USD",
        ),
        IndicatorComponent(
            id="ea_m3_yoy",
            label="Zone Euro M3 (Croissance YoY)",
            series_id=m3.series_id,
            value=round(float(m3_yoy.iloc[-1]), 2),
            formatted=calc.format_value(float(m3_yoy.iloc[-1]), "signed_percent"),
            percentile=round(float(pct_map["m3_yoy"].iloc[-1]), 1) if "m3_yoy" in pct_map else None,
            weight=25.0,
            date=m3_yoy.index[-1].date().isoformat(),
            currency="EUR",
        ),
        IndicatorComponent(
            id="fed_bs_yoy",
            label="Bilan de la Fed (YoY)",
            series_id=walcl.series_id,
            value=round(float(fed_yoy.iloc[-1]), 2),
            formatted=calc.format_value(float(fed_yoy.iloc[-1]), "signed_percent"),
            percentile=round(float(pct_map["fed_yoy"].iloc[-1]), 1) if "fed_yoy" in pct_map else None,
            weight=25.0,
            date=fed_yoy.index[-1].date().isoformat(),
            currency="USD",
        ),
        IndicatorComponent(
            id="real_pol_us",
            label="Taux Directeur Réel US (inversé)",
            series_id="FRED_PUBLIC_DFF - CPI YoY",
            value=round(float(real_pol.iloc[-1]), 2),
            formatted=calc.format_value(float(real_pol.iloc[-1]), "percent"),
            percentile=round(float(pct_map["inv_real_pol"].iloc[-1]), 1) if "inv_real_pol" in pct_map else None,
            weight=25.0,
            date=real_pol.index[-1].date().isoformat(),
            currency="USD",
        ),
    )
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=True,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=score,
        currency="USD / EUR",
        unit="/ 100",
        format_kind="score",
        y_suffix="/100",
        frequency="M",
        provider="Portfolio Engine (FDE)",
        source_series=(m2.series_id, m3.series_id, walcl.series_id, dff.series_id, cpi.series_id),
        components=components,
    )


def _build_recession_score(spec: IndicatorSpec) -> ResolvedIndicator | None:
    y10 = _loaded("UST_NOMINAL_10Y", "USD")
    y3m = _loaded("UST_NOMINAL_3M", "USD")
    y2 = _loaded("UST_NOMINAL_2Y", "USD")
    unrate = _loaded("FRED_PUBLIC_UNRATE", "USD")
    hy = _loaded("FRED_PUBLIC_BAMLH0A0HYM2", "USD")
    baa = _loaded("FRED_PUBLIC_BAA10Y", "USD")
    # Use long-history BAA-10Y (since 1986) if HY OAS is truncated (< 5Y) in local FDE.
    credit = hy if (hy is not None and len(hy.values) >= 1200) else (baa or hy)
    if not (y10 and y3m and y2 and unrate and credit):
        return None

    m10 = y10.values.resample("ME").last().dropna()
    m3m = y3m.values.resample("ME").last().dropna()
    m2 = y2.values.resample("ME").last().dropna()
    s10_3m = (pd.concat({"a": m10, "b": m3m}, axis=1, sort=True).dropna().eval("a - b") * 100.0)
    s10_2y = (pd.concat({"a": m10, "b": m2}, axis=1, sort=True).dropna().eval("a - b") * 100.0)
    sahm = calc.compute_sahm_indicator(unrate.values)
    credit_m = credit.values.resample("ME").last().dropna() * 100.0

    # Higher oriented value = higher recession risk
    score, pct_map = calc.compute_composite_score(
        [
            ("inv_10_3m", -s10_3m, 1.0),
            ("inv_10_2y", -s10_2y, 1.0),
            ("sahm", sahm, 1.0),
            ("credit_oas", credit_m, 1.0),
        ],
        min_periods=24,
    )
    if score.empty:
        return None

    components = (
        IndicatorComponent(
            id="us_10y_3m",
            label="Pente US 10Y–3M (inversée)",
            series_id="UST_NOMINAL_10Y - UST_NOMINAL_3M",
            value=round(float(s10_3m.iloc[-1]), 1),
            formatted=calc.format_value(float(s10_3m.iloc[-1]), "signed_bps"),
            percentile=round(float(pct_map["inv_10_3m"].iloc[-1]), 1) if "inv_10_3m" in pct_map else None,
            weight=25.0,
            date=s10_3m.index[-1].date().isoformat(),
            currency="USD",
        ),
        IndicatorComponent(
            id="us_10y_2y",
            label="Pente US 10Y–2Y (inversée)",
            series_id="UST_NOMINAL_10Y - UST_NOMINAL_2Y",
            value=round(float(s10_2y.iloc[-1]), 1),
            formatted=calc.format_value(float(s10_2y.iloc[-1]), "signed_bps"),
            percentile=round(float(pct_map["inv_10_2y"].iloc[-1]), 1) if "inv_10_2y" in pct_map else None,
            weight=25.0,
            date=s10_2y.index[-1].date().isoformat(),
            currency="USD",
        ),
        IndicatorComponent(
            id="custom_sahm_us",
            label="Règle de Sahm US",
            series_id=unrate.series_id,
            value=round(float(sahm.iloc[-1]), 2),
            formatted=f"{float(sahm.iloc[-1]):+.2f} pp",
            percentile=round(float(pct_map["sahm"].iloc[-1]), 1) if "sahm" in pct_map else None,
            weight=25.0,
            date=sahm.index[-1].date().isoformat(),
            currency="USD",
        ),
        IndicatorComponent(
            id="us_hy_oas" if credit is hy else "us_baa10y_spread",
            label="US High Yield OAS" if credit is hy else "Moody's BAA − US 10Y (long terme)",
            series_id=credit.series_id,
            value=round(float(credit_m.iloc[-1]), 1),
            formatted=calc.format_value(float(credit_m.iloc[-1]), "bps"),
            percentile=round(float(pct_map["credit_oas"].iloc[-1]), 1) if "credit_oas" in pct_map else None,
            weight=25.0,
            date=credit_m.index[-1].date().isoformat(),
            currency="USD",
        ),
    )
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=True,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=score,
        currency="USD",
        unit="/ 100",
        format_kind="score",
        y_suffix="/100",
        frequency="M",
        provider="Portfolio Engine (FDE)",
        source_series=(y10.series_id, y3m.series_id, y2.series_id, unrate.series_id, credit.series_id),
        components=components,
    )


WAVE4_SPECS: tuple[IndicatorSpec, ...] = (
    IndicatorSpec(
        id="us_m2_yoy",
        name="Masse Monétaire US M2 (YoY)",
        tab="economics",
        subtab="monetary",
        category="Monétaire · Masse Monétaire",
        currency="USD",
        unit="%",
        format_kind="signed_percent",
        y_suffix="%",
        default_period="10Y",
        definition="Variation annuelle (%) de l'agrégat monétaire US M2 (FRED M2SL).",
        interpretation="Une contraction de M2 reflète un resserrement monétaire fort ; une expansion rapide nourrit liquidité et actifs.",
        keywords=("m2", "monetaire", "liquidite", "money supply", "us"),
        builder=lambda s: _build_m_yoy(s, "FRED_PUBLIC_M2SL", "USD"),
    ),
    IndicatorSpec(
        id="ea_m3_yoy",
        name="Masse Monétaire Zone Euro M3 (YoY)",
        tab="economics",
        subtab="monetary",
        category="Monétaire · Masse Monétaire",
        currency="EUR",
        unit="%",
        format_kind="signed_percent",
        y_suffix="%",
        default_period="10Y",
        definition="Variation annuelle (%) de l'agrégat monétaire large M3 en zone euro (BCE).",
        interpretation="Indicateur historique du pilier monétaire de la BCE.",
        keywords=("m3", "m2", "monetaire", "liquidite", "euro", "bce"),
        builder=lambda s: _build_m_yoy(s, "ECB_BSI_M_U2_Y_V_M30_X_1_U2_2300_Z01_E", "EUR"),
    ),
    IndicatorSpec(
        id="fed_balance_sheet",
        name="Bilan de la Fed (Total Assets, T$)",
        tab="economics",
        subtab="monetary",
        category="Monétaire · Banques Centrales",
        series_id="FRED_PUBLIC_WALCL",
        currency="USD",
        unit="T$",
        format_kind="number",
        y_suffix=" T$",
        scale=1e-6,
        default_period="10Y",
        definition="Actifs totaux du bilan de la Réserve fédérale américaine (en milliers de milliards USD).",
        interpretation="Expansion = Quantitative Easing (QE) ; contraction = Quantitative Tightening (QT).",
        keywords=("fed", "bilan", "balance sheet", "qe", "qt", "liquidite"),
    ),
    IndicatorSpec(
        id="us_mortgage_30y",
        name="Taux Immobilier US 30 Ans",
        tab="economics",
        subtab="monetary",
        category="Conditions Financières",
        series_id="FRED_PUBLIC_MORTGAGE30US",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="10Y",
        definition="Taux fixe moyen des prêts immobiliers américains à 30 ans (Freddie Mac / FRED).",
        interpretation="Canal de transmission majeur de la politique monétaire vers les ménages américains.",
        keywords=("mortgage", "immobilier", "taux", "credit", "us"),
    ),
    IndicatorSpec(
        id="custom_global_liquidity",
        name="Indice de Liquidité Globale (US + Euro)",
        tab="economics",
        subtab="monetary",
        category="Indicateur Maison · Liquidité",
        currency="USD / EUR",
        unit="/ 100",
        format_kind="score",
        y_suffix="/100",
        custom=True,
        default_period="10Y",
        definition="Score causal maison (0–100) combinant la croissance YoY de M2 US, M3 Zone Euro, bilan de la Fed et le taux directeur réel US inversé.",
        interpretation="> 65 : liquidité abondante/accommodante ; < 35 : drainage de liquidité et conditions financières restrictives.",
        keywords=("maison", "liquidite", "liquidity", "m2", "m3", "fed", "monetaire"),
        builder=_build_global_liquidity,
    ),
    IndicatorSpec(
        id="us_public_debt",
        name="Dette Publique Fédérale US (T$)",
        tab="economics",
        subtab="debt",
        category="Dette & Finances Publiques",
        series_id="US_DEBT_TREASURY",
        currency="USD",
        unit="T$",
        format_kind="number",
        y_suffix=" T$",
        scale=1e-12,
        default_period="MAX",
        definition="Encours total de la dette publique fédérale américaine (US Treasury Fiscal Data, en trillions USD).",
        interpretation="Reflète la trajectoire budgétaire structurelle des États-Unis.",
        keywords=("dette", "debt", "fiscal", "treasury", "us"),
    ),
    IndicatorSpec(
        id="bis_private_debt_us",
        name="Dette Privée Non-Financière US (% PIB)",
        tab="economics",
        subtab="debt",
        category="Dette Privée (BIS)",
        series_id="BIS_CREDIT_PRIVATE_GDP_US",
        currency="USD",
        unit="% PIB",
        format_kind="percent",
        y_suffix="%",
        default_period="MAX",
        definition="Crédit au secteur privé non financier (ménages + entreprises) rapporté au PIB américain (BRI/BIS).",
        interpretation="Mesure le levier structurel du secteur privé et les risques de désendettement à long terme.",
        keywords=("dette", "privee", "credit", "bis", "gdp", "us"),
    ),
    IndicatorSpec(
        id="custom_recession_score",
        name="Score de Risque de Récession US",
        tab="economics",
        subtab="cycles",
        category="Indicateur Maison · Cycles",
        currency="USD",
        unit="/ 100",
        format_kind="score",
        y_suffix="/100",
        custom=True,
        default_period="MAX",
        definition="Score causal maison (0–100) combinant les pentes inversées 10Y–3M et 10Y–2Y, la règle de Sahm (chômage) et le spread US High Yield OAS.",
        interpretation="> 65 : alerte élevée de fin de cycle ; 35–65 : zone de vigilance ; < 35 : risque récessif faible.",
        keywords=("maison", "recession", "cycle", "sahm", "courbe", "probabilite"),
        builder=_build_recession_score,
    ),
)
