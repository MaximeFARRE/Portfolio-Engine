"""Markets -> Sectors view: 11 GICS MSCI sectors, relative strength, risk & correlation matrix."""

from __future__ import annotations

from portfolio_engine.terminal import calc
from portfolio_engine.terminal.contracts import (
    GeoMode,
    HeatmapColumn,
    HeatmapRow,
    KpiItem,
    Period,
    SeriesLine,
    TableColumn,
    TableRow,
    TerminalPanel,
)
from portfolio_engine.terminal.store import load_series

_SECTOR_KEYS: tuple[tuple[str, str], ...] = (
    ("TECHNOLOGY", "Technology"),
    ("FINANCIALS", "Financials"),
    ("INDUSTRIALS", "Industrials"),
    ("COMMUNICATION", "Communication"),
    ("CONSUMER_DISCRETIONARY", "Consumer Disc."),
    ("HEALTH_CARE", "Health Care"),
    ("CONSUMER_STAPLES", "Consumer Staples"),
    ("ENERGY", "Energy"),
    ("MATERIALS", "Materials"),
    ("UTILITIES", "Utilities"),
    ("REAL_ESTATE", "Real Estate"),
)

_UNIVERSES: dict[str, tuple[str, str, str | None]] = {
    "WORLD": ("MSCI World", "USD", "MSCI_WORLD_NET_USD"),
    "US": ("MSCI USA", "USD", "MSCI_USA_NET_USD"),
    "EU": ("MSCI Europe", "EUR", None),  # Europe sectors are EUR; avoid mixing with USD parent
}


def _sector_sid(universe: str, sector_key: str) -> str:
    if universe == "WORLD":
        return f"MSCI_WORLD_{sector_key}_NET_USD"
    if universe == "US":
        if sector_key == "REAL_ESTATE":
            return "MSCI_USA_IMI_REAL_ESTATE_2525_NET_USD"
        return f"MSCI_USA_{sector_key}_NET_USD"
    return f"MSCI_EUROPE_{sector_key}_NET_EUR"


