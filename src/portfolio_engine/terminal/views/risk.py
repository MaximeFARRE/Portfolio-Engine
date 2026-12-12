"""Markets -> Risk & Sentiment view: implied vol, Put/Call, stress, COT, cross-asset corr & drawdowns."""

from __future__ import annotations

import pandas as pd

from portfolio_engine.terminal import analytics_math as am
from portfolio_engine.terminal import calc
from portfolio_engine.terminal.contracts import (
    BarChartData,
    BarItem,
    HeatmapColumn,
    HeatmapRow,
    KpiItem,
    Period,
    ReferenceBand,
    SeriesLine,
    TableColumn,
    TableRow,
    TerminalPanel,
    YieldCurveLine,
)
from portfolio_engine.terminal.indicators import load_recession_spans, resolve_indicator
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
    rec_spans = load_recession_spans()

    # 1. KPI Strip (8 key risk & sentiment indicators)
    kpis = [
        k
        for k in (
            _kpi("custom_market_risk", "Baromètre Risque Marché", invert=True),
            _kpi("vix", "Cboe VIX", invert=True),
            _kpi("move_index", "MOVE (Vol. Oblig.)", invert=True),
            _kpi("vix_term_ratio", "Structure VIX / VIX3M", invert=True),
            _kpi("variance_risk_premium", "Variance Risk Prem.", invert=False),
            _kpi("equity_bond_corr_63d", "Corr. Actions/Oblig.", invert=True),
            _kpi("nfci_chicago", "Chicago Fed NFCI", invert=True),
            _kpi("cnn_fear_greed", "CNN Fear & Greed", invert=False),
        )
        if k is not None
    ]
    if kpis:
        panels.append(
            TerminalPanel(
                id="risk_kpi_strip",
                title="Thermomètre Risque, Volatilité & Sentiment",
                subtitle="Volatilité implicite actions/taux (VIX, MOVE), VRP, corrélation 60/40, NFCI et baromètre maison",
                kind="kpi_strip",
                span=12,
                default_period="3Y",
                effective_period=period or "3Y",
                kpis=kpis,
            )
        )

    # 2. Full 5-Point VIX Term Structure Curve (1D -> 9D -> 30D -> 3M -> 6M, span 6) + Cross-Asset Stress Thermometer (span 6)
    vix_tenors = [
        (lbl, s)
        for lbl, sid in (
            ("1J (VIX1D)", "CBOE_VIX1D"),
            ("9J (VIX9D)", "CBOE_VIX9D"),
            ("30J (VIX)", "CBOE_VIX"),
            ("3M (VIX3M)", "CBOE_VIX3M"),
            ("6M (VIX6M)", "CBOE_VIX6M"),
        )
        if (s := load_series(sid)) is not None
    ]
    vix30 = load_series("CBOE_VIX")
    vix3m = load_series("CBOE_VIX3M")
    if len(vix_tenors) >= 3 and vix30 and vix3m:
        anchor = max(s.values.index[-1] for _, s in vix_tenors)
        vix_curves: list[YieldCurveLine] = []
        for name, offset_days, color, dashed in (
            ("Actuel", 0, "#ff9800", False),
            ("Il y a 1 semaine", 7, "#4da3ff", True),
            ("Il y a 1 mois", 30, "#ffd54f", True),
        ):
            target = anchor - pd.Timedelta(days=offset_days)
            pts: list[tuple[str, float]] = []
            for lbl, src in vix_tenors:
                val = calc.value_on_or_before(src.values, target)
                if val is not None:
                    pts.append((lbl, round(val, 2)))
            if len(pts) >= 3:
                vix_curves.append(
                    YieldCurveLine(name=name, as_of=target.date().isoformat(), points=pts, color=color, dashed=dashed)
                )
        vix_curves.append(
            YieldCurveLine(
                name="Médiane historique",
                as_of="Hist.",
                points=[(lbl, round(float(src.values.median()), 2)) for lbl, src in vix_tenors],
                color="#90a4ae",
                dashed=True,
            )
        )
        is_backwardation = float(vix30.values.iloc[-1]) > float(vix3m.values.iloc[-1])
        panels.append(
            TerminalPanel(
                id="risk_vix_term_curve",
                title="Courbe de Structure à Terme du VIX (1J → 6M · Contango vs Backwardation)",
                subtitle=(
                    "ALERTE BACKWARDATION (VIX > VIX3M) : stress aigu court terme"
                    if is_backwardation
                    else "Contango normal (pente ascendante 1J → 9J → 30J → 3M → 6M) — Actuel vs -1S, -1M et médiane"
                ),
                kind="yield_curve",
                span=6,
                default_period="1Y",
                effective_period="1Y",
                unit="pts",
                y_suffix=" pts",
                custom=True,
                curves=vix_curves,
            )
        )

    therm_items: list[BarItem] = []
    for ind_id, lbl in (
        ("vix", "Actions US (VIX)"),
        ("vstoxx", "Actions Europe (VSTOXX)"),
        ("cboe_skew", "Tail Risk Options (SKEW)"),
        ("move_index", "Obligations US (MOVE)"),
        ("gvz_gold_vol", "Or Implicite (GVZ)"),
        ("ovx_oil_vol", "Pétrole Implicite (OVX)"),
        ("gpr_index", "Risque Géopolitique (GPR)"),
        ("nfci_chicago", "Conditions Fin. (NFCI)"),
    ):
        res = resolve_indicator(ind_id)
        if res is None or res.values.empty:
            continue
        pct = calc.historical_percentile(res.values)
        if pct is None:
            continue
        last_v = float(res.values.iloc[-1])
        therm_items.append(
            BarItem(
                id=f"th_{ind_id}",
                label=lbl,
                value=round(pct, 1),
                secondary_value=50.0,
                color="#ff5c5c" if pct >= 75 else ("#ffd54f" if pct >= 50 else "#22c55e"),
                indicator_id=ind_id,
                sublabel=calc.format_value(last_v, res.format_kind),
            )
        )
    if therm_items:
        panels.append(
            TerminalPanel(
                id="risk_vol_thermometer",
                title="Thermomètre de Stress Multi-Classes (Percentiles Historiques 0–100)",
                subtitle="Identifie instantanément d'où provient le stress : Actions, Taux, Or, Pétrole, Liquidité ou Crédit",
                kind="bar",
                span=6,
                default_period="5Y",
                effective_period="5Y",
                custom=True,
                bar_chart=BarChartData(
                    orientation="bullet",
                    items=therm_items,
                    reference_line=50.0,
                    min_value=0.0,
                    max_value=100.0,
                    suffix="e pct",
                ),
            )
        )

    # 3. Rolling Equity / Bond Correlation (63D & 252D) (span 6) + Variance Risk Premium (VRP) (span 6)
    p_corr = _p("risk_eq_bond_corr", "10Y")
    eq_src = load_series("MSCI_USA_NET_USD", currency_hint="USD")
    bd_src = load_series("SAFE_RATE_0710", currency_hint="USD")
    if eq_src and bd_src:
        c63 = am.rolling_correlation(eq_src.values, bd_src.values, window=63)
        c252 = am.rolling_correlation(eq_src.values, bd_src.values, window=252)
        corr_lines = []
        if not c63.empty:
            corr_lines.append(
                SeriesLine(
                    name="Corrélation 63J (Actions/UST 7–10A)",
                    points=calc.downsample_points(calc.slice_period(c63, p_corr)),
                    color="#ff9800",
                    kind="baseline",
                    baseline_value=0.0,
                    invert_colors=True,
                    indicator_id="equity_bond_corr_63d",
                )
            )
        if not c252.empty:
            corr_lines.append(
                SeriesLine(
                    name="Corrélation 252J (1 an)",
                    points=calc.downsample_points(calc.slice_period(c252, p_corr)),
                    color="#4da3ff",
                    dashed=True,
                )
            )
        if corr_lines:
            panels.append(
                TerminalPanel(
                    id="risk_eq_bond_corr",
                    title="Régime 60/40 — Corrélation Glissante Actions / Obligations US",
                    subtitle="Zone négative (< 0) = diversification protectrice ; zone positive (> 0) = choc inflationniste / taux",
                    kind="timeseries",
                    span=6,
                    default_period="10Y",
                    effective_period=p_corr,
                    currency="USD",
                    custom=True,
                    indicator_id="equity_bond_corr_63d",
                    reference_line=0.0,
                    recession_spans=rec_spans,
                    series=corr_lines,
                )
            )

    p_vrp = _p("risk_vrp_chart", "5Y")
    vrp_res = resolve_indicator("variance_risk_premium")
    if vrp_res is not None:
        win_v = calc.slice_period(vrp_res.values, p_vrp)
        band_v = am.percentile_band(vrp_res.values)
        if not win_v.empty:
            panels.append(
                TerminalPanel(
                    id="risk_vrp_chart",
                    title="Variance Risk Premium (VIX − Volatilité Réalisée 21J)",
                    subtitle="Prime d'assurance des options S&P 500 — négative lors des krachs, élevée quand la peur reste chère",
                    kind="timeseries",
                    span=6,
                    default_period="5Y",
                    effective_period=p_vrp,
                    currency="USD",
                    unit="pts",
                    y_suffix=" pts",
                    custom=True,
                    indicator_id="variance_risk_premium",
                    reference_line=0.0,
                    reference_bands=[ReferenceBand(low=band_v[0], high=band_v[2], label="Zone 25e–75e pct")] if band_v else [],
                    recession_spans=rec_spans,
                    series=[
                        SeriesLine(
                            name="VRP (VIX − RVol 21J)",
                            points=calc.downsample_points(win_v),
                            color="#22c55e",
                            kind="baseline",
                            baseline_value=0.0,
                            unit="pts",
                            indicator_id="variance_risk_premium",
                        )
                    ],
                )
            )

    # 4. House Risk Barometer (span 6) + NFCI Financial Conditions (span 6)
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
                    series=[SeriesLine(name="Risque Marché (0–100)", points=calc.downsample_points(win), color="#b388ff", kind="area")],
                )
            )

    p_nfci = _p("risk_nfci_chart", "10Y")
    nfci_res = resolve_indicator("nfci_chicago")
    if nfci_res is not None:
        win_n = calc.slice_period(nfci_res.values, p_nfci)
        if not win_n.empty:
            panels.append(
                TerminalPanel(
                    id="risk_nfci_chart",
                    title="Conditions Financières US — Chicago Fed NFCI",
                    subtitle="Moyenne historique = 0 · > 0 = resserrement financier ; < 0 = conditions détendues (depuis 1971)",
                    kind="timeseries",
                    span=6,
                    default_period="10Y",
                    effective_period=p_nfci,
                    currency="USD",
                    indicator_id="nfci_chicago",
                    reference_line=0.0,
                    recession_spans=rec_spans,
                    series=[
                        SeriesLine(
                            name="Chicago Fed NFCI",
                            points=calc.downsample_points(win_n),
                            color="#ff9800",
                            kind="baseline",
                            baseline_value=0.0,
                            invert_colors=True,
                            indicator_id="nfci_chicago",
                        )
                    ],
                )
            )

    # 4b. Geopolitical Risk (GPR) & Tail Risk (SKEW) (span 6) + Transatlantic Implied Vol (VIX vs VSTOXX) (span 6)
    p_geo = _p("risk_geo_tail_chart", "10Y")
    geo_lines: list[SeriesLine] = []
    gpr_res = resolve_indicator("gpr_index")
    if gpr_res is not None:
        geo_lines.append(SeriesLine(name="Risque Géopolitique GPR (Moy. 30J)", points=calc.downsample_points(calc.slice_period(gpr_res.values, p_geo)), color="#ff5c5c", kind="area", indicator_id="gpr_index"))
    skew_res = resolve_indicator("cboe_skew")
    if skew_res is not None:
        geo_lines.append(SeriesLine(name="Cboe SKEW (Tail Risk)", points=calc.downsample_points(calc.slice_period(skew_res.values, p_geo)), color="#ffd54f", dashed=True, indicator_id="cboe_skew"))
    epu = load_series("FRED_PUBLIC_USEPUINDXD")
    if epu is not None:
        epu_ma = epu.values.rolling(30).mean().dropna()
        w_epu = calc.slice_period(epu_ma, p_geo)
        if not w_epu.empty:
            geo_lines.append(SeriesLine(name="Incertitude Politique US EPU (Moy. 30J)", points=calc.downsample_points(w_epu), color="#b388ff", dashed=True, indicator_id="us_epu_ma30"))
    if geo_lines:
        panels.append(
            TerminalPanel(
                id="risk_geo_tail_chart",
                title="Risque Géopolitique (GPR), Incertitude Politique (EPU) & SKEW",
                subtitle="Caldara–Iacoviello GPR, Economic Policy Uncertainty (moy. 30J) et Cboe SKEW (tail risk options)",
                kind="timeseries",
                span=6,
                default_period="10Y",
                effective_period=p_geo,
                reference_line=100.0,
                recession_spans=rec_spans,
                series=geo_lines,
            )
        )

    p_vst = _p("risk_vix_vstoxx_chart", "5Y")
    vst_lines: list[SeriesLine] = []
    vix_res = resolve_indicator("vix")
    vst_res = resolve_indicator("vstoxx")
    if vix_res is not None:
        vst_lines.append(SeriesLine(name="US VIX (S&P 500)", points=calc.downsample_points(calc.slice_period(vix_res.values, p_vst)), color="#ff9800", indicator_id="vix"))
    if vst_res is not None:
        vst_lines.append(SeriesLine(name="Europe VSTOXX (Euro Stoxx 50)", points=calc.downsample_points(calc.slice_period(vst_res.values, p_vst)), color="#4da3ff", indicator_id="vstoxx"))
    if vst_lines:
        panels.append(
            TerminalPanel(
                id="risk_vix_vstoxx_chart",
                title="Volatilité Implicite Transatlantique : VIX (US) vs VSTOXX (Europe)",
                subtitle="Compare la prime de stress actions entre États-Unis et Zone Euro (points de volatilité)",
                kind="timeseries",
                span=6,
                default_period="5Y",
                effective_period=p_vst,
                unit="pts",
                reference_line=20.0,
                recession_spans=rec_spans,
                series=vst_lines,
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
        ("VIX Futures (Leveraged)", "COT_VIX_LEV_NET_PCT_OI", "#ff5c5c"),
        ("US 10Y (Leveraged)", "COT_UST10Y_LEV_NET_PCT_OI", "#26c6da"),
        ("US 30Y (Leveraged)", "COT_UST30Y_LEV_NET_PCT_OI", "#b388ff"),
        ("Dollar DXY (Leveraged)", "COT_DXY_LEV_NET_PCT_OI", "#4da3ff"),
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
