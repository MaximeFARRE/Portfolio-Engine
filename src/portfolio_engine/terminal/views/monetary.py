"""Economics -> Monetary & Liquidity view: policy rates, balance sheets, M1/M2/M3, credit & liquidity."""

from __future__ import annotations

import pandas as pd

from portfolio_engine.terminal import analytics_math as am
from portfolio_engine.terminal import calc
from portfolio_engine.terminal.contracts import (
    KpiItem,
    Period,
    SeriesLine,
    TableColumn,
    TableRow,
    TerminalPanel,
)
from portfolio_engine.terminal.indicators import load_recession_spans, resolve_indicator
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
            _kpi("us_net_fed_liquidity", "Liquidité Nette Fed"),
            _kpi("g3_central_bank_liquidity", "Bilans G3 (Fed+BCE+BoJ)"),
            _kpi("fed_funds", "Fed Funds"),
            _kpi("estr", "BCE €STR"),
            _kpi("custom_real_policy_us", "Taux Réel US"),
            _kpi("us_sloos_tightening", "Fed SLOOS Crédit", invert=True),
            _kpi("sofr_effr_spread", "Spread Repo SOFR−EFFR", invert=True),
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

    # 2b. Net Fed Liquidity (WALCL - TGA - RRP, span 6) + G3 Central Bank Liquidity in USD (span 6)
    rec_spans = load_recession_spans()
    p_net = _p("mon_net_fed_liq", "5Y")
    walcl = load_series("FRED_PUBLIC_WALCL", currency_hint="USD")
    tga = load_series("FRED_PUBLIC_WTREGEN", currency_hint="USD")
    rrp = load_series("FRED_PUBLIC_RRPONTSYD", currency_hint="USD")
    if walcl and tga and rrp:
        nl_df = am.net_fed_liquidity_tn(walcl.values, tga.values, rrp.values)
        if not nl_df.empty:
            w_net = calc.slice_period(nl_df["net"], p_net)
            w_walcl = calc.slice_period(nl_df["walcl"], p_net)
            w_tga = calc.slice_period(nl_df["tga"], p_net)
            w_rrp = calc.slice_period(nl_df["rrp"], p_net)
            panels.append(
                TerminalPanel(
                    id="mon_net_fed_liq",
                    title="Liquidité Nette Fed : Bilan (WALCL) − TGA − ON RRP (T$)",
                    subtitle="Injections réelles de liquidité dollar dans le système financier (hebdomadaire, trillions USD)",
                    kind="timeseries",
                    span=6,
                    default_period="5Y",
                    effective_period=p_net,
                    currency="USD",
                    unit="T$",
                    y_suffix=" T$",
                    custom=True,
                    indicator_id="us_net_fed_liquidity",
                    series=[
                        SeriesLine(name="Liquidité Nette Fed (T$)", points=calc.downsample_points(w_net), color="#22c55e", kind="area", currency="USD", indicator_id="us_net_fed_liquidity"),
                        SeriesLine(name="Bilan Brut WALCL (T$)", points=calc.downsample_points(w_walcl), color="#ff9800", dashed=True, currency="USD"),
                        SeriesLine(name="Compte Trésor TGA (T$)", points=calc.downsample_points(w_tga), color="#4da3ff", dashed=True, currency="USD"),
                        SeriesLine(name="Reverse Repo RRP (T$)", points=calc.downsample_points(w_rrp), color="#b388ff", dashed=True, currency="USD"),
                    ],
                )
            )

    p_g3 = _p("mon_g3_liq", "10Y")
    ecb_w = load_series("FRED_PUBLIC_ECBASSETSW", currency_hint="EUR")
    boj_m = load_series("FRED_PUBLIC_JPNASSETS", currency_hint="JPY")
    fx_eur = load_series("FRANKFURTER_ECB_EURUSD_D", currency_hint="USD")
    fx_jpy = load_series("FRED_PUBLIC_DEXJPUS", currency_hint="JPY")
    if walcl and ecb_w and boj_m and fx_eur and fx_jpy:
        g3_df = am.g3_liquidity_tn_usd(walcl.values, ecb_w.values, boj_m.values, fx_eur.values, fx_jpy.values)
        if not g3_df.empty:
            panels.append(
                TerminalPanel(
                    id="mon_g3_liq",
                    title="Liquidité Globale G3 en USD (Fed + BCE + BoJ · Trillions $)",
                    subtitle="Agrégat des bilans des 3 grandes banques centrales convertis en USD aux taux de change courants",
                    kind="timeseries",
                    span=6,
                    default_period="10Y",
                    effective_period=p_g3,
                    currency="USD",
                    unit="T$",
                    y_suffix=" T$",
                    custom=True,
                    indicator_id="g3_central_bank_liquidity",
                    series=[
                        SeriesLine(name="Total G3 (T$ USD)", points=calc.downsample_points(calc.slice_period(g3_df["total_usd"], p_g3)), color="#ff9800", kind="area", currency="USD", indicator_id="g3_central_bank_liquidity"),
                        SeriesLine(name="Fed (T$)", points=calc.downsample_points(calc.slice_period(g3_df["fed_usd"], p_g3)), color="#22c55e", dashed=True, currency="USD"),
                        SeriesLine(name="BCE (T$ USD)", points=calc.downsample_points(calc.slice_period(g3_df["ecb_usd"], p_g3)), color="#4da3ff", dashed=True, currency="USD"),
                        SeriesLine(name="BoJ (T$ USD)", points=calc.downsample_points(calc.slice_period(g3_df["boj_usd"], p_g3)), color="#ffd54f", dashed=True, currency="USD"),
                    ],
                )
            )

    # 2c. Fed SLOOS Credit Tightening & Credit Card Delinquencies (span 6) + NY Fed Repo Plumbing Stress (span 6)
    p_sloos = _p("mon_sloos_chart", "20Y")
    sloos_res = resolve_indicator("us_sloos_tightening")
    cc_res = resolve_indicator("us_cc_delinquency")
    sloos_lines: list[SeriesLine] = []
    if sloos_res is not None:
        sloos_lines.append(
            SeriesLine(
                name="Fed SLOOS (% Banques Durcissant C&I)",
                points=calc.downsample_points(calc.slice_period(sloos_res.values, p_sloos)),
                color="#ff5c5c",
                kind="baseline",
                baseline_value=0.0,
                invert_colors=True,
                currency="USD",
                unit="%",
                indicator_id="us_sloos_tightening",
            )
        )
    if cc_res is not None:
        sloos_lines.append(
            SeriesLine(
                name="Impayés Cartes Crédit US (% ×5)",
                points=calc.downsample_points(calc.slice_period(cc_res.values * 5.0, p_sloos)),
                color="#ffd54f",
                dashed=True,
                currency="USD",
                indicator_id="us_cc_delinquency",
            )
        )
    if sloos_lines:
        panels.append(
            TerminalPanel(
                id="mon_sloos_chart",
                title="Cycle Bancaire : Fed SLOOS (Durcissement Crédit) & Impayés",
                subtitle="> 0 % = banques restrictives (précède de 2–3 trimestres les pics de défauts HY) · impayés cartes ×5 pour lecture visuelle",
                kind="timeseries",
                span=6,
                default_period="20Y",
                effective_period=p_sloos,
                currency="USD",
                unit="%",
                y_suffix="%",
                indicator_id="us_sloos_tightening",
                reference_line=0.0,
                recession_spans=rec_spans,
                series=sloos_lines,
            )
        )

    p_repo = _p("mon_repo_stress", "3Y")
    repo_lines: list[SeriesLine] = []
    sofr_effr = resolve_indicator("sofr_effr_spread")
    if sofr_effr is not None:
        repo_lines.append(
            SeriesLine(
                name="SOFR − EFFR (pb)",
                points=calc.downsample_points(calc.slice_period(sofr_effr.values, p_repo)),
                color="#ff9800",
                kind="baseline",
                baseline_value=0.0,
                invert_colors=True,
                currency="USD",
                unit="pb",
                indicator_id="sofr_effr_spread",
            )
        )
    p99 = load_series("NYFED_SOFR_P99", currency_hint="USD")
    p01 = load_series("NYFED_SOFR_P01", currency_hint="USD")
    if p99 and p01:
        disp_df = pd.concat({"hi": p99.values, "lo": p01.values}, axis=1, sort=True).dropna()
        if not disp_df.empty:
            disp_bps = (disp_df["hi"] - disp_df["lo"]) * 100.0
            repo_lines.append(
                SeriesLine(
                    name="Dispersion SOFR P99−P01 (pb)",
                    points=calc.downsample_points(calc.slice_period(disp_bps, p_repo)),
                    color="#b388ff",
                    dashed=True,
                    currency="USD",
                    unit="pb",
                )
            )
    sofr_iorb = resolve_indicator("sofr_iorb_spread")
    if sofr_iorb is not None:
        repo_lines.append(
            SeriesLine(
                name="SOFR − IORB (pb)",
                points=calc.downsample_points(calc.slice_period(sofr_iorb.values, p_repo)),
                color="#26c6da",
                currency="USD",
                unit="pb",
                indicator_id="sofr_iorb_spread",
            )
        )
    if repo_lines:
        panels.append(
            TerminalPanel(
                id="mon_repo_stress",
                title="Plomberie Monétaire NY Fed — Stress Repo (SOFR − EFFR & P99−P01)",
                subtitle="Détecte les tensions de liquidité interbancaire et la raréfaction des réserves (pb)",
                kind="timeseries",
                span=6,
                default_period="3Y",
                effective_period=p_repo,
                currency="USD",
                unit="pb",
                y_suffix=" pb",
                custom=True,
                indicator_id="sofr_effr_spread",
                reference_line=0.0,
                series=repo_lines,
            )
        )

    # 2d. Exact Taylor Rule (CBO NAIRU) vs Fed Funds (span 12)
    p_tay = _p("mon_taylor_rule", "20Y")
    tay_res = resolve_indicator("us_taylor_rule")
    ff_res = resolve_indicator("fed_funds")
    if tay_res is not None and ff_res is not None:
        w_tay = calc.slice_period(tay_res.values, p_tay)
        w_ff = calc.slice_period(ff_res.values.resample("ME").last().dropna(), p_tay)
        if not w_tay.empty and not w_ff.empty:
            panels.append(
                TerminalPanel(
                    id="mon_taylor_rule",
                    title="Règle de Taylor US (CBO NAIRU) vs Fed Funds Effectif",
                    subtitle="Compare le taux directeur théorique (Taylor 1999, Core PCE & NAIRU CBO) au taux effectif de la Fed (%)",
                    kind="timeseries",
                    span=12,
                    default_period="20Y",
                    effective_period=p_tay,
                    currency="USD",
                    unit="%",
                    y_suffix="%",
                    custom=True,
                    indicator_id="us_taylor_rule",
                    reference_line=0.0,
                    recession_spans=rec_spans,
                    series=[
                        SeriesLine(name="Règle de Taylor Théorique (%)", points=calc.downsample_points(w_tay), color="#b388ff", dashed=True, currency="USD", indicator_id="us_taylor_rule"),
                        SeriesLine(name="Fed Funds Effectif (%)", points=calc.downsample_points(w_ff), color="#ff9800", currency="USD", indicator_id="fed_funds"),
                    ],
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
