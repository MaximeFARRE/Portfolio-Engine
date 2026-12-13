"""Markets -> Sectors view: 11 GICS MSCI sectors, relative strength, risk & correlation matrix."""

from __future__ import annotations

import pandas as pd

from portfolio_engine.terminal import analytics_math as am
from portfolio_engine.terminal import calc
from portfolio_engine.terminal.contracts import (
    GeoMode,
    HeatmapColumn,
    HeatmapRow,
    KpiItem,
    Period,
    PhaseData,
    PhaseQuadrantLabels,
    PhaseSeries,
    PhaseTrajectoryPoint,
    ReferenceBand,
    SeriesLine,
    TableColumn,
    TableRow,
    TerminalPanel,
)
from portfolio_engine.terminal.sector_rotation import build_sector_rotation_panels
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
    "EU": ("MSCI Europe", "EUR", "MSCI_EUROPE_NET_EUR"),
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

    # 1b. Validated GICS Sector Rotation Allocation Table (US & EU, Lot 11 frozen model)
    if not is_compare and focus_u in ("US", "EU"):
        try:
            panels.extend(build_sector_rotation_panels(focus_u))  # type: ignore[arg-type]
        except ValueError as exc:
            warnings.append(f"Allocation sectorielle {focus_u} indisponible : {exc}")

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

    # 3. Relative Rotation Graph (RRG, span 6) + Cyclicals/Defensives & Dispersion/Correlation (span 6)
    parent = load_series(parent_sid, currency_hint=u_ccy) if parent_sid else None
    rrg_bench = (
        parent.values
        if parent is not None
        else pd.concat([calc.base_100(src.values) for _, _, src in loaded], axis=1, sort=True).dropna().mean(axis=1)
    )
    rrg_raw = am.compute_rrg({label: src.values for _, label, src in loaded}, rrg_bench, trail=8)
    _rrg_colors = (
        "#ff9800", "#4da3ff", "#22c55e", "#ffd54f", "#b388ff",
        "#26c6da", "#ff5c5c", "#f48fb1", "#dce775", "#80cbc4", "#ff8a65",
    )
    if rrg_raw:
        rrg_series = [
            PhaseSeries(
                id=item["id"],
                label=item["id"],
                color=_rrg_colors[idx % len(_rrg_colors)],
                current_x=item["current_x"],
                current_y=item["current_y"],
                quadrant=item["quadrant"],
                points=[PhaseTrajectoryPoint(**pt) for pt in item["points"]],
            )
            for idx, item in enumerate(rrg_raw)
        ]
        leaders = [s.label for s in rrg_series if s.quadrant == "leading"]
        improving = [s.label for s in rrg_series if s.quadrant == "improving"]
        panels.append(
            TerminalPanel(
                id="sec_rrg_phase",
                title=f"Relative Rotation Graph (RRG) — 11 Secteurs {u_label}",
                subtitle="Force relative (RS-Ratio, X) vs accélération (RS-Momentum, Y) — traînée hebdomadaire sur 8 semaines",
                kind="phase",
                span=6,
                default_period="1Y",
                effective_period="1Y",
                currency=u_ccy,
                custom=True,
                phase=PhaseData(
                    mode="quadrant",
                    x_label="RS-Ratio (Force Relative · centre 100)",
                    y_label="RS-Momentum (Accélération · centre 100)",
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
                    summary_description=(
                        f"En amélioration (Improving) : {', '.join(improving[:4])}"
                        if improving
                        else "Rotation horaire classique : Improving → Leading → Weakening → Lagging."
                    ),
                    as_of=rrg_raw[0]["points"][-1]["date"],
                    footnote="Gros point = position actuelle · traînée = 8 dernières semaines",
                ),
            )
        )

    # Cyclicals vs Defensives + Average Sector Correlation
    p_cyc = _p("sec_cyc_def_chart", "3Y")
    by_key = {k: src for k, _, src in loaded}
    cyc_keys = ("TECHNOLOGY", "CONSUMER_DISCRETIONARY", "INDUSTRIALS", "FINANCIALS", "MATERIALS")
    def_keys = ("HEALTH_CARE", "CONSUMER_STAPLES", "UTILITIES")
    cyc_list = [calc.base_100(by_key[k].values) for k in cyc_keys if k in by_key]
    def_list = [calc.base_100(by_key[k].values) for k in def_keys if k in by_key]
    if len(cyc_list) >= 3 and len(def_list) >= 2:
        c_idx = pd.concat(cyc_list, axis=1, sort=True).dropna().mean(axis=1)
        d_idx = pd.concat(def_list, axis=1, sort=True).dropna().mean(axis=1)
        cd_df = pd.concat({"c": c_idx, "d": d_idx}, axis=1, sort=True).dropna()
        cd_df = cd_df[cd_df["d"] > 0]
        if len(cd_df) > 20:
            cd_ratio = calc.base_100(calc.slice_period(cd_df["c"] / cd_df["d"], p_cyc))
            cd_sma = calc.slice_period(calc.sma_series(calc.base_100(cd_df["c"] / cd_df["d"]), 200), p_cyc)
            cd_lines = [
                SeriesLine(
                    name="Cycliques / Défensifs",
                    points=calc.downsample_points(cd_ratio),
                    color="#ff9800",
                    kind="baseline",
                    baseline_value=100.0,
                    currency=u_ccy,
                    indicator_id="equity_cyclicals_defensives" if focus_u == "WORLD" else None,
                )
            ]
            if not cd_sma.empty:
                # Rebase SMA onto same window scale cleanly using raw ratio SMA
                raw_ratio = cd_df["c"] / cd_df["d"]
                win_start = cd_ratio.index[0]
                base_val = float(raw_ratio.loc[win_start])
                sma_rebased = (raw_ratio.rolling(200).mean().loc[win_start:] / base_val) * 100.0
                if len(sma_rebased.dropna()) >= 2:
                    cd_lines.append(SeriesLine(name="SMA 200J", points=calc.downsample_points(sma_rebased.dropna()), color="#ffd54f", dashed=True))
            panels.append(
                TerminalPanel(
                    id="sec_cyc_def_chart",
                    title=f"Baromètre Cyclique : Cycliques / Défensifs ({u_label})",
                    subtitle=f"Panier équipondéré Cycliques vs Défensifs en Base 100 ({calc.PERIOD_LABELS[p_cyc]}) — thermomètre boursier de croissance",
                    kind="timeseries",
                    span=6,
                    default_period="3Y",
                    effective_period=p_cyc,
                    currency=u_ccy,
                    custom=True,
                    indicator_id="equity_cyclicals_defensives" if focus_u == "WORLD" else None,
                    reference_line=100.0,
                    series=cd_lines,
                )
            )

    # 3b. Relative Strength vs Parent (span 6) + Risk & Rotation Score Table (span 6)
    p_rel = _p("sec_rel_chart", "1Y")
    rel_lines: list[SeriesLine] = []
    spotlight = (
        ("TECHNOLOGY", "Technology", "#ff9800"),
        ("FINANCIALS", "Financials", "#4da3ff"),
        ("HEALTH_CARE", "Health Care", "#22c55e"),
        ("ENERGY", "Energy", "#ffd54f"),
    )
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

    # 4. Rolling Average Intra-Sector Correlation & Dispersion (span 12) + 1-Year Correlation Matrix (span 12)
    p_disp = _p("sec_dispersion_corr", "5Y")
    avg_corr = am.rolling_average_pairwise_correlation({label: src.values for _, label, src in loaded}, window=63)
    if not avg_corr.empty:
        win_c = calc.slice_period(avg_corr, p_disp)
        band_c = am.percentile_band(avg_corr)
        panels.append(
            TerminalPanel(
                id="sec_dispersion_corr",
                title=f"Régime Macro vs Stock-Picking — Corrélation Moyenne Intra-Sectorielle ({u_label})",
                subtitle="Corrélation moyenne glissante 63J entre les 11 secteurs (> 0,70 = stress systémique / macro-driven ; < 0,40 = forte rotation)",
                kind="timeseries",
                span=12,
                default_period="5Y",
                effective_period=p_disp,
                currency=u_ccy,
                custom=True,
                reference_line=0.5,
                reference_bands=[ReferenceBand(low=band_c[0], high=band_c[2], label="Zone 25e–75e pct")] if band_c else [],
                series=[
                    SeriesLine(
                        name="Corrélation moyenne 63J",
                        points=calc.downsample_points(win_c),
                        color="#b388ff",
                        kind="area",
                    )
                ],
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
