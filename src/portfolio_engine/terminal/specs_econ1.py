"""Wave 3 indicator specs: Economics Growth, Inflation, and Employment."""

from __future__ import annotations

import pandas as pd

from portfolio_engine.terminal import calc
from portfolio_engine.terminal.contracts import IndicatorComponent
from portfolio_engine.terminal.indicators import IndicatorSpec, ResolvedIndicator, _loaded


def _build_yoy(spec: IndicatorSpec, series_id: str, periods: int = 12, resample_rule: str | None = "ME") -> ResolvedIndicator | None:
    src = _loaded(series_id, spec.currency)
    if src is None:
        return None
    s = src.values.resample(resample_rule).last().dropna() if resample_rule else src.values
    yoy = calc.yoy_change(s, periods).dropna()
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
        currency=spec.currency or src.currency,
        unit="%",
        format_kind="signed_percent" if spec.format_kind == "signed_percent" else "percent",
        y_suffix="%",
        frequency=src.frequency,
        provider=src.provider,
        source_series=(src.series_id,),
        health_warnings=src.health_warnings,
    )


def _build_ann(spec: IndicatorSpec, series_id: str, months: int = 6) -> ResolvedIndicator | None:
    src = _loaded(series_id, spec.currency)
    if src is None:
        return None
    s = src.values.resample("ME").last().dropna()
    ann = calc.annualized_change(s, months).dropna()
    if ann.empty:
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
        values=ann,
        currency=spec.currency or src.currency,
        unit="%",
        format_kind="percent",
        y_suffix="%",
        frequency="M",
        provider=src.provider,
        source_series=(src.series_id,),
        health_warnings=src.health_warnings,
    )


def _build_payrolls_delta(spec: IndicatorSpec) -> ResolvedIndicator | None:
    src = _loaded("FRED_PUBLIC_PAYEMS", "USD")
    if src is None:
        return None
    m = src.values.resample("ME").last().dropna()
    diff = m.diff(1).dropna()
    if diff.empty:
        return None
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=False,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=diff,
        currency="USD",
        unit="k",
        format_kind="number",
        y_suffix="k",
        frequency="M",
        provider=src.provider,
        source_series=(src.series_id,),
        health_warnings=src.health_warnings,
    )


