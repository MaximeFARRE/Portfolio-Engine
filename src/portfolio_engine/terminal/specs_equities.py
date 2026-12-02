"""Wave 1 indicator specs: Equities (Valuation/Damodaran, Trend), Sectors, and Factors."""

from __future__ import annotations

import pandas as pd

from portfolio_engine.terminal import calc
from portfolio_engine.terminal.contracts import IndicatorComponent
from portfolio_engine.terminal.indicators import IndicatorSpec, ResolvedIndicator, _loaded


def _build_implied_pe(spec: IndicatorSpec) -> ResolvedIndicator | None:
    ey = _loaded("DAMODARAN_EARNINGS_YIELD", "USD")
    if ey is None:
        return None
    valid = ey.values[ey.values > 0]
    if valid.empty:
        return None
    pe = (1.0 / valid).dropna()
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=False,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=pe,
        currency="USD",
        unit="x",
        format_kind="multiple",
        y_suffix="x",
        frequency=ey.frequency,
        provider=ey.provider,
        source_series=(ey.series_id,),
        health_warnings=ey.health_warnings,
    )


def _build_equity_trend_score(spec: IndicatorSpec, series_id: str, currency: str) -> ResolvedIndicator | None:
    src = _loaded(series_id, currency)
    if src is None or len(src.values) < 220:
        return None
    s = src.values
    mom_6m = ((s / s.shift(126)) - 1.0) * 100.0
    sma200 = s.rolling(200).mean()
    dist_200 = ((s / sma200) - 1.0) * 100.0
    dd = ((s / s.expanding().max()) - 1.0) * 100.0

    score, pct_map = calc.compute_composite_score(
        [
            ("mom_6m", mom_6m.dropna(), 1.0),
            ("dist_200", dist_200.dropna(), 1.0),
            ("dd", dd.dropna(), 1.0),  # Higher (less negative) drawdown = stronger trend
        ],
        min_periods=120,
    )
    if score.empty:
        return None
    components = (
        IndicatorComponent(
            id=f"{spec.id}_mom",
            label="Momentum 6 mois",
            series_id=src.series_id,
            value=round(float(mom_6m.dropna().iloc[-1]), 2),
            formatted=calc.format_value(float(mom_6m.dropna().iloc[-1]), "signed_percent"),
            percentile=round(float(pct_map["mom_6m"].iloc[-1]), 1) if "mom_6m" in pct_map else None,
            weight=33.3,
            date=src.last_date,
            currency=currency,
        ),
        IndicatorComponent(
            id=f"{spec.id}_sma200",
            label="Distance à la SMA 200J",
            series_id=src.series_id,
            value=round(float(dist_200.dropna().iloc[-1]), 2),
            formatted=calc.format_value(float(dist_200.dropna().iloc[-1]), "signed_percent"),
            percentile=round(float(pct_map["dist_200"].iloc[-1]), 1) if "dist_200" in pct_map else None,
            weight=33.3,
            date=src.last_date,
            currency=currency,
        ),
        IndicatorComponent(
            id=f"{spec.id}_dd",
            label="Drawdown courant",
            series_id=src.series_id,
            value=round(float(dd.dropna().iloc[-1]), 2),
            formatted=calc.format_value(float(dd.dropna().iloc[-1]), "signed_percent"),
            percentile=round(float(pct_map["dd"].iloc[-1]), 1) if "dd" in pct_map else None,
            weight=33.3,
            date=src.last_date,
            currency=currency,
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
        currency=currency,
        unit="/ 100",
        format_kind="score",
        y_suffix="/100",
        frequency=src.frequency,
        provider="Portfolio Engine (FDE)",
        source_series=(src.series_id,),
        components=components,
        health_warnings=src.health_warnings,
    )


def _build_factor_spread(
    spec: IndicatorSpec,
    long_id: str,
    short_id: str,
    currency: str,
) -> ResolvedIndicator | None:
    a = _loaded(long_id, currency)
    b = _loaded(short_id, currency)
    if not (a and b):
        return None
    df = pd.concat({"a": a.values, "b": b.values}, axis=1, sort=True).dropna()
    if len(df) < 20:
        return None
    ratio = calc.base_100(df["a"] / df["b"])
    warnings = tuple(dict.fromkeys((*a.health_warnings, *b.health_warnings)))
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=True,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=ratio,
        currency=currency,
        unit="Base 100",
        format_kind="number",
        y_suffix="",
        frequency=a.frequency,
        provider="Portfolio Engine (FDE)",
        source_series=(a.series_id, b.series_id),
        health_warnings=warnings,
    )


