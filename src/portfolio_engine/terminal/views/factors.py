"""Markets -> Factors view: MSCI factor styles, style spreads & Ken French long/short premia."""

from __future__ import annotations

import pandas as pd

from portfolio_engine.terminal import analytics_math as am
from portfolio_engine.terminal import calc
from portfolio_engine.terminal.contracts import (
    BarChartData,
    BarItem,
    GeoMode,
    HeatmapColumn,
    HeatmapRow,
    KpiItem,
    Period,
    PhaseData,
    PhaseQuadrantLabels,
    PhaseSeries,
    PhaseTrajectoryPoint,
    SeriesLine,
    TableColumn,
    TableRow,
    TerminalPanel,
)
from portfolio_engine.terminal.store import load_series

_FACTORS: tuple[tuple[str, str, str], ...] = (
    ("VALUE", "Value", "#ff9800"),
    ("GROWTH", "Growth", "#4da3ff"),
    ("QUALITY", "Quality", "#22c55e"),
    ("MOMENTUM", "Momentum", "#ffd54f"),
    ("SMALL_CAP", "Small Cap", "#b388ff"),
    ("MIN_VOL", "Min Volatility", "#26c6da"),
    ("HIGH_DIVIDEND", "High Dividend", "#ff8a65"),
)

_UNIVERSES: dict[str, tuple[str, str, str | None]] = {
    "WORLD": ("MSCI World", "USD", "MSCI_WORLD_NET_USD"),
    "US": ("MSCI USA", "USD", "MSCI_USA_NET_USD"),
    "EU": ("MSCI Europe", "EUR", None),
}

_KEN_FRENCH: dict[str, tuple[tuple[str, str, str, str | None], ...]] = {
    "WORLD": (
        ("HML (Value)", "FRENCH_DEVELOPED_HML", "#ff9800", "kf_dev_hml"),
        ("SMB (Size)", "FRENCH_DEVELOPED_SMB", "#b388ff", "kf_dev_smb"),
        ("RMW (Quality)", "FRENCH_DEVELOPED_RMW", "#22c55e", "kf_dev_rmw"),
        ("WML (Momentum)", "FRENCH_DEVELOPED_WML", "#ffd54f", "kf_dev_wml"),
        ("CMA (Investment)", "FRENCH_DEVELOPED_CMA", "#26c6da", None),
    ),
    "US": (
        ("HML (Value)", "FRENCH_US_HML", "#ff9800", None),
        ("SMB (Size)", "FRENCH_US_SMB", "#b388ff", None),
        ("RMW (Quality)", "FRENCH_US_RMW", "#22c55e", None),
        ("MOM (Momentum)", "FRENCH_US_MOM", "#ffd54f", None),
        ("CMA (Investment)", "FRENCH_US_CMA", "#26c6da", None),
    ),
    "EU": (
        ("HML (Value)", "FRENCH_EUROPE_HML", "#ff9800", None),
        ("SMB (Size)", "FRENCH_EUROPE_SMB", "#b388ff", None),
        ("RMW (Quality)", "FRENCH_EUROPE_RMW", "#22c55e", None),
        ("WML (Momentum)", "FRENCH_EUROPE_WML", "#ffd54f", None),
        ("CMA (Investment)", "FRENCH_EUROPE_CMA", "#26c6da", None),
    ),
}


def _factor_sid(universe: str, factor_key: str) -> str:
    if universe == "WORLD":
        return f"MSCI_WORLD_{factor_key}_NET_USD"
    if universe == "US":
        return f"MSCI_USA_{factor_key}_NET_USD"
    return f"MSCI_EUROPE_{factor_key}_NET_EUR"


