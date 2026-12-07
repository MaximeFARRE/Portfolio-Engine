"""Terminal tab/subtab registry, catalog builder, view dispatcher, and indicator inspector."""

from __future__ import annotations

from typing import Literal

from portfolio_engine.terminal import calc
from portfolio_engine.terminal.contracts import (
    CatalogIndicator,
    GeoMode,
    IndicatorDetailResponse,
    Period,
    PeriodOption,
    RegionOption,
    SubtabSpec,
    TabSpec,
    TerminalCatalogResponse,
    TerminalViewResponse,
)
from portfolio_engine.terminal.indicators import ALL_SPECS, resolve_indicator
from portfolio_engine.terminal.views.commodities import build_commodities_panels
from portfolio_engine.terminal.views.currencies import build_currencies_panels
from portfolio_engine.terminal.views.cycles import build_cycles_panels
from portfolio_engine.terminal.views.debt import build_debt_panels
from portfolio_engine.terminal.views.employment import build_employment_panels
from portfolio_engine.terminal.views.equities import build_equities_panels
from portfolio_engine.terminal.views.factors import build_factors_panels
from portfolio_engine.terminal.views.fixed_income import build_fixed_income_panels
from portfolio_engine.terminal.views.growth import build_growth_panels
from portfolio_engine.terminal.views.inflation import build_inflation_panels
from portfolio_engine.terminal.views.monetary import build_monetary_panels
from portfolio_engine.terminal.views.overview import build_overview_panels
from portfolio_engine.terminal.views.risk import build_risk_panels
from portfolio_engine.terminal.views.sectors import build_sectors_panels

_FI_REGIONS = [
    RegionOption(code="US", label="États-Unis", currency="USD"),
    RegionOption(code="EA", label="Zone Euro", currency="EUR"),
]

_EQ_REGIONS = [
    RegionOption(code="WORLD", label="World", currency="USD"),
    RegionOption(code="US", label="USA", currency="USD"),
    RegionOption(code="EU", label="Europe", currency="USD"),
    RegionOption(code="EMU", label="Zone Euro", currency="USD"),
    RegionOption(code="JP", label="Japon", currency="USD"),
    RegionOption(code="CN", label="Chine", currency="USD"),
    RegionOption(code="EM", label="Émergents", currency="USD"),
    RegionOption(code="FR", label="France", currency="EUR"),
]

_STYLE_REGIONS = [
    RegionOption(code="WORLD", label="World", currency="USD"),
    RegionOption(code="US", label="USA", currency="USD"),
    RegionOption(code="EU", label="Europe", currency="EUR"),
]

_ECON_REGIONS = [
    RegionOption(code="US", label="États-Unis", currency="USD"),
    RegionOption(code="EA", label="Zone Euro", currency="EUR"),
    RegionOption(code="FR", label="France", currency="EUR"),
    RegionOption(code="DE", label="Allemagne", currency="EUR"),
    RegionOption(code="IT", label="Italie", currency="EUR"),
    RegionOption(code="ES", label="Espagne", currency="EUR"),
]

_GROWTH_REGIONS = [
    *_ECON_REGIONS,
    RegionOption(code="GB", label="Royaume-Uni", currency="GBP"),
    RegionOption(code="JP", label="Japon", currency="JPY"),
    RegionOption(code="CN", label="Chine", currency="CNY"),
]

TABS: tuple[TabSpec, ...] = (
    TabSpec(
        id="overview",
        label="Overview",
        description="Vue d'ensemble des marchés, de la macroéconomie, des risques et du cycle.",
        subtabs=[],
    ),
    TabSpec(
        id="markets",
        label="Markets",
        description="Analyse détaillée par classe d'actifs, régions, secteurs, facteurs et risque.",
        subtabs=[
            SubtabSpec(id="equities", label="Equities", implemented=True, supports_geo=True, regions=_EQ_REGIONS),
            SubtabSpec(id="sectors", label="Sectors", implemented=True, supports_geo=True, regions=_STYLE_REGIONS),
            SubtabSpec(id="factors", label="Factors", implemented=True, supports_geo=True, regions=_STYLE_REGIONS),
            SubtabSpec(id="fixed_income", label="Fixed Income", implemented=True, supports_geo=True, regions=_FI_REGIONS),
            SubtabSpec(id="commodities", label="Commodities", implemented=True),
            SubtabSpec(id="currencies", label="Currencies", implemented=True),
            SubtabSpec(id="risk", label="Risk & Sentiment", implemented=True),
        ],
    ),
    TabSpec(
        id="economics",
        label="Economics",
        description="Environnement macroéconomique mondial, politique monétaire, dette et cycles.",
        subtabs=[
            SubtabSpec(id="growth", label="Growth", implemented=True, supports_geo=True, regions=_GROWTH_REGIONS),
            SubtabSpec(id="inflation", label="Inflation", implemented=True, supports_geo=True, regions=_ECON_REGIONS),
            SubtabSpec(id="employment", label="Employment", implemented=True, supports_geo=True, regions=_ECON_REGIONS),
            SubtabSpec(id="monetary", label="Monetary & Liquidity", implemented=True),
            SubtabSpec(id="debt", label="Debt & Fiscal", implemented=True),
            SubtabSpec(id="cycles", label="Economic Cycles", implemented=True),
        ],
    ),
)

