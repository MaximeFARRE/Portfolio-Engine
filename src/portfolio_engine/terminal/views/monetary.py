"""Economics -> Monetary & Liquidity view: policy rates, balance sheets, M1/M2/M3, credit & liquidity."""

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
from portfolio_engine.terminal.indicators import resolve_indicator
from portfolio_engine.terminal.store import load_series

_CENTRAL_BANKS: tuple[tuple[str, str, str, str], ...] = (
    ("Fed (États-Unis)", "BIS_POLICY_US", "USD", "#ff9800"),
    ("BCE (€STR Zone Euro)", "ECB_ESTR_RATE", "EUR", "#4da3ff"),
    ("BoE (Royaume-Uni)", "BIS_POLICY_GB", "GBP", "#22c55e"),
    ("BoJ (Japon)", "BIS_POLICY_JP", "JPY", "#ffd54f"),
    ("BNS (Suisse)", "BIS_POLICY_CH", "CHF", "#b388ff"),
    ("PBoC (Chine)", "BIS_POLICY_CN", "CNY", "#26c6da"),
)


def _kpi(ind_id: str, label: str, *, invert: bool = False, pct: bool = False) -> KpiItem | None:
    res = resolve_indicator(ind_id)
    if res is None or res.values.empty:
        return None
    v = float(res.values.iloc[-1])
    d = calc.latest_delta(res.values, 1)
    p = calc.historical_percentile(res.values) if pct else None
    return KpiItem(
        id=ind_id,
        label=label,
        value=round(v, 3),
        formatted=calc.format_value(v, res.format_kind),
        delta=round(d, 3) if d is not None else None,
        delta_formatted=f"{d:+.2f}" if d is not None else None,
        delta_tone=calc.tone_for_delta(d, invert=invert),
        currency=res.currency,
        unit=res.unit,
        date=res.values.index[-1].date().isoformat(),
        frequency=res.frequency,
        custom=res.custom,
        indicator_id=ind_id,
        percentile=round(p, 1) if p is not None else None,
    )


