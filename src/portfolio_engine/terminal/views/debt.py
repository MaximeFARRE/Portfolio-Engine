"""Economics -> Debt & Fiscal view: public debt/GDP, US Treasury debt & BIS private credit/GDP."""

from __future__ import annotations

from portfolio_engine.terminal import analytics_math as am
from portfolio_engine.terminal import calc
from portfolio_engine.terminal.contracts import (
    BarChartData,
    BarItem,
    KpiItem,
    Period,
    SeriesLine,
    TableColumn,
    TableRow,
    TerminalPanel,
)
from portfolio_engine.terminal.indicators import load_recession_spans, resolve_indicator
from portfolio_engine.terminal.store import load_series

_PUBLIC_DEBT_WB: tuple[tuple[str, str, str, str], ...] = (
    ("États-Unis", "WB_USA_GC_DOD_TOTL_GD_ZS", "USD", "#ff9800"),
    ("Royaume-Uni", "WB_GBR_GC_DOD_TOTL_GD_ZS", "GBP", "#4da3ff"),
    ("Espagne", "WB_ESP_GC_DOD_TOTL_GD_ZS", "EUR", "#22c55e"),
    ("Canada", "WB_CAN_GC_DOD_TOTL_GD_ZS", "CAD", "#ffd54f"),
    ("Australie", "WB_AUS_GC_DOD_TOTL_GD_ZS", "AUD", "#b388ff"),
    ("Brésil", "WB_BRA_GC_DOD_TOTL_GD_ZS", "BRL", "#26c6da"),
    ("Inde", "WB_IND_GC_DOD_TOTL_GD_ZS", "INR", "#ff8a65"),
)

_PRIVATE_DEBT_BIS: tuple[tuple[str, str, str, str], ...] = (
    ("États-Unis", "BIS_CREDIT_PRIVATE_GDP_US", "USD", "#ff9800"),
    ("Zone Euro", "BIS_CREDIT_PRIVATE_GDP_XM", "EUR", "#4da3ff"),
    ("Royaume-Uni", "BIS_CREDIT_PRIVATE_GDP_GB", "GBP", "#22c55e"),
    ("Japon", "BIS_CREDIT_PRIVATE_GDP_JP", "JPY", "#ffd54f"),
    ("Chine", "BIS_CREDIT_PRIVATE_GDP_CN", "CNY", "#ff5c5c"),
)


