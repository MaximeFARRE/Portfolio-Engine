"""Economics -> Growth view: real GDP, industrial production, structural ratios & OECD CLI."""

from __future__ import annotations

import pandas as pd

from portfolio_engine.terminal import calc
from portfolio_engine.terminal.contracts import (
    GeoMode,
    KpiItem,
    Period,
    SeriesLine,
    TableColumn,
    TableRow,
    TerminalPanel,
)
from portfolio_engine.terminal.indicators import load_recession_spans, resolve_indicator
from portfolio_engine.terminal.store import load_series

_COUNTRIES: dict[str, tuple[str, str, str, str | None, str | None]] = {
    # code -> (label, currency, wb_iso3, eurostat_gdp_qoq, eurostat_ip_idx)
    "US": ("États-Unis", "USD", "USA", None, "FRED_PUBLIC_INDPRO"),
    "EA": ("Zone Euro", "EUR", "", "EUROSTAT_NAMQ_10_GDP_EA21", "EUROSTAT_STS_INPR_M_EA21"),
    "FR": ("France", "EUR", "FRA", "EUROSTAT_NAMQ_10_GDP_FR", "EUROSTAT_STS_INPR_M_FR"),
    "DE": ("Allemagne", "EUR", "DEU", "EUROSTAT_NAMQ_10_GDP_DE", "EUROSTAT_STS_INPR_M_DE"),
    "IT": ("Italie", "EUR", "ITA", "EUROSTAT_NAMQ_10_GDP_IT", "EUROSTAT_STS_INPR_M_IT"),
    "ES": ("Espagne", "EUR", "ESP", "EUROSTAT_NAMQ_10_GDP_ES", "EUROSTAT_STS_INPR_M_ES"),
    "GB": ("Royaume-Uni", "GBP", "GBR", None, None),
    "JP": ("Japon", "JPY", "JPN", None, None),
    "CN": ("Chine", "CNY", "CHN", None, None),
}

_WB_TABLE_ECONOMIES: tuple[tuple[str, str], ...] = (
    ("États-Unis", "USA"),
    ("France", "FRA"),
    ("Allemagne", "DEU"),
    ("Italie", "ITA"),
    ("Espagne", "ESP"),
    ("Royaume-Uni", "GBR"),
    ("Japon", "JPN"),
    ("Chine", "CHN"),
    ("Inde", "IND"),
    ("Brésil", "BRA"),
)

_COLORS = ("#ff9800", "#4da3ff", "#22c55e", "#ffd54f", "#b388ff", "#26c6da", "#ff5c5c", "#f48fb1")


def _gdp_growth_series(code: str):
    """Return best available real GDP growth series (YoY % or quarterly QoQ %)."""
    if code == "US":
        res = resolve_indicator("us_real_gdp_yoy")
        return (res.values, "YoY %", "T", "us_real_gdp_yoy") if res is not None else None
    _, ccy, iso3, eu_qoq, _ = _COUNTRIES[code]
    if iso3:
        wb = load_series(f"WB_{iso3}_NY_GDP_MKTP_KD_ZG", currency_hint=ccy)
        if wb is not None:
            return (wb.values, "YoY %", "A", None)
    if eu_qoq:
        src = load_series(eu_qoq, currency_hint="EUR")
        if src is not None:
            return (src.values, "QoQ %", "T", None)
    return None


