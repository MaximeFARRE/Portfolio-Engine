"""Markets -> Risk & Sentiment view: implied vol, Put/Call, stress, COT, cross-asset corr & drawdowns."""

from __future__ import annotations

from portfolio_engine.terminal import calc
from portfolio_engine.terminal.contracts import (
    HeatmapColumn,
    HeatmapRow,
    KpiItem,
    Period,
    SeriesLine,
    TableColumn,
    TableRow,
    TerminalPanel,
)
from portfolio_engine.terminal.indicators import resolve_indicator
from portfolio_engine.terminal.store import load_series

_CROSS_RISK_ASSETS: tuple[tuple[str, str, str, str], ...] = (
    ("Actions Monde", "MSCI_WORLD_NET_USD", "USD", "World"),
    ("Actions USA", "MSCI_USA_NET_USD", "USD", "USA"),
    ("Oblig. IG US", "FRED_PUBLIC_BAMLCC0A0CMTRIV", "USD", "IG US"),
    ("US Treasury 20A+", "SAFE_RATE_20PL", "USD", "UST20+"),
    ("US High Yield", "FRED_PUBLIC_BAMLHYH0A0HYM2TRIV", "USD", "HY US"),
    ("Or Spot", "GOLDPRICE_GOLD_USD", "USD", "Or"),
    ("Pétrole Brent", "FRED_PUBLIC_DCOILBRENTEU", "USD", "Brent"),
    ("EUR / USD", "ECB_EXR_D_USD_EUR_SP00_A", "USD", "EURUSD"),
)


def _kpi(ind_id: str, label: str, *, invert: bool = True, pct: bool = True) -> KpiItem | None:
    res = resolve_indicator(ind_id)
    if res is None or res.values.empty:
        return None
    val = float(res.values.iloc[-1])
    delta = calc.latest_delta(res.values, 1)
    dfmt = calc.format_value(delta, "signed_bps") if res.format_kind == "bps" and delta is not None else (f"{delta:+.2f}" if delta is not None else None)
    p = calc.historical_percentile(res.values) if pct else None
    return KpiItem(
        id=ind_id,
        label=label,
        value=round(val, 4),
        formatted=calc.format_value(val, res.format_kind),
        delta=round(delta, 4) if delta is not None else None,
        delta_formatted=dfmt,
        delta_tone=calc.tone_for_delta(delta, invert=invert),
        delta_label="1J" if res.frequency == "J" else "1S",
        currency=res.currency,
        unit=res.unit,
        date=res.values.index[-1].date().isoformat(),
        frequency=res.frequency,
        custom=res.custom,
        indicator_id=ind_id,
        percentile=round(p, 1) if p is not None else None,
    )


