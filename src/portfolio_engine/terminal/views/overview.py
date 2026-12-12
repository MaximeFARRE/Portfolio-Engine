"""Overview view: concise global market, macro, risk, regime and sector synthesis."""

from __future__ import annotations

import pandas as pd

from portfolio_engine.terminal import analytics_math as am
from portfolio_engine.terminal import calc
from portfolio_engine.terminal.contracts import (
    HeatmapColumn,
    HeatmapRow,
    KpiItem,
    Period,
    RegimeData,
    RegimePoint,
    SeriesLine,
    TableColumn,
    TableRow,
    TerminalPanel,
)
from portfolio_engine.terminal.indicators import resolve_indicator
from portfolio_engine.terminal.store import load_series

_EQUITY_ROWS = (
    ("msci_world", "MSCI World", "USD"),
    ("msci_usa", "USA", "USD"),
    ("msci_europe", "Europe", "USD"),
    ("msci_japan", "Japon", "USD"),
    ("msci_china", "Chine", "USD"),
    ("msci_em", "Émergents", "USD"),
    ("cac40_nr", "France (CAC 40 NR)", "EUR"),
)

_CROSS_ASSET = (
    ("Actions Monde", "MSCI_WORLD_NET_USD", "#ff9800", "USD", "msci_world"),
    ("Obligations IG US", "FRED_PUBLIC_BAMLCC0A0CMTRIV", "#4da3ff", "USD", None),
    ("Or Spot", "GOLDPRICE_GOLD_USD", "#ffd54f", "USD", "gold_usd"),
    ("Pétrole Brent", "FRED_PUBLIC_DCOILBRENTEU", "#26c6da", "USD", "brent_usd"),
)

_SECTORS = (
    ("tech", "Technology", "MSCI_WORLD_TECHNOLOGY_NET_USD"),
    ("fin", "Financials", "MSCI_WORLD_FINANCIALS_NET_USD"),
    ("ind", "Industrials", "MSCI_WORLD_INDUSTRIALS_NET_USD"),
    ("comm", "Communication", "MSCI_WORLD_COMMUNICATION_NET_USD"),
    ("disc", "Consumer Disc.", "MSCI_WORLD_CONSUMER_DISCRETIONARY_NET_USD"),
    ("hc", "Health Care", "MSCI_WORLD_HEALTH_CARE_NET_USD"),
    ("stap", "Consumer Staples", "MSCI_WORLD_CONSUMER_STAPLES_NET_USD"),
    ("ener", "Energy", "MSCI_WORLD_ENERGY_NET_USD"),
    ("mat", "Materials", "MSCI_WORLD_MATERIALS_NET_USD"),
    ("util", "Utilities", "MSCI_WORLD_UTILITIES_NET_USD"),
    ("re", "Real Estate", "MSCI_WORLD_REAL_ESTATE_NET_USD"),
)


def _kpi_from_indicator(
    indicator_id: str,
    *,
    label: str | None = None,
    delta_mode: str = "pct",
    delta_label: str = "1J",
    invert_tone: bool = False,
    include_percentile: bool = False,
) -> KpiItem | None:
    resolved = resolve_indicator(indicator_id)
    if resolved is None or resolved.values.empty:
        return None
    val = float(resolved.values.iloc[-1])
    if delta_mode == "pct":
        delta = calc.latest_pct_delta(resolved.values, 1)
        delta_fmt = calc.format_value(delta, "signed_percent") if delta is not None else None
    elif delta_mode == "bps":
        delta = calc.latest_delta(resolved.values, 1)
        delta_fmt = calc.format_value(delta, "signed_bps") if delta is not None else None
    elif delta_mode == "rate_bps":
        raw_d = calc.latest_delta(resolved.values, 1)
        delta = raw_d * 100.0 if raw_d is not None else None
        delta_fmt = calc.format_value(delta, "signed_bps") if delta is not None else None
    else:
        delta = calc.latest_delta(resolved.values, 1)
        delta_fmt = f"{delta:+.2f}" if delta is not None else None

    pct = calc.historical_percentile(resolved.values) if include_percentile else None
    return KpiItem(
        id=indicator_id,
        label=label or resolved.name,
        value=round(val, 4),
        formatted=calc.format_value(val, resolved.format_kind),
        delta=round(delta, 4) if delta is not None else None,
        delta_formatted=delta_fmt,
        delta_tone=calc.tone_for_delta(delta, invert=invert_tone),
        delta_label=delta_label,
        currency=resolved.currency,
        unit=resolved.unit,
        date=resolved.values.index[-1].date().isoformat(),
        frequency=resolved.frequency,
        custom=resolved.custom,
        indicator_id=indicator_id,
        percentile=round(pct, 1) if pct is not None else None,
    )