def build_monetary_panels(
    *,
    period: Period | None = None,
    panel_periods: dict[str, Period] | None = None,
) -> tuple[list[TerminalPanel], list[str]]:
    """Build Economics -> Monetary & Liquidity panels."""
    overrides = panel_periods or {}

    def _p(panel_id: str, default: Period = "10Y") -> Period:
        return overrides.get(panel_id) or period or default

    panels: list[TerminalPanel] = []
    warnings: list[str] = []

    # 1. KPI Strip (8 key monetary & liquidity indicators)
    kpis = [
        k
        for k in (
            _kpi("custom_global_liquidity", "Liquidité Globale", pct=True),
            _kpi("fed_funds", "Fed Funds"),
            _kpi("estr", "BCE €STR"),
            _kpi("custom_real_policy_us", "Taux Réel US"),
            _kpi("custom_real_policy_ea", "Taux Réel Zone Euro"),
            _kpi("us_m2_yoy", "US M2 (YoY)"),
            _kpi("ea_m3_yoy", "Zone Euro M3 (YoY)"),
            _kpi("fed_balance_sheet", "Bilan Fed (T$)"),
        )
        if k is not None
    ]
    if kpis:
        panels.append(
            TerminalPanel(
                id="mon_kpi_strip",
                title="Politique Monétaire & Liquidité Globale",
                subtitle="Taux directeurs nominaux et réels, masses monétaires, bilan Fed et indice maison de liquidité",
                kind="kpi_strip",
                span=12,
                default_period="10Y",
                effective_period=period or "10Y",
                kpis=kpis,
            )
        )

    # 2. Central Bank Policy Rates History (span 6) + Global Liquidity House Index (span 6)
    p_cb = _p("mon_policy_chart", "10Y")
    cb_lines: list[SeriesLine] = []
    for label, sid, ccy, color in _CENTRAL_BANKS:
        src = load_series(sid, currency_hint=ccy)
        if src is not None:
            win = calc.slice_period(src.values, p_cb)
            if not win.empty:
                cb_lines.append(SeriesLine(name=label, points=calc.downsample_points(win), color=color, currency=ccy, unit="%"))
    if cb_lines:
        panels.append(
            TerminalPanel(
                id="mon_policy_chart",
                title="Cycles des Taux Directeurs Mondiaux (%)",
                subtitle="Fed, BCE, BoE, BoJ, BNS et PBoC (BRI / BCE)",
                kind="timeseries",
                span=6,
                default_period="10Y",
                effective_period=p_cb,
                unit="%",
                y_suffix="%",
                reference_line=0.0,
                series=cb_lines,
            )
        )

    p_liq = _p("mon_liquidity_chart", "10Y")
    liq_res = resolve_indicator("custom_global_liquidity")
    if liq_res is not None:
        win = calc.slice_period(liq_res.values, p_liq)
        if not win.empty:
            panels.append(
                TerminalPanel(
                    id="mon_liquidity_chart",
                    title="Indice de Liquidité Globale (Composite Maison)",
                    subtitle="Score causal 0–100 : US M2 YoY + Euro M3 YoY + Bilan Fed YoY + Taux réel inversé",
                    kind="timeseries",
                    span=6,
                    default_period="10Y",
                    effective_period=p_liq,
                    currency="USD / EUR",
                    unit="/ 100",
                    y_suffix="/100",
                    custom=True,
                    indicator_id="custom_global_liquidity",
                    reference_line=50.0,
                    series=[SeriesLine(name="Liquidité Globale (0–100)", points=calc.downsample_points(win), color="#b388ff")],
                )
            )

    # 3. Money Supply YoY (US M2 & Euro M1/M2/M3) (span 6) + Central Bank Balance Sheets Base 100 (span 6)
    p_ms = _p("mon_money_supply", "10Y")
    ms_lines: list[SeriesLine] = []
    for label, sid, ccy, color, dashed in (
        ("US M2 (YoY)", "FRED_PUBLIC_M2SL", "USD", "#ff9800", False),
        ("Zone Euro M3 (YoY)", "ECB_BSI_M_U2_Y_V_M30_X_1_U2_2300_Z01_E", "EUR", "#4da3ff", False),
        ("Zone Euro M1 (YoY)", "ECB_BSI_M_U2_Y_V_M10_X_1_U2_2300_Z01_E", "EUR", "#26c6da", True),
    ):
        src = load_series(sid, currency_hint=ccy)
        if src is not None:
            yoy = calc.yoy_change(src.values.resample("ME").last().dropna(), 12).dropna()
            win = calc.slice_period(yoy, p_ms)
            if not win.empty:
                ms_lines.append(SeriesLine(name=label, points=calc.downsample_points(win), color=color, dashed=dashed, currency=ccy, unit="%"))
    if ms_lines:
        panels.append(
            TerminalPanel(
                id="mon_money_supply",
                title="Croissance des Masses Monétaires (YoY %)",
                subtitle="Agrégats US M2 et Zone Euro M1 / M3 — repère 0 %",
                kind="timeseries",
                span=6,
                default_period="10Y",
                effective_period=p_ms,
                unit="%",
                y_suffix="%",
                reference_line=0.0,
                series=ms_lines,
            )
        )

    p_bs = _p("mon_balance_sheets", "10Y")
    bs_lines: list[SeriesLine] = []
    for label, sid, ccy, color in (
        ("Bilan Fed (USD, Base 100)", "FRED_PUBLIC_WALCL", "USD", "#ff9800"),
        ("Bilan BCE (EUR, Base 100)", "ECB_ILM_M_4F_E_T000000_Z5_Z01", "EUR", "#4da3ff"),
    ):
        src = load_series(sid, currency_hint=ccy)
        if src is not None:
            rebased = calc.base_100(calc.slice_period(src.values, p_bs))
            if not rebased.empty:
                bs_lines.append(SeriesLine(name=label, points=calc.downsample_points(rebased), color=color, currency=ccy))
    if bs_lines:
        panels.append(
            TerminalPanel(
                id="mon_balance_sheets",
                title="Bilans des Banques Centrales (Base 100)",
                subtitle="Expansion (QE) et contraction (QT) comparées Fed & BCE",
                kind="timeseries",
                span=6,
                default_period="10Y",
                effective_period=p_bs,
                reference_line=100.0,
                series=bs_lines,
            )
        )

    # 4. Real Policy Rates & Financing Conditions (span 6) + Bank Credit Growth YoY (span 6)
    p_fin = _p("mon_financing", "10Y")
    fin_lines: list[SeriesLine] = []
    for ind_id, name, color, dashed in (
        ("custom_real_policy_us", "Taux Réel Fed (USD)", "#ff9800", False),
        ("custom_real_policy_ea", "Taux Réel BCE (EUR)", "#4da3ff", False),
        ("us_mortgage_30y", "Taux Immo US 30A (USD)", "#ffd54f", True),
    ):
        res = resolve_indicator(ind_id)
        if res is not None:
            win = calc.slice_period(res.values, p_fin)
            if not win.empty:
                fin_lines.append(SeriesLine(name=name, points=calc.downsample_points(win), color=color, dashed=dashed, indicator_id=ind_id))
    eu_mort = load_series("ECB_MIR_M_U2_B_A2C_A_C_A_2250_EUR_N", currency_hint="EUR")
    if eu_mort is not None:
        win = calc.slice_period(eu_mort.values, p_fin)
        if not win.empty:
            fin_lines.append(SeriesLine(name="Taux Immo Zone Euro (EUR)", points=calc.downsample_points(win), color="#26c6da", dashed=True, currency="EUR"))
    if fin_lines:
        panels.append(
            TerminalPanel(
                id="mon_financing",
                title="Taux Réels Directeurs & Conditions de Financement (%)",
                subtitle="Taux directeurs réels (Fed/BCE) et taux immobiliers ménages US & Zone Euro",
                kind="timeseries",
                span=6,
                default_period="10Y",
                effective_period=p_fin,
                unit="%",
                y_suffix="%",
                reference_line=0.0,
                series=fin_lines,
            )
        )

    p_cr = _p("mon_bank_credit", "10Y")
    cr_lines: list[SeriesLine] = []
    for label, sid, ccy, color in (
        ("Crédits Entreprises US (C&I YoY)", "FRED_PUBLIC_BUSLOANS", "USD", "#ff9800"),
        ("Crédits Entreprises Zone Euro (YoY)", "ECB_BSI_M_U2_N_A_A20_A_1_U2_2240_Z01_E", "EUR", "#4da3ff"),
        ("Crédits Ménages Zone Euro (YoY)", "ECB_BSI_M_U2_N_A_A20_A_1_U2_2250_Z01_E", "EUR", "#22c55e"),
    ):
        src = load_series(sid, currency_hint=ccy)
        if src is not None:
            yoy = calc.yoy_change(src.values.resample("ME").last().dropna(), 12).dropna()
            win = calc.slice_period(yoy, p_cr)
            if not win.empty:
                cr_lines.append(SeriesLine(name=label, points=calc.downsample_points(win), color=color, currency=ccy, unit="%"))
    if cr_lines:
        panels.append(
            TerminalPanel(
                id="mon_bank_credit",
                title="Croissance du Crédit Bancaire (YoY %)",
                subtitle="Transmission bancaire vers les entreprises et ménages (Fed / BCE)",
                kind="timeseries",
                span=6,
                default_period="10Y",
                effective_period=p_cr,
                unit="%",
                y_suffix="%",
                reference_line=0.0,
                series=cr_lines,
            )
        )

    # Compact Central Banks table
    cb_rows: list[TableRow] = []
    for label, sid, ccy, _ in _CENTRAL_BANKS:
        src = load_series(sid, currency_hint=ccy)
        if src is None:
            continue
        v = float(src.values.iloc[-1])
        y1 = calc.value_on_or_before(src.values, src.values.index[-1] - calc._OFFSETS["1Y"])
        d1y = round((v - y1) * 100.0, 0) if y1 is not None else None
        pct = calc.historical_percentile(src.values)
        cb_rows.append(
            TableRow(
                id=sid,
                cells={
                    "bank": label,
                    "ccy": ccy,
                    "rate": round(v, 2),
                    "d1y": d1y,
                    "pct": round(pct, 1) if pct is not None else None,
                    "date": src.last_date,
                },
            )
        )
    if cb_rows:
        panels.append(
            TerminalPanel(
                id="mon_cb_table",
                title="Tableau Synthétique des Banques Centrales",
                subtitle="Taux directeur courant, variation sur 1 an (pb) et percentile historique",
                kind="table",
                span=12,
                default_period="10Y",
                effective_period=period or "10Y",
                table_columns=[
                    TableColumn(key="bank", label="Banque Centrale", align="left", kind="text"),
                    TableColumn(key="ccy", label="Dev.", align="left", kind="badge"),
                    TableColumn(key="rate", label="Taux", kind="percent"),
                    TableColumn(key="d1y", label="Var. 1A", kind="bps"),
                    TableColumn(key="pct", label="Percentile", kind="percentile"),
                    TableColumn(key="date", label="Date", kind="text"),
                ],
                table_rows=cb_rows,
            )
        )

    return panels, warnings