def build_growth_panels(
    *,
    period: Period | None = None,
    geo_mode: GeoMode = "focus",
    regions: list[str] | None = None,
    panel_periods: dict[str, Period] | None = None,
) -> tuple[list[TerminalPanel], list[str]]:
    """Build Economics -> Growth panels with Focus / Compare geographic selector."""
    overrides = panel_periods or {}
    selected = [r.upper() for r in (regions or ["US"]) if r.upper() in _COUNTRIES]
    if not selected:
        selected = ["US"]
    is_compare = geo_mode == "compare" or len(selected) > 1
    focus_code = selected[0]

    def _p(panel_id: str, default: Period = "20Y") -> Period:
        return overrides.get(panel_id) or period or default

    panels: list[TerminalPanel] = []
    warnings: list[str] = []

    # 1. KPI Strip
    kpis: list[KpiItem] = []
    if is_compare:
        for code in selected[:8]:
            label, ccy, _, _, _ = _COUNTRIES[code]
            g = _gdp_growth_series(code)
            if g is None:
                continue
            ser, unit_lbl, freq, ind_id = g
            val = float(ser.iloc[-1])
            d = calc.latest_delta(ser, 1)
            kpis.append(
                KpiItem(
                    id=f"gr_gdp_{code}",
                    label=f"PIB Réel {label} ({unit_lbl})",
                    value=round(val, 2),
                    formatted=calc.format_value(val, "signed_percent"),
                    delta=round(d, 2) if d is not None else None,
                    delta_formatted=f"{d:+.2f}" if d is not None else None,
                    delta_tone=calc.tone_for_delta(d),
                    currency=ccy,
                    date=ser.index[-1].date().isoformat(),
                    frequency=freq,
                    indicator_id=ind_id,
                )
            )
    else:
        label, ccy, iso3, eu_qoq, ip_sid = _COUNTRIES[focus_code]
        g = _gdp_growth_series(focus_code)
        if g is not None:
            ser, unit_lbl, freq, ind_id = g
            val = float(ser.iloc[-1])
            d = calc.latest_delta(ser, 1)
            kpis.append(
                KpiItem(
                    id="gr_gdp_main",
                    label=f"PIB Réel {label} ({unit_lbl})",
                    value=round(val, 2),
                    formatted=calc.format_value(val, "signed_percent"),
                    delta=round(d, 2) if d is not None else None,
                    delta_formatted=f"{d:+.2f}" if d is not None else None,
                    delta_tone=calc.tone_for_delta(d),
                    currency=ccy,
                    date=ser.index[-1].date().isoformat(),
                    frequency=freq,
                    indicator_id=ind_id,
                )
            )
        if eu_qoq:
            q = load_series(eu_qoq, currency_hint="EUR")
            if q is not None:
                val = float(q.values.iloc[-1])
                kpis.append(
                    KpiItem(
                        id="gr_gdp_qoq",
                        label=f"PIB {label} (Trim. QoQ)",
                        value=round(val, 2),
                        formatted=calc.format_value(val, "signed_percent"),
                        delta_tone=calc.tone_for_delta(val),
                        currency="EUR",
                        date=q.last_date,
                        frequency="T",
                    )
                )
        if ip_sid:
            ip = load_series(ip_sid, currency_hint=ccy)
            if ip is not None:
                yoy = calc.yoy_change(ip.values.resample("ME").last().dropna(), 12).dropna()
                if not yoy.empty:
                    val = float(yoy.iloc[-1])
                    d = calc.latest_delta(yoy, 1)
                    kpis.append(
                        KpiItem(
                            id="gr_ip_yoy",
                            label="Prod. Industrielle (YoY)",
                            value=round(val, 2),
                            formatted=calc.format_value(val, "signed_percent"),
                            delta=round(d, 2) if d is not None else None,
                            delta_formatted=f"{d:+.2f}" if d is not None else None,
                            delta_tone=calc.tone_for_delta(d),
                            delta_label="1M",
                            currency=ccy,
                            date=yoy.index[-1].date().isoformat(),
                            frequency="M",
                            indicator_id="us_indpro_yoy" if focus_code == "US" else ("ea_indpro_yoy" if focus_code == "EA" else None),
                        )
                    )
        if iso3:
            for suffix, lbl in (
                ("NE_CON_PRVT_ZS", "Consommation (% PIB)"),
                ("NE_GDI_TOTL_ZS", "Investissement (% PIB)"),
                ("NE_TRD_GNFS_ZS", "Commerce Ext. (% PIB)"),
                ("NV_IND_MANF_ZS", "Industrie Manuf. (% PIB)"),
            ):
                s = load_series(f"WB_{iso3}_{suffix}")
                if s is not None:
                    val = float(s.values.iloc[-1])
                    kpis.append(
                        KpiItem(
                            id=f"gr_{suffix}",
                            label=lbl,
                            value=round(val, 1),
                            formatted=f"{val:.1f} %",
                            date=s.last_date,
                            frequency="A",
                        )
                    )
        cli = resolve_indicator("fr_oecd_cli")
        if cli is not None and not cli.values.empty:
            v = float(cli.values.iloc[-1])
            kpis.append(
                KpiItem(
                    id="fr_oecd_cli",
                    label="OECD CLI France",
                    value=round(v, 2),
                    formatted=f"{v:.2f}",
                    delta=calc.latest_delta(cli.values, 1),
                    delta_formatted=f"{calc.latest_delta(cli.values, 1):+.2f}" if calc.latest_delta(cli.values, 1) is not None else None,
                    delta_tone=calc.tone_for_delta(calc.latest_delta(cli.values, 1)),
                    delta_label="1M",
                    currency="EUR",
                    date=cli.values.index[-1].date().isoformat(),
                    frequency="M",
                    indicator_id="fr_oecd_cli",
                )
            )
    if kpis:
        panels.append(
            TerminalPanel(
                id="gr_kpi_strip",
                title="Indicateurs Clés de Croissance",
                subtitle="PIB réel, production industrielle, structure macroéconomique et indicateur avancé",
                kind="kpi_strip",
                span=12,
                default_period="20Y",
                effective_period=period or "20Y",
                kpis=kpis,
            )
        )

    # 2. Real GDP Growth Chart (span 6) + Industrial Production YoY Chart (span 6)
    p_gdp = _p("gr_gdp_chart", "20Y")
    gdp_lines: list[SeriesLine] = []
    targets = selected if is_compare else ([focus_code, "EA"] if focus_code == "US" else [focus_code, "US"])
    for idx, code in enumerate(dict.fromkeys(targets)):
        if code not in _COUNTRIES:
            continue
        label, ccy, _, _, _ = _COUNTRIES[code]
        g = _gdp_growth_series(code)
        if g is None:
            continue
        ser, unit_lbl, _, ind_id = g
        win = calc.slice_period(ser, p_gdp)
        if not win.empty:
            gdp_lines.append(
                SeriesLine(
                    name=f"{label} ({unit_lbl})",
                    points=calc.downsample_points(win),
                    color=_COLORS[idx % len(_COLORS)],
                    currency=ccy,
                    unit="%",
                    indicator_id=ind_id,
                )
            )
    if gdp_lines:
        panels.append(
            TerminalPanel(
                id="gr_gdp_chart",
                title="Croissance du PIB Réel (%)",
                subtitle="Évolution historique de la croissance économique réelle (repère 0 %)",
                kind="timeseries",
                span=6,
                default_period="20Y",
                effective_period=p_gdp,
                unit="%",
                y_suffix="%",
                reference_line=0.0,
                series=gdp_lines,
            )
        )

    p_ip = _p("gr_ip_chart", "10Y")
    ip_lines: list[SeriesLine] = []
    ip_targets = [c for c in (selected if is_compare else [focus_code, "US", "EA"]) if c in _COUNTRIES and _COUNTRIES[c][4]]
    for idx, code in enumerate(dict.fromkeys(ip_targets)):
        label, ccy, _, _, ip_sid = _COUNTRIES[code]
        if not ip_sid:
            continue
        src = load_series(ip_sid, currency_hint=ccy)
        if src is None:
            continue
        yoy = calc.yoy_change(src.values.resample("ME").last().dropna(), 12).dropna()
        win = calc.slice_period(yoy, p_ip)
        if not win.empty:
            ip_lines.append(
                SeriesLine(
                    name=f"Prod. Ind. {label} (YoY)",
                    points=calc.downsample_points(win),
                    color=_COLORS[idx % len(_COLORS)],
                    currency=ccy,
                    unit="%",
                )
            )
    if ip_lines:
        panels.append(
            TerminalPanel(
                id="gr_ip_chart",
                title="Production Industrielle Mensuelle (YoY %)",
                subtitle="Dynamique manufacturière et industrielle — repère 0 %",
                kind="timeseries",
                span=6,
                default_period="10Y",
                effective_period=p_ip,
                unit="%",
                y_suffix="%",
                reference_line=0.0,
                series=ip_lines,
            )
        )

    # 2b. Chicago Fed National Activity Index (CFNAI + MA3, span 6) + US Leading Cycle Indicators (Permits & Real Retail Sales YoY, span 6)
    rec_spans = load_recession_spans()
    p_cfnai = _p("gr_cfnai_chart", "10Y")
    cfnai_src = load_series("FRED_PUBLIC_CFNAI", currency_hint="USD")
    if cfnai_src is not None:
        ma3 = cfnai_src.values.rolling(3).mean().dropna()
        w_raw = calc.slice_period(cfnai_src.values, p_cfnai)
        w_ma3 = calc.slice_period(ma3, p_cfnai)
        if not w_ma3.empty:
            panels.append(
                TerminalPanel(
                    id="gr_cfnai_chart",
                    title="Activité Composite US — Chicago Fed CFNAI (85 Indicateurs)",
                    subtitle="Histogramme mensuel + moyenne 3M (seuil récession historique = −0,70 · tendance = 0)",
                    kind="timeseries",
                    span=6,
                    default_period="10Y",
                    effective_period=p_cfnai,
                    currency="USD",
                    indicator_id="us_cfnai",
                    reference_line=-0.7,
                    recession_spans=rec_spans,
                    series=[
                        SeriesLine(name="CFNAI Mensuel", points=calc.downsample_points(w_raw), color="#4da3ff", kind="histogram"),
                        SeriesLine(name="CFNAI Moy. 3M", points=calc.downsample_points(w_ma3), color="#ff9800", indicator_id="us_cfnai"),
                    ],
                )
            )

    p_lead = _p("gr_leading_us_chart", "10Y")
    lead_lines: list[SeriesLine] = []
    permit = load_series("FRED_PUBLIC_PERMIT", currency_hint="USD")
    if permit is not None:
        p_yoy = calc.yoy_change(permit.values.resample("ME").last().dropna(), 12).dropna()
        w_p = calc.slice_period(p_yoy, p_lead)
        if not w_p.empty:
            lead_lines.append(SeriesLine(name="Permis de Construire US (YoY %)", points=calc.downsample_points(w_p), color="#ff9800", currency="USD", unit="%"))
    rsafs = load_series("FRED_PUBLIC_RSAFS", currency_hint="USD")
    cpi_s = load_series("FRED_PUBLIC_CPIAUCSL", currency_hint="USD")
    if rsafs is not None and cpi_s is not None:
        r_df = pd.concat({"r": rsafs.values.resample("ME").last(), "c": cpi_s.values.resample("ME").last()}, axis=1, sort=True).dropna()
        if len(r_df) > 15:
            real_sales = r_df["r"] / r_df["c"]
            rs_yoy = calc.yoy_change(real_sales, 12).dropna()
            w_rs = calc.slice_period(rs_yoy, p_lead)
            if not w_rs.empty:
                lead_lines.append(SeriesLine(name="Ventes au Détail Réelles US (YoY %)", points=calc.downsample_points(w_rs), color="#22c55e", currency="USD", unit="%"))
    if lead_lines:
        panels.append(
            TerminalPanel(
                id="gr_leading_us_chart",
                title="Indicateurs Avancés US — Logement & Consommation Réelle (YoY %)",
                subtitle="Permis de construire (pivote 12–18M avant récession) et ventes au détail déflatées du CPI",
                kind="timeseries",
                span=6,
                default_period="10Y",
                effective_period=p_lead,
                currency="USD",
                unit="%",
                y_suffix="%",
                custom=True,
                reference_line=0.0,
                recession_spans=rec_spans,
                series=lead_lines,
            )
        )

    # 2c. CBO Output Gap (span 6) + Global Leading Indicators (OECD CLI G7/US/DE/JP/CN & Euro ESI, span 6)
    p_og = _p("gr_output_gap_chart", "20Y")
    og_res = resolve_indicator("us_output_gap")
    if og_res is not None and not og_res.values.empty:
        w_og = calc.slice_period(og_res.values, p_og)
        if not w_og.empty:
            gdpnow = resolve_indicator("us_gdpnow")
            now_txt = f" · Atlanta Fed GDPNow : {float(gdpnow.values.iloc[-1]):+.1f} %" if (gdpnow and not gdpnow.values.empty) else ""
            panels.append(
                TerminalPanel(
                    id="gr_output_gap_chart",
                    title="Output Gap US (PIB Réel vs Potentiel CBO)",
                    subtitle=f"Écart au potentiel économique (> 0 = surchauffe, < 0 = sous-capacité){now_txt}",
                    kind="timeseries",
                    span=6,
                    default_period="20Y",
                    effective_period=p_og,
                    currency="USD",
                    unit="%",
                    y_suffix="%",
                    custom=True,
                    indicator_id="us_output_gap",
                    reference_line=0.0,
                    recession_spans=rec_spans,
                    series=[
                        SeriesLine(
                            name="Output Gap US (%)",
                            points=calc.downsample_points(w_og),
                            color="#22c55e",
                            kind="baseline",
                            baseline_value=0.0,
                            indicator_id="us_output_gap",
                        )
                    ],
                )
            )

    p_cli = _p("gr_global_cli_chart", "10Y")
    cli_lines: list[SeriesLine] = []
    for lbl, sid, color, dashed in (
        ("OECD CLI G7", "OECD_CLI_G7", "#ff9800", False),
        ("OECD CLI USA", "OECD_CLI_USA", "#4da3ff", False),
        ("Zone Euro ESI (Eurostat)", "EUROSTAT_ESI_EA21", "#22c55e", False),
        ("OECD CLI Allemagne", "OECD_CLI_DEU", "#ffd54f", True),
        ("OECD CLI Chine", "OECD_CLI_CHN", "#ff5c5c", True),
    ):
        src = load_series(sid)
        if src is not None:
            w = calc.slice_period(src.values, p_cli)
            if not w.empty:
                cli_lines.append(SeriesLine(name=lbl, points=calc.downsample_points(w), color=color, dashed=dashed))
    if cli_lines:
        panels.append(
            TerminalPanel(
                id="gr_global_cli_chart",
                title="Indicateurs Avancés Mondiaux — OECD CLI & Zone Euro ESI",
                subtitle="Moyenne long terme = 100 · > 100 et en hausse = expansion cyclique ; < 100 = ralentissement",
                kind="timeseries",
                span=6,
                default_period="10Y",
                effective_period=p_cli,
                reference_line=100.0,
                recession_spans=rec_spans,
                series=cli_lines,
            )
        )

    # 3. International Structural Comparison Table (span 12)
    rows: list[TableRow] = []
    for label, iso3 in _WB_TABLE_ECONOMIES:
        gdp_g = load_series(f"WB_{iso3}_NY_GDP_MKTP_KD_ZG")
        gdp_usd = load_series(f"WB_{iso3}_NY_GDP_MKTP_CD")
        pcap = load_series(f"WB_{iso3}_NY_GDP_PCAP_CD")
        conso = load_series(f"WB_{iso3}_NE_CON_PRVT_ZS")
        inv = load_series(f"WB_{iso3}_NE_GDI_TOTL_ZS")
        trade = load_series(f"WB_{iso3}_NE_TRD_GNFS_ZS")
        manf = load_series(f"WB_{iso3}_NV_IND_MANF_ZS")
        if gdp_g is None:
            continue
        rows.append(
            TableRow(
                id=iso3,
                cells={
                    "country": label,
                    "gdp_g": round(float(gdp_g.values.iloc[-1]), 2),
                    "gdp_tn": f"{float(gdp_usd.values.iloc[-1]) / 1e12:.2f} T$" if gdp_usd is not None else "—",
                    "pcap": f"{float(pcap.values.iloc[-1]):,.0f} $".replace(",", " ") if pcap is not None else "—",
                    "conso": round(float(conso.values.iloc[-1]), 1) if conso is not None else None,
                    "inv": round(float(inv.values.iloc[-1]), 1) if inv is not None else None,
                    "trade": round(float(trade.values.iloc[-1]), 1) if trade is not None else None,
                    "manf": round(float(manf.values.iloc[-1]), 1) if manf is not None else None,
                    "year": gdp_g.last_date[:4],
                },
            )
        )
    if rows:
        panels.append(
            TerminalPanel(
                id="gr_international_table",
                title="Comparaison Internationale — Croissance & Structure du PIB (World Bank)",
                subtitle="Croissance réelle, taille économique (USD courants) et composantes structurelles (% du PIB)",
                kind="table",
                span=12,
                default_period="20Y",
                effective_period=period or "20Y",
                table_columns=[
                    TableColumn(key="country", label="Économie", align="left", kind="text"),
                    TableColumn(key="gdp_g", label="PIB Réel %", kind="delta_percent"),
                    TableColumn(key="gdp_tn", label="PIB (USD)", kind="text"),
                    TableColumn(key="pcap", label="PIB / Hab.", kind="text"),
                    TableColumn(key="conso", label="Conso %", kind="percent"),
                    TableColumn(key="inv", label="Invest. %", kind="percent"),
                    TableColumn(key="trade", label="Commerce %", kind="percent"),
                    TableColumn(key="manf", label="Manuf. %", kind="percent"),
                    TableColumn(key="year", label="Année", kind="text"),
                ],
                table_rows=rows,
            )
        )

    return panels, warnings
