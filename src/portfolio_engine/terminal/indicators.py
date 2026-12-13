"""Declarative catalog of Terminal indicators (standard FDE and custom composites)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Literal

import pandas as pd

from portfolio_engine.terminal import calc
from portfolio_engine.terminal.contracts import IndicatorComponent, Period
from portfolio_engine.terminal.store import LoadedSeries, load_series


@dataclass(frozen=True)
class ResolvedIndicator:
    """Computed time series plus full metadata and provenance for one indicator."""

    id: str
    name: str
    tab: Literal["overview", "markets", "economics"]
    subtab: str | None
    category: str
    custom: bool
    definition: str
    interpretation: str
    values: pd.Series
    currency: str | None
    unit: str | None
    format_kind: str
    y_suffix: str | None
    frequency: str
    provider: str
    source_series: tuple[str, ...]
    components: tuple[IndicatorComponent, ...] = ()
    health_warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class IndicatorSpec:
    """Declarative specification for a single standard or house indicator."""

    id: str
    name: str
    tab: Literal["overview", "markets", "economics"]
    subtab: str | None
    category: str
    definition: str
    interpretation: str
    series_id: str | None = None
    currency: str | None = None
    unit: str | None = None
    format_kind: str = "number"
    y_suffix: str | None = None
    custom: bool = False
    default_period: Period = "1Y"
    scale: float = 1.0
    transform: Literal["raw", "yoy_monthly"] = "raw"
    keywords: tuple[str, ...] = field(default_factory=tuple)
    builder: Callable[["IndicatorSpec"], ResolvedIndicator | None] | None = None


def _loaded(series_id: str, currency: str | None = None) -> LoadedSeries | None:
    return load_series(series_id, currency_hint=currency)


def _build_standard(spec: IndicatorSpec) -> ResolvedIndicator | None:
    if not spec.series_id:
        return None
    src = _loaded(spec.series_id, spec.currency)
    if src is None:
        return None
    ser = src.values
    if spec.transform == "yoy_monthly":
        ser = calc.yoy_change(ser.resample("ME").last(), 12).dropna()
    if spec.scale != 1.0:
        ser = ser * spec.scale
    if ser.empty:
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
        values=ser,
        currency=spec.currency or src.currency,
        unit=spec.unit or src.unit,
        format_kind=spec.format_kind,
        y_suffix=spec.y_suffix,
        frequency=src.frequency,
        provider=src.provider,
        source_series=(src.series_id,),
        health_warnings=src.health_warnings,
    )


def _build_spread(
    spec: IndicatorSpec,
    long_id: str,
    short_id: str,
    *,
    scale: float = 100.0,
) -> ResolvedIndicator | None:
    a = _loaded(long_id, spec.currency)
    b = _loaded(short_id, spec.currency)
    if a is None or b is None:
        return None
    df = pd.concat({"a": a.values, "b": b.values}, axis=1, sort=True).dropna()
    if df.empty:
        return None
    spread = (df["a"] - df["b"]) * scale
    warnings = tuple(dict.fromkeys((*a.health_warnings, *b.health_warnings)))
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=spec.custom,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=spread,
        currency=spec.currency or a.currency,
        unit=spec.unit,
        format_kind=spec.format_kind,
        y_suffix=spec.y_suffix,
        frequency=a.frequency,
        provider=f"{a.provider}",
        source_series=(a.series_id, b.series_id),
        health_warnings=warnings,
    )


def _build_bond_stress(spec: IndicatorSpec) -> ResolvedIndicator | None:
    y10 = _loaded("UST_NOMINAL_10Y", "USD")
    y2 = _loaded("UST_NOMINAL_2Y", "USD")
    hy = _loaded("FRED_PUBLIC_BAMLH0A0HYM2", "USD")
    baa = _loaded("FRED_PUBLIC_BAA10Y", "USD")
    move = _loaded("YAHOO_MOVE", "USD")
    ig = _loaded("FRED_PUBLIC_BAMLC0A0CM", "USD")
    # Prefer long-history credit (BAA10Y since 1986) if HY OAS is truncated (< 5Y) in local FDE.
    credit = hy if (hy is not None and len(hy.values) >= 1200) else (baa or hy)
    credit_label = "US High Yield OAS" if credit is hy else "Moody's BAA − US 10Y (long terme)"
    third = move if move is not None else ig
    third_label = "ICE BofA MOVE (Vol. Taux)" if third is move else "US Investment Grade OAS"
    if not (y10 and y2 and credit and third):
        return None

    slope_df = pd.concat({"y10": y10.values, "y2": y2.values}, axis=1, sort=True).dropna()
    slope_bps = (slope_df["y10"] - slope_df["y2"]) * 100.0
    credit_bps = credit.values * 100.0
    third_vals = third.values if third is move else third.values * 100.0

    # Higher oriented value = higher bond stress
    score, pct_map = calc.compute_composite_score(
        [
            ("inv_slope", -slope_bps, 1.0),
            ("credit_spread", credit_bps, 1.0),
            ("rate_vol_or_ig", third_vals, 1.0),
        ],
        min_periods=120,
    )
    if score.empty:
        return None

    components = (
        IndicatorComponent(
            id="us_10y_2y",
            label="Pente US 10Y–2Y (inversée)",
            series_id="UST_NOMINAL_10Y - UST_NOMINAL_2Y",
            value=round(float(slope_bps.iloc[-1]), 1),
            formatted=calc.format_value(float(slope_bps.iloc[-1]), "signed_bps"),
            percentile=round(float(pct_map["inv_slope"].iloc[-1]), 1) if "inv_slope" in pct_map else None,
            weight=33.3,
            date=slope_bps.index[-1].date().isoformat(),
            currency="USD",
        ),
        IndicatorComponent(
            id="us_hy_oas" if credit is hy else "us_baa10y_spread",
            label=credit_label,
            series_id=credit.series_id,
            value=round(float(credit_bps.iloc[-1]), 1),
            formatted=calc.format_value(float(credit_bps.iloc[-1]), "bps"),
            percentile=round(float(pct_map["credit_spread"].iloc[-1]), 1) if "credit_spread" in pct_map else None,
            weight=33.3,
            date=credit.last_date,
            currency="USD",
        ),
        IndicatorComponent(
            id="move_index" if third is move else "us_ig_oas",
            label=third_label,
            series_id=third.series_id,
            value=round(float(third_vals.iloc[-1]), 1),
            formatted=calc.format_value(float(third_vals.iloc[-1]), "number" if third is move else "bps"),
            percentile=round(float(pct_map["rate_vol_or_ig"].iloc[-1]), 1) if "rate_vol_or_ig" in pct_map else None,
            weight=33.3,
            date=third.last_date,
            currency="USD",
        ),
    )
    warnings = tuple(dict.fromkeys((*y10.health_warnings, *y2.health_warnings, *credit.health_warnings, *third.health_warnings)))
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
        frequency="J",
        provider="Portfolio Engine (FDE)",
        source_series=(y10.series_id, y2.series_id, credit.series_id, third.series_id),
        components=components,
        health_warnings=warnings,
    )


def _build_market_risk(spec: IndicatorSpec) -> ResolvedIndicator | None:
    vix = _loaded("CBOE_VIX")
    vix3m = _loaded("CBOE_VIX3M")
    stl = _loaded("FRED_PUBLIC_STLFSI4")
    hy = _loaded("FRED_PUBLIC_BAMLH0A0HYM2", "USD")
    baa = _loaded("FRED_PUBLIC_BAA10Y", "USD")
    # Prefer long-history credit (BAA10Y since 1986) if HY OAS is truncated (< 5Y) in local FDE.
    credit = hy if (hy is not None and len(hy.values) >= 1200) else (baa or hy)
    credit_label = "US High Yield OAS" if credit is hy else "Moody's BAA − US 10Y (long terme)"
    if not (vix and vix3m and stl and credit):
        return None

    term_df = pd.concat({"vix": vix.values, "vix3m": vix3m.values}, axis=1, sort=True).dropna()
    term_ratio = (term_df["vix"] / term_df["vix3m"]).replace([float("inf"), float("-inf")], pd.NA).dropna()
    credit_bps = credit.values * 100.0

    score, pct_map = calc.compute_composite_score(
        [
            ("vix", vix.values, 1.0),
            ("vix_term", term_ratio, 1.0),
            ("stlfsi", stl.values, 1.0),
            ("hy_oas", credit_bps, 1.0),
        ],
        min_periods=120,
    )
    if score.empty:
        return None

    components = (
        IndicatorComponent(
            id="vix",
            label="Cboe VIX",
            series_id=vix.series_id,
            value=round(float(vix.values.iloc[-1]), 2),
            formatted=calc.format_value(float(vix.values.iloc[-1]), "number"),
            percentile=round(float(pct_map["vix"].iloc[-1]), 1) if "vix" in pct_map else None,
            weight=25.0,
            date=vix.last_date,
            currency=None,
        ),
        IndicatorComponent(
            id="vix_term",
            label="Ratio VIX / VIX3M",
            series_id="CBOE_VIX / CBOE_VIX3M",
            value=round(float(term_ratio.iloc[-1]), 3),
            formatted=f"{float(term_ratio.iloc[-1]):.2f}x",
            percentile=round(float(pct_map["vix_term"].iloc[-1]), 1) if "vix_term" in pct_map else None,
            weight=25.0,
            date=term_ratio.index[-1].date().isoformat(),
            currency=None,
        ),
        IndicatorComponent(
            id="stlfsi",
            label="St. Louis Financial Stress",
            series_id=stl.series_id,
            value=round(float(stl.values.iloc[-1]), 2),
            formatted=calc.format_value(float(stl.values.iloc[-1]), "number"),
            percentile=round(float(pct_map["stlfsi"].iloc[-1]), 1) if "stlfsi" in pct_map else None,
            weight=25.0,
            date=stl.last_date,
            currency=None,
        ),
        IndicatorComponent(
            id="us_hy_oas" if credit is hy else "us_baa10y_spread",
            label=credit_label,
            series_id=credit.series_id,
            value=round(float(credit_bps.iloc[-1]), 1),
            formatted=calc.format_value(float(credit_bps.iloc[-1]), "bps"),
            percentile=round(float(pct_map["hy_oas"].iloc[-1]), 1) if "hy_oas" in pct_map else None,
            weight=25.0,
            date=credit.last_date,
            currency="USD",
        ),
    )
    warnings = tuple(dict.fromkeys((*vix.health_warnings, *vix3m.health_warnings, *stl.health_warnings, *credit.health_warnings)))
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
        currency=None,
        unit="/ 100",
        format_kind="score",
        y_suffix="/100",
        frequency="J",
        provider="Portfolio Engine (FDE)",
        source_series=(vix.series_id, vix3m.series_id, stl.series_id, credit.series_id),
        components=components,
        health_warnings=warnings,
    )


def _build_real_policy(
    spec: IndicatorSpec,
    policy_id: str,
    inflation_id: str,
    *,
    inflation_is_index: bool,
    currency: str,
) -> ResolvedIndicator | None:
    pol = _loaded(policy_id, currency)
    inf = _loaded(inflation_id, currency)
    if not (pol and inf):
        return None
    inf_yoy = calc.yoy_change(inf.values.resample("ME").last(), 12).dropna() if inflation_is_index else inf.values
    real = calc.compute_real_policy_rate(pol.values, inf_yoy)
    if real.empty:
        return None
    components = (
        IndicatorComponent(
            id=f"{spec.id}_policy",
            label="Taux directeur nominal",
            series_id=pol.series_id,
            value=round(float(pol.values.iloc[-1]), 2),
            formatted=calc.format_value(float(pol.values.iloc[-1]), "percent"),
            percentile=round(calc.historical_percentile(pol.values) or 0.0, 1),
            weight=None,
            date=pol.last_date,
            currency=currency,
        ),
        IndicatorComponent(
            id=f"{spec.id}_inflation",
            label="Inflation annuelle (YoY)",
            series_id=inf.series_id,
            value=round(float(inf_yoy.iloc[-1]), 2),
            formatted=calc.format_value(float(inf_yoy.iloc[-1]), "percent"),
            percentile=round(calc.historical_percentile(inf_yoy) or 0.0, 1),
            weight=None,
            date=inf_yoy.index[-1].date().isoformat(),
            currency=currency,
        ),
    )
    warnings = tuple(dict.fromkeys((*pol.health_warnings, *inf.health_warnings)))
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=True,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=real,
        currency=currency,
        unit="%",
        format_kind="percent",
        y_suffix="%",
        frequency="M",
        provider="Portfolio Engine (FDE)",
        source_series=(pol.series_id, inf.series_id),
        components=components,
        health_warnings=warnings,
    )


def _build_macro_regime(spec: IndicatorSpec) -> ResolvedIndicator | None:
    indpro = _loaded("FRED_PUBLIC_INDPRO", "USD")
    cpi = _loaded("FRED_PUBLIC_CPIAUCSL", "USD")
    if not (indpro and cpi):
        return None
    df = calc.compute_macro_regime_series(indpro.values, cpi.values)
    if df.empty:
        return None
    # Expose growth momentum as the plottable inspector curve; quadrant details are computed on demand.
    last = df.iloc[-1]
    last_date = df.index[-1].date().isoformat()
    components = (
        IndicatorComponent(
            id="indpro_yoy",
            label="Production industrielle US (YoY)",
            series_id=indpro.series_id,
            value=round(float(last["ip_yoy"]), 2),
            formatted=calc.format_value(float(last["ip_yoy"]), "signed_percent"),
            percentile=round(calc.historical_percentile(df["ip_yoy"]) or 0.0, 1),
            weight=None,
            date=last_date,
            currency="USD",
        ),
        IndicatorComponent(
            id="growth_mom",
            label="Accélération croissance (vs 6M)",
            series_id=indpro.series_id,
            value=round(float(last["growth"]), 2),
            formatted=f"{float(last['growth']):+.2f} pp",
            percentile=round(calc.historical_percentile(df["growth"]) or 0.0, 1),
            weight=50.0,
            date=last_date,
            currency="USD",
        ),
        IndicatorComponent(
            id="cpi_yoy",
            label="Inflation US CPI (YoY)",
            series_id=cpi.series_id,
            value=round(float(last["cpi_yoy"]), 2),
            formatted=calc.format_value(float(last["cpi_yoy"]), "percent"),
            percentile=round(calc.historical_percentile(df["cpi_yoy"]) or 0.0, 1),
            weight=None,
            date=last_date,
            currency="USD",
        ),
        IndicatorComponent(
            id="inf_acc",
            label="Impulsion inflation (6M ann. − YoY)",
            series_id=cpi.series_id,
            value=round(float(last["inflation"]), 2),
            formatted=f"{float(last['inflation']):+.2f} pp",
            percentile=round(calc.historical_percentile(df["inflation"]) or 0.0, 1),
            weight=50.0,
            date=last_date,
            currency="USD",
        ),
    )
    warnings = tuple(dict.fromkeys((*indpro.health_warnings, *cpi.health_warnings)))
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=True,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=df["growth"],
        currency="USD",
        unit="pp",
        format_kind="signed_pp",
        y_suffix=" pp",
        frequency="M",
        provider="Portfolio Engine (FDE)",
        source_series=(indpro.series_id, cpi.series_id),
        components=components,
        health_warnings=warnings,
    )


INDICATOR_SPECS: tuple[IndicatorSpec, ...] = (
    # --- Overview / Market Monitor & Global Equities ---
    IndicatorSpec(
        id="msci_world",
        name="MSCI World Net TR",
        tab="overview",
        subtab=None,
        category="Actions Mondiales",
        series_id="MSCI_WORLD_NET_USD",
        currency="USD",
        unit="pts",
        format_kind="price",
        definition="Indice actions développées mondiales dividendes nets réinvestis (USD).",
        interpretation="Référence globale de la performance des marchés actions développés.",
        keywords=("world", "actions", "msci", "equities"),
    ),
    IndicatorSpec(
        id="msci_usa",
        name="MSCI USA Net TR",
        tab="overview",
        subtab=None,
        category="Actions Mondiales",
        series_id="MSCI_USA_NET_USD",
        currency="USD",
        unit="pts",
        format_kind="price",
        definition="Indice actions américaines dividendes nets réinvestis (USD).",
        interpretation="Baromètre central du marché actions américain.",
        keywords=("usa", "us", "sp500", "actions"),
    ),
    IndicatorSpec(
        id="msci_europe",
        name="MSCI Europe Net TR",
        tab="overview",
        subtab=None,
        category="Actions Mondiales",
        series_id="MSCI_EUROPE_NET_USD",
        currency="USD",
        unit="pts",
        format_kind="price",
        definition="Indice actions européennes dividendes nets réinvestis (USD).",
        interpretation="Mesure la dynamique des grandes et moyennes capitalisations européennes.",
        keywords=("europe", "actions", "msci"),
    ),
    IndicatorSpec(
        id="msci_japan",
        name="MSCI Japan Net TR",
        tab="overview",
        subtab=None,
        category="Actions Mondiales",
        series_id="MSCI_JAPAN_NET_USD",
        currency="USD",
        unit="pts",
        format_kind="price",
        definition="Indice actions japonaises dividendes nets réinvestis (USD).",
        interpretation="Expose la performance des actions japonaises convertie en USD.",
        keywords=("japan", "japon", "nikkei", "actions"),
    ),
    IndicatorSpec(
        id="msci_china",
        name="MSCI China Net TR",
        tab="overview",
        subtab=None,
        category="Actions Mondiales",
        series_id="MSCI_CHINA_NET_USD",
        currency="USD",
        unit="pts",
        format_kind="price",
        definition="Indice actions chinoises dividendes nets réinvestis (USD).",
        interpretation="Reflète le cycle économique et réglementaire des actions chinoises.",
        keywords=("china", "chine", "actions"),
    ),
    IndicatorSpec(
        id="msci_em",
        name="MSCI Emerging Markets Net TR",
        tab="overview",
        subtab=None,
        category="Actions Mondiales",
        series_id="MSCI_EM_NET_USD",
        currency="USD",
        unit="pts",
        format_kind="price",
        definition="Indice marchés actions émergents dividendes nets réinvestis (USD).",
        interpretation="Sensible au dollar, aux matières premières et au cycle mondial.",
        keywords=("emerging", "emergents", "em", "actions"),
    ),
    IndicatorSpec(
        id="cac40_nr",
        name="CAC 40 Net Total Return",
        tab="overview",
        subtab=None,
        category="Actions Mondiales",
        series_id="EURONEXT_CAC40_NR",
        currency="EUR",
        unit="pts",
        format_kind="price",
        definition="Indice CAC 40 dividendes nets réinvestis en euros.",
        interpretation="Référence actions françaises en devise locale EUR.",
        keywords=("france", "cac40", "euronext", "eur"),
    ),
    IndicatorSpec(
        id="vix",
        name="Cboe VIX",
        tab="overview",
        subtab=None,
        category="Risque & Volatilité",
        series_id="CBOE_VIX",
        unit="pts",
        format_kind="number",
        definition="Volatilité implicite à 30 jours des options sur le S&P 500.",
        interpretation="Sous 15 : calme/complaisance ; 15–25 : régime normal ; > 25–30 : stress marqué.",
        keywords=("vix", "volatilite", "risque", "stress"),
    ),
    IndicatorSpec(
        id="gold_usd",
        name="Or Spot (USD/oz)",
        tab="overview",
        subtab=None,
        category="Matières Premières",
        series_id="GOLDPRICE_GOLD_USD",
        currency="USD",
        unit="USD/oz",
        format_kind="price",
        definition="Cours de référence de l'once d'or en dollars américains.",
        interpretation="Actif réel sensible aux taux réels, au dollar et au stress géopolitique.",
        keywords=("gold", "or", "commodities", "metaux"),
    ),
    IndicatorSpec(
        id="brent_usd",
        name="Pétrole Brent (USD/bbl)",
        tab="overview",
        subtab=None,
        category="Matières Premières",
        series_id="FRED_PUBLIC_DCOILBRENTEU",
        currency="USD",
        unit="USD/bbl",
        format_kind="price",
        definition="Prix spot du baril de pétrole brut Brent Europe en dollars.",
        interpretation="Baromètre clé des pressions énergétiques, de la croissance et de l'inflation.",
        keywords=("oil", "petrole", "brent", "energie"),
    ),
    IndicatorSpec(
        id="eurusd",
        name="EUR / USD",
        tab="overview",
        subtab=None,
        category="Devises",
        series_id="FRANKFURTER_ECB_EURUSD_D",
        currency="USD",
        unit="USD/EUR",
        format_kind="fx",
        definition="Taux de change de référence BCE : dollars américains pour 1 euro.",
        interpretation="Synthétise le différentiel de taux et de croissance entre la zone euro et les États-Unis.",
        keywords=("fx", "devises", "eur", "usd", "change"),
    ),
    IndicatorSpec(
        id="cnn_fear_greed",
        name="CNN Fear & Greed",
        tab="overview",
        subtab=None,
        category="Risque & Sentiment",
        series_id="CNN_FEAR_GREED",
        unit="/ 100",
        format_kind="score",
        y_suffix="/100",
        definition="Indicateur composite de sentiment de marché (0 = peur extrême, 100 = avidité extrême).",
        interpretation="Aide à situer le positionnement psychologique sans constituer un signal de timing isolé.",
        keywords=("sentiment", "fear", "greed", "risque"),
    ),
    IndicatorSpec(
        id="stlfsi",
        name="St. Louis Financial Stress",
        tab="overview",
        subtab=None,
        category="Risque & Sentiment",
        series_id="FRED_PUBLIC_STLFSI4",
        unit="idx",
        format_kind="number",
        definition="Indice hebdomadaire de stress financier de la Fed de St. Louis (moyenne historique = 0).",
        interpretation="Valeurs négatives : conditions financières détendues ; > 0 : tensions croissantes ; > 1 : stress sévère.",
        keywords=("stress", "financier", "fed", "risque"),
    ),
    # --- Macro Monitor ---
    IndicatorSpec(
        id="us_cpi_yoy",
        name="US CPI Inflation (YoY)",
        tab="overview",
        subtab=None,
        category="Inflation",
        series_id="FRED_PUBLIC_CPIAUCSL",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        transform="yoy_monthly",
        default_period="10Y",
        definition="Variation annuelle (%) de l'indice des prix à la consommation américain (CPI-U).",
        interpretation="Mesure principale de l'inflation globale aux États-Unis (cible Fed autour de 2 %).",
        keywords=("inflation", "cpi", "us", "prix"),
    ),
    IndicatorSpec(
        id="us_core_cpi_yoy",
        name="US Core CPI (YoY)",
        tab="overview",
        subtab=None,
        category="Inflation",
        series_id="FRED_PUBLIC_CPILFESL",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        transform="yoy_monthly",
        default_period="10Y",
        definition="Inflation américaine hors alimentation et énergie (YoY %).",
        interpretation="Capte la persistance sous-jacente des prix dans les services et biens cœur.",
        keywords=("inflation", "core", "cpi", "us"),
    ),
    IndicatorSpec(
        id="ea_hicp_yoy",
        name="Zone Euro HICP (YoY)",
        tab="overview",
        subtab=None,
        category="Inflation",
        series_id="ECB_ICP_M_U2_N_000000_4_ANR",
        currency="EUR",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="10Y",
        definition="Indice harmonisé des prix à la consommation (IPCH) en zone euro, variation annuelle (%).",
        interpretation="Indicateur officiel suivi par la BCE pour son mandat de stabilité des prix (2 %).",
        keywords=("inflation", "hicp", "euro", "bce", "europe"),
    ),
    IndicatorSpec(
        id="us_unemployment",
        name="Taux de chômage US",
        tab="overview",
        subtab=None,
        category="Emploi",
        series_id="FRED_PUBLIC_UNRATE",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="10Y",
        definition="Taux de chômage mensuel américain (BLS, U-3).",
        interpretation="Une remontée rapide de +0,5 pt par rapport au plus bas récent signale un refroidissement cyclique.",
        keywords=("chomage", "emploi", "unemployment", "us"),
    ),
    IndicatorSpec(
        id="ea_unemployment",
        name="Taux de chômage Zone Euro",
        tab="overview",
        subtab=None,
        category="Emploi",
        series_id="EUROSTAT_EA21_UNEMPLOYMENT_M",
        currency="EUR",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="10Y",
        definition="Taux de chômage mensuel désaisonnalisé de la zone euro (Eurostat).",
        interpretation="Reflète la santé du marché du travail européen et les tensions salariales.",
        keywords=("chomage", "emploi", "euro", "europe"),
    ),
    # --- Fixed Income : Sovereign Yields ---
    IndicatorSpec(
        id="us_2y",
        name="US Treasury 2Y",
        tab="markets",
        subtab="fixed_income",
        category="Taux Souverains",
        series_id="UST_NOMINAL_2Y",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="5Y",
        definition="Rendement nominal par yield des obligations du Trésor américain à 2 ans.",
        interpretation="Très sensible aux anticipations de politique monétaire de la Réserve fédérale.",
        keywords=("taux", "us", "2y", "treasury", "obligations"),
    ),
    IndicatorSpec(
        id="us_10y",
        name="US Treasury 10Y",
        tab="markets",
        subtab="fixed_income",
        category="Taux Souverains",
        series_id="UST_NOMINAL_10Y",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="5Y",
        definition="Rendement nominal par yield des obligations du Trésor américain à 10 ans.",
        interpretation="Taux sans risque mondial de référence pour l'actualisation des actifs financiers.",
        keywords=("taux", "us", "10y", "treasury", "obligations"),
    ),
    IndicatorSpec(
        id="us_30y",
        name="US Treasury 30Y",
        tab="markets",
        subtab="fixed_income",
        category="Taux Souverains",
        series_id="UST_NOMINAL_30Y",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="5Y",
        definition="Rendement nominal par yield des obligations du Trésor américain à 30 ans.",
        interpretation="Incorpore les anticipations de croissance long terme, d'inflation et de prime de terme budgétaire.",
        keywords=("taux", "us", "30y", "treasury", "obligations"),
    ),
    IndicatorSpec(
        id="ea_aaa_2y",
        name="Zone Euro AAA 2Y",
        tab="markets",
        subtab="fixed_income",
        category="Taux Souverains",
        series_id="ECB_YC_B_U2_EUR_4F_G_N_A_SV_C_YM_PY_2Y",
        currency="EUR",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="5Y",
        definition="Rendement par yield BCE 2 ans des émetteurs souverains AAA de la zone euro.",
        interpretation="Ancre courte des anticipations de taux directeurs de la BCE.",
        keywords=("taux", "euro", "aaa", "2y", "bce", "obligations"),
    ),
    IndicatorSpec(
        id="ea_aaa_10y",
        name="Zone Euro AAA 10Y",
        tab="markets",
        subtab="fixed_income",
        category="Taux Souverains",
        series_id="ECB_YC_B_U2_EUR_4F_G_N_A_SV_C_YM_PY_10Y",
        currency="EUR",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="5Y",
        definition="Rendement par yield BCE 10 ans des émetteurs souverains AAA de la zone euro.",
        interpretation="Taux de référence sans risque long terme en euros (proche du Bund allemand).",
        keywords=("taux", "euro", "aaa", "10y", "bund", "bce", "obligations"),
    ),
    IndicatorSpec(
        id="ea_aaa_30y",
        name="Zone Euro AAA 30Y",
        tab="markets",
        subtab="fixed_income",
        category="Taux Souverains",
        series_id="ECB_YC_B_U2_EUR_4F_G_N_A_SV_C_YM_PY_30Y",
        currency="EUR",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="5Y",
        definition="Rendement par yield BCE 30 ans des émetteurs souverains AAA de la zone euro.",
        interpretation="Mesure le coût de financement très long terme de la zone euro core.",
        keywords=("taux", "euro", "aaa", "30y", "bce"),
    ),
    # --- Fixed Income : Real Yields & Breakevens ---
    IndicatorSpec(
        id="us_real_10y",
        name="US TIPS Real Yield 10Y",
        tab="markets",
        subtab="fixed_income",
        category="Taux Réels",
        series_id="UST_REAL_10Y",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="5Y",
        definition="Rendement réel à 10 ans des obligations américaines indexées sur l'inflation (TIPS).",
        interpretation="Un taux réel élevé pèse sur l'or et les valeurs de croissance ; un taux réel bas ou négatif les soutient.",
        keywords=("tips", "reel", "real yield", "10y", "us"),
    ),
    IndicatorSpec(
        id="us_real_5y",
        name="US TIPS Real Yield 5Y",
        tab="markets",
        subtab="fixed_income",
        category="Taux Réels",
        series_id="UST_REAL_5Y",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="5Y",
        definition="Rendement réel à 5 ans des TIPS américains.",
        interpretation="Reflète le degré de restriction monétaire réel sur le moyen terme.",
        keywords=("tips", "reel", "5y", "us"),
    ),
    IndicatorSpec(
        id="us_breakeven_10y",
        name="US 10Y Breakeven Inflation",
        tab="markets",
        subtab="fixed_income",
        category="Anticipations d'Inflation",
        series_id="FRED_PUBLIC_T10YIE",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="5Y",
        definition="Point mort d'inflation à 10 ans (écart entre Treasury nominal 10Y et TIPS 10Y).",
        interpretation="Mesure l'inflation moyenne anticipée par le marché obligataire sur les 10 prochaines années.",
        keywords=("breakeven", "inflation", "10y", "anticipations"),
    ),
    IndicatorSpec(
        id="us_breakeven_5y",
        name="US 5Y Breakeven Inflation",
        tab="markets",
        subtab="fixed_income",
        category="Anticipations d'Inflation",
        series_id="FRED_PUBLIC_T5YIE",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="5Y",
        definition="Point mort d'inflation à 5 ans sur le marché obligataire américain.",
        interpretation="Plus réactif aux chocs pétroliers et cycliques que le breakeven 10 ans.",
        keywords=("breakeven", "inflation", "5y", "anticipations"),
    ),
    # --- Fixed Income : Curve Spreads ---
    IndicatorSpec(
        id="us_10y_2y",
        name="Pente US 10Y–2Y",
        tab="markets",
        subtab="fixed_income",
        category="Spreads de Courbe",
        currency="USD",
        unit="pb",
        format_kind="signed_bps",
        y_suffix=" pb",
        default_period="5Y",
        definition="Écart entre les taux souverains américains 10 ans et 2 ans, en points de base.",
        interpretation="Une pente négative (inversion) précède historiquement les ralentissements ; la repenchée marque souvent la transition de cycle.",
        keywords=("spread", "pente", "curve", "10y-2y", "inversion", "recession"),
        builder=lambda s: _build_spread(s, "UST_NOMINAL_10Y", "UST_NOMINAL_2Y"),
    ),
    IndicatorSpec(
        id="us_10y_3m",
        name="Pente US 10Y–3M",
        tab="markets",
        subtab="fixed_income",
        category="Spreads de Courbe",
        currency="USD",
        unit="pb",
        format_kind="signed_bps",
        y_suffix=" pb",
        default_period="5Y",
        definition="Écart entre les taux américains 10 ans et 3 mois (pb).",
        interpretation="Indicateur de référence de la Fed de New York pour les probabilités de récession à 12 mois.",
        keywords=("spread", "pente", "10y-3m", "recession"),
        builder=lambda s: _build_spread(s, "UST_NOMINAL_10Y", "UST_NOMINAL_3M"),
    ),
    IndicatorSpec(
        id="us_30y_10y",
        name="Pente US 30Y–10Y",
        tab="markets",
        subtab="fixed_income",
        category="Spreads de Courbe",
        currency="USD",
        unit="pb",
        format_kind="signed_bps",
        y_suffix=" pb",
        default_period="5Y",
        definition="Écart entre les taux américains 30 ans et 10 ans (pb).",
        interpretation="Mesure la prime de terme sur la partie très longue de la courbe.",
        keywords=("spread", "pente", "30y-10y"),
        builder=lambda s: _build_spread(s, "UST_NOMINAL_30Y", "UST_NOMINAL_10Y"),
    ),
    IndicatorSpec(
        id="ea_10y_2y",
        name="Pente Zone Euro AAA 10Y–2Y",
        tab="markets",
        subtab="fixed_income",
        category="Spreads de Courbe",
        currency="EUR",
        unit="pb",
        format_kind="signed_bps",
        y_suffix=" pb",
        default_period="5Y",
        definition="Écart entre les taux BCE AAA 10 ans et 2 ans (pb).",
        interpretation="Reflète la pentification ou l'inversion de la courbe souveraine européenne core.",
        keywords=("spread", "pente", "euro", "10y-2y"),
        builder=lambda s: _build_spread(
            s,
            "ECB_YC_B_U2_EUR_4F_G_N_A_SV_C_YM_PY_10Y",
            "ECB_YC_B_U2_EUR_4F_G_N_A_SV_C_YM_PY_2Y",
        ),
    ),
    IndicatorSpec(
        id="ea_all_vs_aaa_10y",
        name="Spread Zone Euro All-Issuers vs AAA 10Y",
        tab="markets",
        subtab="fixed_income",
        category="Spreads Souverains",
        currency="EUR",
        unit="pb",
        format_kind="bps",
        y_suffix=" pb",
        default_period="5Y",
        definition="Écart de rendement 10 ans entre tous les émetteurs souverains zone euro et les seuls émetteurs AAA (BCE).",
        interpretation="Mesure la prime de risque souveraine périphérique / fragmentation au sein de la zone euro.",
        keywords=("spread", "euro", "souverain", "fragmentation", "bce"),
        builder=lambda s: _build_spread(
            s,
            "ECB_YC_B_U2_EUR_4F_G_N_C_SV_C_YM_PY_10Y",
            "ECB_YC_B_U2_EUR_4F_G_N_A_SV_C_YM_PY_10Y",
        ),
    ),
    IndicatorSpec(
        id="us_ea_10y_diff",
        name="Différentiel US 10Y − Zone Euro AAA 10Y",
        tab="markets",
        subtab="fixed_income",
        category="Spreads Internationaux",
        currency="USD/EUR",
        unit="pb",
        format_kind="signed_bps",
        y_suffix=" pb",
        default_period="5Y",
        definition="Écart de rendement souverain 10 ans entre États-Unis et Zone Euro AAA (pb).",
        interpretation="Moteur structurel majeur du taux de change EUR/USD et des flux obligataires transatlantiques.",
        keywords=("spread", "transatlantique", "us", "euro", "10y"),
        builder=lambda s: _build_spread(
            s,
            "UST_NOMINAL_10Y",
            "ECB_YC_B_U2_EUR_4F_G_N_A_SV_C_YM_PY_10Y",
        ),
    ),
    # --- Fixed Income : Credit & Money Market ---
    IndicatorSpec(
        id="us_hy_oas",
        name="US High Yield OAS",
        tab="markets",
        subtab="fixed_income",
        category="Crédit High Yield",
        series_id="FRED_PUBLIC_BAMLH0A0HYM2",
        currency="USD",
        unit="pb",
        format_kind="bps",
        y_suffix=" pb",
        scale=100.0,
        default_period="5Y",
        definition="Option-Adjusted Spread de l'indice ICE BofA US High Yield (en points de base).",
        interpretation="Sous 350 pb : crédit cher/calme ; 400–550 pb : prudence ; > 600 pb : stress de crédit marqué.",
        keywords=("hy", "high yield", "credit", "spread", "oas"),
    ),
    IndicatorSpec(
        id="us_ig_oas",
        name="US Investment Grade OAS",
        tab="markets",
        subtab="fixed_income",
        category="Crédit Investment Grade",
        series_id="FRED_PUBLIC_BAMLC0A0CM",
        currency="USD",
        unit="pb",
        format_kind="bps",
        y_suffix=" pb",
        scale=100.0,
        default_period="5Y",
        definition="Option-Adjusted Spread de l'indice ICE BofA US Corporate Investment Grade (pb).",
        interpretation="Prime demandée sur la dette d'entreprises de bonne qualité par rapport aux Treasuries.",
        keywords=("ig", "investment grade", "credit", "spread", "oas"),
    ),
    IndicatorSpec(
        id="us_bbb_oas",
        name="US Corporate BBB OAS",
        tab="markets",
        subtab="fixed_income",
        category="Crédit Investment Grade",
        series_id="FRED_PUBLIC_BAMLC0A4CBBB",
        currency="USD",
        unit="pb",
        format_kind="bps",
        y_suffix=" pb",
        scale=100.0,
        default_period="5Y",
        definition="Spread OAS des obligations corporate américaines notées BBB (pb).",
        interpretation="Segment frontière de l'Investment Grade, premier à réagir en cas de dégradation du cycle crédit.",
        keywords=("bbb", "ig", "credit", "spread"),
    ),
    IndicatorSpec(
        id="us_bb_oas",
        name="US High Yield BB OAS",
        tab="markets",
        subtab="fixed_income",
        category="Crédit High Yield",
        series_id="FRED_PUBLIC_BAMLH0A1HYBB",
        currency="USD",
        unit="pb",
        format_kind="bps",
        y_suffix=" pb",
        scale=100.0,
        default_period="5Y",
        definition="Spread OAS du segment BB (meilleure qualité du High Yield américain, pb).",
        interpretation="Indicateur plus propre du risque crédit corporate hors défauts extrêmes CCC.",
        keywords=("bb", "hy", "high yield", "credit"),
    ),
    IndicatorSpec(
        id="fed_funds",
        name="Fed Funds Effective Rate",
        tab="markets",
        subtab="fixed_income",
        category="Monétaire",
        series_id="FRED_PUBLIC_DFF",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="5Y",
        definition="Taux effectif au jour le jour des fonds fédéraux américains.",
        interpretation="Ancre directe de la politique monétaire de la Fed et du coût du cash en USD.",
        keywords=("fed", "funds", "taux", "monetaire", "cash"),
    ),
    IndicatorSpec(
        id="sofr",
        name="SOFR (Overnight USD)",
        tab="markets",
        subtab="fixed_income",
        category="Monétaire",
        series_id="NYFED_SOFR",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="5Y",
        definition="Secured Overnight Financing Rate publié par la Fed de New York.",
        interpretation="Taux de référence garanti du marché monétaire américain (remplaçant du LIBOR).",
        keywords=("sofr", "monetaire", "cash", "usd"),
    ),
    IndicatorSpec(
        id="estr",
        name="€STR (Overnight EUR)",
        tab="markets",
        subtab="fixed_income",
        category="Monétaire",
        series_id="ECB_ESTR_RATE",
        currency="EUR",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="5Y",
        definition="Euro Short-Term Rate publié quotidiennement par la Banque Centrale Européenne.",
        interpretation="Taux sans risque au jour le jour de référence en zone euro.",
        keywords=("estr", "euro", "bce", "monetaire", "cash"),
    ),
    # --- House Composite Indicators (V1) ---
    IndicatorSpec(
        id="custom_bond_stress",
        name="Stress Obligataire",
        tab="markets",
        subtab="fixed_income",
        category="Indicateur Maison · Crédit & Taux",
        currency="USD",
        unit="/ 100",
        format_kind="score",
        y_suffix="/100",
        custom=True,
        default_period="5Y",
        definition="Score maison (0–100) combinant à parts égales les percentiles causaux de l'inversion 10Y–2Y, du spread crédit corporate (HY OAS ou BAA–10Y long terme) et de la volatilité obligataire (MOVE).",
        interpretation="0–35 : détente obligataire ; 35–65 : régime intermédiaire ; > 65 : tensions sur la courbe et/ou le crédit.",
        keywords=("maison", "stress", "obligataire", "credit", "composite"),
        builder=_build_bond_stress,
    ),
    IndicatorSpec(
        id="custom_market_risk",
        name="Baromètre Risque Marché",
        tab="overview",
        subtab=None,
        category="Indicateur Maison · Risque",
        unit="/ 100",
        format_kind="score",
        y_suffix="/100",
        custom=True,
        default_period="3Y",
        definition="Score maison (0–100) combinant les percentiles causaux du VIX, du ratio VIX/VIX3M, du St. Louis Financial Stress Index et du HY OAS.",
        interpretation="Synthétise la nervosité cross-asset. > 70 traduit un stress généralisé ; < 30 un environnement calme/euphorique.",
        keywords=("maison", "risque", "barometre", "stress", "vix", "composite"),
        builder=_build_market_risk,
    ),
    IndicatorSpec(
        id="custom_real_policy_us",
        name="Taux Directeur Réel US",
        tab="markets",
        subtab="fixed_income",
        category="Indicateur Maison · Monétaire",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        custom=True,
        default_period="10Y",
        definition="Taux directeur effectif américain (Fed Funds) moins inflation annuelle US CPI (YoY).",
        interpretation="Positif élevé : politique monétaire restrictive ; négatif : politique accommodante en termes réels.",
        keywords=("maison", "taux reel", "fed", "inflation", "monetaire"),
        builder=lambda s: _build_real_policy(
            s, "FRED_PUBLIC_DFF", "FRED_PUBLIC_CPIAUCSL", inflation_is_index=True, currency="USD",
        ),
    ),
    IndicatorSpec(
        id="custom_real_policy_ea",
        name="Taux Directeur Réel Zone Euro",
        tab="markets",
        subtab="fixed_income",
        category="Indicateur Maison · Monétaire",
        currency="EUR",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        custom=True,
        default_period="10Y",
        definition="Taux €STR de la BCE moins inflation annuelle HICP zone euro (YoY).",
        interpretation="Évalue le caractère restrictif ou accommodant de la politique monétaire européenne en termes réels.",
        keywords=("maison", "taux reel", "bce", "estr", "euro", "inflation"),
        builder=lambda s: _build_real_policy(
            s, "ECB_ESTR_RATE", "ECB_ICP_M_U2_N_000000_4_ANR", inflation_is_index=False, currency="EUR",
        ),
    ),
    IndicatorSpec(
        id="custom_macro_regime",
        name="Régime Macroéconomique (4 Quadrants)",
        tab="overview",
        subtab=None,
        category="Indicateur Maison · Cycles",
        currency="USD",
        unit="pp",
        format_kind="signed_pp",
        y_suffix=" pp",
        custom=True,
        default_period="10Y",
        definition="Classification en 4 quadrants croisant accélération de la production industrielle US (YoY vs 6M) et impulsion d'inflation (CPI 6M annualisé − CPI YoY).",
        interpretation="Permet de situer le cycle entre Expansion, Surchauffe, Stagflation et Ralentissement sans dépendre d'un indicateur unique.",
        keywords=("maison", "regime", "cycle", "macro", "quadrant", "stagflation", "expansion"),
        builder=_build_macro_regime,
    ),
)

from portfolio_engine.terminal.specs_analytics import ANALYTICS_SPECS  # noqa: E402
from portfolio_engine.terminal.specs_econ1 import WAVE3_SPECS  # noqa: E402
from portfolio_engine.terminal.specs_econ2 import WAVE4_SPECS  # noqa: E402
from portfolio_engine.terminal.specs_equities import WAVE1_SPECS  # noqa: E402
from portfolio_engine.terminal.specs_markets2 import WAVE2_SPECS  # noqa: E402

ALL_SPECS: tuple[IndicatorSpec, ...] = (
    *INDICATOR_SPECS,
    *WAVE1_SPECS,
    *WAVE2_SPECS,
    *WAVE3_SPECS,
    *WAVE4_SPECS,
    *ANALYTICS_SPECS,
)
SPECS_BY_ID: dict[str, IndicatorSpec] = {spec.id: spec for spec in ALL_SPECS}


def load_recession_spans() -> list[tuple[str, str]]:
    """Return NBER US recession (start, end) spans when FRED_PUBLIC_USREC is present in FDE."""
    from portfolio_engine.terminal import analytics_math as am

    usrec = _loaded("FRED_PUBLIC_USREC")
    if usrec is None:
        return []
    return am.extract_recession_spans(usrec.values)


def resolve_indicator(indicator_id: str) -> ResolvedIndicator | None:
    """Resolve any registered indicator into its computed series and provenance."""
    spec = SPECS_BY_ID.get(indicator_id)
    if spec is None:
        return None
    if spec.builder is not None:
        return spec.builder(spec)
    return _build_standard(spec)
