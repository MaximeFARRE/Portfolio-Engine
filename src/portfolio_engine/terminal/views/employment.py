"""Economics -> Employment view: unemployment rates, US nonfarm payrolls & Sahm Rule indicator."""

from __future__ import annotations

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
from portfolio_engine.terminal.indicators import resolve_indicator
from portfolio_engine.terminal.store import load_series

_UNEMP_MONTHLY: dict[str, tuple[str, str, str, str | None]] = {
    "US": ("États-Unis", "FRED_PUBLIC_UNRATE", "USD", "us_unemployment"),
    "EA": ("Zone Euro", "EUROSTAT_EA21_UNEMPLOYMENT_M", "EUR", "ea_unemployment"),
    "FR": ("France", "EUROSTAT_FR_UNEMPLOYMENT_M", "EUR", None),
    "DE": ("Allemagne", "EUROSTAT_UNE_RT_M_DE", "EUR", None),
    "IT": ("Italie", "EUROSTAT_UNE_RT_M_IT", "EUR", None),
    "ES": ("Espagne", "EUROSTAT_UNE_RT_M_ES", "EUR", None),
}

_WB_UNEMP: tuple[tuple[str, str, str], ...] = (
    ("États-Unis", "USA", "USD"),
    ("France", "FRA", "EUR"),
    ("Allemagne", "DEU", "EUR"),
    ("Italie", "ITA", "EUR"),
    ("Espagne", "ESP", "EUR"),
    ("Royaume-Uni", "GBR", "GBP"),
    ("Japon", "JPN", "JPY"),
    ("Chine", "CHN", "CNY"),
    ("Canada", "CAN", "CAD"),
    ("Australie", "AUS", "AUD"),
)

_COLORS = ("#ff9800", "#4da3ff", "#22c55e", "#ffd54f", "#b388ff", "#26c6da")


