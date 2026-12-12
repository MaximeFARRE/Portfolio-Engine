"""Markets -> Currencies view: major FX pairs, Dollar Index, policy rate differentials & COT."""

from __future__ import annotations

import pandas as pd

from portfolio_engine.terminal import analytics_math as am
from portfolio_engine.terminal import calc
from portfolio_engine.terminal.contracts import (
    BarChartData,
    BarItem,
    KpiItem,
    Period,
    PhaseData,
    PhaseSeries,
    SeriesLine,
    TableColumn,
    TableRow,
    TerminalPanel,
)
from portfolio_engine.terminal.store import load_series

_FX_PAIRS: tuple[tuple[str, str, str, str, str | None], ...] = (
    ("EUR / USD", "ECB_EXR_D_USD_EUR_SP00_A", "USD", "fx", "eurusd"),
    ("EUR / GBP", "ECB_EXR_D_GBP_EUR_SP00_A", "GBP", "fx", "eurgbp"),
    ("EUR / JPY", "ECB_EXR_D_JPY_EUR_SP00_A", "JPY", "number", "eurjpy"),
    ("EUR / CHF", "ECB_EXR_D_CHF_EUR_SP00_A", "CHF", "fx", "eurchf"),
    ("EUR / CAD", "ECB_EXR_D_CAD_EUR_SP00_A", "CAD", "fx", None),
    ("EUR / AUD", "ECB_EXR_D_AUD_EUR_SP00_A", "AUD", "fx", None),
    ("EUR / CNY", "ECB_EXR_D_CNY_EUR_SP00_A", "CNY", "fx", None),
    ("EUR / SEK", "ECB_EXR_D_SEK_EUR_SP00_A", "SEK", "number", None),
    ("EUR / NOK", "ECB_EXR_D_NOK_EUR_SP00_A", "NOK", "number", None),
)

_CARRY_BANKS: tuple[tuple[str, str, str, str | None], ...] = (
    ("États-Unis (Fed)", "BIS_POLICY_US", "USD", "ECB_EXR_D_USD_EUR_SP00_A"),
    ("Royaume-Uni (BoE)", "BIS_POLICY_GB", "GBP", "ECB_EXR_D_GBP_EUR_SP00_A"),
    ("Japon (BoJ)", "BIS_POLICY_JP", "JPY", "ECB_EXR_D_JPY_EUR_SP00_A"),
    ("Suisse (BNS)", "BIS_POLICY_CH", "CHF", "ECB_EXR_D_CHF_EUR_SP00_A"),
    ("Canada (BoC)", "BIS_POLICY_CA", "CAD", "ECB_EXR_D_CAD_EUR_SP00_A"),
    ("Australie (RBA)", "BIS_POLICY_AU", "AUD", "ECB_EXR_D_AUD_EUR_SP00_A"),
    ("Suède (Riksbank)", "BIS_POLICY_SE", "SEK", "ECB_EXR_D_SEK_EUR_SP00_A"),
    ("Norvège (Norges)", "BIS_POLICY_NO", "NOK", "ECB_EXR_D_NOK_EUR_SP00_A"),
    ("Nouvelle-Zélande", "BIS_POLICY_NZ", "NZD", "ECB_EXR_D_NZD_EUR_SP00_A"),
    ("Chine (PBoC)", "BIS_POLICY_CN", "CNY", "ECB_EXR_D_CNY_EUR_SP00_A"),
    ("Brésil (BCB)", "BIS_POLICY_BR", "BRL", "ECB_EXR_D_BRL_EUR_SP00_A"),
    ("Mexique (Banxico)", "BIS_POLICY_MX", "MXN", "ECB_EXR_D_MXN_EUR_SP00_A"),
)


