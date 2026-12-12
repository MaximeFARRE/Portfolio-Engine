"""Markets -> Equities view: regional performance, trend, risk, valuation & equity risk premium."""

from __future__ import annotations

from portfolio_engine.terminal import analytics_math as am
from portfolio_engine.terminal import calc
from portfolio_engine.terminal.contracts import (
    BarChartData,
    BarItem,
    GeoMode,
    KpiItem,
    Period,
    ReferenceBand,
    SeriesLine,
    TableColumn,
    TableRow,
    TerminalPanel,
)
from portfolio_engine.terminal.indicators import load_recession_spans, resolve_indicator
from portfolio_engine.terminal.store import load_series

_REGION_MAP: dict[str, tuple[str, str, str, str | None]] = {
    "WORLD": ("MSCI World", "MSCI_WORLD_NET_USD", "USD", "msci_world"),
    "US": ("USA", "MSCI_USA_NET_USD", "USD", "msci_usa"),
    "EU": ("Europe", "MSCI_EUROPE_NET_USD", "USD", "msci_europe"),
    "EMU": ("Zone Euro", "MSCI_EMU_NET_USD", "USD", "msci_emu"),
    "JP": ("Japon", "MSCI_JAPAN_NET_USD", "USD", "msci_japan"),
    "CN": ("Chine", "MSCI_CHINA_NET_USD", "USD", "msci_china"),
    "EM": ("Émergents", "MSCI_EM_NET_USD", "USD", "msci_em"),
    "FR": ("France (CAC 40 NR)", "EURONEXT_CAC40_NR", "EUR", "cac40_nr"),
}

_TABLE_REGIONS: tuple[tuple[str, str, str, str | None], ...] = (
    ("MSCI World", "MSCI_WORLD_NET_USD", "USD", "msci_world"),
    ("USA", "MSCI_USA_NET_USD", "USD", "msci_usa"),
    ("Europe", "MSCI_EUROPE_NET_USD", "USD", "msci_europe"),
    ("Zone Euro (EMU)", "MSCI_EMU_NET_USD", "USD", "msci_emu"),
    ("France (CAC 40 NR)", "EURONEXT_CAC40_NR", "EUR", "cac40_nr"),
    ("Allemagne", "MSCI_GERMANY_NET_EUR", "EUR", "msci_germany"),
    ("Royaume-Uni", "MSCI_UK_NET_USD", "USD", "msci_uk"),
    ("Japon", "MSCI_JAPAN_NET_USD", "USD", "msci_japan"),
    ("Chine", "MSCI_CHINA_NET_USD", "USD", "msci_china"),
    ("Inde", "MSCI_INDIA_NET_USD", "USD", "msci_india"),
    ("Émergents", "MSCI_EM_NET_USD", "USD", "msci_em"),
)

_COLORS = ("#ff9800", "#4da3ff", "#22c55e", "#ffd54f", "#b388ff", "#26c6da", "#ff5c5c", "#f48fb1")


def _val_kpi(indicator_id: str, label: str, *, invert: bool = False) -> KpiItem | None:
    res = resolve_indicator(indicator_id)
    if res is None or res.values.empty:
        return None
    val = float(res.values.iloc[-1])
    delta = calc.latest_delta(res.values, 1)
    pct = calc.historical_percentile(res.values)
    dfmt = f"{delta:+.2f}" if delta is not None else None
    return KpiItem(
        id=indicator_id,
        label=label,
        value=round(val, 4),
        formatted=calc.format_value(val, res.format_kind),
        delta=round(delta, 4) if delta is not None else None,
        delta_formatted=dfmt,
        delta_tone=calc.tone_for_delta(delta, invert=invert),
        delta_label="1A",
        currency=res.currency,
        unit=res.unit,
        date=res.values.index[-1].date().isoformat(),
        frequency=res.frequency,
        custom=res.custom,
        indicator_id=indicator_id,
        percentile=round(pct, 1) if pct is not None else None,
    )