def build_employment_panels(
    *,
    period: Period | None = None,
    geo_mode: GeoMode = "focus",
    regions: list[str] | None = None,
    panel_periods: dict[str, Period] | None = None,
) -> tuple[list[TerminalPanel], list[str]]:
    """Build Economics -> Employment panels (unemployment, payrolls & Sahm cooling indicator)."""
    overrides = panel_periods or {}
    selected = [r.upper() for r in (regions or ["US"]) if r.upper() in _UNEMP_MONTHLY]
    if not selected:
        selected = ["US"]
    is_compare = geo_mode == "compare" or len(selected) > 1

    def _p(panel_id: str, default: Period = "20Y") -> Period:
        return overrides.get(panel_id) or period or default

    panels: list[TerminalPanel] = []
    warnings: list[str] = []

    # 1. KPI Strip
    kpis: list[KpiItem] = []
    for code in ("US", "EA", "FR", "DE"):
        lbl, sid, ccy, ind_id = _UNEMP_MONTHLY[code]
        src = load_series(sid, currency_hint=ccy)
        if src is None:
            continue
        v = float(src.values.iloc[-1])
        d = calc.latest_delta(src.values, 1)
        kpis.append(
            KpiItem(
                id=f"emp_u_{code}",
                label=f"Chômage {lbl}",
                value=round(v, 2),
                formatted=calc.format_value(v, "percent"),
                delta=round(d, 2) if d is not None else None,
                delta_formatted=f"{d:+.2f}" if d is not None else None,
                delta_tone=calc.tone_for_delta(d, invert=True),
                delta_label="1M",
                currency=ccy,
                date=src.last_date,
                frequency="M",
                indicator_id=ind_id,
            )
        )

    payrolls = resolve_indicator("us_payrolls_mom")
    if payrolls is not None and not payrolls.values.empty:
        last_nfp = float(payrolls.values.iloc[-1])
        avg3 = float(payrolls.values.tail(3).mean())
        kpis.append(
            KpiItem(
                id="us_payrolls_mom",
                label="Créations Emplois US (NFP)",
                value=round(last_nfp, 0),
                formatted=f"{last_nfp:+.0f}k",
                delta=round(avg3, 0),
                delta_formatted=f"moy 3M {avg3:+.0f}k",
                delta_tone=calc.tone_for_delta(last_nfp),
                currency="USD",
                date=payrolls.values.index[-1].date().isoformat(),
                frequency="M",
                indicator_id="us_payrolls_mom",
            )
        )

    payems = load_series("FRED_PUBLIC_PAYEMS", currency_hint="USD")
    if payems is not None:
        yoy = calc.yoy_change(payems.values.resample("ME").last().dropna(), 12).dropna()
        if not yoy.empty:
            v = float(yoy.iloc[-1])
            kpis.append(
                KpiItem(
                    id="us_payems_yoy",
                    label="Croissance Emploi US (YoY)",
                    value=round(v, 2),
                    formatted=calc.format_value(v, "signed_percent"),
                    delta_tone=calc.tone_for_delta(v),
                    currency="USD",
                    date=yoy.index[-1].date().isoformat(),
                    frequency="M",
                )
            )

    sahm = resolve_indicator("custom_sahm_us")
    if sahm is not None and not sahm.values.empty:
        sv = float(sahm.values.iloc[-1])
        sd = calc.latest_delta(sahm.values, 1)
        kpis.append(
            KpiItem(
                id="custom_sahm_us",
                label="Règle de Sahm US (Seuil 0,50)",
                value=round(sv, 2),
                formatted=f"{sv:+.2f} pp",
                delta=round(sd, 2) if sd is not None else None,
                delta_formatted=f"{sd:+.2f}" if sd is not None else None,
                delta_tone=calc.tone_for_delta(sd, invert=True),
                delta_label="1M",
                currency="USD",
                date=sahm.values.index[-1].date().isoformat(),
                frequency="M",
                custom=True,
                indicator_id="custom_sahm_us",
            )
        )

    if kpis:
        panels.append(
            TerminalPanel(
                id="emp_kpi_strip",
                title="Marché du Travail — Chômage, Emplois & Signal Sahm",
                subtitle="Taux de chômage mensuels US & Europe, créations d'emplois NFP et refroidissement cyclique",
                kind="kpi_strip",
                span=12,
                default_period="20Y",
                effective_period=period or "20Y",
                kpis=kpis,
            )
        )

    # 2. Unemployment Rate History (span 6) + Sahm Rule Indicator (span 6)
    p_u = _p("emp_unemp_chart", "20Y")
    u_targets = selected if is_compare else (selected + (["EA"] if selected[0] == "US" else ["US"]))
    u_lines: list[SeriesLine] = []
    for idx, code in enumerate(dict.fromkeys(u_targets)):
        lbl, sid, ccy, ind_id = _UNEMP_MONTHLY[code]
        src = load_series(sid, currency_hint=ccy)
        if src is not None:
            win = calc.slice_period(src.values, p_u)
            if not win.empty:
                u_lines.append(
                    SeriesLine(name=f"Chômage {lbl}", points=calc.downsample_points(win), color=_COLORS[idx % len(_COLORS)], currency=ccy, unit="%", indicator_id=ind_id)
                )
    if u_lines:
        panels.append(
            TerminalPanel(
                id="emp_unemp_chart",
                title="Évolution du Taux de Chômage (%)",
                subtitle="Séries mensuelles désaisonnalisées (BLS / Eurostat)",
                kind="timeseries",
                span=6,
                default_period="20Y",
                effective_period=p_u,
                unit="%",
                y_suffix="%",
                series=u_lines,
            )
        )

    p_sahm = _p("emp_sahm_chart", "20Y")
    if sahm is not None:
        win = calc.slice_period(sahm.values, p_sahm)
        if not win.empty:
            panels.append(
                TerminalPanel(
                    id="emp_sahm_chart",
                    title="Indicateur de Sahm US (Seuil Récession +0,50 pp)",
                    subtitle="Moyenne 3M du chômage US moins plus bas 12 mois (points de pourcentage)",
                    kind="timeseries",
                    span=6,
                    default_period="20Y",
                    effective_period=p_sahm,
                    currency="USD",
                    unit="pp",
                    y_suffix=" pp",
                    custom=True,
                    indicator_id="custom_sahm_us",
                    reference_line=0.5,
                    series=[SeriesLine(name="Indicateur de Sahm US", points=calc.downsample_points(win), color="#b388ff")],
                )
            )

    # 3. US Monthly Job Creations 3M Avg (span 6) + International Unemployment Table (span 6)
    p_nfp = _p("emp_nfp_chart", "10Y")
    if payrolls is not None:
        ma3 = payrolls.values.rolling(3).mean().dropna()
        win = calc.slice_period(ma3, p_nfp)
        if not win.empty:
            panels.append(
                TerminalPanel(
                    id="emp_nfp_chart",
                    title="Créations d'Emplois US Nonfarm Payrolls (Moy. 3M)",
                    subtitle="Variation mensuelle lissée sur 3 mois en milliers d'emplois (BLS)",
                    kind="timeseries",
                    span=6,
                    default_period="10Y",
                    effective_period=p_nfp,
                    currency="USD",
                    unit="k",
                    y_suffix="k",
                    indicator_id="us_payrolls_mom",
                    reference_line=0.0,
                    series=[SeriesLine(name="NFP Moyenne 3M (k)", points=calc.downsample_points(win), color="#22c55e")],
                )
            )

    intl_rows: list[TableRow] = []
    for label, iso3, ccy in _WB_UNEMP:
        src = load_series(f"WB_{iso3}_SL_UEM_TOTL_ZS", currency_hint=ccy)
        if src is None:
            continue
        v = float(src.values.iloc[-1])
        d1 = calc.latest_delta(src.values, 1)
        pct = calc.historical_percentile(src.values)
        intl_rows.append(
            TableRow(
                id=iso3,
                cells={
                    "country": label,
                    "ccy": ccy,
                    "rate": round(v, 2),
                    "d1y": round(d1, 2) if d1 is not None else None,
                    "pct": round(pct, 1) if pct is not None else None,
                    "year": src.last_date[:4],
                },
            )
        )
    if intl_rows:
        panels.append(
            TerminalPanel(
                id="emp_intl_table",
                title="Chômage International (World Bank / OIT)",
                subtitle="Taux de chômage harmonisé, variation sur 1 an et percentile historique",
                kind="table",
                span=6,
                default_period="20Y",
                effective_period=period or "20Y",
                table_columns=[
                    TableColumn(key="country", label="Pays", align="left", kind="text"),
                    TableColumn(key="ccy", label="Dev.", align="left", kind="badge"),
                    TableColumn(key="rate", label="Chômage", kind="percent"),
                    TableColumn(key="d1y", label="Var. 1A", kind="delta_percent"),
                    TableColumn(key="pct", label="Percentile", kind="percentile"),
                    TableColumn(key="year", label="Année", kind="text"),
                ],
                table_rows=intl_rows,
            )
        )

    return panels, warnings
