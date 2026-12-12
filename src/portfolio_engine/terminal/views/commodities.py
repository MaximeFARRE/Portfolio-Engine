"""Markets -> Commodities view: 4 commodity families, intermarket ratios & CFTC COT positioning."""

from __future__ import annotations

import pandas as pd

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
from portfolio_engine.terminal.indicators import resolve_indicator
from portfolio_engine.terminal.store import load_series

_COMMODITY_TABLE: tuple[tuple[str, str, str, str, str | None], ...] = (
    ("Métaux précieux", "Or Spot", "GOLDPRICE_GOLD_USD", "USD/oz", "gold_usd"),
    ("Métaux précieux", "Argent", "PINK_SILVER", "USD/oz", "silver_usd"),
    ("Métaux précieux", "Platine", "PINK_PLATINUM", "USD/oz", None),
    ("Métaux industriels", "Cuivre", "PINK_COPPER", "USD/mt", "copper_usd"),
    ("Métaux industriels", "Aluminium", "PINK_ALUMINUM", "USD/mt", None),
    ("Métaux industriels", "Nickel", "PINK_NICKEL", "USD/mt", None),
    ("Métaux industriels", "Zinc", "PINK_ZINC", "USD/mt", None),
    ("Métaux industriels", "Minerai de fer", "PINK_IRON_ORE_CFR_SPOT", "USD/dmtu", None),
    ("Énergie", "Pétrole Brent", "FRED_PUBLIC_DCOILBRENTEU", "USD/bbl", "brent_usd"),
    ("Énergie", "Pétrole WTI", "FRED_PUBLIC_DCOILWTICO", "USD/bbl", "wti_usd"),
    ("Énergie", "Gaz Naturel US", "PINK_NATURAL_GAS_US", "USD/mmbtu", "natgas_us"),
    ("Énergie", "Gaz Naturel Europe", "PINK_NATURAL_GAS_EUROPE", "USD/mmbtu", None),
    ("Agriculture", "Blé US (HRW)", "PINK_WHEAT_US_HRW", "USD/mt", None),
    ("Agriculture", "Maïs", "PINK_MAIZE", "USD/mt", None),
    ("Agriculture", "Café Arabica", "PINK_COFFEE_ARABICA", "USD/kg", None),
    ("Agriculture", "Cacao", "PINK_COCOA", "USD/kg", None),
    ("Agriculture", "Sucre Mondial", "PINK_SUGAR_WORLD", "USD/kg", None),
)

_COT_COMMODITIES: tuple[tuple[str, str, str], ...] = (
    ("Or (Gold)", "COT_GOLD_MM_NET_PCT_OI", "#ffd54f"),
    ("Argent (Silver)", "COT_SILVER_MM_NET_PCT_OI", "#90a4ae"),
    ("Cuivre (Copper)", "COT_COPPER_MM_NET_PCT_OI", "#ff9800"),
    ("Pétrole WTI", "COT_WTI_MM_NET_PCT_OI", "#26c6da"),
    ("Gaz Naturel", "COT_NATGAS_MM_NET_PCT_OI", "#b388ff"),
)


def _kpi(ind_id: str, label: str, *, delta_mode: str = "pct") -> KpiItem | None:
    res = resolve_indicator(ind_id)
    if res is None or res.values.empty:
        return None
    val = float(res.values.iloc[-1])
    if delta_mode == "pct":
        delta = calc.latest_pct_delta(res.values, 1)
        dfmt = calc.format_value(delta, "signed_percent") if delta is not None else None
    else:
        delta = calc.latest_delta(res.values, 1)
        dfmt = f"{delta:+.2f}" if delta is not None else None
    return KpiItem(
        id=ind_id,
        label=label,
        value=round(val, 4),
        formatted=calc.format_value(val, res.format_kind),
        delta=round(delta, 4) if delta is not None else None,
        delta_formatted=dfmt,
        delta_tone=calc.tone_for_delta(delta),
        delta_label="1J" if res.frequency == "J" else "1M",
        currency=res.currency or "USD",
        unit=res.unit,
        date=res.values.index[-1].date().isoformat(),
        frequency=res.frequency,
        custom=res.custom,
        indicator_id=ind_id,
    )