def build_equities_panels(
    *,
    period: Period | None = None,
    geo_mode: GeoMode = "focus",
    regions: list[str] | None = None,
    panel_periods: dict[str, Period] | None = None,
) -> tuple[list[TerminalPanel], list[str]]:
    """Build Markets -> Equities panels with Focus / Compare regional modes."""
    overrides = panel_periods or {}
    selected = [r.upper() for r in (regions or ["WORLD"]) if r.upper() in _REGION_MAP]
    if not selected:
        selected = ["WORLD"]
    is_compare = geo_mode == "compare" or len(selected) > 1
    focus_key = selected[0]

    def _p(panel_id: str, default: Period = "3Y") -> Period:
        return overrides.get(panel_id) or period or default

    panels: list[TerminalPanel] = []
    warnings: list[str] = []

    # 1. Top KPI strip
    top_kpis: list[KpiItem] = []
    if is_compare:
        for code in selected[:8]:
            label, sid, ccy, ind_id = _REGION_MAP[code]
            src = load_series(sid, currency_hint=ccy)
            if src is None:
                continue
            r1y = calc.period_return(src.values, "1Y")
            r1m = calc.period_return(src.values, "1M")
            top_kpis.append(
                KpiItem(
                    id=f"eq_cmp_{code}",
                    label=f"{label} (1A)",
                    value=round(r1y, 2) if r1y is not None else None,
                    formatted=calc.format_value(r1y, "signed_percent"),
                    delta=round(r1m, 2) if r1m is not None else None,
                    delta_formatted=calc.format_value(r1m, "signed_percent") if r1m is not None else None,
                    delta_tone=calc.tone_for_delta(r1m),
                    delta_label="1M",
                    currency=ccy,
                    unit="%",
                    date=src.last_date,
                    frequency=src.frequency,
                    indicator_id=ind_id,
                )
            )
    else:
        label, sid, ccy, ind_id = _REGION_MAP[focus_key]
        src = load_series(sid, currency_hint=ccy)
        if src is not None:
            r1m = calc.period_return(src.values, "1M")
            rytd = calc.period_return(src.values, "YTD")
            r1y = calc.period_return(src.values, "1Y")
            r3y = calc.period_return(src.values, "3Y")
            dist200 = calc.sma_distance(src.values, 200)
            vol63 = calc.annualized_volatility(src.values, 63)
            dd = calc.current_drawdown(src.values)
            trend_id = "custom_equity_trend_usa" if focus_key == "US" else "custom_equity_trend_world"
            trend_res = resolve_indicator(trend_id)
            top_kpis = [
                KpiItem(
                    id="eq_level",
                    label=f"{label} (Niveau)",
                    value=round(float(src.values.iloc[-1]), 2),
                    formatted=calc.format_value(float(src.values.iloc[-1]), "price"),
                    delta=calc.latest_pct_delta(src.values, 1),
                    delta_formatted=calc.format_value(calc.latest_pct_delta(src.values, 1), "signed_percent"),
                    delta_tone=calc.tone_for_delta(calc.latest_pct_delta(src.values, 1)),
                    delta_label="1J",
                    currency=ccy,
                    date=src.last_date,
                    frequency=src.frequency,
                    indicator_id=ind_id,
                ),
                KpiItem(
                    id="eq_ytd",
                    label="Performance YTD",
                    value=round(rytd, 2) if rytd is not None else None,
                    formatted=calc.format_value(rytd, "signed_percent"),
                    delta=round(r1m, 2) if r1m is not None else None,
                    delta_formatted=calc.format_value(r1m, "signed_percent") if r1m is not None else None,
                    delta_tone=calc.tone_for_delta(r1m),
                    delta_label="1M",
                    currency=ccy,
                    date=src.last_date,
                    frequency=src.frequency,
                    indicator_id=ind_id,
                ),
                KpiItem(
                    id="eq_1y",
                    label="Performance 1A",
                    value=round(r1y, 2) if r1y is not None else None,
                    formatted=calc.format_value(r1y, "signed_percent"),
                    delta=round(r3y, 2) if r3y is not None else None,
                    delta_formatted=calc.format_value(r3y, "signed_percent") if r3y is not None else None,
                    delta_tone=calc.tone_for_delta(r3y),
                    delta_label="3A",
                    currency=ccy,
                    date=src.last_date,
                    frequency=src.frequency,
                    indicator_id=ind_id,
                ),
                KpiItem(
                    id="eq_sma200",
                    label="Distance SMA 200J",
                    value=round(dist200, 2) if dist200 is not None else None,
                    formatted=calc.format_value(dist200, "signed_percent"),
                    delta_tone=calc.tone_for_delta(dist200),
                    currency=ccy,
                    date=src.last_date,
                    frequency=src.frequency,
                    indicator_id=ind_id,
                ),
                KpiItem(
                    id="eq_vol",
                    label="Volatilité 63J (ann.)",
                    value=round(vol63, 2) if vol63 is not None else None,
                    formatted=calc.format_value(vol63, "percent"),
                    currency=ccy,
                    date=src.last_date,
                    frequency=src.frequency,
                ),
                KpiItem(
                    id="eq_dd",
                    label="Drawdown Courant",
                    value=round(dd, 2) if dd is not None else None,
                    formatted=calc.format_value(dd, "signed_percent"),
                    delta_tone=calc.tone_for_delta(dd),
                    currency=ccy,
                    date=src.last_date,
                    frequency=src.frequency,
                ),
            ]
            if trend_res is not None and not trend_res.values.empty:
                tv = float(trend_res.values.iloc[-1])
                top_kpis.append(
                    KpiItem(
                        id=trend_id,
                        label="Score Tendance" + (" USA" if focus_key == "US" else " Monde"),
                        value=round(tv, 1),
                        formatted=calc.format_value(tv, "score"),
                        delta=calc.latest_delta(trend_res.values, 1),
                        delta_formatted=f"{calc.latest_delta(trend_res.values, 1):+.1f}" if calc.latest_delta(trend_res.values, 1) is not None else None,
                        delta_tone=calc.tone_for_delta(calc.latest_delta(trend_res.values, 1)),
                        delta_label="1J",
                        currency=trend_res.currency,
                        date=trend_res.values.index[-1].date().isoformat(),
                        frequency="J",
                        custom=True,
                        indicator_id=trend_id,
                        percentile=round(calc.historical_percentile(trend_res.values) or 0.0, 1),
                    )
                )
            erp_kpi = _val_kpi("sp500_implied_erp", "US Equity Risk Premium")
            if erp_kpi is not None:
                top_kpis.append(erp_kpi)

    if top_kpis:
        panels.append(
            TerminalPanel(
                id="eq_kpi_strip",
                title="Synthèse Actions & Tendance",
                subtitle="Performances Net Total Return, tendance SMA 200J, risque et prime de risque — devises natives",
                kind="kpi_strip",
                span=12,
                default_period="1Y",
                effective_period=_p("eq_kpi_strip", "1Y"),
                kpis=top_kpis,
            )
        )

    # 2. Main Price/Trend or Regional Comparison chart (span 8) + Damodaran Valuation Strip (span 4)
    p_main = _p("eq_price_trend", "3Y")
    main_lines: list[SeriesLine] = []
    if is_compare:
        for idx, code in enumerate(selected):
            label, sid, ccy, ind_id = _REGION_MAP[code]
            src = load_series(sid, currency_hint=ccy)
            if src is None:
                continue
            rebased = calc.base_100(calc.slice_period(src.values, p_main))
            if not rebased.empty:
                main_lines.append(
                    SeriesLine(
                        name=f"{label} ({ccy})",
                        points=calc.downsample_points(rebased),
                        color=_COLORS[idx % len(_COLORS)],
                        currency=ccy,
                        unit="Base 100",
                        indicator_id=ind_id,
                    )
                )
        main_title = "Comparaison Régionale Actions (Base 100)"
        main_sub = f"Évolution relative Net Total Return sur {calc.PERIOD_LABELS[p_main]} — devises natives"
        main_ccy = "USD / EUR"
        main_ref = 100.0
    else:
        label, sid, ccy, ind_id = _REGION_MAP[focus_key]
        src = load_series(sid, currency_hint=ccy)
        if src is not None:
            win = calc.slice_period(src.values, p_main)
            sma50 = calc.slice_period(calc.sma_series(src.values, 50), p_main)
            sma200 = calc.slice_period(calc.sma_series(src.values, 200), p_main)
            main_lines.append(
                SeriesLine(name=f"{label} ({ccy})", points=calc.downsample_points(win), color="#ff9800", currency=ccy, indicator_id=ind_id)
            )
            if not sma50.empty:
                main_lines.append(SeriesLine(name="SMA 50J", points=calc.downsample_points(sma50), color="#4da3ff", dashed=True))
            if not sma200.empty:
                main_lines.append(SeriesLine(name="SMA 200J", points=calc.downsample_points(sma200), color="#ffd54f", dashed=True))
        main_title = f"{label} — Prix & Moyennes Mobiles"
        main_sub = f"Indice Net Total Return, SMA 50J et SMA 200J ({ccy})"
        main_ccy = ccy
        main_ref = None

    if main_lines:
        panels.append(
            TerminalPanel(
                id="eq_price_trend",
                title=main_title,
                subtitle=main_sub,
                kind="timeseries",
                span=8,
                default_period="3Y",
                effective_period=p_main,
                currency=main_ccy,
                reference_line=main_ref,
                series=main_lines,
            )
        )

    val_kpis = [
        k
        for k in (
            _val_kpi("shiller_cape", "Shiller CAPE (10A)", invert=True),
            _val_kpi("shiller_ecy", "Excess CAPE Yield"),
            _val_kpi("sp500_implied_pe", "S&P 500 P/E Implicite", invert=True),
            _val_kpi("sp500_shareholder_yield", "Shareholder Yield"),
            _val_kpi("sp500_implied_erp", "Implied ERP (FCFE)"),
            _val_kpi("buffett_indicator_us", "Buffett Indicator US", invert=True),
        )
        if k is not None
    ]
    if val_kpis:
        panels.append(
            TerminalPanel(
                id="eq_valuation_kpis",
                title="Valorisation & Fondamentaux US",
                subtitle="Damodaran S&P 500 (annuel, USD) et percentiles historiques",
                kind="kpi_strip",
                span=4,
                default_period="20Y",
                effective_period="20Y",
                currency="USD",
                kpis=val_kpis,
            )
        )

    # 3. Full Regional Comparison Table (span 12)
    world_src = load_series("MSCI_WORLD_NET_USD", currency_hint="USD")
    reg_rows: list[TableRow] = []
    for label, sid, ccy, ind_id in _TABLE_REGIONS:
        src = load_series(sid, currency_hint=ccy)
        if src is None:
            continue
        beta = calc.rolling_beta(src.values, world_src.values, 252) if world_src is not None else None
        reg_rows.append(
            TableRow(
                id=sid,
                indicator_id=ind_id,
                cells={
                    "region": label,
                    "currency": ccy,
                    "r1w": round(calc.period_return(src.values, "1W"), 2) if calc.period_return(src.values, "1W") is not None else None,
                    "r1m": round(calc.period_return(src.values, "1M"), 2) if calc.period_return(src.values, "1M") is not None else None,
                    "r3m": round(calc.period_return(src.values, "3M"), 2) if calc.period_return(src.values, "3M") is not None else None,
                    "ytd": round(calc.period_return(src.values, "YTD"), 2) if calc.period_return(src.values, "YTD") is not None else None,
                    "r1y": round(calc.period_return(src.values, "1Y"), 2) if calc.period_return(src.values, "1Y") is not None else None,
                    "r3y": round(calc.period_return(src.values, "3Y"), 2) if calc.period_return(src.values, "3Y") is not None else None,
                    "r5y": round(calc.period_return(src.values, "5Y"), 2) if calc.period_return(src.values, "5Y") is not None else None,
                    "sma200": round(calc.sma_distance(src.values, 200), 2) if calc.sma_distance(src.values, 200) is not None else None,
                    "vol": round(calc.annualized_volatility(src.values, 63), 1) if calc.annualized_volatility(src.values, 63) is not None else None,
                    "beta": f"{beta:.2f}" if beta is not None else "—",
                    "dd": round(calc.current_drawdown(src.values), 2) if calc.current_drawdown(src.values) is not None else None,
                },
            )
        )
    if reg_rows:
        panels.append(
            TerminalPanel(
                id="eq_regional_table",
                title="Tableau Comparatif des Marchés Actions Mondiaux",
                subtitle="Performances multi-horizons, distance SMA 200J, volatilité 63J, bêta vs MSCI World et drawdown",
                kind="table",
                span=12,
                default_period="1Y",
                effective_period=period or "1Y",
                table_columns=[
                    TableColumn(key="region", label="Marché", align="left", kind="text"),
                    TableColumn(key="currency", label="Dev.", align="left", kind="badge"),
                    TableColumn(key="r1w", label="1S", kind="delta_percent"),
                    TableColumn(key="r1m", label="1M", kind="delta_percent"),
                    TableColumn(key="r3m", label="3M", kind="delta_percent"),
                    TableColumn(key="ytd", label="YTD", kind="delta_percent"),
                    TableColumn(key="r1y", label="1A", kind="delta_percent"),
                    TableColumn(key="r3y", label="3A", kind="delta_percent"),
                    TableColumn(key="r5y", label="5A", kind="delta_percent"),
                    TableColumn(key="sma200", label="vs SMA200", kind="delta_percent"),
                    TableColumn(key="vol", label="Vol 63J", kind="percent"),
                    TableColumn(key="beta", label="Bêta", kind="text"),
                    TableColumn(key="dd", label="DD", kind="delta_percent"),
                ],
                table_rows=reg_rows,
            )
        )

    # 4. Breadth & Concentration (Equal-Weight vs Cap-Weight + US vs ex-US) (span 6) + Global Geographic Breadth % > SMA200 (span 6)
    rec_spans = load_recession_spans()
    p_br = _p("eq_breadth_chart", "5Y")
    br_lines: list[SeriesLine] = []
    for ind_id, name, color, dashed in (
        ("equity_breadth_ew_world", "MSCI World Equal-Weight / Cap-Weight", "#ff9800", False),
        ("equity_us_vs_world_ex_us", "USA / World ex-USA", "#4da3ff", False),
    ):
        res = resolve_indicator(ind_id)
        if res is not None:
            rebased = calc.base_100(calc.slice_period(res.values, p_br))
            if not rebased.empty:
                br_lines.append(SeriesLine(name=name, points=calc.downsample_points(rebased), color=color, dashed=dashed, currency="USD", indicator_id=ind_id))
    rsp = load_series("YAHOO_RSP", currency_hint="USD")
    usa = load_series("MSCI_USA_NET_USD", currency_hint="USD")
    if rsp is not None and usa is not None:
        rsp_rel = calc.relative_strength(rsp.values, usa.values, p_br)
        if not rsp_rel.empty:
            br_lines.append(SeriesLine(name="S&P 500 Equal-Weight (RSP) / USA", points=calc.downsample_points(rsp_rel), color="#22c55e", dashed=True, currency="USD"))
    if br_lines:
        panels.append(
            TerminalPanel(
                id="eq_breadth_chart",
                title="Concentration & Cycles Géographiques (Base 100)",
                subtitle=f"Equal-Weight vs Cap-Weight (participation large vs méga-caps) et cycle USA / Reste du Monde ({calc.PERIOD_LABELS[p_br]})",
                kind="timeseries",
                span=6,
                default_period="5Y",
                effective_period=p_br,
                currency="USD",
                custom=True,
                reference_line=100.0,
                series=br_lines,
            )
        )

    p_gb = _p("eq_geo_breadth_chart", "5Y")
    country_sids = (
        "MSCI_USA_NET_USD", "MSCI_CANADA_NET_USD", "MSCI_UK_NET_USD", "MSCI_GERMANY_NET_EUR",
        "MSCI_FRANCE_NET_EUR", "MSCI_SWITZERLAND_NET_USD", "MSCI_NORDIC_COUNTRIES_NET_USD",
        "MSCI_JAPAN_NET_USD", "MSCI_AUSTRALIA_NET_USD", "MSCI_CHINA_NET_USD",
        "MSCI_INDIA_NET_USD", "MSCI_KOREA_NET_USD", "MSCI_BRAZIL_NET_USD",
        "MSCI_SOUTH_AFRICA_NET_USD", "MSCI_GREECE_IMI_NET_USD", "MSCI_EM_LATAM_NET_USD",
    )
    country_map = {sid: s.values for sid in country_sids if (s := load_series(sid)) is not None}
    geo_breadth = am.breadth_above_sma(country_map, window=200)
    if not geo_breadth.empty:
        win_gb = calc.slice_period(geo_breadth, p_gb)
        panels.append(
            TerminalPanel(
                id="eq_geo_breadth_chart",
                title=f"Breadth Mondial — % de Marchés Pays au-dessus de la SMA 200J ({len(country_map)} pays)",
                subtitle="Santé globale de la tendance haussière (> 70 % = participation large ; < 30 % = capitulation / stress mondial)",
                kind="timeseries",
                span=6,
                default_period="5Y",
                effective_period=p_gb,
                unit="%",
                y_suffix="%",
                custom=True,
                reference_line=50.0,
                reference_bands=[ReferenceBand(low=30.0, high=70.0, label="Zone neutre 30–70 %")],
                recession_spans=rec_spans,
                series=[
                    SeriesLine(
                        name="% marchés > SMA 200J",
                        points=calc.downsample_points(win_gb),
                        color="#22c55e",
                        kind="baseline",
                        baseline_value=50.0,
                        unit="%",
                    )
                ],
            )
        )

    # 5. Fed Model Spread & ERP (span 6) + Buffett Indicator Multi-Country Bars (span 6) + Historical P/E with Percentile Band (span 12)
    p_val = _p("eq_erp_history", "20Y")
    erp_lines: list[SeriesLine] = []
    fed_res = resolve_indicator("sp500_fed_model_spread")
    if fed_res is not None:
        win_f = calc.slice_period(fed_res.values, p_val)
        if not win_f.empty:
            erp_lines.append(
                SeriesLine(
                    name="Fed Model (E/P − US 10Y)",
                    points=calc.downsample_points(win_f),
                    color="#22c55e",
                    kind="baseline",
                    baseline_value=0.0,
                    currency="USD",
                    unit="pp",
                    indicator_id="sp500_fed_model_spread",
                )
            )
    for ind_id, name, color, dashed in (
        ("sp500_implied_erp", "Implied ERP (FCFE)", "#ff9800", False),
        ("sp500_shareholder_yield", "Shareholder Yield (Div+Buybacks)", "#4da3ff", True),
    ):
        res = resolve_indicator(ind_id)
        if res is not None:
            win = calc.slice_period(res.values, p_val)
            if not win.empty:
                erp_lines.append(
                    SeriesLine(name=name, points=calc.downsample_points(win), color=color, dashed=dashed, currency="USD", unit="%", indicator_id=ind_id)
                )
    if erp_lines:
        panels.append(
            TerminalPanel(
                id="eq_erp_history",
                title="Attractivité Actions vs Obligations — Fed Model, ERP & Shareholder Yield",
                subtitle="Aire bicolore E/P − US 10Y (pp), prime de risque implicite FCFE et rendement total actionnaire (%)",
                kind="timeseries",
                span=6,
                default_period="20Y",
                effective_period=p_val,
                currency="USD",
                unit="%",
                y_suffix="%",
                reference_line=0.0,
                series=erp_lines,
            )
        )

    buffett_countries = (
        ("USA", "USA"), ("France", "FRA"), ("Allemagne", "DEU"), ("Royaume-Uni", "GBR"),
        ("Japon", "JPN"), ("Chine", "CHN"), ("Inde", "IND"), ("Canada", "CAN"),
    )
    buf_items: list[BarItem] = []
    for lbl, iso3 in buffett_countries:
        src = load_series(f"WB_{iso3}_CM_MKT_LCAP_GD_ZS")
        if src is None or len(src.values) < 5:
            continue
        cur = float(src.values.iloc[-1])
        med = float(src.values.median())
        buf_items.append(
            BarItem(
                id=f"buf_{iso3}",
                label=lbl,
                value=round(cur, 1),
                secondary_value=round(med, 1),
                secondary_label="Médiane hist.",
                color="#ff9800" if cur > med * 1.2 else "#4da3ff",
                indicator_id="buffett_indicator_us" if iso3 == "USA" else None,
            )
        )
    buf_items.sort(key=lambda it: it.value, reverse=True)
    if buf_items:
        panels.append(
            TerminalPanel(
                id="eq_buffett_bar",
                title="Buffett Indicator International (Capitalisation / PIB %)",
                subtitle="Dernière lecture World Bank (barres) vs médiane historique de chaque pays (repères blancs)",
                kind="bar",
                span=6,
                default_period="MAX",
                effective_period="MAX",
                unit="% PIB",
                custom=True,
                bar_chart=BarChartData(
                    orientation="vertical",
                    items=buf_items,
                    reference_line=100.0,
                    reference_label="100 % PIB",
                    suffix="%",
                    primary_legend="Actuel (% PIB)",
                    secondary_legend="Médiane historique",
                ),
            )
        )

    p_pe = _p("eq_pe_history", "20Y")
    cape_res = resolve_indicator("shiller_cape")
    pe_res = resolve_indicator("sp500_implied_pe")
    val_hist_lines: list[SeriesLine] = []
    med = None
    band_val = None
    if cape_res is not None:
        w_cape = calc.slice_period(cape_res.values, p_pe)
        if not w_cape.empty:
            med = float(cape_res.values.median())
            band_val = am.percentile_band(cape_res.values)
            val_hist_lines.append(
                SeriesLine(name="Shiller CAPE (10A réel)", points=calc.downsample_points(w_cape), color="#ff9800", kind="area", currency="USD", indicator_id="shiller_cape")
            )
    if pe_res is not None:
        w_pe = calc.slice_period(pe_res.values, p_pe)
        if not w_pe.empty:
            if med is None:
                med = float(pe_res.values.median())
                band_val = am.percentile_band(pe_res.values)
            val_hist_lines.append(
                SeriesLine(name="S&P 500 P/E Implicite (Damodaran)", points=calc.downsample_points(w_pe), color="#ffd54f", dashed=True, currency="USD", indicator_id="sp500_implied_pe")
            )
    if val_hist_lines:
        panels.append(
            TerminalPanel(
                id="eq_pe_history",
                title="Valorisation Historique S&P 500 — Shiller CAPE (depuis 1881) & P/E Implicite",
                subtitle=f"Médiane historique Shiller CAPE : {med:.1f}x · bande 25e–75e percentile · ombrage récessions NBER" if med is not None else "Shiller CAPE & Damodaran P/E",
                kind="timeseries",
                span=12,
                default_period="20Y",
                effective_period=p_pe,
                currency="USD",
                unit="x",
                y_suffix="x",
                indicator_id="shiller_cape" if cape_res is not None else "sp500_implied_pe",
                reference_line=round(med, 1) if med is not None else None,
                reference_bands=[ReferenceBand(low=band_val[0], high=band_val[2], label="Zone 25e–75e pct")] if band_val else [],
                recession_spans=rec_spans,
                series=val_hist_lines,
            )
        )

    return panels, warnings
