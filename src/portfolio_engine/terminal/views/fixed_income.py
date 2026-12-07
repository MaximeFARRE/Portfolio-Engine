"""Markets -> Fixed Income view: yield curves, spreads, real rates, credit, duration & money market."""

from __future__ import annotations

import pandas as pd

from portfolio_engine.terminal import calc
from portfolio_engine.terminal.contracts import (
    GeoMode,
    KpiItem,
    Period,
    SeriesLine,
    TableColumn,
    TableRow,
    TerminalPanel,
    YieldCurveLine,
)
from portfolio_engine.terminal.indicators import resolve_indicator
from portfolio_engine.terminal.store import load_series

_US_TENORS: tuple[tuple[str, str], ...] = (
    ("1M", "UST_NOMINAL_1M"),
    ("3M", "UST_NOMINAL_3M"),
    ("6M", "UST_NOMINAL_6M"),
    ("1Y", "UST_NOMINAL_1Y"),
    ("2Y", "UST_NOMINAL_2Y"),
    ("3Y", "UST_NOMINAL_3Y"),
    ("5Y", "UST_NOMINAL_5Y"),
    ("7Y", "UST_NOMINAL_7Y"),
    ("10Y", "UST_NOMINAL_10Y"),
    ("20Y", "UST_NOMINAL_20Y"),
    ("30Y", "UST_NOMINAL_30Y"),
)

_EA_AAA_TENORS: tuple[tuple[str, str], ...] = (
    ("1Y", "ECB_YC_B_U2_EUR_4F_G_N_A_SV_C_YM_SR_1Y"),
    ("2Y", "ECB_YC_B_U2_EUR_4F_G_N_A_SV_C_YM_PY_2Y"),
    ("5Y", "ECB_YC_B_U2_EUR_4F_G_N_A_SV_C_YM_PY_5Y"),
    ("10Y", "ECB_YC_B_U2_EUR_4F_G_N_A_SV_C_YM_PY_10Y"),
    ("20Y", "ECB_YC_B_U2_EUR_4F_G_N_A_SV_C_YM_PY_20Y"),
    ("30Y", "ECB_YC_B_U2_EUR_4F_G_N_A_SV_C_YM_PY_30Y"),
)

_EA_ALL_TENORS: tuple[tuple[str, str], ...] = (
    ("1Y", "ECB_YC_B_U2_EUR_4F_G_N_C_SV_C_YM_SR_1Y"),
    ("2Y", "ECB_YC_B_U2_EUR_4F_G_N_C_SV_C_YM_PY_2Y"),
    ("5Y", "ECB_YC_B_U2_EUR_4F_G_N_C_SV_C_YM_PY_5Y"),
    ("10Y", "ECB_YC_B_U2_EUR_4F_G_N_C_SV_C_YM_PY_10Y"),
    ("20Y", "ECB_YC_B_U2_EUR_4F_G_N_C_SV_C_YM_PY_20Y"),
    ("30Y", "ECB_YC_B_U2_EUR_4F_G_N_C_SV_C_YM_PY_30Y"),
)

_COMMON_TENORS = ("1Y", "2Y", "5Y", "10Y", "20Y", "30Y")

_CREDIT_TABLE = (
    ("us_ig_oas", "US Corporate IG", "FRED_PUBLIC_BAMLCC0A0CMTRIV", "USD"),
    ("us_bbb_oas", "US Corporate BBB", "FRED_PUBLIC_BAMLCC0A4BBBTRIV", "USD"),
    ("us_hy_oas", "US High Yield", "FRED_PUBLIC_BAMLHYH0A0HYM2TRIV", "USD"),
    ("us_bb_oas", "US High Yield BB", None, "USD"),
)

_DURATION_BUCKETS = (
    ("ust_1_3", "US Treasury 1–3A", "SAFE_RATE_0103", "USD"),
    ("ust_3_7", "US Treasury 3–7A", "SAFE_RATE_0307", "USD"),
    ("ust_7_10", "US Treasury 7–10A", "SAFE_RATE_0710", "USD"),
    ("ust_10_20", "US Treasury 10–20A", "SAFE_RATE_1020", "USD"),
    ("ust_20p", "US Treasury 20A+", "SAFE_RATE_20PL", "USD"),
    ("ig_1_3", "US Corp IG 1–3A", "FRED_PUBLIC_BAMLCC1A013YTRIV", "USD"),
    ("ig_7_10", "US Corp IG 7–10A", "FRED_PUBLIC_BAMLCC4A0710YTRIV", "USD"),
    ("ig_15p", "US Corp IG 15A+", "FRED_PUBLIC_BAMLCC8A015PYTRIV", "USD"),
)


