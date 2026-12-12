"""Economics -> Inflation view: headline, core, 3M/6M annualized trends, sector breakdown & breakevens."""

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
    YieldCurveLine,
)
from portfolio_engine.terminal.indicators import load_recession_spans, resolve_indicator
from portfolio_engine.terminal.store import load_series

_HICP_COUNTRIES: dict[str, tuple[str, str]] = {
    "EA": ("Zone Euro", "U2"),
    "FR": ("France", "FR"),
    "DE": ("Allemagne", "DE"),
    "IT": ("Italie", "IT"),
    "ES": ("Espagne", "ES"),
}

_ALL_REGIONS = {
    "US": ("États-Unis", "USD"),
    "EA": ("Zone Euro", "EUR"),
    "FR": ("France", "EUR"),
    "DE": ("Allemagne", "EUR"),
    "IT": ("Italie", "EUR"),
    "ES": ("Espagne", "EUR"),
}

_COLORS = ("#ff9800", "#4da3ff", "#22c55e", "#ffd54f", "#b388ff", "#26c6da")


def _headline_and_index(code: str) -> tuple[pd.Series | None, pd.Series | None, str]:
    """Return (yoy_series, index_series, currency) for one economy."""
    if code == "US":
        idx = load_series("FRED_PUBLIC_CPIAUCSL", currency_hint="USD")
        if idx is None:
            return None, None, "USD"
        m = idx.values.resample("ME").last().dropna()
        return calc.yoy_change(m, 12).dropna(), m, "USD"
    _, ecb_code = _HICP_COUNTRIES[code]
    anr = load_series(f"ECB_ICP_M_{ecb_code}_N_000000_4_ANR", currency_hint="EUR")
    inx = load_series(f"ECB_ICP_M_{ecb_code}_N_000000_4_INX", currency_hint="EUR")
    return (
        anr.values if anr is not None else None,
        inx.values.resample("ME").last().dropna() if inx is not None else None,
        "EUR",
    )


def _core_yoy(code: str) -> pd.Series | None:
    if code == "US":
        src = load_series("FRED_PUBLIC_CPILFESL", currency_hint="USD")
        return calc.yoy_change(src.values.resample("ME").last().dropna(), 12).dropna() if src is not None else None
    _, ecb_code = _HICP_COUNTRIES[code]
    src = load_series(f"ECB_ICP_M_{ecb_code}_N_XEF000_4_ANR", currency_hint="EUR")
    return src.values if src is not None else None


