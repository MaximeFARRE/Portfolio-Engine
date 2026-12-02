"""Markets -> Currencies view: major FX pairs, Dollar Index, policy rate differentials & COT."""

from __future__ import annotations

from portfolio_engine.terminal import calc
from portfolio_engine.terminal.contracts import (
    KpiItem,
    Period,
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
    ("Chine (PBoC)", "BIS_POLICY_CN", "CNY", "ECB_EXR_D_CNY_EUR_SP00_A"),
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

    # 3. Policy Rate Differentials vs Euro Area (span 6) + FX CFTC COT Positioning (span 6)
    estr = load_series("ECB_ESTR_RATE", currency_hint="EUR")
    estr_val = float(estr.values.iloc[-1]) if estr is not None else None
    carry_rows: list[TableRow] = []
    for label, pol_sid, ccy, fx_sid in _CARRY_BANKS:
        pol = load_series(pol_sid, currency_hint=ccy)
        if pol is None:
            continue
        p_val = float(pol.values.iloc[-1])
        diff_bps = round((p_val - estr_val) * 100.0, 0) if estr_val is not None else None
        fx_3m = None
        if fx_sid:
            fsrc = load_series(fx_sid, currency_hint=ccy)
            if fsrc is not None:
                fx_3m = calc.period_return(fsrc.values, "3M")
        carry_rows.append(
            TableRow(
                id=pol_sid,
                cells={
                    "bank": label,
                    "ccy": ccy,
                    "rate": round(p_val, 2),
                    "diff": diff_bps,
                    "fx3m": round(fx_3m, 2) if fx_3m is not None else None,
                    "date": pol.last_date,
                },
            )
        )
    if carry_rows:
        panels.append(
            TerminalPanel(
                id="fx_carry_table",
                title="Différentiels de Taux Directeurs vs Zone Euro",
                subtitle="Taux directeurs BIS comparés à l'€STR BCE (pb) et momentum FX 3M",
                kind="table",
                span=6,
                default_period="5Y",
                effective_period=period or "5Y",
                table_columns=[
                    TableColumn(key="bank", label="Banque Centrale", align="left", kind="text"),
                    TableColumn(key="ccy", label="Dev.", align="left", kind="badge"),
                    TableColumn(key="rate", label="Taux", kind="percent"),
                    TableColumn(key="diff", label="vs €STR", kind="bps"),
                    TableColumn(key="fx3m", label="EUR/Dev 3M", kind="delta_percent"),
                    TableColumn(key="date", label="Date", kind="text"),
                ],
                table_rows=carry_rows,
            )
        )

    p_cot = _p("fx_cot_chart", "3Y")
    cot_lines: list[SeriesLine] = []
    for label, sid, color in (
        ("Euro FX (Leveraged)", "COT_EUR_LEV_NET_PCT_OI", "#4da3ff"),
        ("Euro FX (Asset Mgr)", "COT_EUR_AM_NET_PCT_OI", "#26c6da"),
        ("Yen JPY (Leveraged)", "COT_JPY_LEV_NET_PCT_OI", "#ff9800"),
        ("Yen JPY (Asset Mgr)", "COT_JPY_AM_NET_PCT_OI", "#ffd54f"),
    ):
        src = load_series(sid)
        if src is not None:
            win = calc.slice_period(src.values, p_cot)
            if not win.empty:
                cot_lines.append(SeriesLine(name=label, points=calc.downsample_points(win), color=color, unit="% OI"))
    if cot_lines:
        panels.append(
            TerminalPanel(
                id="fx_cot_chart",
                title="Positionnement CFTC COT Devises (% Open Interest)",
                subtitle="Futures Euro FX et Yen japonais (Leveraged Money & Asset Managers)",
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

    return panels, warnings
