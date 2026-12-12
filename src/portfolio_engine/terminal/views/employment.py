"""Economics -> Employment view: unemployment rates, US nonfarm payrolls & Sahm Rule indicator."""

from __future__ import annotations

import pandas as pd

from portfolio_engine.terminal import calc
from portfolio_engine.terminal.contracts import (
    GeoMode,
    KpiItem,
    Period,
    PhaseData,
    PhaseSeries,
    PhaseTrajectoryPoint,
    SeriesLine,
    TableColumn,
    TableRow,
    TerminalPanel,
)
from portfolio_engine.terminal.indicators import load_recession_spans, resolve_indicator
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

    for ind_id, lbl, invert in (("us_u6_rate", "Sous-Emploi US (U-6)", True), ("us_prime_epop", "Emploi 25–54 Ans US", False)):
        res = resolve_indicator(ind_id)
        if res is not None and not res.values.empty:
            v = float(res.values.iloc[-1])
            d = calc.latest_delta(res.values, 1)
            kpis.append(
                KpiItem(
                    id=ind_id,
                    label=lbl,
                    value=round(v, 2),
                    formatted=calc.format_value(v, "percent"),
                    delta=round(d, 2) if d is not None else None,
                    delta_formatted=f"{d:+.2f}" if d is not None else None,
                    delta_tone=calc.tone_for_delta(d, invert=invert),
                    delta_label="1M",
                    currency="USD",
                    date=res.values.index[-1].date().isoformat(),
                    frequency="M",
                    indicator_id=ind_id,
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

    # 2. Beveridge Curve (Unemployment vs JOLTS Openings, span 6) + Sahm Rule US & Euro Area (span 6)
    rec_spans = load_recession_spans()
    u_us = load_series("FRED_PUBLIC_UNRATE", currency_hint="USD")
    jolts = load_series("FRED_PUBLIC_JTSJOL", currency_hint="USD")
    if u_us is not None and jolts is not None:
        bev_df = pd.concat(
            {"x": u_us.values.resample("ME").last(), "y": jolts.values.resample("ME").last() / 1000.0},
            axis=1,
            sort=True,
        ).dropna().tail(48)
        if len(bev_df) >= 12:
            # Take every 2nd month + final point for a crisp readable 4-year curve
            idx_pts = list(range(0, len(bev_df), 2))
            if idx_pts[-1] != len(bev_df) - 1:
                idx_pts.append(len(bev_df) - 1)
            sub = bev_df.iloc[idx_pts]
            last_b = sub.iloc[-1]
            panels.append(
                TerminalPanel(
                    id="emp_beveridge_phase",
                    title="Courbe de Beveridge US (Chômage vs Postes Vacants JOLTS · 4 Ans)",
                    subtitle="Descente verticale = atterrissage en douceur (soft landing) ; glissement vers la droite = destruction d'emplois (récession)",
                    kind="phase",
                    span=6,
                    default_period="5Y",
                    effective_period="5Y",
                    currency="USD",
                    custom=True,
                    indicator_id="us_jolts_openings",
                    phase=PhaseData(
                        mode="trajectory",
                        x_label="Taux de chômage US (%)",
                        y_label="Postes vacants JOLTS (Millions)",
                        x_suffix="%",
                        y_suffix=" M",
                        x_center=float(bev_df["x"].median()),
                        y_center=float(bev_df["y"].median()),
                        series=[
                            PhaseSeries(
                                id="beveridge_us",
                                label="Trajectoire US",
                                color="#ff9800",
                                indicator_id="us_jolts_openings",
                                current_x=round(float(last_b["x"]), 2),
                                current_y=round(float(last_b["y"]), 2),
                                points=[
                                    PhaseTrajectoryPoint(date=ts.date().isoformat(), x=round(float(r["x"]), 2), y=round(float(r["y"]), 2))
                                    for ts, r in sub.iterrows()
                                ],
                            )
                        ],
                        summary_label=f"Chômage {float(last_b['x']):.1f} % · {float(last_b['y']):.2f} M postes",
                        summary_description="Plus le point glisse vers le bas sans partir à droite, plus le refroidissement est indolore.",
                        as_of=sub.index[-1].date().isoformat(),
                        footnote="Trajectoire sur 48 mois · point orange = dernière publication BLS/JOLTS",
                    ),
                )
            )

    p_sahm = _p("emp_sahm_chart", "20Y")
    sahm_lines: list[SeriesLine] = []
    if sahm is not None:
        win = calc.slice_period(sahm.values, p_sahm)
        if not win.empty:
            sahm_lines.append(
                SeriesLine(
                    name="Sahm US",
                    points=calc.downsample_points(win),
                    color="#b388ff",
                    kind="baseline",
                    baseline_value=0.5,
                    invert_colors=True,
                    indicator_id="custom_sahm_us",
                )
            )
    ea_sahm = resolve_indicator("ea_sahm")
    if ea_sahm is not None:
        win_ea = calc.slice_period(ea_sahm.values, p_sahm)
        if not win_ea.empty:
            sahm_lines.append(
                SeriesLine(name="Sahm Zone Euro", points=calc.downsample_points(win_ea), color="#4da3ff", dashed=True, indicator_id="ea_sahm")
            )
    if sahm_lines:
        panels.append(
            TerminalPanel(
                id="emp_sahm_chart",
                title="Indicateur de Sahm — USA & Zone Euro (Seuil +0,50 pp)",
                subtitle="Moyenne 3M du chômage moins plus bas 12 mois — le franchissement de +0,50 pp signale un début de récession",
                kind="timeseries",
                span=6,
                default_period="20Y",
                effective_period=p_sahm,
                currency="USD / EUR",
                unit="pp",
                y_suffix=" pp",
                custom=True,
                indicator_id="custom_sahm_us",
                reference_line=0.5,
                recession_spans=rec_spans,
                series=sahm_lines,
            )
        )

    # 3. High-Frequency Weekly Jobless Claims (span 6) + Real Wages & Quits Rate (span 6)
    p_claims = _p("emp_claims_chart", "5Y")
    icsa = load_series("FRED_PUBLIC_ICSA", currency_hint="USD")
    if icsa is not None:
        icsa_k = icsa.values / 1000.0
        ma4 = icsa_k.rolling(4).mean().dropna()
        w_ma4 = calc.slice_period(ma4, p_claims)
        w_raw = calc.slice_period(icsa_k, p_claims)
        if not w_ma4.empty:
            panels.append(
                TerminalPanel(
                    id="emp_claims_chart",
                    title="Pouls Hebdomadaire : Demandes de Chômage US (Initial Claims)",
                    subtitle="Moyenne mobile 4 semaines et lecture hebdomadaire (en milliers, DOL) — seuil d'alerte 300k",
                    kind="timeseries",
                    span=6,
                    default_period="5Y",
                    effective_period=p_claims,
                    currency="USD",
                    unit="k",
                    y_suffix="k",
                    indicator_id="us_initial_claims",
                    reference_line=300.0,
                    recession_spans=rec_spans,
                    series=[
                        SeriesLine(name="Initial Claims (Moy. 4S)", points=calc.downsample_points(w_ma4), color="#ff9800", indicator_id="us_initial_claims"),
                        SeriesLine(name="Hebdomadaire brut", points=calc.downsample_points(w_raw), color="#4da3ff", dashed=True),
                    ],
                )
            )

    p_rw = _p("emp_real_wages_chart", "10Y")
    rw_res = resolve_indicator("us_real_wages_yoy")
    quits_res = resolve_indicator("us_jolts_quits")
    rw_lines: list[SeriesLine] = []
    if rw_res is not None:
        rw_lines.append(
            SeriesLine(
                name="Salaires Réels US (YoY − CPI, pp)",
                points=calc.downsample_points(calc.slice_period(rw_res.values, p_rw)),
                color="#22c55e",
                kind="baseline",
                baseline_value=0.0,
                indicator_id="us_real_wages_yoy",
            )
        )
    if quits_res is not None:
        rw_lines.append(
            SeriesLine(
                name="Taux de Démissions JOLTS (%)",
                points=calc.downsample_points(calc.slice_period(quits_res.values, p_rw)),
                color="#ffd54f",
                dashed=True,
                indicator_id="us_jolts_quits",
            )
        )
    if rw_lines:
        panels.append(
            TerminalPanel(
                id="emp_real_wages_chart",
                title="Pouvoir d'Achat & Tension Salariale (Salaires Réels & Quits Rate)",
                subtitle="Salaires horaires moins CPI (aire bicolore) et taux de démissions JOLTS (indicateur avancé des salaires à 6–9M)",
                kind="timeseries",
                span=6,
                default_period="10Y",
                effective_period=p_rw,
                currency="USD",
                unit="% / pp",
                y_suffix="%",
                custom=True,
                indicator_id="us_real_wages_yoy",
                reference_line=0.0,
                series=rw_lines,
            )
        )

    # 4. Unemployment Rate History (span 6) + US Monthly Job Creations Histogram + 3M Avg (span 6)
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
    if not is_compare and selected[0] == "US":
        u6 = load_series("FRED_PUBLIC_U6RATE", currency_hint="USD")
        if u6 is not None:
            w_u6 = calc.slice_period(u6.values, p_u)
            if not w_u6.empty:
                u_lines.append(
                    SeriesLine(name="Sous-Emploi Large US (U-6)", points=calc.downsample_points(w_u6), color="#ff5c5c", dashed=True, currency="USD", unit="%", indicator_id="us_u6_rate")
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
                recession_spans=rec_spans,
                series=u_lines,
            )
        )

    p_nfp = _p("emp_nfp_chart", "3Y")
    if payrolls is not None:
        ma3 = payrolls.values.rolling(3).mean().dropna()
        win_m = calc.slice_period(payrolls.values, p_nfp)
        win = calc.slice_period(ma3, p_nfp)
        if not win.empty:
            panels.append(
                TerminalPanel(
                    id="emp_nfp_chart",
                    title="Créations d'Emplois US Nonfarm Payrolls (Barres & Moy. 3M)",
                    subtitle="Variation mensuelle brute (histogramme) et tendance lissée 3M (en milliers d'emplois, BLS)",
                    kind="timeseries",
                    span=6,
                    default_period="3Y",
                    effective_period=p_nfp,
                    currency="USD",
                    unit="k",
                    y_suffix="k",
                    indicator_id="us_payrolls_mom",
                    reference_line=0.0,
                    recession_spans=rec_spans,
                    series=[
                        SeriesLine(name="NFP Mensuel (k)", points=calc.downsample_points(win_m), color="#4da3ff", kind="histogram"),
                        SeriesLine(name="NFP Moyenne 3M (k)", points=calc.downsample_points(win), color="#22c55e"),
                    ],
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
                span=12,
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
