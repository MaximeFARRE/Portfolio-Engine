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
)
from portfolio_engine.terminal.indicators import resolve_indicator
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

    # 3. Breakeven Inflation Expectations (span 6) + International Comparison Table (span 6)
    p_be = _p("inf_breakeven_chart", "10Y")
    be_lines: list[SeriesLine] = []
    for ind_id, name, color in (("us_breakeven_10y", "US Breakeven 10Y", "#ff9800"), ("us_breakeven_5y", "US Breakeven 5Y", "#4da3ff")):
        res = resolve_indicator(ind_id)
        if res is not None:
            be_lines.append(SeriesLine(name=name, points=calc.downsample_points(calc.slice_period(res.values, p_be)), color=color, currency="USD", indicator_id=ind_id))
    if be_lines:
        panels.append(
            TerminalPanel(
                id="inf_breakeven_chart",
                title="Anticipations d'Inflation de Marché (Breakevens US)",
                subtitle="Points morts d'inflation 5A et 10A issus du marché TIPS (USD, %)",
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