def _build_ken_french_cum(spec: IndicatorSpec, series_id: str) -> ResolvedIndicator | None:
    src = _loaded(series_id, "USD")
    if src is None:
        return None
    wealth = calc.cumulate_daily_pct_returns(src.values)
    if wealth.empty:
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
        values=wealth,
        currency="USD",
        unit="Base 100",
        format_kind="number",
        y_suffix="",
        frequency=src.frequency,
        provider=src.provider,
        source_series=(src.series_id,),
        health_warnings=src.health_warnings,
    )


WAVE1_SPECS: tuple[IndicatorSpec, ...] = (
    # --- Equities : Additional Regional Benchmarks & Damodaran Valuation ---
    IndicatorSpec(
        id="msci_emu",
        name="MSCI EMU (Zone Euro) Net TR",
        tab="markets",
        subtab="equities",
        category="Actions Régionales",
        series_id="MSCI_EMU_NET_USD",
        currency="USD",
        unit="pts",
        format_kind="price",
        definition="Indice actions zone euro (MSCI EMU) dividendes nets réinvestis (USD).",
        interpretation="Reflète la performance globale des marchés actions de la zone euro.",
        keywords=("emu", "zone euro", "europe", "actions", "equities"),
    ),
    IndicatorSpec(
        id="msci_germany",
        name="MSCI Germany Net TR",
        tab="markets",
        subtab="equities",
        category="Actions Régionales",
        series_id="MSCI_GERMANY_NET_EUR",
        currency="EUR",
        unit="pts",
        format_kind="price",
        definition="Indice actions allemandes MSCI dividendes nets réinvestis (EUR).",
        interpretation="Baromètre industriel et exportateur de la zone euro.",
        keywords=("allemagne", "germany", "dax", "eur", "actions"),
    ),
    IndicatorSpec(
        id="msci_uk",
        name="MSCI United Kingdom Net TR",
        tab="markets",
        subtab="equities",
        category="Actions Régionales",
        series_id="MSCI_UK_NET_USD",
        currency="USD",
        unit="pts",
        format_kind="price",
        definition="Indice actions britanniques MSCI dividendes nets réinvestis (USD).",
        interpretation="Profil défensif/value riche en énergie, santé et financières.",
        keywords=("uk", "royaume-uni", "ftse", "actions"),
    ),
    IndicatorSpec(
        id="msci_india",
        name="MSCI India Net TR",
        tab="markets",
        subtab="equities",
        category="Actions Régionales",
        series_id="MSCI_INDIA_NET_USD",
        currency="USD",
        unit="pts",
        format_kind="price",
        definition="Indice actions indiennes MSCI dividendes nets réinvestis (USD).",
        interpretation="Moteur de croissance structurelle au sein des marchés émergents.",
        keywords=("india", "inde", "em", "actions"),
    ),
    IndicatorSpec(
        id="sp500_implied_pe",
        name="S&P 500 P/E Implicite (Damodaran)",
        tab="markets",
        subtab="equities",
        category="Valorisation Actions",
        currency="USD",
        unit="x",
        format_kind="multiple",
        y_suffix="x",
        default_period="20Y",
        definition="Ratio cours/bénéfices implicite du S&P 500 calculé comme l'inverse de l'Earnings Yield annuel (Damodaran).",
        interpretation="Permet de situer la cherté historique du marché américain sur 65 ans (médiane historique autour de 16–18x).",
        keywords=("pe", "p/e", "valorisation", "valuation", "damodaran", "sp500"),
        builder=_build_implied_pe,
    ),
    IndicatorSpec(
        id="sp500_earnings_yield",
        name="S&P 500 Earnings Yield",
        tab="markets",
        subtab="equities",
        category="Valorisation Actions",
        series_id="DAMODARAN_EARNINGS_YIELD",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        scale=100.0,
        default_period="20Y",
        definition="Rendement bénéficiaire (E/P) annuel du S&P 500 (Damodaran, %).",
        interpretation="À comparer directement au rendement souverain US 10Y pour jauger l'attractivité relative actions vs obligations.",
        keywords=("earnings yield", "valorisation", "damodaran", "sp500"),
    ),
    IndicatorSpec(
        id="sp500_dividend_yield",
        name="S&P 500 Dividend Yield",
        tab="markets",
        subtab="equities",
        category="Rendement Actions",
        series_id="DAMODARAN_DIVIDEND_YIELD",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        scale=100.0,
        default_period="20Y",
        definition="Rendement en dividendes annuel du S&P 500 (Damodaran, %).",
        interpretation="Complémentaire aux rachats d'actions pour évaluer le cash retourné aux actionnaires.",
        keywords=("dividend", "yield", "rendement", "sp500"),
    ),
    IndicatorSpec(
        id="sp500_earnings_growth",
        name="S&P 500 Croissance des Bénéfices",
        tab="markets",
        subtab="equities",
        category="Croissance Actions",
        series_id="DAMODARAN_EARNINGS_GROWTH",
        currency="USD",
        unit="%",
        format_kind="signed_percent",
        y_suffix="%",
        scale=100.0,
        default_period="20Y",
        definition="Variation annuelle (%) des bénéfices du S&P 500 (Damodaran).",
        interpretation="Moteur fondamental de long terme des performances actions.",
        keywords=("earnings", "benefices", "croissance", "sp500"),
    ),
    IndicatorSpec(
        id="sp500_implied_erp",
        name="S&P 500 Equity Risk Premium (FCFE)",
        tab="markets",
        subtab="equities",
        category="Prime de Risque",
        series_id="DAMODARAN_IMPLIED_ERP_FCFE",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        scale=100.0,
        default_period="20Y",
        definition="Prime de risque actions implicite (modèle FCFE, Damodaran) au-dessus du taux sans risque US 10Y (%).",
        interpretation="Plus l'ERP est élevée (> 5 %), plus la rémunération attendue du risque actions est attractive ; < 3,5 % signale une prime comprimée.",
        keywords=("erp", "prime de risque", "equity risk premium", "valorisation", "damodaran"),
    ),
    IndicatorSpec(
        id="custom_equity_trend_world",
        name="Score de Tendance Actions Monde",
        tab="markets",
        subtab="equities",
        category="Indicateur Maison · Actions",
        currency="USD",
        unit="/ 100",
        format_kind="score",
        y_suffix="/100",
        custom=True,
        default_period="5Y",
        definition="Score causal maison (0–100) combinant momentum 6M, distance à la SMA 200J et drawdown courant du MSCI World.",
        interpretation="> 65 : tendance haussière affirmée ; 35–65 : consolidation ; < 35 : régime baissier ou correction.",
        keywords=("maison", "tendance", "trend", "world", "actions", "score"),
        builder=lambda s: _build_equity_trend_score(s, "MSCI_WORLD_NET_USD", "USD"),
    ),
    IndicatorSpec(
        id="custom_equity_trend_usa",
        name="Score de Tendance Actions USA",
        tab="markets",
        subtab="equities",
        category="Indicateur Maison · Actions",
        currency="USD",
        unit="/ 100",
        format_kind="score",
        y_suffix="/100",
        custom=True,
        default_period="5Y",
        definition="Score causal maison (0–100) combinant momentum 6M, distance à la SMA 200J et drawdown courant du MSCI USA.",
        interpretation="Mesure la qualité technique et la résilience de la tendance actions américaine.",
        keywords=("maison", "tendance", "trend", "usa", "actions", "score"),
        builder=lambda s: _build_equity_trend_score(s, "MSCI_USA_NET_USD", "USD"),
    ),
    # --- Factors : MSCI Style Spreads & Ken French Long-Short ---
    IndicatorSpec(
        id="factor_world_val_gro",
        name="Spread Value / Growth (MSCI World)",
        tab="markets",
        subtab="factors",
        category="Rotation Factorielle",
        currency="USD",
        unit="Base 100",
        format_kind="number",
        custom=True,
        default_period="5Y",
        definition="Ratio MSCI World Value / MSCI World Growth rebasé à 100.",
        interpretation="Hausse : rotation vers les titres faiblement valorisés (Value) ; baisse : domination de la croissance (Growth).",
        keywords=("value", "growth", "factor", "facteur", "rotation"),
        builder=lambda s: _build_factor_spread(s, "MSCI_WORLD_VALUE_NET_USD", "MSCI_WORLD_GROWTH_NET_USD", "USD"),
    ),
    IndicatorSpec(
        id="factor_world_small_large",
        name="Spread Small / Large Cap (MSCI World)",
        tab="markets",
        subtab="factors",
        category="Rotation Factorielle",
        currency="USD",
        unit="Base 100",
        format_kind="number",
        custom=True,
        default_period="5Y",
        definition="Ratio MSCI World Small Cap / MSCI World Large & Mid Cap rebasé à 100.",
        interpretation="Mesure l'appétit pour la prime de taille et le risque domestique/cyclique.",
        keywords=("small", "size", "large", "factor", "facteur"),
        builder=lambda s: _build_factor_spread(s, "MSCI_WORLD_SMALL_CAP_NET_USD", "MSCI_WORLD_NET_USD", "USD"),
    ),
    IndicatorSpec(
        id="kf_dev_hml",
        name="Ken French Developed HML (Value)",
        tab="markets",
        subtab="factors",
        category="Primes Factorielles (Ken French)",
        currency="USD",
        unit="Base 100",
        format_kind="number",
        default_period="10Y",
        definition="Indice cumulé (base 100) du facteur long/short High-Minus-Low (Value) sur marchés développés (Kenneth French).",
        interpretation="Isole la prime pure Value contre Growth indépendamment de la direction globale du marché.",
        keywords=("ken french", "hml", "value", "prime", "factor"),
        builder=lambda s: _build_ken_french_cum(s, "FRENCH_DEVELOPED_HML"),
    ),
    IndicatorSpec(
        id="kf_dev_smb",
        name="Ken French Developed SMB (Size)",
        tab="markets",
        subtab="factors",
        category="Primes Factorielles (Ken French)",
        currency="USD",
        unit="Base 100",
        format_kind="number",
        default_period="10Y",
        definition="Indice cumulé (base 100) du facteur long/short Small-Minus-Big (Size) sur marchés développés.",
        interpretation="Mesure la prime pure des petites capitalisations face aux grandes capitalisations.",
        keywords=("ken french", "smb", "size", "small", "factor"),
        builder=lambda s: _build_ken_french_cum(s, "FRENCH_DEVELOPED_SMB"),
    ),
    IndicatorSpec(
        id="kf_dev_rmw",
        name="Ken French Developed RMW (Quality)",
        tab="markets",
        subtab="factors",
        category="Primes Factorielles (Ken French)",
        currency="USD",
        unit="Base 100",
        format_kind="number",
        default_period="10Y",
        definition="Indice cumulé (base 100) du facteur Robust-Minus-Weak (profitabilité / qualité) sur marchés développés.",
        interpretation="Capte la surperformance structurelle des entreprises les plus rentables.",
        keywords=("ken french", "rmw", "quality", "profitability", "factor"),
        builder=lambda s: _build_ken_french_cum(s, "FRENCH_DEVELOPED_RMW"),
    ),
    IndicatorSpec(
        id="kf_dev_wml",
        name="Ken French Developed WML (Momentum)",
        tab="markets",
        subtab="factors",
        category="Primes Factorielles (Ken French)",
        currency="USD",
        unit="Base 100",
        format_kind="number",
        default_period="10Y",
        definition="Indice cumulé (base 100) du facteur Winners-Minus-Losers (Momentum 12-2M) sur marchés développés.",
        interpretation="Prime historiquement forte mais exposée aux retournements brusques (« momentum crashes »).",
        keywords=("ken french", "wml", "mom", "momentum", "factor"),
        builder=lambda s: _build_ken_french_cum(s, "FRENCH_DEVELOPED_WML"),
    ),
)