def build_sectors_panels(
    *,
    period: Period | None = None,
    geo_mode: GeoMode = "focus",
    regions: list[str] | None = None,
    panel_periods: dict[str, Period] | None = None,
) -> tuple[list[TerminalPanel], list[str]]:
    """Build Markets -> Sectors panels for World, USA, Europe or cross-region comparison."""
    overrides = panel_periods or {}
    selected = [r.upper() for r in (regions or ["WORLD"]) if r.upper() in _UNIVERSES]
    if not selected:
        selected = ["WORLD"]
    is_compare = geo_mode == "compare" or len(selected) > 1
    focus_u = selected[0]
    u_label, u_ccy, parent_sid = _UNIVERSES[focus_u]

    def _p(panel_id: str, default: Period = "1Y") -> Period:
        return overrides.get(panel_id) or period or default

    panels: list[TerminalPanel] = []
    warnings: list[str] = []

    # Load all 11 sectors for focus universe
    loaded: list[tuple[str, str, object]] = []
    for key, label in _SECTOR_KEYS:
        src = load_series(_sector_sid(focus_u, key), currency_hint=u_ccy)
        if src is not None:
            loaded.append((key, label, src))

    if not loaded:
        return panels, ["Aucune série sectorielle trouvée dans FDE."]

    # 1. KPI Strip: Leaders, Laggards, Dispersion
    m1_list = [(label, calc.period_return(src.values, "1M"), src.last_date) for _, label, src in loaded]
    m1_valid = [(lbl, val, dt) for lbl, val, dt in m1_list if val is not None]
    y1_valid = [(label, calc.period_return(src.values, "1Y"), src.last_date) for _, label, src in loaded if calc.period_return(src.values, "1Y") is not None]
    m1_valid.sort(key=lambda x: x[1], reverse=True)
    y1_valid.sort(key=lambda x: x[1], reverse=True)

    kpis: list[KpiItem] = []
    if m1_valid:
        top_lbl, top_v, dt = m1_valid[0]
        bot_lbl, bot_v, _ = m1_valid[-1]
        disp = top_v - bot_v
        kpis.extend(
            [
                KpiItem(
                    id="sec_top_1m",
                    label=f"Leader 1M · {top_lbl}",
                    value=round(top_v, 2),
                    formatted=calc.format_value(top_v, "signed_percent"),
                    delta_tone="positive",
                    currency=u_ccy,
                    date=dt,
                    frequency="J",
                ),
                KpiItem(
                    id="sec_bot_1m",
                    label=f"Retardataire 1M · {bot_lbl}",
                    value=round(bot_v, 2),
                    formatted=calc.format_value(bot_v, "signed_percent"),
                    delta_tone="negative",
                    currency=u_ccy,
                    date=dt,
                    frequency="J",
                ),
                KpiItem(
                    id="sec_dispersion",
                    label="Dispersion 1M (Top−Flop)",
                    value=round(disp, 2),
                    formatted=f"{disp:.1f} pp",
                    currency=u_ccy,
                    date=dt,
                    frequency="J",
                ),
            ]
        )
    if y1_valid:
        top_y_lbl, top_y_v, dt = y1_valid[0]
        kpis.append(
            KpiItem(
                id="sec_top_1y",
                label=f"Leader 1A · {top_y_lbl}",
                value=round(top_y_v, 2),
                formatted=calc.format_value(top_y_v, "signed_percent"),
                delta_tone="positive",
                currency=u_ccy,
                date=dt,
                frequency="J",
            )
        )
    if kpis:
        panels.append(
            TerminalPanel(
                id="sec_kpi_strip",
                title=f"Synthèse Sectorielle ({u_label})",
                subtitle="Leaders, retardataires et dispersion de rotation sur les 11 secteurs GICS Net Total Return",
                kind="kpi_strip",
                span=12,
                default_period="3M",
                effective_period=period or "3M",
                currency=u_ccy,
                kpis=kpis,
            )
        )

    # 2. Heatmap (Compare regions on 1Y, or multi-horizon on focus universe)
    if is_compare:
        cols = [HeatmapColumn(key=u, label=f"{_UNIVERSES[u][0]} ({_UNIVERSES[u][1]})") for u in selected]
        rows: list[HeatmapRow] = []
        for key, label in _SECTOR_KEYS:
            cells: dict[str, float | None] = {}
            for u in selected:
                s_u = load_series(_sector_sid(u, key), currency_hint=_UNIVERSES[u][1])
                r = calc.period_return(s_u.values, period or "1Y") if s_u is not None else None
                cells[u] = round(r, 2) if r is not None else None
            rows.append(HeatmapRow(id=key, label=label, cells=cells))
        first_u = selected[0]
        rows.sort(key=lambda r: r.cells.get(first_u) if r.cells.get(first_u) is not None else -999.0, reverse=True)
        panels.append(
            TerminalPanel(
                id="sec_heatmap",
                title=f"Comparaison Sectorielle Inter-Régions ({calc.PERIOD_LABELS[period or '1Y']})",
                subtitle="Performances Net Total Return en devise native de chaque univers",
                kind="heatmap",
                span=12,
                default_period="1Y",
                effective_period=period or "1Y",
                heatmap_scale="return",
                heatmap_columns=cols,
                heatmap_rows=rows,
            )
        )
    else:
        rows = []
        for key, label, src in loaded:
            cells = {
                h: (round(calc.period_return(src.values, h), 2) if calc.period_return(src.values, h) is not None else None)
                for h in ("1M", "3M", "YTD", "1Y", "3Y")
            }
            rows.append(HeatmapRow(id=key, label=label, currency=u_ccy, cells=cells))
        rows.sort(key=lambda r: r.cells.get("1M") if r.cells.get("1M") is not None else -999.0, reverse=True)
        panels.append(
            TerminalPanel(
                id="sec_heatmap",
                title=f"Heatmap Sectorielle — {u_label} GICS",
                subtitle=f"11 secteurs MSCI Net Total Return ({u_ccy}) triés par momentum 1 mois",
                kind="heatmap",
                span=12,
                default_period="3M",
                effective_period=period or "3M",
                currency=u_ccy,
                heatmap_scale="return",
                heatmap_columns=[
                    HeatmapColumn(key="1M", label="1M"),
                    HeatmapColumn(key="3M", label="3M"),
                    HeatmapColumn(key="YTD", label="YTD"),
                    HeatmapColumn(key="1Y", label="1A"),
                    HeatmapColumn(key="3Y", label="3A"),
                ],
                heatmap_rows=rows,
            )
        )

    # 3. Relative Strength vs Parent (span 6) + Risk & Rotation Score Table (span 6)
    p_rel = _p("sec_rel_chart", "1Y")
    parent = load_series(parent_sid, currency_hint=u_ccy) if parent_sid else None
    rel_lines: list[SeriesLine] = []
    spotlight = (
        ("TECHNOLOGY", "Technology", "#ff9800"),
        ("FINANCIALS", "Financials", "#4da3ff"),
        ("HEALTH_CARE", "Health Care", "#22c55e"),
        ("ENERGY", "Energy", "#ffd54f"),
    )
    by_key = {k: src for k, _, src in loaded}
    for key, label, color in spotlight:
        src = by_key.get(key)
        if src is None:
            continue
        ser = (
            calc.relative_strength(src.values, parent.values, p_rel)
            if parent is not None
            else calc.base_100(calc.slice_period(src.values, p_rel))
        )
        if not ser.empty:
            rel_lines.append(SeriesLine(name=label, points=calc.downsample_points(ser), color=color, currency=u_ccy))
    if rel_lines:
        panels.append(
            TerminalPanel(
                id="sec_rel_chart",
                title=f"Force Relative Sectorielle vs {u_label}" if parent is not None else f"Dynamique Sectorielle {u_label} (Base 100)",
                subtitle=f"Ratio secteur / indice parent en Base 100 ({calc.PERIOD_LABELS[p_rel]}, {u_ccy})" if parent is not None else f"Base 100 ({calc.PERIOD_LABELS[p_rel]}, {u_ccy})",
                kind="timeseries",
                span=6,
                default_period="1Y",
                effective_period=p_rel,
                currency=u_ccy,
                reference_line=100.0,
                series=rel_lines,
            )
        )

    # Risk & Rotation Score table
    risk_rows: list[TableRow] = []
    for key, label, src in loaded:
        r3m = calc.period_return(src.values, "3M")
        r6m = calc.period_return(src.values, "6M")
        vol = calc.annualized_volatility(src.values, 63)
        dd = calc.current_drawdown(src.values)
        dist = calc.sma_distance(src.values, 200)
        # Rotation score = volatility-adjusted average momentum (3M & 6M)
        rot = None
        if r3m is not None and r6m is not None and vol is not None and vol > 0:
            rot = round(((r3m + r6m) / 2.0) / vol * 10.0, 2)
        risk_rows.append(
            TableRow(
                id=key,
                cells={
                    "sector": label,
                    "r3m": round(r3m, 2) if r3m is not None else None,
                    "sma200": round(dist, 2) if dist is not None else None,
                    "vol": round(vol, 1) if vol is not None else None,
                    "dd": round(dd, 2) if dd is not None else None,
                    "rot": f"{rot:+.2f}" if rot is not None else "—",
                },
            )
        )
    risk_rows.sort(
        key=lambda r: float(str(r.cells["rot"]).replace("+", "")) if r.cells["rot"] != "—" else -999.0,
        reverse=True,
    )
    panels.append(
        TerminalPanel(
            id="sec_risk_table",
            title="Score de Rotation & Risque Sectoriel",
            subtitle=f"Classement par momentum 3M/6M ajusté de la volatilité ({u_ccy})",
            kind="table",
            span=6,
            default_period="3M",
            effective_period=period or "3M",
            currency=u_ccy,
            custom=True,
            table_columns=[
                TableColumn(key="sector", label="Secteur", align="left", kind="text"),
                TableColumn(key="r3m", label="3M", kind="delta_percent"),
                TableColumn(key="sma200", label="vs SMA200", kind="delta_percent"),
                TableColumn(key="vol", label="Vol 63J", kind="percent"),
                TableColumn(key="dd", label="DD", kind="delta_percent"),
                TableColumn(key="rot", label="Score Rot.", kind="text"),
            ],
            table_rows=risk_rows,
        )
    )

    # 4. 1-Year Sector Correlation Matrix (span 12)
    corr_map = calc.return_correlation_matrix({label: src.values for _, label, src in loaded}, window=252)
    if corr_map:
        short_names = {
            "Technology": "Tech",
            "Financials": "Fin",
            "Industrials": "Ind",
            "Communication": "Comm",
            "Consumer Disc.": "CDisc",
            "Health Care": "Health",
            "Consumer Staples": "CStap",
            "Energy": "Ener",
            "Materials": "Mat",
            "Utilities": "Util",
            "Real Estate": "RE",
        }
        labels = list(corr_map.keys())
        panels.append(
            TerminalPanel(
                id="sec_corr_matrix",
                title=f"Matrice de Corrélation Sectorielle ({u_label} · 252 séances)",
                subtitle="Corrélations des rendements quotidiens entre les 11 secteurs GICS (-1 à +1)",
                kind="heatmap",
                span=12,
                default_period="1Y",
                effective_period="1Y",
                currency=u_ccy,
                heatmap_scale="correlation",
                heatmap_columns=[HeatmapColumn(key=lbl, label=short_names.get(lbl, lbl[:5])) for lbl in labels],
                heatmap_rows=[
                    HeatmapRow(id=lbl, label=lbl, cells=corr_map[lbl])
                    for lbl in labels
                ],
            )
        )

    return panels, warnings