def _kpi(
    indicator_id: str,
    *,
    label: str | None = None,
    delta_mode: str = "rate_bps",
    invert: bool = False,
    percentile: bool = False,
) -> KpiItem | None:
    res = resolve_indicator(indicator_id)
    if res is None or res.values.empty:
        return None
    val = float(res.values.iloc[-1])
    if delta_mode == "rate_bps":
        d = calc.latest_delta(res.values, 1)
        delta = d * 100.0 if d is not None else None
        dfmt = calc.format_value(delta, "signed_bps") if delta is not None else None
    elif delta_mode == "bps":
        delta = calc.latest_delta(res.values, 1)
        dfmt = calc.format_value(delta, "signed_bps") if delta is not None else None
    else:
        delta = calc.latest_delta(res.values, 1)
        dfmt = f"{delta:+.2f}" if delta is not None else None
    pct = calc.historical_percentile(res.values) if percentile else None
    return KpiItem(
        id=indicator_id,
        label=label or res.name,
        value=round(val, 4),
        formatted=calc.format_value(val, res.format_kind),
        delta=round(delta, 4) if delta is not None else None,
        delta_formatted=dfmt,
        delta_tone=calc.tone_for_delta(delta, invert=invert),
        delta_label="1J" if res.frequency == "J" else "1M",
        currency=res.currency,
        unit=res.unit,
        date=res.values.index[-1].date().isoformat(),
        frequency=res.frequency,
        custom=res.custom,
        indicator_id=indicator_id,
        percentile=round(pct, 1) if pct is not None else None,
    )


def _curve_snapshot(
    tenors: tuple[tuple[str, str], ...],
    *,
    name: str,
    currency: str,
    months_ago: int = 0,
    color: str | None = None,
    dashed: bool = False,
    only_tenors: tuple[str, ...] | None = None,
) -> YieldCurveLine | None:
    loaded = []
    latest_dates: list[pd.Timestamp] = []
    for tenor, sid in tenors:
        if only_tenors is not None and tenor not in only_tenors:
            continue
        src = load_series(sid, currency_hint=currency)
        if src is not None:
            loaded.append((tenor, src))
            latest_dates.append(src.values.index[-1])
    if len(loaded) < 2:
        return None
    anchor = max(latest_dates)
    target = anchor if months_ago == 0 else anchor - pd.DateOffset(months=months_ago)
    pts: list[tuple[str, float]] = []
    for tenor, src in loaded:
        v = calc.value_on_or_before(src.values, target)
        if v is not None:
            pts.append((tenor, round(v, 3)))
    if len(pts) < 2:
        return None
    return YieldCurveLine(
        name=name,
        as_of=target.date().isoformat(),
        points=pts,
        color=color,
        dashed=dashed,
        currency=currency,
    )


def _series_line(
    indicator_id: str,
    period: Period,
    *,
    name: str | None = None,
    color: str | None = None,
    dashed: bool = False,
) -> SeriesLine | None:
    res = resolve_indicator(indicator_id)
    if res is None:
        return None
    window = calc.slice_period(res.values, period)
    if window.empty:
        return None
    return SeriesLine(
        name=name or res.name,
        points=calc.downsample_points(window),
        color=color,
        dashed=dashed,
        currency=res.currency,
        unit=res.unit,
        indicator_id=indicator_id,
    )