def build_inflation_panels(
    *,
    period: Period | None = None,
    geo_mode: GeoMode = "focus",
    regions: list[str] | None = None,
    panel_periods: dict[str, Period] | None = None,
) -> tuple[list[TerminalPanel], list[str]]:
    """Build Economics -> Inflation panels comparing YoY vs 3M/6M annualized trends & core."""
    overrides = panel_periods or {}
    selected = [r.upper() for r in (regions or ["US"]) if r.upper() in _ALL_REGIONS]
    if not selected:
        selected = ["US"]
    is_compare = geo_mode == "compare" or len(selected) > 1
    focus = selected[0]
    f_label, f_ccy = _ALL_REGIONS[focus]

    def _p(panel_id: str, default: Period = "10Y") -> Period:
        return overrides.get(panel_id) or period or default

    panels: list[TerminalPanel] = []
    warnings: list[str] = []

    # 1. KPI Strip
    kpis: list[KpiItem] = []
    yoy, idx_m, ccy = _headline_and_index(focus)
    core = _core_yoy(focus)
    ann6 = calc.annualized_change(idx_m, 6).dropna() if idx_m is not None else pd.Series(dtype=float)
    ann3 = calc.annualized_change(idx_m, 3).dropna() if idx_m is not None else pd.Series(dtype=float)

    if yoy is not None and not yoy.empty:
        v = float(yoy.iloc[-1])
        d = calc.latest_delta(yoy, 1)
        kpis.append(
            KpiItem(
                id="inf_headline",
                label=f"{f_label} Headline (YoY)",
                value=round(v, 2),
                formatted=calc.format_value(v, "percent"),
                delta=round(d, 2) if d is not None else None,
                delta_formatted=f"{d:+.2f}" if d is not None else None,
                delta_tone=calc.tone_for_delta(d, invert=True),
                delta_label="1M",
                currency=ccy,
                date=yoy.index[-1].date().isoformat(),
                frequency="M",
                indicator_id="us_cpi_yoy" if focus == "US" else ("ea_hicp_yoy" if focus == "EA" else None),
            )
        )
    if core is not None and not core.empty:
        v = float(core.iloc[-1])
        d = calc.latest_delta(core, 1)
        kpis.append(
            KpiItem(
                id="inf_core",
                label=f"{f_label} Core (YoY)",
                value=round(v, 2),
                formatted=calc.format_value(v, "percent"),
                delta=round(d, 2) if d is not None else None,
                delta_formatted=f"{d:+.2f}" if d is not None else None,
                delta_tone=calc.tone_for_delta(d, invert=True),
                delta_label="1M",
                currency=ccy,
                date=core.index[-1].date().isoformat(),
                frequency="M",
                indicator_id="us_core_cpi_yoy" if focus == "US" else ("ea_core_hicp_yoy" if focus == "EA" else None),
            )
        )
    if not ann6.empty:
        v6 = float(ann6.iloc[-1])
        kpis.append(
            KpiItem(
                id="inf_6m",
                label="Tendance 6M Annualisée",
                value=round(v6, 2),
                formatted=calc.format_value(v6, "percent"),
                delta_tone="negative" if v6 > 2.5 else "positive",
                currency=ccy,
                date=ann6.index[-1].date().isoformat(),
                frequency="M",
                custom=True,
                indicator_id="us_cpi_6m_ann" if focus == "US" else ("ea_hicp_6m_ann" if focus == "EA" else None),
            )
        )
    if not ann3.empty:
        v3 = float(ann3.iloc[-1])
        kpis.append(
            KpiItem(
                id="inf_3m",
                label="Tendance 3M Annualisée",
                value=round(v3, 2),
                formatted=calc.format_value(v3, "percent"),
                delta_tone="negative" if v3 > 2.5 else "positive",
                currency=ccy,
                date=ann3.index[-1].date().isoformat(),
                frequency="M",
                custom=True,
            )
        )
    if yoy is not None and not yoy.empty and not ann6.empty:
        imp = float(ann6.iloc[-1]) - float(yoy.iloc[-1])
        kpis.append(
            KpiItem(
                id="inf_impulse",
                label="Impulsion (6M ann. − YoY)",
                value=round(imp, 2),
                formatted=f"{imp:+.2f} pp",
                delta_tone=calc.tone_for_delta(imp, invert=True),
                currency=ccy,
                date=ann6.index[-1].date().isoformat(),
                frequency="M",
                custom=True,
            )
        )
    for ind_id, lbl in (("us_core_pce_yoy", "US Core PCE (Fed)"), ("us_breakeven_5y", "US Breakeven 5Y"), ("us_breakeven_10y", "US Breakeven 10Y")):
        res = resolve_indicator(ind_id)
        if res is not None and not res.values.empty:
            val = float(res.values.iloc[-1])
            d = calc.latest_delta(res.values, 1)
            kpis.append(
                KpiItem(
                    id=ind_id,
                    label=lbl,
                    value=round(val, 2),
                    formatted=calc.format_value(val, "percent"),
                    delta=round(d, 2) if d is not None else None,
                    delta_formatted=f"{d:+.2f}" if d is not None else None,
                    delta_tone=calc.tone_for_delta(d, invert=True),
                    currency="USD",
                    date=res.values.index[-1].date().isoformat(),
                    frequency=res.frequency,
                    indicator_id=ind_id,
                )
            )
    if kpis:
        panels.append(
            TerminalPanel(
                id="inf_kpi_strip",
                title=f"Synthèse Inflation & Tendances ({f_label})",
                subtitle="Inflation annuelle YoY, tendances récentes 3M/6M annualisées et anticipations de marché",
                kind="kpi_strip",
                span=12,
                default_period="10Y",
                effective_period=period or "10Y",
                kpis=kpis,
            )
        )

    # 2. YoY vs 3M/6M Annualized Trend Chart (span 6) + Core/Sector or International Compare Chart (span 6)
    p_tr = _p("inf_trend_chart", "10Y")
    trend_lines: list[SeriesLine] = []
    if yoy is not None and not yoy.empty:
        trend_lines.append(SeriesLine(name=f"{f_label} YoY", points=calc.downsample_points(calc.slice_period(yoy, p_tr)), color="#ff9800", currency=ccy))
    if not ann6.empty:
        trend_lines.append(SeriesLine(name="6M Annualisée", points=calc.downsample_points(calc.slice_period(ann6, p_tr)), color="#4da3ff", currency=ccy))
    if not ann3.empty:
        trend_lines.append(SeriesLine(name="3M Annualisée", points=calc.downsample_points(calc.slice_period(ann3, p_tr)), color="#26c6da", dashed=True, currency=ccy))
    if trend_lines:
        panels.append(
            TerminalPanel(
                id="inf_trend_chart",
                title=f"Inflation Annuelle vs Tendances Récentes ({f_label})",
                subtitle="Comparaison YoY classique vs rythmes annualisés 3M & 6M (cible 2 %)",
                kind="timeseries",
                span=6,
                default_period="10Y",
                effective_period=p_tr,
                currency=ccy,
                unit="%",
                y_suffix="%",
                reference_line=2.0,
                series=trend_lines,
            )
        )

    p_dec = _p("inf_decomp_chart", "10Y")
    dec_lines: list[SeriesLine] = []
    if is_compare:
        for idx, code in enumerate(selected):
            lbl, c_ccy = _ALL_REGIONS[code]
            s_yoy, _, _ = _headline_and_index(code)
            if s_yoy is not None and not s_yoy.empty:
                dec_lines.append(
                    SeriesLine(name=f"{lbl} YoY", points=calc.downsample_points(calc.slice_period(s_yoy, p_dec)), color=_COLORS[idx % len(_COLORS)], currency=c_ccy)
                )
        dec_title = "Comparaison Internationale de l'Inflation (YoY %)"
        dec_sub = "Inflation globale annuelle des économies sélectionnées (cible 2 %)"
    elif focus == "US":
        for ind_id, name, color, dashed in (
            ("us_cpi_yoy", "US CPI", "#ff9800", False),
            ("us_core_cpi_yoy", "US Core CPI", "#4da3ff", False),
            ("us_pce_yoy", "US PCE", "#22c55e", True),
            ("us_core_pce_yoy", "US Core PCE", "#b388ff", False),
        ):
            res = resolve_indicator(ind_id)
            if res is not None:
                dec_lines.append(
                    SeriesLine(name=name, points=calc.downsample_points(calc.slice_period(res.values, p_dec)), color=color, dashed=dashed, currency="USD", indicator_id=ind_id)
                )
        dec_title = "Mesures d'Inflation US : CPI vs PCE (Global & Core)"
        dec_sub = "Comparaison des indices prix à la consommation et PCE (Fed, %)"
    else:
        if focus == "EA":
            for sid, name, color, dashed, ind_id in (
                ("EUROSTAT_HICP_SERVICES_YOY_EA", "Services (Sticky)", "#ff5c5c", False, "ea_hicp_services_yoy"),
                ("EUROSTAT_HICP_GOODS_YOY_EA", "Biens Industriels", "#4da3ff", False, None),
                ("ECB_ICP_M_U2_N_XEF000_4_ANR", "Core (sous-jacent)", "#ffd54f", False, "ea_core_hicp_yoy"),
                ("EUROSTAT_HICP_ENERGY_YOY_EA", "Énergie", "#26c6da", True, None),
            ):
                src = load_series(sid, currency_hint="EUR")
                if src is not None:
                    dec_lines.append(
                        SeriesLine(name=name, points=calc.downsample_points(calc.slice_period(src.values, p_dec)), color=color, dashed=dashed, currency="EUR", indicator_id=ind_id)
                    )
            dec_title = "Inflation Zone Euro : Services (Sticky) vs Biens & Énergie"
            dec_sub = "Distingue l'inflation inerte des services de la composante biens/énergie (Eurostat, YoY %)"
        else:
            _, ecb_code = _HICP_COUNTRIES[focus]
            for suffix, name, color, dashed in (
                ("000000", "Global HICP", "#ff9800", False),
                ("XEF000", "Core (hors alim/éner)", "#4da3ff", False),
                ("011000", "Alimentation", "#22c55e", True),
                ("045000", "Énergie / Gaz / Élec.", "#ff5c5c", True),
            ):
                src = load_series(f"ECB_ICP_M_{ecb_code}_N_{suffix}_4_ANR", currency_hint="EUR")
                if src is not None:
                    dec_lines.append(
                        SeriesLine(name=name, points=calc.downsample_points(calc.slice_period(src.values, p_dec)), color=color, dashed=dashed, currency="EUR")
                    )
            dec_title = f"Décomposition Sectorielle HICP — {f_label}"
            dec_sub = "Global, sous-jacent (Core), alimentation et énergie (Eurostat/BCE, YoY %)"

    if dec_lines:
        panels.append(
            TerminalPanel(
                id="inf_decomp_chart",
                title=dec_title,
                subtitle=dec_sub,
                kind="timeseries",
                span=6,
                default_period="10Y",
                effective_period=p_dec,
                unit="%",
                y_suffix="%",
                reference_line=2.0,
                series=dec_lines,
            )
        )

    # 3. Term Structure of Expected Inflation (Cleveland Fed 1Y->30Y, span 6) + Inflation Pipeline PPI->CPI->Wages (span 6)
    clev_tenors = (
        ("1Y", "CLEVFED_EXP_INF_1Y"),
        ("2Y", "CLEVFED_EXP_INF_2Y"),
        ("5Y", "CLEVFED_EXP_INF_5Y"),
        ("10Y", "CLEVFED_EXP_INF_10Y"),
        ("30Y", "CLEVFED_EXP_INF_30Y"),
    )
    clev_loaded = [(lbl, s) for lbl, sid in clev_tenors if (s := load_series(sid, currency_hint="USD")) is not None]
    if len(clev_loaded) >= 4:
        anchor = max(s.values.index[-1] for _, s in clev_loaded)
        exp_curves: list[YieldCurveLine] = []
        for name, m_ago, color, dashed in (
            ("Actuel", 0, "#ff9800", False),
            ("Il y a 6 mois", 6, "#4da3ff", True),
            ("Il y a 1 an", 12, "#90a4ae", True),
        ):
            target = anchor - pd.DateOffset(months=m_ago)
            pts: list[tuple[str, float]] = []
            for lbl, src in clev_loaded:
                v = calc.value_on_or_before(src.values, target)
                if v is not None:
                    # CLEVFED_EXP_INF_* are decimal ratios -> * 100 for %
                    pts.append((lbl, round(v * 100.0, 2)))
            if len(pts) >= 4:
                exp_curves.append(YieldCurveLine(name=name, as_of=target.date().isoformat(), points=pts, color=color, dashed=dashed, currency="USD"))
        if exp_curves:
            panels.append(
                TerminalPanel(
                    id="inf_exp_curve",
                    title="Courbe à Terme des Anticipations d'Inflation (Cleveland Fed)",
                    subtitle="Structure 1A → 30A : vérifie si l'inflation reste ancrée autour de 2 % ou s'il existe une bosse court/long terme",
                    kind="yield_curve",
                    span=6,
                    default_period="1Y",
                    effective_period="1Y",
                    currency="USD",
                    unit="%",
                    y_suffix="%",
                    curves=exp_curves,
                )
            )

    p_pipe = _p("inf_pipeline_chart", "10Y")
    pipe_lines: list[SeriesLine] = []
    ppi_res = resolve_indicator("us_ppi_yoy")
    if ppi_res is not None:
        pipe_lines.append(SeriesLine(name="PPI Producteurs US (YoY)", points=calc.downsample_points(calc.slice_period(ppi_res.values, p_pipe)), color="#26c6da", dashed=True, currency="USD", indicator_id="us_ppi_yoy"))
    cpi_res = resolve_indicator("us_cpi_yoy")
    if cpi_res is not None:
        pipe_lines.append(SeriesLine(name="CPI Consommateurs US (YoY)", points=calc.downsample_points(calc.slice_period(cpi_res.values, p_pipe)), color="#ff9800", currency="USD", indicator_id="us_cpi_yoy"))
    wages_src = load_series("FRED_PUBLIC_CES0500000003", currency_hint="USD")
    if wages_src is not None:
        w_yoy = calc.yoy_change(wages_src.values.resample("ME").last().dropna(), 12).dropna()
        if not w_yoy.empty:
            pipe_lines.append(SeriesLine(name="Salaires Horaires US (YoY)", points=calc.downsample_points(calc.slice_period(w_yoy, p_pipe)), color="#b388ff", currency="USD"))
    if pipe_lines:
        panels.append(
            TerminalPanel(
                id="inf_pipeline_chart",
                title="Chaîne de Transmission des Prix (Pipeline PPI → CPI → Salaires)",
                subtitle="Détecte les pressions amont (PPI) et les risques de boucle prix-salaires (cible 2 %)",
                kind="timeseries",
                span=6,
                default_period="10Y",
                effective_period=p_pipe,
                currency="USD",
                unit="%",
                y_suffix="%",
                reference_line=2.0,
                series=pipe_lines,
            )
        )

    # 3b. US Underlying Sticky Inflation (Atlanta Sticky, Cleveland Median & Trimmed-Mean, Shelter YoY, span 6) + Supply Chain GSCPI (span 6)
    rec_spans = load_recession_spans()
    p_st = _p("inf_sticky_us_chart", "10Y")
    st_lines: list[SeriesLine] = []
    for ind_id, lbl, color, dashed in (
        ("us_sticky_cpi", "Atlanta Sticky Core CPI (YoY)", "#ff5c5c", False),
        ("us_median_cpi", "Cleveland Median CPI (% ann.)", "#ff9800", False),
    ):
        res = resolve_indicator(ind_id)
        if res is not None:
            w = calc.slice_period(res.values, p_st)
            if not w.empty:
                st_lines.append(SeriesLine(name=lbl, points=calc.downsample_points(w), color=color, dashed=dashed, currency="USD", indicator_id=ind_id))
    trm = load_series("FRED_PUBLIC_TRMMEANCPIM158SFRBCLE", currency_hint="USD")
    if trm is not None:
        w_t = calc.slice_period(trm.values, p_st)
        if not w_t.empty:
            st_lines.append(SeriesLine(name="16% Trimmed-Mean CPI", points=calc.downsample_points(w_t), color="#4da3ff", dashed=True, currency="USD"))
    shlt = load_series("FRED_PUBLIC_CUSR0000SAH1", currency_hint="USD")
    if shlt is not None:
        sh_yoy = calc.yoy_change(shlt.values.resample("ME").last().dropna(), 12).dropna()
        w_sh = calc.slice_period(sh_yoy, p_st)
        if not w_sh.empty:
            st_lines.append(SeriesLine(name="CPI Logement (Shelter YoY)", points=calc.downsample_points(w_sh), color="#b388ff", dashed=True, currency="USD"))
    if st_lines:
        panels.append(
            TerminalPanel(
                id="inf_sticky_us_chart",
                title="Inflation Persistante US : Sticky Core, Median, Trimmed-Mean & Shelter",
                subtitle="Mesures privilégiées par la Fed pour isoler l'inflation inerte du bruit cyclique (cible 2 %)",
                kind="timeseries",
                span=6,
                default_period="10Y",
                effective_period=p_st,
                currency="USD",
                unit="%",
                y_suffix="%",
                reference_line=2.0,
                recession_spans=rec_spans,
                series=st_lines,
            )
        )

    p_gsc = _p("inf_gscpi_chart", "10Y")
    gsc = resolve_indicator("nyfed_gscpi")
    if gsc is not None:
        w_g = calc.slice_period(gsc.values, p_gsc)
        if not w_g.empty:
            panels.append(
                TerminalPanel(
                    id="inf_gscpi_chart",
                    title="Pressions Chaînes d'Approvisionnement (NY Fed GSCPI)",
                    subtitle="Écarts-types vs moyenne historique (0) — indicateur avancé d'inflation des biens",
                    kind="timeseries",
                    span=6,
                    default_period="10Y",
                    effective_period=p_gsc,
                    unit="σ",
                    y_suffix="σ",
                    indicator_id="nyfed_gscpi",
                    reference_line=0.0,
                    recession_spans=rec_spans,
                    series=[SeriesLine(name="NY Fed GSCPI (σ)", points=calc.downsample_points(w_g), color="#26c6da", kind="baseline", baseline_value=0.0, invert_colors=True, indicator_id="nyfed_gscpi")],
                )
            )

    # 4. Breakeven Inflation Expectations + 5Y5Y Forward + Michigan 1Y (span 6) + International Comparison Table (span 6)
    p_be = _p("inf_breakeven_chart", "10Y")
    be_lines: list[SeriesLine] = []
    for ind_id, name, color, dashed in (
        ("us_5y5y_forward_inf", "US 5Y5Y Forward (Fed)", "#22c55e", False),
        ("us_breakeven_10y", "US Breakeven 10Y", "#ff9800", False),
        ("us_breakeven_5y", "US Breakeven 5Y", "#4da3ff", True),
    ):
        res = resolve_indicator(ind_id)
        if res is not None:
            be_lines.append(SeriesLine(name=name, points=calc.downsample_points(calc.slice_period(res.values, p_be)), color=color, dashed=dashed, currency="USD", indicator_id=ind_id))
    mich = load_series("FRED_PUBLIC_MICH", currency_hint="USD")
    if mich is not None:
        be_lines.append(SeriesLine(name="Ménages Michigan 1A", points=calc.downsample_points(calc.slice_period(mich.values, p_be)), color="#ff5c5c", dashed=True, currency="USD"))
    if be_lines:
        panels.append(
            TerminalPanel(
                id="inf_breakeven_chart",
                title="Anticipations d'Inflation : Marché (Breakevens & 5Y5Y) vs Ménages",
                subtitle="Points morts TIPS, 5Y5Y Forward (ancrage Fed) et anticipations ménages Michigan 1A (USD, %)",
                kind="timeseries",
                span=6,
                default_period="10Y",
                effective_period=p_be,
                currency="USD",
                unit="%",
                y_suffix="%",
                reference_line=2.0,
                series=be_lines,
            )
        )

    intl_rows: list[TableRow] = []
    for code, (lbl, c_ccy) in _ALL_REGIONS.items():
        s_yoy, s_idx, _ = _headline_and_index(code)
        s_core = _core_yoy(code)
        if s_yoy is None or s_yoy.empty:
            continue
        s6 = calc.annualized_change(s_idx, 6).dropna() if s_idx is not None else pd.Series(dtype=float)
        pct = calc.historical_percentile(s_yoy)
        intl_rows.append(
            TableRow(
                id=code,
                cells={
                    "region": lbl,
                    "ccy": c_ccy,
                    "yoy": round(float(s_yoy.iloc[-1]), 2),
                    "core": round(float(s_core.iloc[-1]), 2) if s_core is not None and not s_core.empty else None,
                    "ann6": round(float(s6.iloc[-1]), 2) if not s6.empty else None,
                    "pct": round(pct, 1) if pct is not None else None,
                    "date": s_yoy.index[-1].date().isoformat()[:7],
                },
            )
        )
    if intl_rows:
        panels.append(
            TerminalPanel(
                id="inf_intl_table",
                title="Comparaison Internationale de l'Inflation",
                subtitle="YoY global, Core, rythme 6M annualisé et rang historique",
                kind="table",
                span=6,
                default_period="10Y",
                effective_period=period or "10Y",
                table_columns=[
                    TableColumn(key="region", label="Zone", align="left", kind="text"),
                    TableColumn(key="ccy", label="Dev.", align="left", kind="badge"),
                    TableColumn(key="yoy", label="YoY", kind="percent"),
                    TableColumn(key="core", label="Core", kind="percent"),
                    TableColumn(key="ann6", label="6M Ann.", kind="percent"),
                    TableColumn(key="pct", label="Percentile", kind="percentile"),
                    TableColumn(key="date", label="Mois", kind="text"),
                ],
                table_rows=intl_rows,
            )
        )

    return panels, warnings
