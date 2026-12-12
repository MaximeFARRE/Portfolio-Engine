"""Economics -> Economic Cycles view: 4-quadrant regime, recession score, asset returns per regime & sync."""

from __future__ import annotations

import pandas as pd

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
from portfolio_engine.terminal.indicators import load_recession_spans, resolve_indicator
from portfolio_engine.terminal.store import load_series

_REGIME_ASSETS: tuple[tuple[str, str, str], ...] = (
    ("Actions Monde", "MSCI_WORLD_NET_USD", "USD"),
    ("Actions USA", "MSCI_USA_NET_USD", "USD"),
    ("US Treasury 7–10A", "SAFE_RATE_0710", "USD"),
    ("US Corp IG", "FRED_PUBLIC_BAMLCC0A0CMTRIV", "USD"),
    ("Or Spot", "GOLDPRICE_GOLD_USD", "USD"),
    ("Pétrole Brent", "FRED_PUBLIC_DCOILBRENTEU", "USD"),
)

_QUAD_ORDER = (
    ("expansion", "Expansion"),
    ("reflation", "Surchauffe"),
    ("stagflation", "Stagflation"),
    ("slowdown", "Ralentissement"),
)


def _kpi(ind_id: str, label: str, *, invert: bool = False, pct: bool = True) -> KpiItem | None:
    res = resolve_indicator(ind_id)
    if res is None or res.values.empty:
        return None
    v = float(res.values.iloc[-1])
    d = calc.latest_delta(res.values, 1)
    p = calc.historical_percentile(res.values) if pct else None
    return KpiItem(
        id=ind_id,
        label=label,
        value=round(v, 2),
        formatted=calc.format_value(v, res.format_kind),
        delta=round(d, 2) if d is not None else None,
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


def _asset_returns_by_regime(regime_df: pd.DataFrame) -> list[HeatmapRow]:
    """Empirical annualized return (%) of each asset class inside each macro quadrant."""
    quads = pd.Series(
        [calc.classify_macro_quadrant(float(r["growth"]), float(r["inflation"]))[0] for _, r in regime_df.iterrows()],
        index=regime_df.index,
        name="quad",
    )
    rows: list[HeatmapRow] = []
    for label, sid, ccy in _REGIME_ASSETS:
        src = load_series(sid, currency_hint=ccy)
        if src is None:
            continue
        m = src.values.resample("ME").last().dropna()
        m_ret = m.pct_change().dropna()
        joined = pd.concat({"ret": m_ret, "quad": quads}, axis=1, sort=True).dropna()
        if len(joined) < 24:
            continue
        cells: dict[str, float | None] = {}
        for q_key, _ in _QUAD_ORDER:
            sub = joined.loc[joined["quad"] == q_key, "ret"]
            if len(sub) >= 6:
                # Annualized mean monthly return (%)
                ann = ((1.0 + float(sub.mean())) ** 12 - 1.0) * 100.0
                cells[q_key] = round(ann, 1)
            else:
                cells[q_key] = None
        rows.append(HeatmapRow(id=sid, label=label, currency=ccy, cells=cells))
    return rows


def build_cycles_panels(
    *,
    period: Period | None = None,
    panel_periods: dict[str, Period] | None = None,
) -> tuple[list[TerminalPanel], list[str]]:
    """Build Economics -> Economic Cycles panels (regimes, recession risk, asset matrix & sync)."""
    overrides = panel_periods or {}

    def _p(panel_id: str, default: Period = "20Y") -> Period:
        return overrides.get(panel_id) or period or default

    panels: list[TerminalPanel] = []
    warnings: list[str] = []

    # 1. KPI Strip: 4 house cycle scores & key cycle markers
    kpis = [
        k
        for k in (
            _kpi("custom_recession_score", "Risque de Récession US", invert=True),
            _kpi("nyfed_recession_prob", "Probit Récession 12M (NY Fed)", invert=True),
            _kpi("custom_global_liquidity", "Liquidité Globale", invert=False),
            _kpi("custom_bond_stress", "Stress Obligataire", invert=True),
            _kpi("us_cfnai", "Chicago Fed CFNAI", invert=False),
            _kpi("custom_sahm_us", "Règle de Sahm US", invert=True),
            _kpi("us_sloos_tightening", "Fed SLOOS Crédit", invert=True),
            _kpi("us_10y_3m", "Pente US 10Y–3M", invert=False),
        )
        if k is not None
    ]
    if kpis:
        panels.append(
            TerminalPanel(
                id="cyc_kpi_strip",
                title="Tableau de Bord des Cycles & Indicateurs Maison",
                subtitle="Risque de récession, liquidité, stress obligataire, règle de Sahm et pentes souveraines",
                kind="kpi_strip",
                span=12,
                default_period="MAX",
                effective_period=period or "MAX",
                kpis=kpis,
            )
        )

    # 2. Macro Regime 4 Quadrants (span 6) + Recession Risk Score History (span 6)
    indpro = load_series("FRED_PUBLIC_INDPRO", currency_hint="USD")
    cpi = load_series("FRED_PUBLIC_CPIAUCSL", currency_hint="USD")
    regime_df = calc.compute_macro_regime_series(indpro.values, cpi.values) if (indpro and cpi) else pd.DataFrame()

    if not regime_df.empty:
        last = regime_df.iloc[-1]
        quad, label, desc = calc.classify_macro_quadrant(float(last["growth"]), float(last["inflation"]))
        recent = regime_df.tail(18)
        trajectory = [
            RegimePoint(
                date=ts.date().isoformat(),
                growth=round(float(r["growth"]), 2),
                inflation=round(float(r["inflation"]), 2),
                quadrant=calc.classify_macro_quadrant(float(r["growth"]), float(r["inflation"]))[0],
            )
            for ts, r in recent.iterrows()
        ]
        panels.append(
            TerminalPanel(
                id="cyc_macro_regime",
                title="Régime Macroéconomique (4 Quadrants · 18 Mois)",
                subtitle="Accélération croissance industrielle US vs impulsion inflation (6M ann. − YoY)",
                kind="regime",
                span=6,
                default_period="MAX",
                effective_period="MAX",
                currency="USD",
                custom=True,
                indicator_id="custom_macro_regime",
                regime=RegimeData(
                    current_quadrant=quad,
                    label=label,
                    description=desc,
                    growth_label="Accélération croissance (pp)",
                    inflation_label="Impulsion inflation (pp)",
                    growth_value=round(float(last["growth"]), 2),
                    inflation_value=round(float(last["inflation"]), 2),
                    as_of=regime_df.index[-1].date().isoformat(),
                    trajectory=trajectory,
                    indicator_id="custom_macro_regime",
                ),
            )
        )

    rec_spans = load_recession_spans()
    p_rec = _p("cyc_recession_chart", "20Y")
    rec_res = resolve_indicator("custom_recession_score")
    probit_res = resolve_indicator("nyfed_recession_prob")
    chauvet_res = resolve_indicator("rec_prob_chauvet")
    rec_lines: list[SeriesLine] = []
    if rec_res is not None:
        win = calc.slice_period(rec_res.values, p_rec)
        if not win.empty:
            rec_lines.append(
                SeriesLine(name="Score Récession Maison (/100)", points=calc.downsample_points(win), color="#ff5c5c", kind="area", indicator_id="custom_recession_score")
            )
    if probit_res is not None:
        win_p = calc.slice_period(probit_res.values, p_rec)
        if not win_p.empty:
            rec_lines.append(
                SeriesLine(name="Probit NY Fed 12M (%)", points=calc.downsample_points(win_p), color="#ffd54f", dashed=True, indicator_id="nyfed_recession_prob")
            )
    if chauvet_res is not None:
        win_c = calc.slice_period(chauvet_res.values, p_rec)
        if not win_c.empty:
            rec_lines.append(
                SeriesLine(name="Chauvet–Piger Coïncident (%)", points=calc.downsample_points(win_c), color="#4da3ff", indicator_id="rec_prob_chauvet")
            )
    if rec_lines:
        panels.append(
            TerminalPanel(
                id="cyc_recession_chart",
                title="Risque de Récession US — Composite Maison, Probit NY Fed & Chauvet–Piger",
                subtitle="Croise signal avancé (Probit 10Y–3M), composite maison (0–100) et probabilité coïncidente Chauvet–Piger · ombrage NBER",
                kind="timeseries",
                span=6,
                default_period="20Y",
                effective_period=p_rec,
                currency="USD",
                unit="% / 100",
                y_suffix="",
                custom=True,
                indicator_id="custom_recession_score",
                reference_line=50.0,
                recession_spans=rec_spans,
                series=rec_lines,
            )
        )

    # 2b. Sequential Cycle Dashboard (Leading -> Coincident -> Lagging) (span 12)
    seq_specs: tuple[tuple[str, str, str, bool], ...] = (
        ("1 · Avancé (Monétaire)", "custom_real_policy_us", "Taux Directeur Réel US", True),
        ("1 · Avancé (Monétaire)", "us_net_fed_liquidity", "Liquidité Nette Fed (T$)", False),
        ("2 · Avancé (Courbe & Banques)", "us_10y_3m", "Pente US 10Y–3M", False),
        ("2 · Avancé (Courbe & Banques)", "us_butterfly_2s5s10s", "Courbure Butterfly 2s5s10s", False),
        ("2 · Avancé (Courbe & Banques)", "us_sloos_tightening", "Fed SLOOS Durcissement Crédit", True),
        ("3 · Coïncident (Activité)", "us_cfnai", "Chicago Fed CFNAI", False),
        ("3 · Coïncident (Activité)", "us_output_gap", "Output Gap US (CBO)", False),
        ("3 · Coïncident (Activité)", "us_indpro_yoy", "Production Industrielle US (YoY)", False),
        ("4 · Retardé (Emploi & Défauts)", "us_initial_claims", "Initial Jobless Claims (k)", True),
        ("4 · Retardé (Emploi & Défauts)", "custom_sahm_us", "Règle de Sahm US", True),
        ("4 · Retardé (Emploi & Défauts)", "us_baa10y_spread", "Spread Crédit Moody's BAA−10Y", True),
    )
    seq_rows: list[TableRow] = []
    for stage, ind_id, label, high_is_stress in seq_specs:
        res = resolve_indicator(ind_id)
        if res is None or res.values.empty:
            continue
        val = float(res.values.iloc[-1])
        pct = calc.historical_percentile(res.values)
        stress_pct = pct if (pct is not None and high_is_stress) else ((100.0 - pct) if pct is not None else None)
        regime_tag = "—"
        if stress_pct is not None:
            regime_tag = "ALERTE" if stress_pct >= 75 else ("VIGILANCE" if stress_pct >= 50 else "CALME")
        seq_rows.append(
            TableRow(
                id=f"seq_{ind_id}",
                indicator_id=ind_id,
                cells={
                    "stage": stage,
                    "indicator": label,
                    "value": calc.format_value(val, res.format_kind),
                    "stress_pct": round(stress_pct, 1) if stress_pct is not None else None,
                    "signal": regime_tag,
                    "date": res.values.index[-1].date().isoformat(),
                },
            )
        )
    if seq_rows:
        panels.append(
            TerminalPanel(
                id="cyc_sequence_table",
                title="Séquence Temporelle du Cycle Économique (Avancés → Coïncidents → Retardés)",
                subtitle="Suit la propagation d'un cycle : la tension part du monétaire et de la courbe avant d'atteindre l'activité puis l'emploi (percentile orienté en stress 0–100)",
                kind="table",
                span=12,
                default_period="MAX",
                effective_period="MAX",
                currency="USD",
                custom=True,
                table_columns=[
                    TableColumn(key="stage", label="Phase du Cycle", align="left", kind="badge"),
                    TableColumn(key="indicator", label="Indicateur", align="left", kind="text"),
                    TableColumn(key="value", label="Dernier", kind="text"),
                    TableColumn(key="stress_pct", label="Tension Hist.", kind="percentile"),
                    TableColumn(key="signal", label="Statut", align="left", kind="badge"),
                    TableColumn(key="date", label="Date", kind="text"),
                ],
                table_rows=seq_rows,
            )
        )

    # 3. Empirical Asset Class Performance per Macro Regime (span 12)
    if not regime_df.empty:
        asset_rows = _asset_returns_by_regime(regime_df)
        if asset_rows:
            panels.append(
                TerminalPanel(
                    id="cyc_regime_assets",
                    title="Performances Historiques Annualisées des Classes d'Actifs par Régime",
                    subtitle="Calcul empirique sur l'historique mensuel commun FDE dans chacun des 4 quadrants (USD, % annualisé)",
                    kind="heatmap",
                    span=12,
                    default_period="MAX",
                    effective_period="MAX",
                    currency="USD",
                    custom=True,
                    heatmap_scale="return",
                    heatmap_columns=[HeatmapColumn(key=k, label=lbl) for k, lbl in _QUAD_ORDER],
                    heatmap_rows=asset_rows,
                )
            )

    # 4. International Cycle Synchronization (span 6) + Credit & Monetary Cycle (span 6)
    p_sync = _p("cyc_sync_chart", "10Y")
    sync_lines: list[SeriesLine] = []
    for label, sid, ccy, color in (
        ("États-Unis (INDPRO YoY)", "FRED_PUBLIC_INDPRO", "USD", "#ff9800"),
        ("Zone Euro (Prod. Ind. YoY)", "EUROSTAT_STS_INPR_M_EA21", "EUR", "#4da3ff"),
        ("Allemagne (Prod. Ind. YoY)", "EUROSTAT_STS_INPR_M_DE", "EUR", "#22c55e"),
        ("France (Prod. Ind. YoY)", "EUROSTAT_STS_INPR_M_FR", "EUR", "#ffd54f"),
    ):
        src = load_series(sid, currency_hint=ccy)
        if src is not None:
            yoy = calc.yoy_change(src.values.resample("ME").last().dropna(), 12).dropna()
            win = calc.slice_period(yoy, p_sync)
            if not win.empty:
                sync_lines.append(SeriesLine(name=label, points=calc.downsample_points(win), color=color, currency=ccy, unit="%"))
    if sync_lines:
        panels.append(
            TerminalPanel(
                id="cyc_sync_chart",
                title="Synchronisation des Cycles Industriels (USA vs Europe)",
                subtitle="Production industrielle mensuelle YoY (%) — repère 0 %",
                kind="timeseries",
                span=6,
                default_period="10Y",
                effective_period=p_sync,
                unit="%",
                y_suffix="%",
                reference_line=0.0,
                series=sync_lines,
            )
        )

    p_cm = _p("cyc_credit_monetary", "10Y")
    cm_lines: list[SeriesLine] = []
    for ind_id, name, color in (
        ("custom_global_liquidity", "Liquidité Globale (0–100)", "#22c55e"),
        ("custom_recession_score", "Risque Récession US (0–100)", "#ff5c5c"),
    ):
        res = resolve_indicator(ind_id)
        if res is not None:
            win = calc.slice_period(res.values, p_cm)
            if not win.empty:
                cm_lines.append(SeriesLine(name=name, points=calc.downsample_points(win), color=color, indicator_id=ind_id))
    if cm_lines:
        panels.append(
            TerminalPanel(
                id="cyc_credit_monetary",
                title="Cycle de Liquidité vs Risque de Récession",
                subtitle="Mise en regard des deux composites maison (0–100, repère 50)",
                kind="timeseries",
                span=6,
                default_period="10Y",
                effective_period=p_cm,
                unit="/ 100",
                y_suffix="/100",
                custom=True,
                reference_line=50.0,
                series=cm_lines,
            )
        )

    return panels, warnings