def build_commodities_panels(
    *,
    period: Period | None = None,
    panel_periods: dict[str, Period] | None = None,
) -> tuple[list[TerminalPanel], list[str]]:
    """Build Markets -> Commodities panels from Pink Sheet, FRED, GoldPrice & CFTC COT."""
    overrides = panel_periods or {}

    def _p(panel_id: str, default: Period = "5Y") -> Period:
        return overrides.get(panel_id) or period or default

    panels: list[TerminalPanel] = []
    warnings: list[str] = []

    # 1. KPI strip (8 key benchmarks + intermarket ratios + implied vols)
    kpis = [
        k
        for k in (
            _kpi("gold_usd", "Or Spot"),
            _kpi("copper_usd", "Cuivre"),
            _kpi("brent_usd", "Pétrole Brent"),
            _kpi("ratio_gold_silver", "Ratio Or / Argent", delta_mode="abs"),
            _kpi("ratio_copper_gold", "Ratio Cuivre / Or", delta_mode="abs"),
            _kpi("ratio_gold_oil", "Ratio Or / Pétrole", delta_mode="abs"),
            _kpi("gvz_gold_vol", "Vol. Or (GVZ)", delta_mode="abs"),
            _kpi("ovx_oil_vol", "Vol. Pétrole (OVX)", delta_mode="abs"),
        )
        if k is not None
    ]
    if kpis:
        panels.append(
            TerminalPanel(
                id="cmd_kpi_strip",
                title="Repères Matières Premières & Ratios",
                subtitle="Métaux précieux, industriels, énergie et ratios intermarchés (USD)",
                kind="kpi_strip",
                span=12,
                default_period="5Y",
                effective_period=period or "5Y",
                currency="USD",
                kpis=kpis,
            )
        )

    # 2. All 4 Families Comparative Table (span 12)
    rows: list[TableRow] = []
    for family, label, sid, unit, ind_id in _COMMODITY_TABLE:
        src = load_series(sid, currency_hint="USD")
        if src is None:
            continue
        val = float(src.values.iloc[-1])
        pct = calc.historical_percentile(src.values)
        rows.append(
            TableRow(
                id=sid,
                indicator_id=ind_id,
                cells={
                    "family": family,
                    "name": label,
                    "unit": unit,
                    "last": calc.format_value(val, "price"),
                    "r1m": round(calc.period_return(src.values, "1M"), 2) if calc.period_return(src.values, "1M") is not None else None,
                    "r3m": round(calc.period_return(src.values, "3M"), 2) if calc.period_return(src.values, "3M") is not None else None,
                    "ytd": round(calc.period_return(src.values, "YTD"), 2) if calc.period_return(src.values, "YTD") is not None else None,
                    "r1y": round(calc.period_return(src.values, "1Y"), 2) if calc.period_return(src.values, "1Y") is not None else None,
                    "r3y": round(calc.period_return(src.values, "3Y"), 2) if calc.period_return(src.values, "3Y") is not None else None,
                    "pct": round(pct, 1) if pct is not None else None,
                },
            )
        )
    if rows:
        panels.append(
            TerminalPanel(
                id="cmd_families_table",
                title="Panorama des 4 Familles de Matières Premières",
                subtitle="Métaux précieux, industriels, énergie et agriculture (Pink Sheet / FRED / GoldPrice, USD)",
                kind="table",
                span=12,
                default_period="5Y",
                effective_period=period or "5Y",
                currency="USD",
                table_columns=[
                    TableColumn(key="family", label="Famille", align="left", kind="badge"),
                    TableColumn(key="name", label="Actif", align="left", kind="text"),
                    TableColumn(key="unit", label="Unité", align="left", kind="text"),
                    TableColumn(key="last", label="Dernier", kind="text"),
                    TableColumn(key="r1m", label="1M", kind="delta_percent"),
                    TableColumn(key="r3m", label="3M", kind="delta_percent"),
                    TableColumn(key="ytd", label="YTD", kind="delta_percent"),
                    TableColumn(key="r1y", label="1A", kind="delta_percent"),
                    TableColumn(key="r3y", label="3A", kind="delta_percent"),
                    TableColumn(key="pct", label="Percentile", kind="percentile"),
                ],
                table_rows=rows,
            )
        )

    # 3. Relative Performance Base 100 (span 6) + Intermarket Ratios Base 100 (span 6)
    p_perf = _p("cmd_perf_chart", "5Y")
    perf_lines: list[SeriesLine] = []
    for label, sid, color in (
        ("Or Spot", "GOLDPRICE_GOLD_USD", "#ffd54f"),
        ("Cuivre", "PINK_COPPER", "#ff9800"),
        ("Pétrole Brent", "FRED_PUBLIC_DCOILBRENTEU", "#26c6da"),
        ("Blé US", "PINK_WHEAT_US_HRW", "#22c55e"),
    ):
        src = load_series(sid, currency_hint="USD")
        if src is not None:
            rebased = calc.base_100(calc.slice_period(src.values, p_perf))
            if not rebased.empty:
                perf_lines.append(SeriesLine(name=label, points=calc.downsample_points(rebased), color=color, currency="USD"))
    if perf_lines:
        panels.append(
            TerminalPanel(
                id="cmd_perf_chart",
                title="Dynamique Comparée des Grandes Familles (Base 100)",
                subtitle=f"Évolution relative sur {calc.PERIOD_LABELS[p_perf]} (USD)",
                kind="timeseries",
                span=6,
                default_period="5Y",
                effective_period=p_perf,
                currency="USD",
                reference_line=100.0,
                series=perf_lines,
            )
        )

    p_rat = _p("cmd_ratios_chart", "10Y")
    rat_lines: list[SeriesLine] = []
    for ind_id, name, color in (
        ("ratio_copper_gold", "Cuivre / Or (Croissance)", "#ff9800"),
        ("ratio_gold_silver", "Or / Argent (Défensif)", "#4da3ff"),
        ("ratio_gold_usa", "Or / MSCI USA", "#ffd54f"),
    ):
        res = resolve_indicator(ind_id)
        if res is not None:
            rebased = calc.base_100(calc.slice_period(res.values, p_rat))
            if not rebased.empty:
                rat_lines.append(SeriesLine(name=name, points=calc.downsample_points(rebased), color=color, indicator_id=ind_id))
    if rat_lines:
        panels.append(
            TerminalPanel(
                id="cmd_ratios_chart",
                title="Ratios Intermarchés (Base 100)",
                subtitle=f"Signaux de croissance, d'inflation et d'aversion au risque ({calc.PERIOD_LABELS[p_rat]})",
                kind="timeseries",
                span=6,
                default_period="10Y",
                effective_period=p_rat,
                custom=True,
                reference_line=100.0,
                series=rat_lines,
            )
        )

    # 3b. Intermarket Institutional Signals: Gold vs Inverted TIPS Real 10Y (span 6) + Daily Copper/Gold vs US 10Y (span 6)
    def _zscore_window(s: pd.Series, per: Period) -> pd.Series:
        w = calc.slice_period(s.dropna(), per)
        if len(w) < 15:
            return pd.Series(dtype=float)
        std = float(w.std(ddof=0))
        if std <= 1e-12:
            return pd.Series(dtype=float)
        return (w - float(w.mean())) / std

    p_gr = _p("cmd_gold_vs_real", "5Y")
    gold_src = load_series("GOLDPRICE_GOLD_USD", currency_hint="USD")
    real10_src = load_series("UST_REAL_10Y", currency_hint="USD")
    if gold_src and real10_src:
        z_gold = _zscore_window(gold_src.values, p_gr)
        z_inv_real = _zscore_window(-real10_src.values, p_gr)
        if not z_gold.empty and not z_inv_real.empty:
            panels.append(
                TerminalPanel(
                    id="cmd_gold_vs_real",
                    title="Or Spot vs Taux Réels TIPS 10Y Inversés (Z-Score)",
                    subtitle=f"Relation macro historique sur {calc.PERIOD_LABELS[p_gr]} — révèle le décrochage récent (achats banques centrales / prime géopolitique)",
                    kind="timeseries",
                    span=6,
                    default_period="5Y",
                    effective_period=p_gr,
                    currency="USD",
                    unit="σ",
                    y_suffix="σ",
                    custom=True,
                    reference_line=0.0,
                    series=[
                        SeriesLine(name="Or Spot (Z-Score)", points=calc.downsample_points(z_gold), color="#ffd54f", indicator_id="gold_usd"),
                        SeriesLine(name="−TIPS Réel 10Y (inversé, Z-Score)", points=calc.downsample_points(z_inv_real), color="#4da3ff", dashed=True, indicator_id="us_real_10y"),
                    ],
                )
            )

    p_cg = _p("cmd_copper_gold_vs_10y", "5Y")
    hg_src = load_series("YAHOO_HG_F", currency_hint="USD")
    y10_src = load_series("UST_NOMINAL_10Y", currency_hint="USD")
    if hg_src and gold_src and y10_src:
        cg_df = pd.concat({"cu": hg_src.values, "au": gold_src.values}, axis=1, sort=True).dropna()
        cg_df = cg_df[cg_df["au"] > 0]
        if len(cg_df) > 30:
            cg_daily = cg_df["cu"] / cg_df["au"]
            z_cg = _zscore_window(cg_daily, p_cg)
            z_10 = _zscore_window(y10_src.values, p_cg)
            if not z_cg.empty and not z_10.empty:
                panels.append(
                    TerminalPanel(
                        id="cmd_copper_gold_vs_10y",
                        title="Signal Gundlach : Cuivre / Or (Quotidien) vs US 10Y (Z-Score)",
                        subtitle=f"Baromètre quotidien croissance industrielle vs taux souverain sur {calc.PERIOD_LABELS[p_cg]} — repère les divergences taux/cycle",
                        kind="timeseries",
                        span=6,
                        default_period="5Y",
                        effective_period=p_cg,
                        currency="USD",
                        unit="σ",
                        y_suffix="σ",
                        custom=True,
                        indicator_id="ratio_copper_gold_daily",
                        reference_line=0.0,
                        series=[
                            SeriesLine(name="Cuivre / Or Quotidien (Z-Score)", points=calc.downsample_points(z_cg), color="#ff9800", indicator_id="ratio_copper_gold_daily"),
                            SeriesLine(name="US Treasury 10Y (Z-Score)", points=calc.downsample_points(z_10), color="#26c6da", dashed=True, indicator_id="us_10y"),
                        ],
                    )
                )

    # 3c. US Weekly Crude Oil Inventories (EIA, span 6) + Global Supply Chain Pressure (NY Fed GSCPI, span 6)
    p_inv = _p("cmd_crude_stocks", "5Y")
    stocks = load_series("EIA_US_CRUDE_STOCKS_W", currency_hint="USD")
    if stocks is not None:
        st_m = stocks.values / 1000.0  # MBBL -> Millions of Barrels
        w_st = calc.slice_period(st_m, p_inv)
        ma5y = st_m.rolling(260, min_periods=52).mean().dropna()
        w_ma = calc.slice_period(ma5y, p_inv)
        if not w_st.empty:
            panels.append(
                TerminalPanel(
                    id="cmd_crude_stocks",
                    title="Stocks Commerciaux de Pétrole Brut US (EIA · Millions de Barils)",
                    subtitle="Inventaires hebdomadaires EIA face à leur moyenne glissante 5 ans — baromètre physique offre/demande",
                    kind="timeseries",
                    span=6,
                    default_period="5Y",
                    effective_period=p_inv,
                    unit="Mbbl",
                    y_suffix=" M",
                    series=[
                        SeriesLine(name="Stocks Brut US (Mbbl)", points=calc.downsample_points(w_st), color="#26c6da", kind="area"),
                        *(
                            [SeriesLine(name="Moyenne 5 ans", points=calc.downsample_points(w_ma), color="#ffd54f", dashed=True)]
                            if not w_ma.empty
                            else []
                        ),
                    ],
                )
            )

    p_gsc = _p("cmd_gscpi_chart", "10Y")
    gscpi = resolve_indicator("nyfed_gscpi")
    if gscpi is not None:
        w_g = calc.slice_period(gscpi.values, p_gsc)
        if not w_g.empty:
            panels.append(
                TerminalPanel(
                    id="cmd_gscpi_chart",
                    title="Pressions Chaînes d'Approvisionnement Mondiales (NY Fed GSCPI)",
                    subtitle="Écarts-types par rapport à la moyenne historique (> +1σ = tensions logistiques / fret élevées)",
                    kind="timeseries",
                    span=6,
                    default_period="10Y",
                    effective_period=p_gsc,
                    unit="σ",
                    y_suffix="σ",
                    indicator_id="nyfed_gscpi",
                    reference_line=0.0,
                    series=[
                        SeriesLine(
                            name="NY Fed GSCPI (σ)",
                            points=calc.downsample_points(w_g),
                            color="#ff9800",
                            kind="baseline",
                            baseline_value=0.0,
                            invert_colors=True,
                            indicator_id="nyfed_gscpi",
                        )
                    ],
                )
            )

    # 4. CFTC COT Index 0-100 Bullet Gauge (span 6) + CFTC COT History (span 6) + COT Table (span 12)
    p_cot = _p("cmd_cot_chart", "3Y")
    cot_lines: list[SeriesLine] = []
    cot_rows: list[TableRow] = []
    cot_bullets: list[BarItem] = []
    for label, sid, color in _COT_COMMODITIES:
        src = load_series(sid)
        if src is None:
            continue
        win = calc.slice_period(src.values, p_cot)
        if not win.empty:
            cot_lines.append(SeriesLine(name=label, points=calc.downsample_points(win), color=color, unit="% OI"))
        val = float(src.values.iloc[-1])
        w4 = calc.value_on_or_before(src.values, src.values.index[-1] - pd.DateOffset(weeks=4))
        d4 = round(val - w4, 2) if w4 is not None else None
        pct = calc.historical_percentile(src.values)
        idx_3y = am.cot_index(src.values, window=156)
        c_idx = float(idx_3y.iloc[-1]) if not idx_3y.empty else None
        if c_idx is not None:
            cot_bullets.append(
                BarItem(
                    id=f"cidx_{sid}",
                    label=label,
                    value=round(c_idx, 1),
                    secondary_value=50.0,
                    color="#ff5c5c" if c_idx >= 85 else ("#22c55e" if c_idx <= 15 else "#4da3ff"),
                    sublabel=f"{val:+.1f}% OI",
                )
            )
        cot_rows.append(
            TableRow(
                id=sid,
                indicator_id="cot_gold_pct" if sid == "COT_GOLD_MM_NET_PCT_OI" else None,
                cells={
                    "asset": label,
                    "net": round(val, 2),
                    "d4w": d4,
                    "cot_idx": round(c_idx, 0) if c_idx is not None else None,
                    "pct": round(pct, 1) if pct is not None else None,
                    "date": src.last_date,
                },
            )
        )
    if cot_bullets:
        panels.append(
            TerminalPanel(
                id="cmd_cot_bullet",
                title="COT Index 3 Ans Normalisé (0–100 · Extrêmes de Positionnement)",
                subtitle="> 85 (rouge) = consensus spéculatif saturé ; < 15 (vert) = capitulation / sous-positionnement",
                kind="bar",
                span=6,
                default_period="3Y",
                effective_period="3Y",
                custom=True,
                bar_chart=BarChartData(
                    orientation="bullet",
                    items=cot_bullets,
                    reference_line=50.0,
                    min_value=0.0,
                    max_value=100.0,
                    suffix="/100",
                ),
            )
        )
    if cot_lines:
        panels.append(
            TerminalPanel(
                id="cmd_cot_chart",
                title="Positionnement Spéculatif CFTC COT (% Open Interest)",
                subtitle="Managed Money Net % OI hebdomadaire — repère 0 % = neutralité",
                kind="timeseries",
                span=6,
                default_period="3Y",
                effective_period=p_cot,
                unit="% OI",
                y_suffix="%",
                reference_line=0.0,
                series=cot_lines,
            )
        )
    if cot_rows:
        panels.append(
            TerminalPanel(
                id="cmd_cot_table",
                title="Synthèse COT Matières Premières",
                subtitle="Position nette spéculative, variation 4 semaines, COT Index 3 ans (0–100) et percentile historique",
                kind="table",
                span=12,
                default_period="3Y",
                effective_period=p_cot,
                table_columns=[
                    TableColumn(key="asset", label="Contrat", align="left", kind="text"),
                    TableColumn(key="net", label="Net % OI", kind="delta_percent"),
                    TableColumn(key="d4w", label="Var. 4S", kind="delta_percent"),
                    TableColumn(key="cot_idx", label="COT Idx 3A", kind="percentile"),
                    TableColumn(key="pct", label="Pct Hist.", kind="percentile"),
                    TableColumn(key="date", label="Date", kind="text"),
                ],
                table_rows=cot_rows,
            )
        )

    return panels, warnings