def build_fixed_income_panels(
    *,
    period: Period | None = None,
    geo_mode: GeoMode = "focus",
    regions: list[str] | None = None,
    panel_periods: dict[str, Period] | None = None,
) -> tuple[list[TerminalPanel], list[str]]:
    """Build Fixed Income panels for US, Euro Area, or side-by-side comparison."""
    overrides = panel_periods or {}
    selected = [r.upper() for r in (regions or ["US"]) if r.upper() in ("US", "EA")]
    if not selected:
        selected = ["US"]
    is_compare = geo_mode == "compare" or len(selected) > 1
    focus_region = selected[0]
    eff_period: Period = period or "5Y"

    def _p(panel_id: str, default: Period = "5Y") -> Period:
        return overrides.get(panel_id) or period or default

    panels: list[TerminalPanel] = []
    warnings: list[str] = []

    # 1. Top KPI strip adapted to Focus US / Focus EA / Compare
    if is_compare:
        kpi_candidates = [
            _kpi("us_10y", label="US 10Y"),
            _kpi("ea_aaa_10y", label="Euro AAA 10Y"),
            _kpi("us_ea_10y_diff", label="US − Euro 10Y", delta_mode="bps"),
            _kpi("us_10y_2y", label="Pente US 10Y–2Y", delta_mode="bps"),
            _kpi("ea_10y_2y", label="Pente Euro 10Y–2Y", delta_mode="bps"),
            _kpi("fed_funds", label="Fed Funds"),
            _kpi("estr", label="BCE €STR"),
            _kpi("custom_bond_stress", label="Stress Obligataire", delta_mode="abs", invert=True, percentile=True),
        ]
    elif focus_region == "EA":
        kpi_candidates = [
            _kpi("ea_aaa_2y", label="Euro AAA 2Y"),
            _kpi("ea_aaa_10y", label="Euro AAA 10Y"),
            _kpi("ea_aaa_30y", label="Euro AAA 30Y"),
            _kpi("ea_10y_2y", label="Pente 10Y–2Y", delta_mode="bps"),
            _kpi("ea_all_vs_aaa_10y", label="All-Issuers vs AAA", delta_mode="bps", invert=True, percentile=True),
            _kpi("estr", label="BCE €STR"),
            _kpi("custom_real_policy_ea", label="Taux Réel BCE", delta_mode="abs"),
        ]
    else:
        kpi_candidates = [
            _kpi("us_2y", label="US 2Y"),
            _kpi("us_10y", label="US 10Y"),
            _kpi("us_30y", label="US 30Y"),
            _kpi("us_10y_2y", label="Pente 10Y–2Y", delta_mode="bps"),
            _kpi("us_real_10y", label="TIPS Réel 10Y"),
            _kpi("us_breakeven_10y", label="Breakeven 10Y"),
            _kpi("us_hy_oas", label="US HY OAS", delta_mode="bps", invert=True, percentile=True),
            _kpi("custom_bond_stress", label="Stress Obligataire", delta_mode="abs", invert=True, percentile=True),
        ]
    kpis = [k for k in kpi_candidates if k is not None]
    if kpis:
        panels.append(
            TerminalPanel(
                id="fi_kpi_strip",
                title="Taux Souverains, Crédit & Stress",
                subtitle="Rendements nominaux, pentes de courbe et indicateurs maison — devises natives",
                kind="kpi_strip",
                span=12,
                default_period="5Y",
                effective_period=eff_period,
                kpis=kpis,
            )
        )

    # 2. Yield Curves (span 8) + House Composite TimeSeries (span 4)
    curves: list[YieldCurveLine] = []
    if is_compare:
        c_us = _curve_snapshot(_US_TENORS, name="USA Nominal (USD)", currency="USD", color="#ff9800", only_tenors=_COMMON_TENORS)
        c_ea = _curve_snapshot(_EA_AAA_TENORS, name="Zone Euro AAA (EUR)", currency="EUR", color="#4da3ff", only_tenors=_COMMON_TENORS)
        c_ea_all = _curve_snapshot(_EA_ALL_TENORS, name="Zone Euro All-Issuers (EUR)", currency="EUR", color="#26c6da", dashed=True, only_tenors=_COMMON_TENORS)
        curves = [c for c in (c_us, c_ea, c_ea_all) if c is not None]
        curve_title = "Comparaison des Courbes des Taux (USA vs Zone Euro)"
        curve_sub = "Maturités communes 1A à 30A — rendements nominaux en devise native (%)"
        curve_ccy = "USD / EUR"
    elif focus_region == "EA":
        curves = [
            c
            for c in (
                _curve_snapshot(_EA_AAA_TENORS, name="Actuel (AAA)", currency="EUR", months_ago=0, color="#ff9800"),
                _curve_snapshot(_EA_AAA_TENORS, name="Il y a 1 mois", currency="EUR", months_ago=1, color="#4da3ff", dashed=True),
                _curve_snapshot(_EA_AAA_TENORS, name="Il y a 6 mois", currency="EUR", months_ago=6, color="#ffd54f", dashed=True),
                _curve_snapshot(_EA_AAA_TENORS, name="Il y a 1 an", currency="EUR", months_ago=12, color="#90a4ae", dashed=True),
                _curve_snapshot(_EA_ALL_TENORS, name="All-Issuers Actuel", currency="EUR", months_ago=0, color="#26c6da"),
            )
            if c is not None
        ]
        curve_title = "Courbe des Taux Zone Euro (BCE)"
        curve_sub = "Déformation historique AAA (Actuel, -1M, -6M, -1A) et courbe All-Issuers (%)"
        curve_ccy = "EUR"
    else:
        curves = [
            c
            for c in (
                _curve_snapshot(_US_TENORS, name="Actuel", currency="USD", months_ago=0, color="#ff9800"),
                _curve_snapshot(_US_TENORS, name="Il y a 1 mois", currency="USD", months_ago=1, color="#4da3ff", dashed=True),
                _curve_snapshot(_US_TENORS, name="Il y a 6 mois", currency="USD", months_ago=6, color="#ffd54f", dashed=True),
                _curve_snapshot(_US_TENORS, name="Il y a 1 an", currency="USD", months_ago=12, color="#90a4ae", dashed=True),
            )
            if c is not None
        ]
        curve_title = "Courbe des Taux US Treasury"
        curve_sub = "Déformation historique de 1M à 30A : Actuel vs -1M, -6M et -1A (%)"
        curve_ccy = "USD"

    if curves:
        panels.append(
            TerminalPanel(
                id="fi_yield_curve",
                title=curve_title,
                subtitle=curve_sub,
                kind="yield_curve",
                span=8,
                default_period="1Y",
                effective_period=eff_period,
                currency=curve_ccy,
                unit="%",
                curves=curves,
            )
        )

    # Companion house indicator chart (span 4)
    p_house = _p("fi_house_signal", "5Y")
    if focus_region == "EA" and not is_compare:
        house_line = _series_line("custom_real_policy_ea", p_house, name="Taux Réel BCE (EUR)", color="#b388ff")
        if house_line:
            panels.append(
                TerminalPanel(
                    id="fi_house_signal",
                    title="Taux Directeur Réel BCE",
                    subtitle="€STR moins inflation HICP YoY (%)",
                    kind="timeseries",
                    span=4,
                    default_period="5Y",
                    effective_period=p_house,
                    currency="EUR",
                    unit="%",
                    y_suffix="%",
                    custom=True,
                    indicator_id="custom_real_policy_ea",
                    reference_line=0.0,
                    series=[house_line],
                )
            )
    else:
        stress_line = _series_line("custom_bond_stress", p_house, name="Stress Obligataire (0–100)", color="#b388ff")
        if stress_line:
            panels.append(
                TerminalPanel(
                    id="fi_house_signal",
                    title="Score de Stress Obligataire",
                    subtitle="Composite causal (10Y–2Y inversé + HY OAS + IG OAS)",
                    kind="timeseries",
                    span=4,
                    default_period="5Y",
                    effective_period=p_house,
                    currency="USD",
                    unit="/ 100",
                    y_suffix="/100",
                    custom=True,
                    indicator_id="custom_bond_stress",
                    reference_line=50.0,
                    series=[stress_line],
                )
            )

    # 3. Curve Spreads (span 6) + Real Yields & Breakevens / Transatlantic Rates (span 6)
    p_spreads = _p("fi_curve_spreads", "5Y")
    if is_compare:
        spread_lines = [
            line
            for line in (
                _series_line("us_10y_2y", p_spreads, name="US 10Y–2Y (USD)", color="#ff9800"),
                _series_line("ea_10y_2y", p_spreads, name="Euro AAA 10Y–2Y (EUR)", color="#4da3ff"),
                _series_line("us_ea_10y_diff", p_spreads, name="US − Euro 10Y", color="#26c6da", dashed=True),
            )
            if line is not None
        ]
        spread_title = "Spreads de Courbe & Écart Transatlantique"
    elif focus_region == "EA":
        spread_lines = [
            line
            for line in (
                _series_line("ea_10y_2y", p_spreads, name="Euro AAA 10Y–2Y (EUR)", color="#ff9800"),
                _series_line("ea_all_vs_aaa_10y", p_spreads, name="All-Issuers vs AAA 10Y (EUR)", color="#ff5c5c"),
            )
            if line is not None
        ]
        spread_title = "Pente & Fragmentation Souveraine Zone Euro"
    else:
        spread_lines = [
            line
            for line in (
                _series_line("us_10y_2y", p_spreads, name="10Y–2Y", color="#ff9800"),
                _series_line("us_10y_3m", p_spreads, name="10Y–3M", color="#4da3ff"),
                _series_line("us_30y_10y", p_spreads, name="30Y–10Y", color="#26c6da", dashed=True),
            )
            if line is not None
        ]
        spread_title = "Spreads de Courbe US (points de base)"

    if spread_lines:
        panels.append(
            TerminalPanel(
                id="fi_curve_spreads",
                title=spread_title,
                subtitle="Repère 0 pb : zone négative = inversion de courbe",
                kind="timeseries",
                span=6,
                default_period="5Y",
                effective_period=p_spreads,
                currency="USD" if focus_region == "US" and not is_compare else ("EUR" if focus_region == "EA" and not is_compare else "USD / EUR"),
                unit="pb",
                y_suffix=" pb",
                reference_line=0.0,
                series=spread_lines,
            )
        )

    p_real = _p("fi_real_breakeven", "5Y")
    if focus_region == "EA" and not is_compare:
        rate_lines = [
            line
            for line in (
                _series_line("ea_aaa_2y", p_real, name="Euro AAA 2Y", color="#4da3ff"),
                _series_line("ea_aaa_10y", p_real, name="Euro AAA 10Y", color="#ff9800"),
                _series_line("ea_aaa_30y", p_real, name="Euro AAA 30Y", color="#ffd54f", dashed=True),
            )
            if line is not None
        ]
        rate_title = "Évolution des Taux Souverains Zone Euro AAA"
        rate_sub = "Historique des rendements par yield 2A, 10A et 30A (EUR, %)"
        rate_ccy = "EUR"
    else:
        rate_lines = [
            line
            for line in (
                _series_line("us_real_10y", p_real, name="TIPS Réel 10Y (USD)", color="#ff9800"),
                _series_line("us_real_5y", p_real, name="TIPS Réel 5Y (USD)", color="#4da3ff", dashed=True),
                _series_line("us_breakeven_10y", p_real, name="Breakeven 10Y (USD)", color="#ffd54f"),
                _series_line("us_breakeven_5y", p_real, name="Breakeven 5Y (USD)", color="#26c6da", dashed=True),
            )
            if line is not None
        ]
        rate_title = "Taux Réels TIPS & Anticipations d'Inflation"
        rate_sub = "Décomposition taux réels vs breakeven inflation (USD, %)"
        rate_ccy = "USD"

    if rate_lines:
        panels.append(
            TerminalPanel(
                id="fi_real_breakeven",
                title=rate_title,
                subtitle=rate_sub,
                kind="timeseries",
                span=6,
                default_period="5Y",
                effective_period=p_real,
                currency=rate_ccy,
                unit="%",
                y_suffix="%",
                reference_line=0.0,
                series=rate_lines,
            )
        )

    # 4. Credit Spreads (span 6) + Credit Summary Table with Percentiles (span 6)
    p_credit = _p("fi_credit_spreads", "5Y")
    credit_lines = [
        line
        for line in (
            _series_line("us_hy_oas", p_credit, name="US High Yield OAS", color="#ff5c5c"),
            _series_line("us_bb_oas", p_credit, name="US HY BB OAS", color="#ff9800", dashed=True),
            _series_line("us_bbb_oas", p_credit, name="US IG BBB OAS", color="#ffd54f"),
            _series_line("us_ig_oas", p_credit, name="US Corporate IG OAS", color="#4da3ff"),
        )
        if line is not None
    ]
    if credit_lines:
        panels.append(
            TerminalPanel(
                id="fi_credit_spreads",
                title="Spreads de Crédit Corporate (ICE BofA OAS)",
                subtitle="High Yield et Investment Grade en points de base (USD)",
                kind="timeseries",
                span=6,
                default_period="5Y",
                effective_period=p_credit,
                currency="USD",
                unit="pb",
                y_suffix=" pb",
                series=credit_lines,
            )
        )

    credit_rows: list[TableRow] = []
    for ind_id, label, tr_sid, ccy in _CREDIT_TABLE:
        res = resolve_indicator(ind_id)
        if res is None:
            continue
        val = float(res.values.iloc[-1])
        m1_ago = calc.value_on_or_before(res.values, res.values.index[-1] - pd.DateOffset(months=1))
        d1m = round(val - m1_ago, 0) if m1_ago is not None else None
        pct = calc.historical_percentile(res.values)
        tr_1y = None
        if tr_sid:
            tr_src = load_series(tr_sid, currency_hint=ccy)
            if tr_src is not None:
                tr_1y = calc.period_return(tr_src.values, "1Y")
        credit_rows.append(
            TableRow(
                id=ind_id,
                indicator_id=ind_id,
                cells={
                    "segment": label,
                    "currency": ccy,
                    "oas": round(val, 0),
                    "d1m": d1m,
                    "pct": round(pct, 1) if pct is not None else None,
                    "tr1y": round(tr_1y, 2) if tr_1y is not None else None,
                },
            )
        )
    if credit_rows:
        panels.append(
            TerminalPanel(
                id="fi_credit_table",
                title="Synthèse Crédit & Percentiles Historiques",
                subtitle="Niveau OAS courant, variation 1M, rang historique et Total Return 1A (USD)",
                kind="table",
                span=6,
                default_period="5Y",
                effective_period=eff_period,
                currency="USD",
                table_columns=[
                    TableColumn(key="segment", label="Segment", align="left", kind="text"),
                    TableColumn(key="currency", label="Dev.", align="left", kind="badge"),
                    TableColumn(key="oas", label="OAS", kind="bps"),
                    TableColumn(key="d1m", label="Var. 1M", kind="delta_bps"),
                    TableColumn(key="pct", label="Percentile", kind="percentile"),
                    TableColumn(key="tr1y", label="TR 1A", kind="delta_percent"),
                ],
                table_rows=credit_rows,
            )
        )

    # 5. Duration Performance Table (span 6) + Money Market Rates (span 6)
    dur_rows: list[TableRow] = []
    for key, label, sid, ccy in _DURATION_BUCKETS:
        src = load_series(sid, currency_hint=ccy)
        if src is None:
            continue
        r1m = calc.period_return(src.values, "1M")
        r3m = calc.period_return(src.values, "3M")
        rytd = calc.period_return(src.values, "YTD")
        r1y = calc.period_return(src.values, "1Y")
        dd = calc.current_drawdown(src.values)
        dur_rows.append(
            TableRow(
                id=key,
                cells={
                    "bucket": label,
                    "currency": ccy,
                    "r1m": round(r1m, 2) if r1m is not None else None,
                    "r3m": round(r3m, 2) if r3m is not None else None,
                    "ytd": round(rytd, 2) if rytd is not None else None,
                    "r1y": round(r1y, 2) if r1y is not None else None,
                    "dd": round(dd, 2) if dd is not None else None,
                },
            )
        )
    if dur_rows:
        panels.append(
            TerminalPanel(
                id="fi_duration_table",
                title="Performance Obligataire par Duration (Total Return)",
                subtitle="Poches souveraines US Treasury & Corporate IG (USD)",
                kind="table",
                span=6,
                default_period="1Y",
                effective_period=period or "1Y",
                currency="USD",
                table_columns=[
                    TableColumn(key="bucket", label="Poche", align="left", kind="text"),
                    TableColumn(key="currency", label="Dev.", align="left", kind="badge"),
                    TableColumn(key="r1m", label="1M", kind="delta_percent"),
                    TableColumn(key="r3m", label="3M", kind="delta_percent"),
                    TableColumn(key="ytd", label="YTD", kind="delta_percent"),
                    TableColumn(key="r1y", label="1A", kind="delta_percent"),
                    TableColumn(key="dd", label="DD", kind="delta_percent"),
                ],
                table_rows=dur_rows,
            )
        )

    p_mm = _p("fi_money_market", "5Y")
    mm_lines = [
        line
        for line in (
            _series_line("fed_funds", p_mm, name="Fed Funds (USD)", color="#ff9800"),
            _series_line("sofr", p_mm, name="SOFR (USD)", color="#ffd54f", dashed=True),
            _series_line("estr", p_mm, name="BCE €STR (EUR)", color="#4da3ff"),
        )
        if line is not None
    ]
    if mm_lines:
        panels.append(
            TerminalPanel(
                id="fi_money_market",
                title="Marché Monétaire & Taux Directeurs",
                subtitle="Taux au jour le jour US et Zone Euro (%)",
                kind="timeseries",
                span=6,
                default_period="5Y",
                effective_period=p_mm,
                currency="USD / EUR",
                unit="%",
                y_suffix="%",
                series=mm_lines,
            )
        )

    return panels, warnings