def build_debt_panels(
    *,
    period: Period | None = None,
    panel_periods: dict[str, Period] | None = None,
) -> tuple[list[TerminalPanel], list[str]]:
    """Build Economics -> Debt & Fiscal panels (long-term 10Y-MAX structural horizons)."""
    overrides = panel_periods or {}

    def _p(panel_id: str, default: Period = "MAX") -> Period:
        return overrides.get(panel_id) or period or default

    panels: list[TerminalPanel] = []
    warnings: list[str] = []

    # 1. KPI Strip
    kpis: list[KpiItem] = []
    us_tot = load_series("US_DEBT_TREASURY", currency_hint="USD")
    us_pub = load_series("US_DEBT_HELD_PUBLIC_TREASURY", currency_hint="USD")
    if us_tot is not None:
        v = float(us_tot.values.iloc[-1]) / 1e12
        y1 = calc.value_on_or_before(us_tot.values, us_tot.values.index[-1] - calc._OFFSETS["1Y"])
        d1y = (float(us_tot.values.iloc[-1]) - y1) / 1e12 if y1 is not None else None
        kpis.append(
            KpiItem(
                id="us_public_debt",
                label="Dette Fédérale US Totale",
                value=round(v, 2),
                formatted=f"{v:.2f} T$",
                delta=round(d1y, 2) if d1y is not None else None,
                delta_formatted=f"{d1y:+.2f} T$" if d1y is not None else None,
                delta_tone=calc.tone_for_delta(d1y, invert=True),
                delta_label="1A",
                currency="USD",
                date=us_tot.last_date,
                frequency="J",
                indicator_id="us_public_debt",
            )
        )
    if us_pub is not None:
        v = float(us_pub.values.iloc[-1]) / 1e12
        kpis.append(
            KpiItem(
                id="us_debt_public",
                label="Dette US Détenue par le Public",
                value=round(v, 2),
                formatted=f"{v:.2f} T$",
                currency="USD",
                date=us_pub.last_date,
                frequency="J",
            )
        )
    for label, sid, ccy, _ in _PUBLIC_DEBT_WB[:2]:
        src = load_series(sid, currency_hint=ccy)
        if src is not None:
            v = float(src.values.iloc[-1])
            d1 = calc.latest_delta(src.values, 1)
            kpis.append(
                KpiItem(
                    id=sid,
                    label=f"Dette Publique {label} (% PIB)",
                    value=round(v, 1),
                    formatted=f"{v:.1f} %",
                    delta=round(d1, 1) if d1 is not None else None,
                    delta_formatted=f"{d1:+.1f} pp" if d1 is not None else None,
                    delta_tone=calc.tone_for_delta(d1, invert=True),
                    delta_label="1A",
                    currency=ccy,
                    date=src.last_date,
                    frequency="A",
                )
            )
    for label, sid, ccy, _ in _PRIVATE_DEBT_BIS[:4]:
        src = load_series(sid, currency_hint=ccy)
        if src is not None:
            v = float(src.values.iloc[-1])
            kpis.append(
                KpiItem(
                    id=sid,
                    label=f"Dette Privée {label} (% PIB)",
                    value=round(v, 1),
                    formatted=f"{v:.1f} %",
                    currency=ccy,
                    date=src.last_date,
                    frequency="T",
                    indicator_id="bis_private_debt_us" if sid == "BIS_CREDIT_PRIVATE_GDP_US" else None,
                )
            )
    # 1b. Add fiscal sustainability & Euro debt KPIs into the top strip
    for ind_id, lbl in (
        ("us_r_minus_g", "Dynamique US (r − g)"),
        ("us_interest_to_receipts", "Intérêts / Recettes US"),
        ("us_fiscal_deficit_gdp", "Déficit US (% PIB)"),
        ("fr_gov_debt_gdp", "Dette Pub. France (% PIB)"),
        ("bis_credit_gap_us", "BIS Credit Gap US"),
    ):
        res = resolve_indicator(ind_id)
        if res is not None and not res.values.empty:
            v = float(res.values.iloc[-1])
            kpis.append(
                KpiItem(
                    id=ind_id,
                    label=lbl,
                    value=round(v, 2),
                    formatted=calc.format_value(v, res.format_kind),
                    delta_tone=calc.tone_for_delta(v, invert=True),
                    currency=res.currency,
                    unit=res.unit,
                    date=res.values.index[-1].date().isoformat(),
                    frequency=res.frequency,
                    custom=True,
                    indicator_id=ind_id,
                )
            )
    if kpis:
        panels.append(
            TerminalPanel(
                id="debt_kpi_strip",
                title="Endettement Public & Privé — Repères Structurels",
                subtitle="Dette fédérale US (Treasury Fiscal), dette publique/PIB (World Bank) et dette privée/PIB (BRI)",
                kind="kpi_strip",
                span=12,
                default_period="MAX",
                effective_period=period or "MAX",
                kpis=kpis,
            )
        )

    # 2. Public Debt % GDP Long-Term History (span 6) + US Federal Debt Trillions USD (span 6)
    p_pub = _p("debt_public_gdp_chart", "20Y")
    pub_lines: list[SeriesLine] = []
    for label, sid, ccy, color in _PUBLIC_DEBT_WB[:5]:
        src = load_series(sid, currency_hint=ccy)
        if src is not None:
            win = calc.slice_period(src.values, p_pub)
            if not win.empty:
                pub_lines.append(SeriesLine(name=label, points=calc.downsample_points(win), color=color, unit="% PIB"))
    if pub_lines:
        panels.append(
            TerminalPanel(
                id="debt_public_gdp_chart",
                title="Dette Publique Centrale (% du PIB — Horizon Long)",
                subtitle="Trajectoires structurelles souveraines (World Bank, % du PIB)",
                kind="timeseries",
                span=6,
                default_period="20Y",
                effective_period=p_pub,
                unit="% PIB",
                y_suffix="%",
                reference_line=100.0,
                series=pub_lines,
            )
        )

    p_us = _p("debt_us_treasury_chart", "20Y")
    us_lines: list[SeriesLine] = []
    for label, sid, color, dashed in (
        ("Dette Fédérale Totale (T$)", "US_DEBT_TREASURY", "#ff9800", False),
        ("Détenue par le Public (T$)", "US_DEBT_HELD_PUBLIC_TREASURY", "#4da3ff", False),
        ("Intragouvernementale (T$)", "US_DEBT_INTRAGOV_TREASURY", "#90a4ae", True),
    ):
        src = load_series(sid, currency_hint="USD")
        if src is not None:
            scaled = src.values / 1e12
            win = calc.slice_period(scaled, p_us)
            if not win.empty:
                us_lines.append(SeriesLine(name=label, points=calc.downsample_points(win), color=color, dashed=dashed, currency="USD", unit="T$"))
    if us_lines:
        panels.append(
            TerminalPanel(
                id="debt_us_treasury_chart",
                title="Encours de la Dette Fédérale Américaine (Trillions USD)",
                subtitle="Décomposition dette détenue par le public vs intragouvernementale (US Treasury)",
                kind="timeseries",
                span=6,
                default_period="20Y",
                effective_period=p_us,
                currency="USD",
                unit="T$",
                y_suffix=" T$",
                indicator_id="us_public_debt",
                series=us_lines,
            )
        )

    # 2b. Debt Sustainability r - g (US 10Y - Nominal GDP YoY, span 6) + BIS Credit-to-GDP Gap (One-Sided HP Filter, span 6)
    rec_spans = load_recession_spans()
    p_rg = _p("debt_r_minus_g", "20Y")
    rg_res = resolve_indicator("us_r_minus_g")
    if rg_res is not None and not rg_res.values.empty:
        win_rg = calc.slice_period(rg_res.values, p_rg)
        if not win_rg.empty:
            panels.append(
                TerminalPanel(
                    id="debt_r_minus_g",
                    title="Soutenabilité de la Dette US : Dynamique r − g (US 10Y − PIB Nominal)",
                    subtitle="> 0 pp (rouge) : effet boule de neige où les taux dépassent la croissance nominale ; < 0 pp : dilution mécanique de la dette",
                    kind="timeseries",
                    span=6,
                    default_period="20Y",
                    effective_period=p_rg,
                    currency="USD",
                    unit="pp",
                    y_suffix=" pp",
                    custom=True,
                    indicator_id="us_r_minus_g",
                    reference_line=0.0,
                    recession_spans=rec_spans,
                    series=[
                        SeriesLine(
                            name="US r − g (pp)",
                            points=calc.downsample_points(win_rg),
                            color="#ff5c5c",
                            kind="baseline",
                            baseline_value=0.0,
                            invert_colors=True,
                            currency="USD",
                            indicator_id="us_r_minus_g",
                        )
                    ],
                )
            )

    p_gap = _p("debt_bis_credit_gap", "MAX")
    gap_lines: list[SeriesLine] = []
    for label, sid, ccy, color in (
        ("États-Unis", "BIS_CREDIT_PRIVATE_GDP_US", "USD", "#ff9800"),
        ("Zone Euro", "BIS_CREDIT_PRIVATE_GDP_XM", "EUR", "#4da3ff"),
        ("Chine", "BIS_CREDIT_PRIVATE_GDP_CN", "CNY", "#ff5c5c"),
        ("Japon", "BIS_CREDIT_PRIVATE_GDP_JP", "JPY", "#ffd54f"),
    ):
        src = load_series(sid, currency_hint=ccy)
        if src is None:
            continue
        gap = am.hp_filter_one_sided_gap(src.values, lamb=400_000.0, min_periods=20)
        if not gap.empty:
            win_g = calc.slice_period(gap, p_gap)
            if not win_g.empty:
                gap_lines.append(
                    SeriesLine(
                        name=label,
                        points=calc.downsample_points(win_g),
                        color=color,
                        unit="pp",
                        indicator_id="bis_credit_gap_us" if sid == "BIS_CREDIT_PRIVATE_GDP_US" else None,
                    )
                )
    if gap_lines:
        panels.append(
            TerminalPanel(
                id="debt_bis_credit_gap",
                title="BIS Credit-to-GDP Gap — Alerte Levier Privé (Filtre HP Unilatéral)",
                subtitle="Écart du crédit privé/PIB à sa tendance (λ = 400 000, strictement causal) — seuil officiel BRI d'alerte bancaire = +10 pp",
                kind="timeseries",
                span=6,
                default_period="MAX",
                effective_period=p_gap,
                unit="pp",
                y_suffix=" pp",
                custom=True,
                indicator_id="bis_credit_gap_us",
                reference_line=10.0,
                series=gap_lines,
            )
        )

    # 2c. US Fiscal Sustainability (Interest Payments / Tax Receipts & Deficit % GDP, span 6) + Eurostat Quarterly Public Debt (span 6)
    p_fisc = _p("debt_us_fiscal_burden", "MAX")
    intr_res = resolve_indicator("us_interest_to_receipts")
    def_res = resolve_indicator("us_fiscal_deficit_gdp")
    fisc_lines: list[SeriesLine] = []
    if intr_res is not None:
        w_i = calc.slice_period(intr_res.values, p_fisc)
        if not w_i.empty:
            fisc_lines.append(SeriesLine(name="Charge d'Intérêts / Recettes Fiscales (%)", points=calc.downsample_points(w_i), color="#ff5c5c", kind="area", currency="USD", indicator_id="us_interest_to_receipts"))
    if def_res is not None:
        w_d = calc.slice_period(def_res.values, p_fisc)
        if not w_d.empty:
            fisc_lines.append(SeriesLine(name="Solde Budgétaire US (% PIB)", points=calc.downsample_points(w_d), color="#4da3ff", dashed=True, currency="USD", indicator_id="us_fiscal_deficit_gdp"))
    if fisc_lines:
        panels.append(
            TerminalPanel(
                id="debt_us_fiscal_burden",
                title="Contrainte Budgétaire US — Intérêts / Recettes & Déficit (% PIB)",
                subtitle="Part des recettes fiscales absorbée par les intérêts (BEA depuis 1947) et solde fédéral % PIB (OMB)",
                kind="timeseries",
                span=6,
                default_period="MAX",
                effective_period=p_fisc,
                currency="USD",
                unit="%",
                y_suffix="%",
                custom=True,
                indicator_id="us_interest_to_receipts",
                reference_line=0.0,
                recession_spans=rec_spans,
                series=fisc_lines,
            )
        )

    p_eu_d = _p("debt_eurostat_pub", "MAX")
    eu_debt_lines: list[SeriesLine] = []
    for lbl, sid, color, ind_id in (
        ("Italie", "EUROSTAT_GOV_DEBT_GDP_IT", "#ff5c5c", None),
        ("France", "EUROSTAT_GOV_DEBT_GDP_FR", "#ff9800", "fr_gov_debt_gdp"),
        ("Espagne", "EUROSTAT_GOV_DEBT_GDP_ES", "#ffd54f", None),
        ("Zone Euro", "EUROSTAT_GOV_DEBT_GDP_EA21", "#4da3ff", "ea_gov_debt_gdp"),
        ("Allemagne", "EUROSTAT_GOV_DEBT_GDP_DE", "#22c55e", None),
    ):
        src = load_series(sid, currency_hint="EUR")
        if src is not None:
            w = calc.slice_period(src.values, p_eu_d)
            if not w.empty:
                eu_debt_lines.append(SeriesLine(name=lbl, points=calc.downsample_points(w), color=color, currency="EUR", unit="% PIB", indicator_id=ind_id))
    if eu_debt_lines:
        panels.append(
            TerminalPanel(
                id="debt_eurostat_pub",
                title="Dette Publique Zone Euro (% du PIB · Eurostat Trimestriel)",
                subtitle="Trajectoires consolidées Maastricht (Italie, France, Espagne, Zone Euro, Allemagne · seuil 60 %)",
                kind="timeseries",
                span=6,
                default_period="MAX",
                effective_period=p_eu_d,
                currency="EUR",
                unit="% PIB",
                y_suffix="%",
                reference_line=60.0,
                series=eu_debt_lines,
            )
        )

    # 2d. BIS Private Debt Service Ratios (span 6) + BIS Real Residential Property Prices since 1970 (span 6)
    dsr_items: list[BarItem] = []
    for lbl, sid in (
        ("France", "BIS_DSR_FR"),
        ("Chine", "BIS_DSR_CN"),
        ("Japon", "BIS_DSR_JP"),
        ("États-Unis", "BIS_DSR_US"),
        ("Royaume-Uni", "BIS_DSR_GB"),
        ("Allemagne", "BIS_DSR_DE"),
        ("Espagne", "BIS_DSR_ES"),
        ("Italie", "BIS_DSR_IT"),
    ):
        src = load_series(sid)
        if src is None or len(src.values) < 8:
            continue
        cur = float(src.values.iloc[-1])
        med = float(src.values.median())
        dsr_items.append(
            BarItem(
                id=f"dsr_{sid}",
                label=lbl,
                value=round(cur, 1),
                secondary_value=round(med, 1),
                secondary_label="Médiane hist.",
                color="#ff5c5c" if cur > med + 1.5 else "#4da3ff",
            )
        )
    dsr_items.sort(key=lambda it: it.value, reverse=True)
    if dsr_items:
        panels.append(
            TerminalPanel(
                id="debt_bis_dsr_bar",
                title="Ratio de Service de la Dette Privée — BIS DSR (% du Revenu)",
                subtitle="Part du revenu du secteur privé absorbée par intérêts + amortissements (barres) vs médiane historique (repères blancs)",
                kind="bar",
                span=6,
                default_period="MAX",
                effective_period="MAX",
                unit="%",
                custom=True,
                bar_chart=BarChartData(
                    orientation="vertical",
                    items=dsr_items,
                    suffix="%",
                    primary_legend="DSR Actuel (% revenu)",
                    secondary_legend="Médiane historique",
                ),
            )
        )

    p_rpp = _p("debt_real_housing_chart", "MAX")
    rpp_lines: list[SeriesLine] = []
    for lbl, sid, color, ind_id in (
        ("États-Unis", "BIS_RPP_REAL_US", "#ff9800", "bis_real_housing_us"),
        ("Zone Euro", "BIS_RPP_REAL_XM", "#4da3ff", None),
        ("France", "BIS_RPP_REAL_FR", "#22c55e", None),
        ("Allemagne", "BIS_RPP_REAL_DE", "#ffd54f", None),
    ):
        src = load_series(sid)
        if src is not None:
            w = calc.slice_period(src.values, p_rpp)
            if not w.empty:
                rpp_lines.append(SeriesLine(name=lbl, points=calc.downsample_points(w), color=color, indicator_id=ind_id))
    if rpp_lines:
        panels.append(
            TerminalPanel(
                id="debt_real_housing_chart",
                title="Cycle Immobilier Réel Long Terme (BRI · Base 2010 = 100)",
                subtitle="Prix résidentiels corrigés de l'inflation depuis 1970 (US, Zone Euro, France, Allemagne)",
                kind="timeseries",
                span=6,
                default_period="MAX",
                effective_period=p_rpp,
                indicator_id="bis_real_housing_us",
                reference_line=100.0,
                recession_spans=rec_spans,
                series=rpp_lines,
            )
        )

    # 3. Private Sector Non-Financial Debt % GDP (BIS) (span 6) + International Structural Debt Table (span 6)
    p_priv = _p("debt_private_bis_chart", "MAX")
    priv_lines: list[SeriesLine] = []
    for label, sid, ccy, color in _PRIVATE_DEBT_BIS:
        src = load_series(sid, currency_hint=ccy)
        if src is not None:
            win = calc.slice_period(src.values, p_priv)
            if not win.empty:
                priv_lines.append(SeriesLine(name=label, points=calc.downsample_points(win), color=color, unit="% PIB"))
    if priv_lines:
        panels.append(
            TerminalPanel(
                id="debt_private_bis_chart",
                title="Dette du Secteur Privé Non-Financier (% du PIB · BRI)",
                subtitle="Ménages et entreprises — cycle de levier long terme (USA, Zone Euro, UK, Japon, Chine)",
                kind="timeseries",
                span=6,
                default_period="MAX",
                effective_period=p_priv,
                unit="% PIB",
                y_suffix="%",
                series=priv_lines,
            )
        )

    debt_rows: list[TableRow] = []
    for label, sid, ccy, _ in _PUBLIC_DEBT_WB:
        src = load_series(sid, currency_hint=ccy)
        if src is None:
            continue
        v = float(src.values.iloc[-1])
        v10 = calc.value_on_or_before(src.values, src.values.index[-1] - calc._OFFSETS["10Y"])
        d10 = round(v - v10, 1) if v10 is not None else None
        pct = calc.historical_percentile(src.values)
        debt_rows.append(
            TableRow(
                id=sid,
                cells={
                    "country": label,
                    "ccy": ccy,
                    "debt_gdp": round(v, 1),
                    "d10y": d10,
                    "pct": round(pct, 1) if pct is not None else None,
                    "year": src.last_date[:4],
                },
            )
        )
    if debt_rows:
        panels.append(
            TerminalPanel(
                id="debt_intl_table",
                title="Dynamique d'Endettement Public Souverain (10 Ans)",
                subtitle="Dette centrale % PIB, dérive sur 10 ans (pp) et percentile historique (World Bank)",
                kind="table",
                span=6,
                default_period="MAX",
                effective_period=period or "MAX",
                table_columns=[
                    TableColumn(key="country", label="Pays", align="left", kind="text"),
                    TableColumn(key="ccy", label="Dev.", align="left", kind="badge"),
                    TableColumn(key="debt_gdp", label="Dette / PIB", kind="percent"),
                    TableColumn(key="d10y", label="Var. 10A", kind="delta_percent"),
                    TableColumn(key="pct", label="Percentile", kind="percentile"),
                    TableColumn(key="year", label="Année", kind="text"),
                ],
                table_rows=debt_rows,
            )
        )

    return panels, warnings