def build_currencies_panels(
    *,
    period: Period | None = None,
    panel_periods: dict[str, Period] | None = None,
) -> tuple[list[TerminalPanel], list[str]]:
    """Build Markets -> Currencies panels from ECB, FRED Dollar Index, BIS & CFTC COT."""
    overrides = panel_periods or {}

    def _p(panel_id: str, default: Period = "5Y") -> Period:
        return overrides.get(panel_id) or period or default

    panels: list[TerminalPanel] = []
    warnings: list[str] = []

    # 1. KPI strip: Broad Dollar Index + 7 major EUR pairs
    kpis: list[KpiItem] = []
    dxy = load_series("FRED_PUBLIC_DTWEXBGS", currency_hint="USD")
    if dxy is not None:
        d1 = calc.latest_pct_delta(dxy.values, 1)
        kpis.append(
            KpiItem(
                id="dollar_index",
                label="US Dollar Index (Broad)",
                value=round(float(dxy.values.iloc[-1]), 2),
                formatted=f"{float(dxy.values.iloc[-1]):.2f}",
                delta=round(d1, 2) if d1 is not None else None,
                delta_formatted=calc.format_value(d1, "signed_percent") if d1 is not None else None,
                delta_tone=calc.tone_for_delta(d1),
                delta_label="1J",
                currency="USD",
                date=dxy.last_date,
                frequency="J",
                indicator_id="dollar_index",
            )
        )
    for label, sid, ccy, fkind, ind_id in _FX_PAIRS[:7]:
        src = load_series(sid, currency_hint=ccy)
        if src is None:
            continue
        d1 = calc.latest_pct_delta(src.values, 1)
        kpis.append(
            KpiItem(
                id=sid,
                label=label,
                value=round(float(src.values.iloc[-1]), 4),
                formatted=calc.format_value(float(src.values.iloc[-1]), fkind),
                delta=round(d1, 2) if d1 is not None else None,
                delta_formatted=calc.format_value(d1, "signed_percent") if d1 is not None else None,
                delta_tone=calc.tone_for_delta(d1),
                delta_label="1J",
                currency=ccy,
                date=src.last_date,
                frequency="J",
                indicator_id=ind_id,
            )
        )
    if kpis:
        panels.append(
            TerminalPanel(
                id="fx_kpi_strip",
                title="Principales Devises & Dollar Index",
                subtitle="Taux de change de référence BCE (unités de devise par EUR) et Broad Dollar Index",
                kind="kpi_strip",
                span=12,
                default_period="5Y",
                effective_period=period or "5Y",
                kpis=kpis,
            )
        )

    # 2. Broad Dollar vs EUR/USD & EUR/JPY Base 100 (span 6) + Majors FX Table (span 6)
    p_fx = _p("fx_trend_chart", "5Y")
    fx_lines: list[SeriesLine] = []
    for label, sid, color in (
        ("US Dollar Index (Broad)", "FRED_PUBLIC_DTWEXBGS", "#ff9800"),
        ("EUR / USD", "ECB_EXR_D_USD_EUR_SP00_A", "#4da3ff"),
        ("EUR / JPY", "ECB_EXR_D_JPY_EUR_SP00_A", "#ffd54f"),
        ("EUR / CHF", "ECB_EXR_D_CHF_EUR_SP00_A", "#22c55e"),
    ):
        src = load_series(sid)
        if src is not None:
            rebased = calc.base_100(calc.slice_period(src.values, p_fx))
            if not rebased.empty:
                fx_lines.append(SeriesLine(name=label, points=calc.downsample_points(rebased), color=color))
    if fx_lines:
        panels.append(
            TerminalPanel(
                id="fx_trend_chart",
                title="Dynamique Comparée des Grandes Devises (Base 100)",
                subtitle=f"Évolution relative sur {calc.PERIOD_LABELS[p_fx]}",
                kind="timeseries",
                span=6,
                default_period="5Y",
                effective_period=p_fx,
                reference_line=100.0,
                series=fx_lines,
            )
        )

    fx_rows: list[TableRow] = []
    for label, sid, ccy, fkind, ind_id in _FX_PAIRS:
        src = load_series(sid, currency_hint=ccy)
        if src is None:
            continue
        pct = calc.historical_percentile(src.values)
        vol = calc.annualized_volatility(src.values, 63)
        fx_rows.append(
            TableRow(
                id=sid,
                indicator_id=ind_id,
                cells={
                    "pair": label,
                    "spot": calc.format_value(float(src.values.iloc[-1]), fkind),
                    "r1m": round(calc.period_return(src.values, "1M"), 2) if calc.period_return(src.values, "1M") is not None else None,
                    "r3m": round(calc.period_return(src.values, "3M"), 2) if calc.period_return(src.values, "3M") is not None else None,
                    "r1y": round(calc.period_return(src.values, "1Y"), 2) if calc.period_return(src.values, "1Y") is not None else None,
                    "vol": round(vol, 1) if vol is not None else None,
                    "pct": round(pct, 1) if pct is not None else None,
                },
            )
        )
    if fx_rows:
        panels.append(
            TerminalPanel(
                id="fx_majors_table",
                title="Momentum, Volatilité & Position Historique FX",
                subtitle="Paires majeures contre Euro (BCE) — variations, volatilité 63J et percentile",
                kind="table",
                span=6,
                default_period="5Y",
                effective_period=period or "5Y",
                table_columns=[
                    TableColumn(key="pair", label="Paire", align="left", kind="text"),
                    TableColumn(key="spot", label="Spot", kind="text"),
                    TableColumn(key="r1m", label="1M", kind="delta_percent"),
                    TableColumn(key="r3m", label="3M", kind="delta_percent"),
                    TableColumn(key="r1y", label="1A", kind="delta_percent"),
                    TableColumn(key="vol", label="Vol 63J", kind="percent"),
                    TableColumn(key="pct", label="Percentile", kind="percentile"),
                ],
                table_rows=fx_rows,
            )
        )

    # 3. Carry vs Volatility Scatter Map (span 6) + EUR/USD vs Rate Differential Z-Score (span 6)
    estr = load_series("ECB_ESTR_RATE", currency_hint="EUR")
    estr_val = float(estr.values.iloc[-1]) if estr is not None else None
    carry_rows: list[TableRow] = []
    scatter_series: list[PhaseSeries] = []
    _sc_colors = ("#ff9800", "#4da3ff", "#22c55e", "#ffd54f", "#b388ff", "#26c6da", "#ff5c5c", "#f48fb1", "#dce775", "#80cbc4", "#ff8a65", "#90a4ae")
    for idx, (label, pol_sid, ccy, fx_sid) in enumerate(_CARRY_BANKS):
        pol = load_series(pol_sid, currency_hint=ccy)
        if pol is None:
            continue
        p_val = float(pol.values.iloc[-1])
        diff_pp = (p_val - estr_val) if estr_val is not None else None
        diff_bps = round(diff_pp * 100.0, 0) if diff_pp is not None else None
        fx_3m = None
        vol63 = None
        if fx_sid:
            fsrc = load_series(fx_sid, currency_hint=ccy)
            if fsrc is not None:
                fx_3m = calc.period_return(fsrc.values, "3M")
                vol63 = calc.annualized_volatility(fsrc.values, 63)
        carry_to_vol = round(diff_pp / vol63, 2) if (diff_pp is not None and vol63 is not None and vol63 > 0) else None
        if diff_pp is not None and vol63 is not None:
            scatter_series.append(
                PhaseSeries(
                    id=ccy,
                    label=ccy,
                    color=_sc_colors[idx % len(_sc_colors)],
                    current_x=round(diff_pp, 2),
                    current_y=round(vol63, 1),
                    points=[],
                )
            )
        carry_rows.append(
            TableRow(
                id=pol_sid,
                cells={
                    "bank": label,
                    "ccy": ccy,
                    "rate": round(p_val, 2),
                    "diff": diff_bps,
                    "ctv": f"{carry_to_vol:+.2f}" if carry_to_vol is not None else "—",
                    "fx3m": round(fx_3m, 2) if fx_3m is not None else None,
                    "date": pol.last_date,
                },
            )
        )

    if scatter_series:
        panels.append(
            TerminalPanel(
                id="fx_carry_vol_phase",
                title="Carte Portage vs Volatilité FX (Carry-to-Vol vs €STR)",
                subtitle="Différentiel de taux directeur vs €STR (X, pp) contre volatilité réalisée 63J (Y, %) — bas-droite = portage le plus efficient",
                kind="phase",
                span=6,
                default_period="1Y",
                effective_period="1Y",
                custom=True,
                phase=PhaseData(
                    mode="scatter",
                    x_label="Différentiel de taux vs €STR (pp)",
                    y_label="Volatilité FX réalisée 63J (%)",
                    x_suffix=" pp",
                    y_suffix="%",
                    x_center=0.0,
                    y_center=8.0,
                    series=scatter_series,
                    footnote="Devises G10 & émergentes (taux directeurs BRI vs spot BCE)",
                ),
            )
        )

    p_rd = _p("fx_eurusd_rates", "5Y")
    eurusd_s = load_series("ECB_EXR_D_USD_EUR_SP00_A", currency_hint="USD")
    us10_s = load_series("UST_NOMINAL_10Y", currency_hint="USD")
    ea10_s = load_series("ECB_YC_B_U2_EUR_4F_G_N_A_SV_C_YM_PY_10Y", currency_hint="EUR")
    if eurusd_s and us10_s and ea10_s:
        rd_df = pd.concat({"fx": eurusd_s.values, "us": us10_s.values, "ea": ea10_s.values}, axis=1, sort=True).dropna()
        if len(rd_df) > 40:
            # EUR-US 10Y spread moves in same direction as EUR/USD
            ea_us = calc.slice_period(rd_df["ea"] - rd_df["us"], p_rd)
            fx_w = calc.slice_period(rd_df["fx"], p_rd)
            if len(ea_us) > 15 and len(fx_w) > 15 and float(ea_us.std(ddof=0)) > 0 and float(fx_w.std(ddof=0)) > 0:
                z_fx = (fx_w - float(fx_w.mean())) / float(fx_w.std(ddof=0))
                z_sp = (ea_us - float(ea_us.mean())) / float(ea_us.std(ddof=0))
                panels.append(
                    TerminalPanel(
                        id="fx_eurusd_rates",
                        title="EUR / USD vs Différentiel de Taux Euro − US 10Y (Z-Score)",
                        subtitle=f"Relation taux/change sur {calc.PERIOD_LABELS[p_rd]} — identifie si l'euro est en avance ou en retard sur son différentiel souverain",
                        kind="timeseries",
                        span=6,
                        default_period="5Y",
                        effective_period=p_rd,
                        unit="σ",
                        y_suffix="σ",
                        custom=True,
                        reference_line=0.0,
                        series=[
                            SeriesLine(name="EUR / USD (Z-Score)", points=calc.downsample_points(z_fx), color="#4da3ff", indicator_id="eurusd"),
                            SeriesLine(name="Spread Euro − US 10Y (Z-Score)", points=calc.downsample_points(z_sp), color="#ff9800", dashed=True, indicator_id="us_ea_10y_diff"),
                        ],
                    )
                )

    # 3b. USD/JPY vs Daily US-JGB 10Y Spread (span 6) + BIS REER Fundamental Valuation (span 6)
    p_jpy = _p("fx_usdjpy_rates", "5Y")
    usdjpy_s = load_series("FRED_PUBLIC_DEXJPUS", currency_hint="JPY")
    jgb10_s = load_series("JGB_10Y", currency_hint="JPY")
    if usdjpy_s and us10_s and jgb10_s:
        jdf = pd.concat({"fx": usdjpy_s.values, "us": us10_s.values, "jp": jgb10_s.values}, axis=1, sort=True).dropna()
        if len(jdf) > 40:
            us_jp = calc.slice_period(jdf["us"] - jdf["jp"], p_jpy)
            jfx_w = calc.slice_period(jdf["fx"], p_jpy)
            if len(us_jp) > 15 and len(jfx_w) > 15 and float(us_jp.std(ddof=0)) > 0 and float(jfx_w.std(ddof=0)) > 0:
                z_jfx = (jfx_w - float(jfx_w.mean())) / float(jfx_w.std(ddof=0))
                z_jsp = (us_jp - float(us_jp.mean())) / float(us_jp.std(ddof=0))
                panels.append(
                    TerminalPanel(
                        id="fx_usdjpy_rates",
                        title="USD / JPY vs Différentiel Quotidien US − JGB 10Y (Z-Score)",
                        subtitle=f"Baromètre du carry trade en yen sur {calc.PERIOD_LABELS[p_jpy]} (taux MoF Japon quotidiens)",
                        kind="timeseries",
                        span=6,
                        default_period="5Y",
                        effective_period=p_jpy,
                        unit="σ",
                        y_suffix="σ",
                        custom=True,
                        indicator_id="us_jgb_10y_diff",
                        reference_line=0.0,
                        series=[
                            SeriesLine(name="USD / JPY (Z-Score)", points=calc.downsample_points(z_jfx), color="#ffd54f"),
                            SeriesLine(name="Spread US − JGB 10Y (Z-Score)", points=calc.downsample_points(z_jsp), color="#ff9800", dashed=True, indicator_id="us_jgb_10y_diff"),
                        ],
                    )
                )

    reer_items: list[BarItem] = []
    for lbl, sid in (
        ("Dollar US (USD)", "BIS_REER_US"),
        ("Euro (EUR)", "BIS_REER_XM"),
        ("Livre Sterling (GBP)", "BIS_REER_GB"),
        ("Franc Suisse (CHF)", "BIS_REER_CH"),
        ("Yuan Chinois (CNY)", "BIS_REER_CN"),
        ("Yen Japonais (JPY)", "BIS_REER_JP"),
    ):
        src = load_series(sid)
        if src is None:
            continue
        dev = am.reer_deviation_pct(src.values, months=240)
        if dev is not None:
            reer_items.append(
                BarItem(
                    id=f"reer_{sid}",
                    label=lbl,
                    value=round(dev, 1),
                    color="#ff9800" if dev >= 0 else "#4da3ff",
                    tone="positive" if dev >= 0 else "negative",
                )
            )
    reer_items.sort(key=lambda it: it.value, reverse=True)
    if reer_items:
        panels.append(
            TerminalPanel(
                id="fx_reer_bar",
                title="Valorisation Fondamentale FX — BIS REER (Écart % vs Moyenne 20 Ans)",
                subtitle="Taux de change effectif réel corrigé de l'inflation (BRI) : positif = devise chère, négatif = sous-évaluée",
                kind="bar",
                span=6,
                default_period="20Y",
                effective_period="20Y",
                custom=True,
                bar_chart=BarChartData(
                    orientation="horizontal",
                    items=reer_items,
                    reference_line=0.0,
                    suffix="%",
                ),
            )
        )

    if carry_rows:
        panels.append(
            TerminalPanel(
                id="fx_carry_table",
                title="Différentiels de Taux Directeurs & Carry-to-Vol vs Zone Euro",
                subtitle="Taux directeurs BIS comparés à l'€STR BCE (pb), ratio Carry/Vol et momentum FX 3M",
                kind="table",
                span=6,
                default_period="5Y",
                effective_period=period or "5Y",
                table_columns=[
                    TableColumn(key="bank", label="Banque Centrale", align="left", kind="text"),
                    TableColumn(key="ccy", label="Dev.", align="left", kind="badge"),
                    TableColumn(key="rate", label="Taux", kind="percent"),
                    TableColumn(key="diff", label="vs €STR", kind="bps"),
                    TableColumn(key="ctv", label="Carry/Vol", kind="text"),
                    TableColumn(key="fx3m", label="EUR/Dev 3M", kind="delta_percent"),
                ],
                table_rows=carry_rows,
            )
        )

    p_cot = _p("fx_cot_chart", "3Y")
    cot_lines: list[SeriesLine] = []
    eur_lev = load_series("COT_EUR_LEV_NET_PCT_OI")
    eur_am = load_series("COT_EUR_AM_NET_PCT_OI")
    jpy_lev = load_series("COT_JPY_LEV_NET_PCT_OI")
    jpy_am = load_series("COT_JPY_AM_NET_PCT_OI")
    if eur_lev and eur_am:
        div_eur = pd.concat({"l": eur_lev.values, "a": eur_am.values}, axis=1, sort=True).dropna()
        if not div_eur.empty:
            win = calc.slice_period(div_eur["l"] - div_eur["a"], p_cot)
            cot_lines.append(
                SeriesLine(
                    name="EUR : Leveraged − Asset Mgr",
                    points=calc.downsample_points(win),
                    color="#4da3ff",
                    kind="baseline",
                    baseline_value=0.0,
                    unit="% OI",
                )
            )
    if jpy_lev and jpy_am:
        div_jpy = pd.concat({"l": jpy_lev.values, "a": jpy_am.values}, axis=1, sort=True).dropna()
        if not div_jpy.empty:
            win = calc.slice_period(div_jpy["l"] - div_jpy["a"], p_cot)
            cot_lines.append(
                SeriesLine(name="JPY : Leveraged − Asset Mgr", points=calc.downsample_points(win), color="#ff9800", dashed=True, unit="% OI")
            )
    if cot_lines:
        panels.append(
            TerminalPanel(
                id="fx_cot_chart",
                title="Divergence COT Devises (Hedge Funds vs Institutionnels)",
                subtitle="Écart Leveraged Money − Asset Managers (% OI) sur Euro FX et Yen — les extrêmes précèdent souvent les retournements",
                kind="timeseries",
                span=6,
                default_period="3Y",
                effective_period=p_cot,
                unit="% OI",
                y_suffix="%",
                custom=True,
                reference_line=0.0,
                series=cot_lines,
            )
        )

    return panels, warnings