def _build_sahm(spec: IndicatorSpec) -> ResolvedIndicator | None:
    src = _loaded("FRED_PUBLIC_UNRATE", "USD")
    if src is None:
        return None
    sahm = calc.compute_sahm_indicator(src.values)
    if sahm.empty:
        return None
    u_m = src.values.resample("ME").last().dropna()
    ma3 = u_m.rolling(3).mean().dropna()
    min12 = ma3.rolling(12).min().dropna()
    last_date = sahm.index[-1].date().isoformat()
    components = (
        IndicatorComponent(
            id="unrate_ma3",
            label="Chômage US (moyenne 3M)",
            series_id=src.series_id,
            value=round(float(ma3.iloc[-1]), 2),
            formatted=calc.format_value(float(ma3.iloc[-1]), "percent"),
            percentile=round(calc.historical_percentile(ma3) or 0.0, 1),
            weight=None,
            date=last_date,
            currency="USD",
        ),
        IndicatorComponent(
            id="unrate_min12",
            label="Plus bas 12 mois (moyenne 3M)",
            series_id=src.series_id,
            value=round(float(min12.iloc[-1]), 2),
            formatted=calc.format_value(float(min12.iloc[-1]), "percent"),
            percentile=None,
            weight=None,
            date=last_date,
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
        values=sahm,
        currency="USD",
        unit="pp",
        format_kind="signed_pp",
        y_suffix=" pp",
        frequency="M",
        provider="Portfolio Engine (FDE)",
        source_series=(src.series_id,),
        components=components,
        health_warnings=src.health_warnings,
    )


WAVE3_SPECS: tuple[IndicatorSpec, ...] = (
    # --- Growth ---
    IndicatorSpec(
        id="us_real_gdp_yoy",
        name="PIB Réel US (Croissance YoY)",
        tab="economics",
        subtab="growth",
        category="Croissance · PIB",
        currency="USD",
        unit="%",
        format_kind="signed_percent",
        y_suffix="%",
        default_period="20Y",
        definition="Variation annuelle (%) du PIB réel américain (FRED GDPC1, dollars chaînés 2017).",
        interpretation="Référence trimestrielle de l'expansion ou contraction de l'économie américaine.",
        keywords=("pib", "gdp", "croissance", "growth", "us"),
        builder=lambda s: _build_yoy(s, "FRED_PUBLIC_GDPC1", periods=4, resample_rule=None),
    ),
    IndicatorSpec(
        id="us_indpro_yoy",
        name="Production Industrielle US (YoY)",
        tab="economics",
        subtab="growth",
        category="Croissance · Production",
        currency="USD",
        unit="%",
        format_kind="signed_percent",
        y_suffix="%",
        default_period="20Y",
        definition="Variation annuelle (%) de l'indice mensuel de production industrielle américaine (Fed).",
        interpretation="Indicateur mensuel très réactif aux retournements cycliques manufacturiers.",
        keywords=("production", "industrielle", "indpro", "growth", "us"),
        builder=lambda s: _build_yoy(s, "FRED_PUBLIC_INDPRO", periods=12, resample_rule="ME"),
    ),
    IndicatorSpec(
        id="ea_indpro_yoy",
        name="Production Industrielle Zone Euro (YoY)",
        tab="economics",
        subtab="growth",
        category="Croissance · Production",
        currency="EUR",
        unit="%",
        format_kind="signed_percent",
        y_suffix="%",
        default_period="20Y",
        definition="Variation annuelle (%) de la production industrielle en zone euro (Eurostat).",
        interpretation="Reflète la dynamique industrielle européenne mensuelle.",
        keywords=("production", "industrielle", "euro", "growth"),
        builder=lambda s: _build_yoy(s, "EUROSTAT_STS_INPR_M_EA21", periods=12, resample_rule="ME"),
    ),
    IndicatorSpec(
        id="fr_oecd_cli",
        name="OECD CLI France (Indicateur Avancé)",
        tab="economics",
        subtab="growth",
        category="Croissance · Indicateurs Avancés",
        series_id="OECD_CLI_FRA_HIST",
        currency="EUR",
        unit="idx",
        format_kind="number",
        default_period="20Y",
        definition="Composite Leading Indicator de l'OCDE pour la France (moyenne de long terme = 100).",
        interpretation="> 100 et en hausse : expansion ; < 100 et en baisse : ralentissement cyclique.",
        keywords=("oecd", "cli", "france", "avance", "growth"),
    ),
    # --- Inflation ---
    IndicatorSpec(
        id="us_pce_yoy",
        name="US PCE Inflation (YoY)",
        tab="economics",
        subtab="inflation",
        category="Inflation · US",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="10Y",
        definition="Variation annuelle (%) du déflateur des dépenses de consommation personnelle US (PCE).",
        interpretation="Indice de référence officiel de la Réserve fédérale pour sa cible de 2 %.",
        keywords=("pce", "inflation", "fed", "us"),
        builder=lambda s: _build_yoy(s, "FRED_PUBLIC_PCEPI", periods=12, resample_rule="ME"),
    ),
    IndicatorSpec(
        id="us_core_pce_yoy",
        name="US Core PCE (YoY)",
        tab="economics",
        subtab="inflation",
        category="Inflation · US",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="10Y",
        definition="Inflation PCE sous-jacente américaine hors alimentation et énergie (YoY %).",
        interpretation="Mesure privilégiée par la Fed pour évaluer la persistance de l'inflation.",
        keywords=("core", "pce", "inflation", "fed", "us"),
        builder=lambda s: _build_yoy(s, "FRED_PUBLIC_PCEPILFE", periods=12, resample_rule="ME"),
    ),
    IndicatorSpec(
        id="us_cpi_6m_ann",
        name="US CPI Tendance 6M Annualisée",
        tab="economics",
        subtab="inflation",
        category="Inflation · Tendances",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        custom=True,
        default_period="10Y",
        definition="Rythme annualisé (%) de l'inflation US CPI sur les 6 derniers mois.",
        interpretation="Signale plus vite que le YoY une réaccélération ou une désinflation en cours.",
        keywords=("inflation", "cpi", "tendance", "6m", "annualise"),
        builder=lambda s: _build_ann(s, "FRED_PUBLIC_CPIAUCSL", months=6),
    ),
    IndicatorSpec(
        id="ea_core_hicp_yoy",
        name="Zone Euro Core HICP (YoY)",
        tab="economics",
        subtab="inflation",
        category="Inflation · Zone Euro",
        series_id="ECB_ICP_M_U2_N_XEF000_4_ANR",
        currency="EUR",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="10Y",
        definition="Inflation sous-jacente zone euro (HICP hors énergie et alimentation, YoY %).",
        interpretation="Mesure centrale de la persistance inflationniste suivie par la BCE.",
        keywords=("hicp", "core", "inflation", "euro", "bce"),
    ),
    IndicatorSpec(
        id="ea_hicp_6m_ann",
        name="Zone Euro HICP Tendance 6M Annualisée",
        tab="economics",
        subtab="inflation",
        category="Inflation · Tendances",
        currency="EUR",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        custom=True,
        default_period="10Y",
        definition="Rythme annualisé (%) de l'indice HICP zone euro sur les 6 derniers mois.",
        interpretation="Permet de comparer la dynamique récente des prix européens à l'inflation annuelle classique.",
        keywords=("hicp", "inflation", "tendance", "6m", "euro"),
        builder=lambda s: _build_ann(s, "ECB_ICP_M_U2_N_000000_4_INX", months=6),
    ),
    # --- Employment ---
    IndicatorSpec(
        id="us_payrolls_mom",
        name="US Nonfarm Payrolls (Créations mensuelles)",
        tab="economics",
        subtab="employment",
        category="Emploi · US",
        currency="USD",
        unit="k",
        format_kind="number",
        y_suffix="k",
        default_period="10Y",
        definition="Variation mensuelle (en milliers d'emplois) des emplois non agricoles américains (BLS PAYEMS).",
        interpretation="> 150k/mois : marché du travail dynamique ; < 50k ou négatif : refroidissement cyclique.",
        keywords=("payrolls", "nfp", "emploi", "employment", "us"),
        builder=_build_payrolls_delta,
    ),
    IndicatorSpec(
        id="custom_sahm_us",
        name="Indicateur de Sahm US (Refroidissement Emploi)",
        tab="economics",
        subtab="employment",
        category="Indicateur Maison · Emploi",
        currency="USD",
        unit="pp",
        format_kind="signed_pp",
        y_suffix=" pp",
        custom=True,
        default_period="20Y",
        definition="Écart entre la moyenne mobile 3 mois du taux de chômage US et son plus bas des 12 mois précédents (en points de pourcentage).",
        interpretation="Un franchissement du seuil +0,50 pp a historiquement coïncidé avec le début des récessions américaines.",
        keywords=("sahm", "recession", "chomage", "emploi", "maison"),
        builder=_build_sahm,
    ),
)