_TABS_BY_ID = {tab.id: tab for tab in TABS}


def get_catalog() -> TerminalCatalogResponse:
    """Return full navigation structure, periods, and searchable indicator index."""
    return TerminalCatalogResponse(
        tabs=list(TABS),
        periods=[PeriodOption(id=p, label=calc.PERIOD_LABELS[p]) for p in calc.PERIOD_ORDER],
        indicators=[
            CatalogIndicator(
                id=spec.id,
                name=spec.name,
                tab=spec.tab,
                subtab=spec.subtab,
                category=spec.category,
                currency=spec.currency,
                unit=spec.unit,
                custom=spec.custom,
                keywords=list(spec.keywords),
            )
            for spec in ALL_SPECS
        ],
    )


def get_view(
    tab: Literal["overview", "markets", "economics"],
    *,
    subtab: str | None = None,
    period: Period | None = None,
    geo_mode: GeoMode = "focus",
    regions: list[str] | None = None,
    panel_periods: dict[str, Period] | None = None,
) -> TerminalViewResponse:
    """Build and return the typed panels for one Terminal view."""
    spec = _TABS_BY_ID.get(tab)
    if spec is None:
        raise KeyError(f"Unknown terminal tab: {tab}")

    if tab == "overview":
        panels, warnings = build_overview_panels(period=period, panel_periods=panel_periods)
        return TerminalViewResponse(
            tab="overview",
            subtab=None,
            title="Global Market & Macro Overview",
            subtitle="Synthèse temps réel des données locales Financial Data Engine — devises natives",
            period=period,
            geo_mode="focus",
            regions=[],
            available_regions=[],
            implemented=True,
            panels=panels,
            warnings=warnings,
        )

    active_sub = None
    if subtab:
        active_sub = next((s for s in spec.subtabs if s.id == subtab), None)
        if active_sub is None:
            raise KeyError(f"Unknown subtab {subtab!r} for tab {tab!r}")
    else:
        active_sub = next((s for s in spec.subtabs if s.implemented), spec.subtabs[0])

    if tab == "markets":
        if active_sub.id == "equities":
            eff_regions = regions or (["WORLD", "US", "EU", "EM"] if geo_mode == "compare" else ["WORLD"])
            panels, warnings = build_equities_panels(
                period=period, geo_mode=geo_mode, regions=eff_regions, panel_periods=panel_periods,
            )
            return TerminalViewResponse(
                tab="markets",
                subtab="equities",
                title="Equities — Marchés Actions, Tendance & Valorisation",
                subtitle="Comparaison régionale Net Total Return, moyennes mobiles, risque et fondamentaux Damodaran",
                period=period,
                geo_mode=geo_mode,
                regions=eff_regions,
                available_regions=list(active_sub.regions),
                implemented=True,
                panels=panels,
                warnings=warnings,
            )
        if active_sub.id == "sectors":
            eff_regions = regions or (["WORLD", "US", "EU"] if geo_mode == "compare" else ["WORLD"])
            panels, warnings = build_sectors_panels(
                period=period, geo_mode=geo_mode, regions=eff_regions, panel_periods=panel_periods,
            )
            return TerminalViewResponse(
                tab="markets",
                subtab="sectors",
                title="Sectors — Rotation Sectorielle GICS",
                subtitle="11 secteurs MSCI Net Total Return, force relative, volatilité et matrice de corrélations",
                period=period,
                geo_mode=geo_mode,
                regions=eff_regions,
                available_regions=list(active_sub.regions),
                implemented=True,
                panels=panels,
                warnings=warnings,
            )
        if active_sub.id == "factors":
            eff_regions = regions or (["WORLD", "US", "EU"] if geo_mode == "compare" else ["WORLD"])
            panels, warnings = build_factors_panels(
                period=period, geo_mode=geo_mode, regions=eff_regions, panel_periods=panel_periods,
            )
            return TerminalViewResponse(
                tab="markets",
                subtab="factors",
                title="Factors — Styles & Primes Factorielles",
                subtitle="7 facteurs MSCI Net Total Return, ratios de rotation et primes long/short Ken French",
                period=period,
                geo_mode=geo_mode,
                regions=eff_regions,
                available_regions=list(active_sub.regions),
                implemented=True,
                panels=panels,
                warnings=warnings,
            )
        if active_sub.id == "fixed_income":
            eff_regions = regions or (["US", "EA"] if geo_mode == "compare" else ["US"])
            panels, warnings = build_fixed_income_panels(
                period=period, geo_mode=geo_mode, regions=eff_regions, panel_periods=panel_periods,
            )
            return TerminalViewResponse(
                tab="markets",
                subtab="fixed_income",
                title="Fixed Income — Taux, Courbes & Crédit",
                subtitle="Courbes souveraines US & Zone Euro, spreads, taux réels TIPS, crédit IG/HY et monétaire",
                period=period,
                geo_mode=geo_mode,
                regions=eff_regions,
                available_regions=list(active_sub.regions),
                implemented=True,
                panels=panels,
                warnings=warnings,
            )
        if active_sub.id == "commodities":
            panels, warnings = build_commodities_panels(period=period, panel_periods=panel_periods)
            return TerminalViewResponse(
                tab="markets",
                subtab="commodities",
                title="Commodities — Matières Premières & Ratios Intermarchés",
                subtitle="Métaux précieux & industriels, énergie, agriculture, ratios intermarchés et positionnement COT",
                period=period,
                geo_mode="focus",
                regions=[],
                available_regions=[],
                implemented=True,
                panels=panels,
                warnings=warnings,
            )
        if active_sub.id == "currencies":
            panels, warnings = build_currencies_panels(period=period, panel_periods=panel_periods)
            return TerminalViewResponse(
                tab="markets",
                subtab="currencies",
                title="Currencies — Devises, Portage & Positionnement",
                subtitle="Dollar Index, paires majeures BCE, différentiels de taux directeurs BIS et futures COT",
                period=period,
                geo_mode="focus",
                regions=[],
                available_regions=[],
                implemented=True,
                panels=panels,
                warnings=warnings,
            )
        if active_sub.id == "risk":
            panels, warnings = build_risk_panels(period=period, panel_periods=panel_periods)
            return TerminalViewResponse(
                tab="markets",
                subtab="risk",
                title="Risk & Sentiment — Volatilité, Stress & Positionnement",
                subtitle="Structure VIX, ratios Put/Call Cboe, Fear & Greed, COT cross-asset, corrélations et drawdowns",
                period=period,
                geo_mode="focus",
                regions=[],
                available_regions=[],
                implemented=True,
                panels=panels,
                warnings=warnings,
            )

    if tab == "economics":
        if active_sub.id == "growth":
            eff_regions = regions or (["US", "EA", "FR", "DE"] if geo_mode == "compare" else ["US"])
            panels, warnings = build_growth_panels(
                period=period, geo_mode=geo_mode, regions=eff_regions, panel_periods=panel_periods,
            )
            return TerminalViewResponse(
                tab="economics",
                subtab="growth",
                title="Growth — Croissance Économique & Production",
                subtitle="PIB réel, production industrielle mensuelle, structure macroéconomique et indicateur avancé",
                period=period,
                geo_mode=geo_mode,
                regions=eff_regions,
                available_regions=list(active_sub.regions),
                implemented=True,
                panels=panels,
                warnings=warnings,
            )
        if active_sub.id == "inflation":
            eff_regions = regions or (["US", "EA", "FR", "DE"] if geo_mode == "compare" else ["US"])
            panels, warnings = build_inflation_panels(
                period=period, geo_mode=geo_mode, regions=eff_regions, panel_periods=panel_periods,
            )
            return TerminalViewResponse(
                tab="economics",
                subtab="inflation",
                title="Inflation — Prix, Tendances Récentes & Anticipations",
                subtitle="CPI, PCE & HICP : comparaison YoY classique vs rythmes annualisés 3M/6M et breakevens",
                period=period,
                geo_mode=geo_mode,
                regions=eff_regions,
                available_regions=list(active_sub.regions),
                implemented=True,
                panels=panels,
                warnings=warnings,
            )
        if active_sub.id == "employment":
            eff_regions = regions or (["US", "EA", "FR", "DE"] if geo_mode == "compare" else ["US"])
            panels, warnings = build_employment_panels(
                period=period, geo_mode=geo_mode, regions=eff_regions, panel_periods=panel_periods,
            )
            return TerminalViewResponse(
                tab="economics",
                subtab="employment",
                title="Employment — Marché du Travail & Règle de Sahm",
                subtitle="Chômage mensuel US & Europe, créations d'emplois Nonfarm Payrolls et signal cyclique Sahm",
                period=period,
                geo_mode=geo_mode,
                regions=eff_regions,
                available_regions=list(active_sub.regions),
                implemented=True,
                panels=panels,
                warnings=warnings,
            )
        if active_sub.id == "monetary":
            panels, warnings = build_monetary_panels(period=period, panel_periods=panel_periods)
            return TerminalViewResponse(
                tab="economics",
                subtab="monetary",
                title="Monetary & Liquidity — Banques Centrales, Masses Monétaires & Crédit",
                subtitle="Taux directeurs mondiaux, bilans Fed/BCE, M1/M2/M3, crédit bancaire et liquidité globale",
                period=period,
                geo_mode="focus",
                regions=[],
                available_regions=[],
                implemented=True,
                panels=panels,
                warnings=warnings,
            )
        if active_sub.id == "debt":
            panels, warnings = build_debt_panels(period=period, panel_periods=panel_periods)
            return TerminalViewResponse(
                tab="economics",
                subtab="debt",
                title="Debt & Fiscal — Endettement Public & Privé (Long Terme)",
                subtitle="Dette publique % PIB (World Bank), dette fédérale US (Treasury) et dette privée % PIB (BRI)",
                period=period,
                geo_mode="focus",
                regions=[],
                available_regions=[],
                implemented=True,
                panels=panels,
                warnings=warnings,
            )
        if active_sub.id == "cycles":
            panels, warnings = build_cycles_panels(period=period, panel_periods=panel_periods)
            return TerminalViewResponse(
                tab="economics",
                subtab="cycles",
                title="Economic Cycles — Régimes Macro, Récession & Classes d'Actifs",
                subtitle="4 quadrants croissance/inflation, score de récession US, performances historiques par régime et synchronisation",
                period=period,
                geo_mode="focus",
                regions=[],
                available_regions=[],
                implemented=True,
                panels=panels,
                warnings=warnings,
            )

    return TerminalViewResponse(
        tab=tab,
        subtab=active_sub.id,
        title=f"{spec.label} — {active_sub.label}",
        subtitle="Sous-onglet prêt dans le catalogue — branchement déclaratif Python à venir.",
        period=period,
        geo_mode=geo_mode,
        regions=[],
        available_regions=list(active_sub.regions),
        implemented=False,
        panels=[],
        warnings=[],
    )