def build_factors_panels(
    *,
    period: Period | None = None,
    geo_mode: GeoMode = "focus",
    regions: list[str] | None = None,
    panel_periods: dict[str, Period] | None = None,
) -> tuple[list[TerminalPanel], list[str]]:
    """Build Markets -> Factors panels for World, USA, Europe or cross-region comparison."""
    overrides = panel_periods or {}
    selected = [r.upper() for r in (regions or ["WORLD"]) if r.upper() in _UNIVERSES]
    if not selected:
        selected = ["WORLD"]
    is_compare = geo_mode == "compare" or len(selected) > 1
    focus_u = selected[0]
    u_label, u_ccy, parent_sid = _UNIVERSES[focus_u]

    def _p(panel_id: str, default: Period = "3Y") -> Period:
        return overrides.get(panel_id) or period or default

    panels: list[TerminalPanel] = []
    warnings: list[str] = []

    loaded = []
    for key, label, color in _FACTORS:
        src = load_series(_factor_sid(focus_u, key), currency_hint=u_ccy)
        if src is not None:
            loaded.append((key, label, color, src))
    if not loaded:
        return panels, ["Aucune série factorielle trouvée dans FDE."]

    by_key = {k: src for k, _, _, src in loaded}

    # 1. KPI strip: 7 factors (1Y + 1M delta) + Value - Growth spread (1Y)
    kpis: list[KpiItem] = []
    for key, label, _, src in loaded:
        r1y = calc.period_return(src.values, "1Y")
        r1m = calc.period_return(src.values, "1M")
        kpis.append(
            KpiItem(
                id=f"fac_{focus_u}_{key}",
                label=f"{label} (1A)",
                value=round(r1y, 2) if r1y is not None else None,
                formatted=calc.format_value(r1y, "signed_percent"),
                delta=round(r1m, 2) if r1m is not None else None,
                delta_formatted=calc.format_value(r1m, "signed_percent") if r1m is not None else None,
                delta_tone=calc.tone_for_delta(r1m),
                delta_label="1M",
                currency=u_ccy,
                date=src.last_date,
                frequency=src.frequency,
            )
        )
    if "VALUE" in by_key and "GROWTH" in by_key:
        rv = calc.period_return(by_key["VALUE"].values, "1Y")
        rg = calc.period_return(by_key["GROWTH"].values, "1Y")
        if rv is not None and rg is not None:
            vg = rv - rg
            kpis.append(
                KpiItem(
                    id="fac_val_gro_1y",
                    label="Value − Growth (1A)",
                    value=round(vg, 2),
                    formatted=f"{vg:+.2f} pp",
                    delta_tone=calc.tone_for_delta(vg),
                    currency=u_ccy,
                    date=by_key["VALUE"].last_date,
                    frequency="J",
                    custom=True,
                    indicator_id="factor_world_val_gro" if focus_u == "WORLD" else None,
                )
            )
    panels.append(
        TerminalPanel(
            id="fac_kpi_strip",
            title=f"Performance Factorielle 1A ({u_label})",
            subtitle=f"7 grands facteurs MSCI Net Total Return ({u_ccy}) et écart Value − Growth",
            kind="kpi_strip",
            span=12,
            default_period="3Y",
            effective_period=period or "3Y",
            currency=u_ccy,
            kpis=kpis,
        )
    )

    # 2. Factor Cumulative Performance Base 100 (span 8) + Style Rotation Ratios (span 4)
    p_perf = _p("fac_perf_chart", "3Y")
    perf_lines: list[SeriesLine] = []
    for _, label, color, src in loaded:
        rebased = calc.base_100(calc.slice_period(src.values, p_perf))
        if not rebased.empty:
            perf_lines.append(SeriesLine(name=label, points=calc.downsample_points(rebased), color=color, currency=u_ccy))
    if perf_lines:
        panels.append(
            TerminalPanel(
                id="fac_perf_chart",
                title=f"Comparaison des Facteurs — {u_label} (Base 100)",
                subtitle=f"Évolution Net Total Return sur {calc.PERIOD_LABELS[p_perf]} ({u_ccy})",
                kind="timeseries",
                span=8,
                default_period="3Y",
                effective_period=p_perf,
                currency=u_ccy,
                reference_line=100.0,
                series=perf_lines,
            )
        )

    p_rot = _p("fac_style_spreads", "5Y")
    rot_lines: list[SeriesLine] = []
    if "VALUE" in by_key and "GROWTH" in by_key:
        vg_rel = calc.relative_strength(by_key["VALUE"].values, by_key["GROWTH"].values, p_rot)
        if not vg_rel.empty:
            rot_lines.append(
                SeriesLine(
                    name="Value / Growth",
                    points=calc.downsample_points(vg_rel),
                    color="#ff9800",
                    currency=u_ccy,
                    indicator_id="factor_world_val_gro" if focus_u == "WORLD" else None,
                )
            )
    parent = load_series(parent_sid, currency_hint=u_ccy) if parent_sid else None
    if "SMALL_CAP" in by_key and parent is not None:
        sl_rel = calc.relative_strength(by_key["SMALL_CAP"].values, parent.values, p_rot)
        if not sl_rel.empty:
            rot_lines.append(
                SeriesLine(
                    name="Small / Large",
                    points=calc.downsample_points(sl_rel),
                    color="#b388ff",
                    currency=u_ccy,
                    indicator_id="factor_world_small_large" if focus_u == "WORLD" else None,
                )
            )
    if "QUALITY" in by_key and parent is not None:
        ql_rel = calc.relative_strength(by_key["QUALITY"].values, parent.values, p_rot)
        if not ql_rel.empty:
            rot_lines.append(SeriesLine(name="Quality / Marché", points=calc.downsample_points(ql_rel), color="#22c55e", dashed=True, currency=u_ccy))
    if rot_lines:
        panels.append(
            TerminalPanel(
                id="fac_style_spreads",
                title="Rotations de Style (Base 100)",
                subtitle=f"Ratios relatifs sur {calc.PERIOD_LABELS[p_rot]} (> 100 = surperformance)",
                kind="timeseries",
                span=4,
                default_period="5Y",
                effective_period=p_rot,
                currency=u_ccy,
                custom=True,
                reference_line=100.0,
                series=rot_lines,
            )
        )

    # 2b. Factor RRG (span 6) + Factor Interest Rate Sensitivity / Implied Duration (span 6)
    rrg_bench = (
        parent.values
        if parent is not None
        else pd.concat([calc.base_100(src.values) for _, _, _, src in loaded], axis=1, sort=True).dropna().mean(axis=1)
    )
    fac_rrg = am.compute_rrg({label: src.values for _, label, _, src in loaded}, rrg_bench, trail=8)
    color_by_label = {label: color for _, label, color, _ in loaded}
    if fac_rrg:
        rrg_series = [
            PhaseSeries(
                id=item["id"],
                label=item["id"],
                color=color_by_label.get(item["id"], "#ff9800"),
                current_x=item["current_x"],
                current_y=item["current_y"],
                quadrant=item["quadrant"],
                points=[PhaseTrajectoryPoint(**pt) for pt in item["points"]],
            )
            for item in fac_rrg
        ]
        leaders = [s.label for s in rrg_series if s.quadrant == "leading"]
        panels.append(
            TerminalPanel(
                id="fac_rrg_phase",
                title=f"Relative Rotation Graph (RRG) — Styles {u_label}",
                subtitle="Force relative vs accélération des 7 facteurs MSCI (traînée 8 semaines)",
                kind="phase",
                span=6,
                default_period="1Y",
                effective_period="1Y",
                currency=u_ccy,
                custom=True,
                phase=PhaseData(
                    mode="quadrant",
                    x_label="RS-Ratio (centre 100)",
                    y_label="RS-Momentum (centre 100)",
                    x_center=100.0,
                    y_center=100.0,
                    quadrants=PhaseQuadrantLabels(
                        top_left="IMPROVING",
                        top_right="LEADING",
                        bottom_left="LAGGING",
                        bottom_right="WEAKENING",
                    ),
                    series=rrg_series,
                    summary_label=f"Leading : {', '.join(leaders[:3]) or '—'}",
                    summary_description="Visualise instantanément quels styles accélèrent face à l'indice parent.",
                    as_of=fac_rrg[0]["points"][-1]["date"],
                    footnote="Gros point = position actuelle · traînée = 8 semaines",
                ),
            )
        )

    rate_sid = "ECB_YC_B_U2_EUR_4F_G_N_A_SV_C_YM_PY_10Y" if focus_u == "EU" else "UST_NOMINAL_10Y"
    rate_lbl = "Euro AAA 10Y" if focus_u == "EU" else "US 10Y"
    rate_src = load_series(rate_sid)
    if rate_src is not None:
        beta_items: list[BarItem] = []
        for key, label, _, src in loaded:
            beta = am.rate_sensitivity_beta(src.values, rrg_bench, rate_src.values, window=252)
            if beta is not None:
                beta_items.append(
                    BarItem(
                        id=f"rb_{key}",
                        label=label,
                        value=round(beta, 2),
                        color="#22c55e" if beta >= 0 else "#ff5c5c",
                        tone="positive" if beta >= 0 else "negative",
                    )
                )
        beta_items.sort(key=lambda it: it.value, reverse=True)
        if beta_items:
            panels.append(
                TerminalPanel(
                    id="fac_rate_beta_bar",
                    title=f"Sensibilité des Facteurs aux Taux ({rate_lbl} · 252J)",
                    subtitle="Surperformance estimée (%) pour +100 pb de hausse du taux 10Y — vert = pro-taux (Value), rouge = longue duration implicite",
                    kind="bar",
                    span=6,
                    default_period="1Y",
                    effective_period="1Y",
                    currency=u_ccy,
                    custom=True,
                    bar_chart=BarChartData(
                        orientation="horizontal",
                        items=beta_items,
                        reference_line=0.0,
                        suffix="%",
                    ),
                )
            )

    # 3. Multi-horizon Factor Heatmap (or Compare across regions)
    if is_compare:
        cols = [HeatmapColumn(key=u, label=f"{_UNIVERSES[u][0]} ({_UNIVERSES[u][1]})") for u in selected]
        h_rows: list[HeatmapRow] = []
        for key, label, _ in _FACTORS:
            cells: dict[str, float | None] = {}
            for u in selected:
                s_u = load_series(_factor_sid(u, key), currency_hint=_UNIVERSES[u][1])
                r = calc.period_return(s_u.values, period or "1Y") if s_u is not None else None
                cells[u] = round(r, 2) if r is not None else None
            h_rows.append(HeatmapRow(id=key, label=label, cells=cells))
        panels.append(
            TerminalPanel(
                id="fac_heatmap",
                title=f"Comparaison Factorielle Inter-Régions ({calc.PERIOD_LABELS[period or '1Y']})",
                subtitle="Performances Net Total Return en devise native",
                kind="heatmap",
                span=12,
                default_period="1Y",
                effective_period=period or "1Y",
                heatmap_scale="return",
                heatmap_columns=cols,
                heatmap_rows=h_rows,
            )
        )
    else:
        h_rows = []
        for key, label, _, src in loaded:
            cells = {
                h: (round(calc.period_return(src.values, h), 2) if calc.period_return(src.values, h) is not None else None)
                for h in ("1M", "3M", "YTD", "1Y", "3Y", "5Y")
            }
            h_rows.append(HeatmapRow(id=key, label=label, currency=u_ccy, cells=cells))
        h_rows.sort(key=lambda r: r.cells.get("1Y") if r.cells.get("1Y") is not None else -999.0, reverse=True)
        panels.append(
            TerminalPanel(
                id="fac_heatmap",
                title=f"Heatmap Factorielle Multi-Horizons ({u_label})",
                subtitle=f"Performances cumulées Net Total Return ({u_ccy}) triées par 1A",
                kind="heatmap",
                span=12,
                default_period="3Y",
                effective_period=period or "3Y",
                currency=u_ccy,
                heatmap_scale="return",
                heatmap_columns=[
                    HeatmapColumn(key="1M", label="1M"),
                    HeatmapColumn(key="3M", label="3M"),
                    HeatmapColumn(key="YTD", label="YTD"),
                    HeatmapColumn(key="1Y", label="1A"),
                    HeatmapColumn(key="3Y", label="3A"),
                    HeatmapColumn(key="5Y", label="5A"),
                ],
                heatmap_rows=h_rows,
            )
        )

    # 4. Ken French + AQR (BAB / QMJ) Long/Short Pure Factor Premia (span 6) + Underwater Drawdowns (span 6)
    p_kf = _p("fac_kf_chart", "10Y")
    kf_lines: list[SeriesLine] = []
    kf_dd_lines: list[SeriesLine] = []
    for name, sid, color, ind_id in _KEN_FRENCH[focus_u]:
        src = load_series(sid, currency_hint="USD")
        if src is None:
            continue
        wealth = calc.cumulate_daily_pct_returns(src.values, period=p_kf)
        if not wealth.empty:
            kf_lines.append(
                SeriesLine(name=name, points=calc.downsample_points(wealth), color=color, currency="USD", indicator_id=ind_id)
            )
            dd_ser = am.drawdown_series(wealth)
            if not dd_ser.empty:
                kf_dd_lines.append(
                    SeriesLine(name=name, points=calc.downsample_points(dd_ser), color=color, currency="USD", unit="%", indicator_id=ind_id)
                )
    aqr_region = {"WORLD": "GLOBAL", "US": "USA", "EU": "EUROPE"}[focus_u]
    for aqr_name, aqr_sid, aqr_color, aqr_ind in (
        ("AQR BAB (Low-Beta)", f"AQR_BAB_{aqr_region}", "#f48fb1", "aqr_bab_usa" if focus_u == "US" else None),
        ("AQR QMJ (Quality)", f"AQR_QMJ_{aqr_region}", "#80cbc4", "aqr_qmj_usa" if focus_u == "US" else None),
    ):
        aqr_src = load_series(aqr_sid, currency_hint="USD")
        if aqr_src is not None:
            w_ret = calc.slice_period(aqr_src.values, p_kf)
            if len(w_ret) >= 2:
                aqr_wealth = (1.0 + w_ret).cumprod() * 100.0
                kf_lines.append(
                    SeriesLine(name=aqr_name, points=calc.downsample_points(aqr_wealth), color=aqr_color, dashed=True, currency="USD", indicator_id=aqr_ind)
                )
    if kf_lines:
        kf_region_label = {"WORLD": "Developed", "US": "US", "EU": "Europe"}[focus_u]
        panels.append(
            TerminalPanel(
                id="fac_kf_chart",
                title=f"Primes Factorielles Long/Short — Ken French & AQR ({kf_region_label})",
                subtitle=f"Richesse cumulée en Base 100 sur {calc.PERIOD_LABELS[p_kf]} (HML, SMB, RMW, WML + AQR BAB & QMJ, USD)",
                kind="timeseries",
                span=6,
                default_period="10Y",
                effective_period=p_kf,
                currency="USD",
                reference_line=100.0,
                series=kf_lines,
            )
        )
    if kf_dd_lines:
        panels.append(
            TerminalPanel(
                id="fac_kf_drawdowns",
                title="Drawdowns des Primes Factorielles (Underwater · Ken French)",
                subtitle=f"Pertes maximales depuis le sommet sur {calc.PERIOD_LABELS[p_kf]} — révèle les retournements (« momentum crashes », cycles Value)",
                kind="timeseries",
                span=6,
                default_period="10Y",
                effective_period=p_kf,
                currency="USD",
                unit="%",
                y_suffix="%",
                custom=True,
                reference_line=0.0,
                series=kf_dd_lines,
            )
        )

    risk_rows: list[TableRow] = []
    for key, label, _, src in loaded:
        r3m = calc.period_return(src.values, "3M")
        r1y = calc.period_return(src.values, "1Y")
        vol = calc.annualized_volatility(src.values, 63)
        dd = calc.current_drawdown(src.values)
        dist = calc.sma_distance(src.values, 200)
        mom_score = round((r3m / vol) * 10.0, 2) if (r3m is not None and vol is not None and vol > 0) else None
        risk_rows.append(
            TableRow(
                id=key,
                cells={
                    "factor": label,
                    "r3m": round(r3m, 2) if r3m is not None else None,
                    "r1y": round(r1y, 2) if r1y is not None else None,
                    "sma200": round(dist, 2) if dist is not None else None,
                    "vol": round(vol, 1) if vol is not None else None,
                    "dd": round(dd, 2) if dd is not None else None,
                    "score": f"{mom_score:+.2f}" if mom_score is not None else "—",
                },
            )
        )
    panels.append(
        TerminalPanel(
            id="fac_risk_table",
            title="Risque & Score de Momentum Factoriel",
            subtitle=f"Volatilité 63J, drawdown, distance SMA 200J et momentum ajusté du risque ({u_ccy})",
            kind="table",
            span=12,
            default_period="3Y",
            effective_period=period or "3Y",
            currency=u_ccy,
            custom=True,
            table_columns=[
                TableColumn(key="factor", label="Facteur", align="left", kind="text"),
                TableColumn(key="r3m", label="3M", kind="delta_percent"),
                TableColumn(key="r1y", label="1A", kind="delta_percent"),
                TableColumn(key="sma200", label="vs SMA200", kind="delta_percent"),
                TableColumn(key="vol", label="Vol 63J", kind="percent"),
                TableColumn(key="dd", label="DD", kind="delta_percent"),
                TableColumn(key="score", label="Mom/Vol", kind="text"),
            ],
            table_rows=risk_rows,
        )
    )

    return panels, warnings