def _build_regime_panel() -> TerminalPanel | None:
    indpro = load_series("FRED_PUBLIC_INDPRO", currency_hint="USD")
    cpi = load_series("FRED_PUBLIC_CPIAUCSL", currency_hint="USD")
    if not (indpro and cpi):
        return None
    df = calc.compute_macro_regime_series(indpro.values, cpi.values)
    if df.empty:
        return None
    last = df.iloc[-1]
    quad, label, desc = calc.classify_macro_quadrant(float(last["growth"]), float(last["inflation"]))
    recent = df.tail(12)
    trajectory = [
        RegimePoint(
            date=ts.date().isoformat(),
            growth=round(float(row["growth"]), 2),
            inflation=round(float(row["inflation"]), 2),
            quadrant=calc.classify_macro_quadrant(float(row["growth"]), float(row["inflation"]))[0],
        )
        for ts, row in recent.iterrows()
    ]
    return TerminalPanel(
        id="overview_macro_regime",
        title="Régime Macroéconomique",
        subtitle="Croissance industrielle US vs impulsion inflation (trajectoire 12M)",
        kind="regime",
        span=6,
        default_period="10Y",
        effective_period="10Y",
        currency="USD",
        custom=True,
        indicator_id="custom_macro_regime",
        regime=RegimeData(
            current_quadrant=quad,
            label=label,
            description=desc,
            growth_label="Accélération croissance (pp)",
            inflation_label="Impulsion inflation 6M−YoY (pp)",
            growth_value=round(float(last["growth"]), 2),
            inflation_value=round(float(last["inflation"]), 2),
            as_of=df.index[-1].date().isoformat(),
            trajectory=trajectory,
            indicator_id="custom_macro_regime",
        ),
    )