def get_indicator_detail(indicator_id: str, *, period: Period = "MAX") -> IndicatorDetailResponse:
    """Return full history, statistics, provenance, and composite breakdown for one indicator."""
    resolved = resolve_indicator(indicator_id)
    if resolved is None:
        raise KeyError(f"Unknown or unavailable indicator: {indicator_id}")
    window = calc.slice_period(resolved.values, period)
    last_val = float(resolved.values.iloc[-1])
    return IndicatorDetailResponse(
        id=resolved.id,
        name=resolved.name,
        tab=resolved.tab,
        subtab=resolved.subtab,
        category=resolved.category,
        custom=resolved.custom,
        definition=resolved.definition,
        interpretation=resolved.interpretation,
        currency=resolved.currency,
        unit=resolved.unit,
        frequency=resolved.frequency,
        provider=resolved.provider,
        source_series=list(resolved.source_series),
        last_date=resolved.values.index[-1].date().isoformat(),
        last_value=round(last_val, 4),
        last_formatted=calc.format_value(last_val, resolved.format_kind),
        period=period,
        y_suffix=resolved.y_suffix,
        stats=calc.summary_stats(resolved.values),
        points=calc.downsample_points(window, max_points=750),
        components=list(resolved.components),
        health_warnings=list(resolved.health_warnings),
    )