def build_risk_panels(
    *,
    period: Period | None = None,
    panel_periods: dict[str, Period] | None = None,
) -> tuple[list[TerminalPanel], list[str]]:
    """Build Markets -> Risk & Sentiment panels from CBOE, CNN, FRED & CFTC COT."""
    overrides = panel_periods or {}

    def _p(panel_id: str, default: Period = "3Y") -> Period:
        return overrides.get(panel_id) or period or default

    panels: list[TerminalPanel] = []
    warnings: list[str] = []

    # 1. KPI Strip (8 key risk & sentiment indicators)
    kpis = [
        k
        for k in (
            _kpi("custom_market_risk", "Baromètre Risque Marché", invert=True),
            _kpi("vix", "Cboe VIX", invert=True),
            _kpi("vix_term_ratio", "Structure VIX / VIX3M", invert=True),
            _kpi("vvix", "Cboe VVIX", invert=True),
            _kpi("put_call_equity", "Put/Call Equity", invert=True),
            _kpi("cnn_fear_greed", "CNN Fear & Greed", invert=False),
            _kpi("stlfsi", "St. Louis Stress Index", invert=True),
            _kpi("us_hy_oas", "US High Yield OAS", invert=True),
        )
        if k is not None
    ]
    if kpis:
        panels.append(
            TerminalPanel(
                id="risk_kpi_strip",
                title="Thermomètre Risque, Volatilité & Sentiment",
                subtitle="Volatilité implicite, options, stress financier, crédit et baromètre maison (percentiles historiques)",
                kind="kpi_strip",
                span=12,
                default_period="3Y",
                effective_period=period or "3Y",
                kpis=kpis,
            )
        )

    # 2. Implied Volatility Term Structure (span 6) + House Risk Barometer (span 6)
    p_vol = _p("risk_vol_chart", "3Y")
    vol_lines: list[SeriesLine] = []
    for label, sid, color, dashed in (
        ("VIX (30J)", "CBOE_VIX", "#ff9800", False),
        ("VIX3M (3M)", "CBOE_VIX3M", "#4da3ff", False),
        ("VIX9D (9J)", "CBOE_VIX9D", "#ff5c5c", True),
    ):
        src = load_series(sid)
        if src is not None:
            win = calc.slice_period(src.values, p_vol)
            if not win.empty:
                vol_lines.append(SeriesLine(name=label, points=calc.downsample_points(win), color=color, dashed=dashed))
    if vol_lines:
        panels.append(
            TerminalPanel(
                id="risk_vol_chart",
                title="Structure de Terme de la Volatilité Implicite (Cboe)",
                subtitle="VIX9D, VIX et VIX3M — VIX9D > VIX3M traduit un pic de stress court terme",
                kind="timeseries",
                span=6,
                default_period="3Y",
                effective_period=p_vol,
                unit="pts",
                reference_line=20.0,
                series=vol_lines,
            )
        )

    p_bar = _p("risk_barometer_chart", "3Y")
    bar_res = resolve_indicator("custom_market_risk")
    if bar_res is not None:
        win = calc.slice_period(bar_res.values, p_bar)
        if not win.empty:
            panels.append(
                TerminalPanel(
                    id="risk_barometer_chart",
                    title="Baromètre Risque Marché (Composite Maison)",
                    subtitle="Score causal 0–100 : VIX + VIX/VIX3M + St. Louis Stress + US HY OAS",
                    kind="timeseries",
                    span=6,
                    default_period="3Y",
                    effective_period=p_bar,
                    unit="/ 100",
                    y_suffix="/100",
                    custom=True,
                    indicator_id="custom_market_risk",
                    reference_line=50.0,
                    series=[SeriesLine(name="Risque Marché (0–100)", points=calc.downsample_points(win), color="#b388ff")],
                )
            )

    # 3. Options Put/Call Ratio (10D SMA smoothed) (span 6) + Cross-Asset CFTC COT (span 6)
    p_pc = _p("risk_put_call_chart", "3Y")
    pc_lines: list[SeriesLine] = []
    for label, sid, color in (
        ("Equity Put/Call (SMA 10J)", "CBOE_PUT_CALL_EQUITY", "#ff9800"),
        ("Total Put/Call (SMA 10J)", "CBOE_PUT_CALL_TOTAL", "#4da3ff"),
        ("Index Put/Call (SMA 10J)", "CBOE_PUT_CALL_INDEX", "#26c6da"),
    ):
        src = load_series(sid)
        if src is not None:
            smoothed = calc.sma_series(src.values, 10)
            win = calc.slice_period(smoothed, p_pc)
            if not win.empty:
                pc_lines.append(SeriesLine(name=label, points=calc.downsample_points(win), color=color))
    if pc_lines:
        panels.append(
            TerminalPanel(
                id="risk_put_call_chart",
                title="Ratios Put / Call Cboe (Lissés SMA 10J)",
                subtitle="Demande relative de protection par options sur actions et indices US",
                kind="timeseries",
                span=6,
                default_period="3Y",
                effective_period=p_pc,
                reference_line=0.8,
                series=pc_lines,
            )
        )

    p_cot = _p("risk_cot_chart", "3Y")
    cot_lines: list[SeriesLine] = []
    for label, sid, color in (
        ("S&P 500 (Leveraged)", "COT_SP500_LEV_NET_PCT_OI", "#ff9800"),
        ("Nasdaq-100 (Leveraged)", "COT_NASDAQ_LEV_NET_PCT_OI", "#4da3ff"),
        ("US 10Y (Leveraged)", "COT_UST10Y_LEV_NET_PCT_OI", "#26c6da"),
        ("Or (Managed Money)", "COT_GOLD_MM_NET_PCT_OI", "#ffd54f"),
    ):
        src = load_series(sid)
        if src is not None:
            win = calc.slice_period(src.values, p_cot)
            if not win.empty:
                cot_lines.append(SeriesLine(name=label, points=calc.downsample_points(win), color=color, unit="% OI"))
    if cot_lines:
        panels.append(
            TerminalPanel(
                id="risk_cot_chart",
                title="Positionnement Spéculatif Cross-Asset (CFTC COT)",
                subtitle="Positions nettes en % de l'Open Interest sur actions, taux et or",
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

    # 4. Cross-Asset Correlation Matrix (span 6) + Drawdowns & Realized Vol Table (span 6)
    loaded_cross = []
    for label, sid, ccy, short in _CROSS_RISK_ASSETS:
        src = load_series(sid, currency_hint=ccy)
        if src is not None:
            loaded_cross.append((label, ccy, short, src))

    corr_map = calc.return_correlation_matrix({short: src.values for _, _, short, src in loaded_cross}, window=252)
    if corr_map:
        shorts = list(corr_map.keys())
        panels.append(
            TerminalPanel(
                id="risk_corr_matrix",
                title="Corrélations Cross-Asset (252 séances)",
                subtitle="Corrélations des rendements quotidiens (-1 bleu à +1 ambre)",
                kind="heatmap",
                span=6,
                default_period="1Y",
                effective_period="1Y",
                heatmap_scale="correlation",
                heatmap_columns=[HeatmapColumn(key=s, label=s) for s in shorts],
                heatmap_rows=[HeatmapRow(id=s, label=s, cells=corr_map[s]) for s in shorts],
            )
        )

    dd_rows: list[TableRow] = []
    for label, ccy, _, src in loaded_cross:
        dd = calc.current_drawdown(src.values)
        vol = calc.annualized_volatility(src.values, 63)
        r1m = calc.period_return(src.values, "1M")
        dd_rows.append(
            TableRow(
                id=src.series_id,
                cells={
                    "asset": label,
                    "ccy": ccy,
                    "r1m": round(r1m, 2) if r1m is not None else None,
                    "vol": round(vol, 1) if vol is not None else None,
                    "dd": round(dd, 2) if dd is not None else None,
                },
            )
        )
    if dd_rows:
        panels.append(
            TerminalPanel(
                id="risk_drawdowns_table",
                title="Drawdowns & Volatilité Historique Cross-Asset",
                subtitle="Distance aux plus hauts historiques et volatilité réalisée 63J (devises natives)",
                kind="table",
                span=6,
                default_period="1Y",
                effective_period=period or "1Y",
                table_columns=[
                    TableColumn(key="asset", label="Classe d'actifs", align="left", kind="text"),
                    TableColumn(key="ccy", label="Dev.", align="left", kind="badge"),
                    TableColumn(key="r1m", label="1M", kind="delta_percent"),
                    TableColumn(key="vol", label="Vol 63J", kind="percent"),
                    TableColumn(key="dd", label="Drawdown", kind="delta_percent"),
                ],
                table_rows=dd_rows,
            )
        )

    return panels, warnings