def build_overview_panels(
    period: Period | None = None,
    panel_periods: dict[str, Period] | None = None,
) -> tuple[list[TerminalPanel], list[str]]:
    """Build the complete Overview dashboard strictly from local FDE data."""
    overrides = panel_periods or {}
    panels: list[TerminalPanel] = []
    warnings: list[str] = []

    # 1. Global Market Monitor strip
    monitor_items = [
        _kpi_from_indicator("msci_world", label="MSCI World", delta_mode="pct", delta_label="1J"),
        _kpi_from_indicator("msci_usa", label="MSCI USA", delta_mode="pct", delta_label="1J"),
        _kpi_from_indicator("vix", label="VIX", delta_mode="abs", delta_label="1J", invert_tone=True),
        _kpi_from_indicator("us_10y", label="US 10Y", delta_mode="rate_bps", delta_label="1J"),
        _kpi_from_indicator("ea_aaa_10y", label="Euro AAA 10Y", delta_mode="rate_bps", delta_label="1J"),
        _kpi_from_indicator("gold_usd", label="Or Spot", delta_mode="pct", delta_label="1J"),
        _kpi_from_indicator("eurusd", label="EUR / USD", delta_mode="pct", delta_label="1J"),
        _kpi_from_indicator("brent_usd", label="Brent", delta_mode="pct", delta_label="1J"),
    ]
    monitor_kpis = [item for item in monitor_items if item is not None]
    if monitor_kpis:
        panels.append(
            TerminalPanel(
                id="overview_market_monitor",
                title="Market Monitor",
                subtitle="Principaux repères actions, taux, devises et matières premières — devises natives",
                kind="kpi_strip",
                span=12,
                default_period="1Y",
                effective_period=period or "1Y",
                kpis=monitor_kpis,
            )
        )

    # 1b. Instant Multi-Dimension Market Regime Strip (Macro, Curve Shift, VIX Term, 60/40 Corr)
    regime_kpis: list[KpiItem] = []
    # Curve Shift regime (US 2Y vs 10Y-2Y over 3M)
    us2 = load_series("UST_NOMINAL_2Y", currency_hint="USD")
    us10 = load_series("UST_NOMINAL_10Y", currency_hint="USD")
    if us2 and us10:
        cdf = pd.concat({"y2": us2.values, "y10": us10.values}, axis=1, sort=True).dropna()
        w_cdf = cdf.resample("W-FRI").last().dropna()
        if len(w_cdf) >= 14:
            dy2 = float((w_cdf["y2"].iloc[-1] - w_cdf["y2"].iloc[-14]) * 100.0)
            dsl = float(((w_cdf["y10"].iloc[-1] - w_cdf["y2"].iloc[-1]) - (w_cdf["y10"].iloc[-14] - w_cdf["y2"].iloc[-14])) * 100.0)
            q_id, q_lbl, _ = am.classify_curve_shift(dy2, dsl)
            regime_kpis.append(
                KpiItem(
                    id="ov_reg_curve",
                    label="Régime Courbe US (3M)",
                    formatted=q_lbl,
                    delta_formatted=f"2Y {dy2:+.0f} pb · pente {dsl:+.0f} pb",
                    delta_tone="negative" if q_id == "bull_steepener" else ("neutral" if "bear" in q_id else "positive"),
                    currency="USD",
                    date=w_cdf.index[-1].date().isoformat(),
                    custom=True,
                    indicator_id="us_10y_2y",
                )
            )
    vix_tr = resolve_indicator("vix_term_ratio")
    if vix_tr is not None and not vix_tr.values.empty:
        vr = float(vix_tr.values.iloc[-1])
        is_back = vr > 1.0
        regime_kpis.append(
            KpiItem(
                id="ov_reg_vix",
                label="Structure Volatilité VIX",
                value=round(vr, 2),
                formatted="Backwardation" if is_back else "Contango",
                delta_formatted=f"VIX/VIX3M = {vr:.2f}x",
                delta_tone="negative" if is_back else "positive",
                date=vix_tr.values.index[-1].date().isoformat(),
                custom=True,
                indicator_id="vix_term_ratio",
            )
        )
    eb_corr = resolve_indicator("equity_bond_corr_63d")
    if eb_corr is not None and not eb_corr.values.empty:
        cv = float(eb_corr.values.iloc[-1])
        regime_kpis.append(
            KpiItem(
                id="ov_reg_6040",
                label="Régime 60/40 (Actions/Oblig.)",
                value=round(cv, 2),
                formatted="Diversifiant" if cv < -0.1 else ("Corrélé (+)" if cv > 0.15 else "Neutre"),
                delta_formatted=f"Corr. 63J = {cv:+.2f}",
                delta_tone="positive" if cv < -0.1 else ("negative" if cv > 0.15 else "neutral"),
                currency="USD",
                date=eb_corr.values.index[-1].date().isoformat(),
                custom=True,
                indicator_id="equity_bond_corr_63d",
            )
        )
    net_liq = resolve_indicator("us_net_fed_liquidity")
    if net_liq is not None and len(net_liq.values) >= 14:
        lv = float(net_liq.values.iloc[-1])
        l3m = float(net_liq.values.iloc[-1] - net_liq.values.iloc[-13])
        regime_kpis.append(
            KpiItem(
                id="ov_reg_liq",
                label="Liquidité Nette Fed (3M)",
                value=round(lv, 2),
                formatted=f"{lv:.2f} T$",
                delta=round(l3m, 2),
                delta_formatted=f"{l3m:+.2f} T$ sur 3M",
                delta_tone=calc.tone_for_delta(l3m),
                currency="USD",
                date=net_liq.values.index[-1].date().isoformat(),
                custom=True,
                indicator_id="us_net_fed_liquidity",
            )
        )
    if regime_kpis:
        panels.append(
            TerminalPanel(
                id="overview_regime_badges",
                title="Lecture Instantanée des Régimes de Marché",
                subtitle="Synthèse temps réel : déformation de courbe, structure VIX, diversification 60/40 et impulsion de liquidité Fed",
                kind="kpi_strip",
                span=12,
                default_period="1Y",
                effective_period=period or "1Y",
                custom=True,
                kpis=regime_kpis,
            )
        )

    # 2. Global Equities table
    eq_rows: list[TableRow] = []
    for ind_id, label, ccy in _EQUITY_ROWS:
        res = resolve_indicator(ind_id)
        if res is None:
            continue
        eq_rows.append(
            TableRow(
                id=ind_id,
                indicator_id=ind_id,
                cells={
                    "region": label,
                    "currency": res.currency or ccy,
                    "r1w": round(calc.period_return(res.values, "1W"), 2) if calc.period_return(res.values, "1W") is not None else None,
                    "r1m": round(calc.period_return(res.values, "1M"), 2) if calc.period_return(res.values, "1M") is not None else None,
                    "ytd": round(calc.period_return(res.values, "YTD"), 2) if calc.period_return(res.values, "YTD") is not None else None,
                    "r1y": round(calc.period_return(res.values, "1Y"), 2) if calc.period_return(res.values, "1Y") is not None else None,
                    "dd": round(calc.current_drawdown(res.values), 2) if calc.current_drawdown(res.values) is not None else None,
                },
            )
        )
    if eq_rows:
        panels.append(
            TerminalPanel(
                id="overview_global_equities",
                title="Global Equities",
                subtitle="Performances dividendes nets réinvestis par grande région",
                kind="table",
                span=6,
                default_period="1Y",
                effective_period=period or "1Y",
                table_columns=[
                    TableColumn(key="region", label="Région", align="left", kind="text"),
                    TableColumn(key="currency", label="Dev.", align="left", kind="badge"),
                    TableColumn(key="r1w", label="1S", kind="delta_percent"),
                    TableColumn(key="r1m", label="1M", kind="delta_percent"),
                    TableColumn(key="ytd", label="YTD", kind="delta_percent"),
                    TableColumn(key="r1y", label="1A", kind="delta_percent"),
                    TableColumn(key="dd", label="DD Max", kind="delta_percent"),
                ],
                table_rows=eq_rows,
            )
        )

    # 3. Cross-Asset relative performance (base 100)
    cross_period = overrides.get("overview_cross_asset") or period or "1Y"
    cross_lines: list[SeriesLine] = []
    for label, sid, color, ccy, ind_id in _CROSS_ASSET:
        src = load_series(sid, currency_hint=ccy)
        if src is None:
            continue
        window = calc.slice_period(src.values, cross_period)
        rebased = calc.base_100(window)
        if rebased.empty:
            continue
        cross_lines.append(
            SeriesLine(
                name=f"{label} ({ccy})",
                points=calc.downsample_points(rebased),
                color=color,
                currency=ccy,
                unit="Base 100",
                indicator_id=ind_id,
            )
        )
    if cross_lines:
        panels.append(
            TerminalPanel(
                id="overview_cross_asset",
                title="Cross-Asset Performance",
                subtitle=f"Évolution comparée en base 100 ({calc.PERIOD_LABELS[cross_period]}) — devises natives",
                kind="timeseries",
                span=6,
                default_period="1Y",
                effective_period=cross_period,
                unit="Base 100",
                reference_line=100.0,
                series=cross_lines,
            )
        )

    # 4. Macro Monitor
    macro_items = [
        _kpi_from_indicator("us_cpi_yoy", label="US Inflation (CPI)", delta_mode="abs", delta_label="1M", invert_tone=True),
        _kpi_from_indicator("us_core_cpi_yoy", label="US Core CPI", delta_mode="abs", delta_label="1M", invert_tone=True),
        _kpi_from_indicator("ea_hicp_yoy", label="Euro Inflation (HICP)", delta_mode="abs", delta_label="1M", invert_tone=True),
        _kpi_from_indicator("us_unemployment", label="Chômage US", delta_mode="abs", delta_label="1M", invert_tone=True),
        _kpi_from_indicator("ea_unemployment", label="Chômage Zone Euro", delta_mode="abs", delta_label="1M", invert_tone=True),
        _kpi_from_indicator("fed_funds", label="Fed Funds", delta_mode="rate_bps", delta_label="1J"),
        _kpi_from_indicator("estr", label="BCE €STR", delta_mode="rate_bps", delta_label="1J"),
        _kpi_from_indicator("custom_real_policy_us", label="Taux Réel US", delta_mode="abs", delta_label="1M"),
    ]
    macro_kpis = [item for item in macro_items if item is not None]
    if macro_kpis:
        panels.append(
            TerminalPanel(
                id="overview_macro_monitor",
                title="Macro Monitor",
                subtitle="Dernières publications disponibles (dates et fréquences natives)",
                kind="kpi_strip",
                span=12,
                default_period="10Y",
                effective_period=period or "10Y",
                kpis=macro_kpis,
            )
        )

    # 5. Market Risk (left) + Economic Regime (right)
    risk_items = [
        _kpi_from_indicator("custom_market_risk", label="Risque Marché", delta_mode="abs", delta_label="1J", invert_tone=True, include_percentile=True),
        _kpi_from_indicator("custom_bond_stress", label="Stress Obligataire", delta_mode="abs", delta_label="1J", invert_tone=True, include_percentile=True),
        _kpi_from_indicator("move_index", label="MOVE (Vol. Taux)", delta_mode="abs", delta_label="1J", invert_tone=True, include_percentile=True),
        _kpi_from_indicator("us_10y_2y", label="Pente US 10Y–2Y", delta_mode="bps", delta_label="1J"),
        _kpi_from_indicator("nfci_chicago", label="Chicago Fed NFCI", delta_mode="abs", delta_label="1S", invert_tone=True, include_percentile=True),
        _kpi_from_indicator("cnn_fear_greed", label="Fear & Greed", delta_mode="abs", delta_label="1J"),
    ]
    risk_kpis = [item for item in risk_items if item is not None]
    if risk_kpis:
        panels.append(
            TerminalPanel(
                id="overview_market_risk",
                title="Market Risk & Stress",
                subtitle="Volatilité, spreads de crédit et scores composites maison (0–100)",
                kind="kpi_strip",
                span=6,
                default_period="3Y",
                effective_period=period or "3Y",
                kpis=risk_kpis,
            )
        )

    regime_panel = _build_regime_panel()
    if regime_panel is not None:
        panels.append(regime_panel)

    # 6. Sector Leaders Heatmap (11 US GICS sectors)
    sector_rows: list[HeatmapRow] = []
    for key, label, sid in _SECTORS:
        src = load_series(sid, currency_hint="USD")
        if src is None:
            continue
        r1m = calc.period_return(src.values, "1M")
        r3m = calc.period_return(src.values, "3M")
        rytd = calc.period_return(src.values, "YTD")
        r1y = calc.period_return(src.values, "1Y")
        sector_rows.append(
            HeatmapRow(
                id=key,
                label=label,
                currency="USD",
                cells={
                    "1M": round(r1m, 2) if r1m is not None else None,
                    "3M": round(r3m, 2) if r3m is not None else None,
                    "YTD": round(rytd, 2) if rytd is not None else None,
                    "1Y": round(r1y, 2) if r1y is not None else None,
                },
            )
        )
    sector_rows.sort(key=lambda row: row.cells.get("1M") if row.cells.get("1M") is not None else -999.0, reverse=True)
    if sector_rows:
        panels.append(
            TerminalPanel(
                id="overview_sector_leaders",
                title="Sector Rotation Monitor (MSCI World GICS)",
                subtitle="11 secteurs MSCI World Net Total Return (USD) triés par momentum 1 mois",
                kind="heatmap",
                span=12,
                default_period="3M",
                effective_period=period or "3M",
                currency="USD",
                heatmap_columns=[
                    HeatmapColumn(key="1M", label="1M"),
                    HeatmapColumn(key="3M", label="3M"),
                    HeatmapColumn(key="YTD", label="YTD"),
                    HeatmapColumn(key="1Y", label="1A"),
                ],
                heatmap_rows=sector_rows,
            )
        )

    return panels, warnings
