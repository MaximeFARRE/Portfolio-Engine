"""Fixed Income analytical panels: bond convexity, sensitivity table, carry+roll-down, curve shift & Cleveland Fed decomposition."""

from __future__ import annotations

import pandas as pd

from portfolio_engine.terminal import analytics_math as am
from portfolio_engine.terminal import calc
from portfolio_engine.terminal.contracts import (
    BarChartData,
    BarItem,
    Period,
    PhaseData,
    PhaseQuadrantLabels,
    PhaseSeries,
    PhaseTrajectoryPoint,
    ReferenceBand,
    SeriesLine,
    TableColumn,
    TableRow,
    TerminalPanel,
    YieldCurveLine,
)
from portfolio_engine.terminal.store import load_series

_TENOR_YEARS: dict[str, float] = {
    "1M": 1.0 / 12.0,
    "3M": 0.25,
    "6M": 0.5,
    "1Y": 1.0,
    "2Y": 2.0,
    "3Y": 3.0,
    "5Y": 5.0,
    "7Y": 7.0,
    "10Y": 10.0,
    "20Y": 20.0,
    "30Y": 30.0,
}

_SENSITIVITY_TENORS_US = ("2Y", "5Y", "10Y", "20Y", "30Y")
_SENSITIVITY_TENORS_EA = ("2Y", "5Y", "10Y", "20Y", "30Y")


def build_forward_curve_line(
    tenors: tuple[tuple[str, str], ...],
    *,
    name: str,
    currency: str,
    already_spot: bool = False,
    color: str = "#b388ff",
) -> YieldCurveLine | None:
    """Compute implied 1Y forward rate curve f(T-1, T) across tenors >= 1Y."""
    yrs: list[float] = []
    yields: list[float] = []
    labels_by_yr: dict[float, str] = {}
    as_of = ""
    for label, sid in tenors:
        t = _TENOR_YEARS.get(label)
        if t is None:
            continue
        src = load_series(sid, currency_hint=currency)
        if src is None:
            continue
        yrs.append(t)
        yields.append(float(src.values.iloc[-1]))
        labels_by_yr[t] = label
        if src.last_date > as_of:
            as_of = src.last_date
    if len(yrs) < 3:
        return None
    spot = yields if already_spot else am.bootstrap_spot_from_par(yrs, yields, freq=2)
    fwds = am.implied_forward_1y_curve(yrs, spot)
    pts: list[tuple[str, float]] = []
    for t, f_val in fwds:
        lbl = labels_by_yr.get(t)
        if lbl and -5.0 <= f_val <= 20.0:
            pts.append((lbl, round(f_val, 3)))
    if len(pts) < 2:
        return None
    return YieldCurveLine(
        name=name,
        as_of=as_of,
        points=pts,
        color=color,
        dashed=True,
        currency=currency,
    )


def build_curve_shift_phase_panel(
    short_sid: str,
    long_sid: str,
    *,
    region_label: str,
    currency: str,
) -> TerminalPanel | None:
    """4-quadrant Bull/Bear Steepener/Flattener trajectory over the last 6 months (weekly steps)."""
    s2 = load_series(short_sid, currency_hint=currency)
    s10 = load_series(long_sid, currency_hint=currency)
    if not (s2 and s10):
        return None
    df = pd.concat({"y2": s2.values, "y10": s10.values}, axis=1, sort=True).dropna()
    if len(df) < 40:
        return None
    w = df.resample("W-FRI").last().dropna()
    if len(w) < 16:
        return None
    # Rolling 13-week (~3M) change in 2Y yield (bps) and 10Y-2Y slope (bps)
    slope = (w["y10"] - w["y2"]) * 100.0
    dy2 = w["y2"].diff(13) * 100.0
    dslope = slope.diff(13)
    traj = pd.concat({"x": dy2, "y": dslope}, axis=1).dropna().tail(12)
    if len(traj) < 2:
        return None
    last = traj.iloc[-1]
    quad, q_label, q_desc = am.classify_curve_shift(float(last["x"]), float(last["y"]))
    as_of = traj.index[-1].date().isoformat()
    pts = [
        PhaseTrajectoryPoint(date=ts.date().isoformat(), x=round(float(r["x"]), 1), y=round(float(r["y"]), 1))
        for ts, r in traj.iterrows()
    ]
    return TerminalPanel(
        id="fi_curve_shift_phase",
        title=f"Régime de Déformation de Courbe ({region_label})",
        subtitle="Variation 3M du taux 2Y (X) vs variation 3M de la pente 10Y–2Y (Y) en pb",
        kind="phase",
        span=4,
        default_period="1Y",
        effective_period="1Y",
        currency=currency,
        custom=True,
        phase=PhaseData(
            mode="quadrant",
            x_label="Δ Taux 2Y sur 3M (pb)",
            y_label="Δ Pente 10Y–2Y sur 3M (pb)",
            x_suffix=" pb",
            y_suffix=" pb",
            x_center=0.0,
            y_center=0.0,
            quadrants=PhaseQuadrantLabels(
                top_left="BULL STEEPENER",
                top_right="BEAR STEEPENER",
                bottom_left="BULL FLATTENER",
                bottom_right="BEAR FLATTENER",
            ),
            series=[
                PhaseSeries(
                    id="curve_shift",
                    label=f"Courbe {region_label}",
                    color="#ff9800",
                    current_x=round(float(last["x"]), 1),
                    current_y=round(float(last["y"]), 1),
                    quadrant=quad,
                    points=pts,
                )
            ],
            summary_label=q_label,
            summary_description=q_desc,
            as_of=as_of,
            footnote="Trajectoire hebdomadaire sur 12 semaines · point orange = dernier régime",
        ),
    )


def build_convexity_and_sensitivity_panels(
    tenors: tuple[tuple[str, str], ...],
    *,
    region_label: str,
    currency: str,
    freq: int = 2,
) -> list[TerminalPanel]:
    """Build (1) Price-Yield Convexity curve, (2) 12M Carry + Roll-Down bar chart, (3) Sensitivity table."""
    tenor_map: dict[str, tuple[float, float, str]] = {}
    for label, sid in tenors:
        t = _TENOR_YEARS.get(label)
        if t is None:
            continue
        src = load_series(sid, currency_hint=currency)
        if src is not None:
            tenor_map[label] = (t, float(src.values.iloc[-1]), src.last_date)
    if len(tenor_map) < 3:
        return []

    panels: list[TerminalPanel] = []
    as_of = max(v[2] for v in tenor_map.values())

    # 1. Price-Yield Convexity Profile (exact curved price change vs linear Modified Duration tangent)
    conv_curves: list[YieldCurveLine] = []
    for tenor_key, color_exact, color_lin in (
        ("30Y", "#ff9800", "#ff9800"),
        ("10Y", "#4da3ff", "#4da3ff"),
        ("2Y", "#22c55e", None),
    ):
        if tenor_key not in tenor_map:
            continue
        t_yr, y_pct, dt = tenor_map[tenor_key]
        exact_pts, lin_pts = am.bond_convexity_profile(y_pct, t_yr, freq=freq)
        conv_curves.append(
            YieldCurveLine(
                name=f"{tenor_key} Exact ({y_pct:.2f}%)",
                as_of=dt,
                points=exact_pts,
                color=color_exact,
                dashed=False,
                currency=currency,
            )
        )
        if color_lin is not None:
            conv_curves.append(
                YieldCurveLine(
                    name=f"{tenor_key} Duration linéaire",
                    as_of=dt,
                    points=lin_pts,
                    color=color_lin,
                    dashed=True,
                    currency=currency,
                )
            )
    if conv_curves:
        panels.append(
            TerminalPanel(
                id="fi_convexity_curve",
                title=f"Profil Prix–Rendement & Convexité Obligataire ({region_label})",
                subtitle="Variation exacte de prix (%) vs tangente linéaire de Duration Modifiée (chocs −200 à +200 pb) — l'écart au-dessus de la tangente mesure le gain de convexité positive",
                kind="yield_curve",
                span=6,
                default_period="1Y",
                effective_period="1Y",
                currency=currency,
                unit="%",
                y_suffix="%",
                x_label="Choc de taux parallèle (pb)",
                custom=True,
                curves=conv_curves,
            )
        )

    # 2. 12M Carry + Roll-Down bar chart across maturities
    yrs_all = [v[0] for v in tenor_map.values()]
    ylds_all = [v[1] for v in tenor_map.values()]
    cr_rows = am.carry_and_rolldown_12m(yrs_all, ylds_all, freq=freq)
    cr_by_yr = {round(r["tenor_years"], 4): r for r in cr_rows}

    bar_items: list[BarItem] = []
    for label, (t_yr, _, _) in tenor_map.items():
        if t_yr < 1.0:
            continue
        cr = cr_by_yr.get(round(t_yr, 4))
        if cr is None:
            continue
        bar_items.append(
            BarItem(
                id=f"cr_{label}",
                label=label,
                value=round(cr["total_pct"], 2),
                secondary_value=round(cr["carry_pct"], 2),
                secondary_label="Portage seul (Yield)",
                color="#4da3ff" if cr["rolldown_pct"] >= 0 else "#ff9800",
                sublabel=f"Roll {cr['rolldown_pct']:+.2f}%",
            )
        )
    if bar_items:
        panels.append(
            TerminalPanel(
                id="fi_carry_rolldown_bar",
                title=f"Portage & Roll-Down 12M par Maturité ({region_label})",
                subtitle="Rendement total estimé à courbe inchangée (barres : Carry + Roll-Down) vs rendement facial seul (repères blancs) — identifie le « sweet spot » de la courbe",
                kind="bar",
                span=6,
                default_period="1Y",
                effective_period="1Y",
                currency=currency,
                unit="%",
                custom=True,
                bar_chart=BarChartData(
                    orientation="vertical",
                    items=bar_items,
                    reference_line=0.0,
                    suffix="%",
                    primary_legend="Carry + Roll-Down 12M (%)",
                    secondary_legend="Carry seul (Yield %)",
                ),
            )
        )

    # 3. Analytical Sensitivity & Convexity Table (2Y, 5Y, 10Y, 20Y, 30Y)
    target_keys = _SENSITIVITY_TENORS_US if currency == "USD" else _SENSITIVITY_TENORS_EA
    rows: list[TableRow] = []
    for label in target_keys:
        if label not in tenor_map:
            continue
        t_yr, y_pct, _ = tenor_map[label]
        m = am.par_bond_metrics(y_pct, t_yr, freq=freq)
        cr = cr_by_yr.get(round(t_yr, 4))
        rows.append(
            TableRow(
                id=f"sens_{label}",
                cells={
                    "tenor": f"{region_label} {label}",
                    "yield": round(y_pct, 2),
                    "mod_dur": f"{m['modified_duration']:.2f} ans",
                    "convexity": f"{m['convexity']:.1f}",
                    "dv01": f"{m['dv01']:.3f}",
                    "cushion": round(m["breakeven_bps"], 0),
                    "down100": round(m["gain_down_100"], 2),
                    "up100": round(m["loss_up_100"], 2),
                    "asym": round(m["convexity_asymmetry_100"], 2),
                    "cr12m": round(cr["total_pct"], 2) if cr is not None else None,
                },
            )
        )
    if rows:
        panels.append(
            TerminalPanel(
                id="fi_sensitivity_table",
                title=f"Analytique Obligataire — Duration, Convexité & Coussin de Taux ({region_label})",
                subtitle=f"Obligations au pair au {as_of} · Cushion = hausse de taux (pb) absorbable sur 12M avant perte · Asymétrie = gain net de convexité sur un choc ±100 pb",
                kind="table",
                span=12,
                default_period="1Y",
                effective_period="1Y",
                currency=currency,
                custom=True,
                table_columns=[
                    TableColumn(key="tenor", label="Maturité", align="left", kind="text"),
                    TableColumn(key="yield", label="Yield", kind="percent"),
                    TableColumn(key="mod_dur", label="Dur. Mod.", kind="text"),
                    TableColumn(key="convexity", label="Convexité", kind="text"),
                    TableColumn(key="dv01", label="DV01", kind="text"),
                    TableColumn(key="cushion", label="Coussin 12M", kind="bps"),
                    TableColumn(key="down100", label="−100 pb", kind="delta_percent"),
                    TableColumn(key="up100", label="+100 pb", kind="delta_percent"),
                    TableColumn(key="asym", label="Gain Conv.", kind="delta_percent"),
                    TableColumn(key="cr12m", label="Carry+Roll", kind="percent"),
                ],
                table_rows=rows,
            )
        )

    return panels


def build_cleveland_fed_decomp_panel(period: Period) -> TerminalPanel | None:
    """Decompose US 10Y yield using Cleveland Fed model (Real Rate, Expected Inflation, Term & Inflation Risk Premia)."""
    real_10 = load_series("CLEVFED_REAL_RATE_10Y", currency_hint="USD")
    exp_inf = load_series("CLEVFED_EXP_INF_10Y", currency_hint="USD")
    irp = load_series("CLEVFED_INFLATION_RISK_PREMIUM_10Y", currency_hint="USD")
    rrp = load_series("CLEVFED_REAL_RISK_PREMIUM_10Y", currency_hint="USD")
    if not (real_10 and exp_inf and irp and rrp):
        return None
    # Note verified FDE units: real_10 & exp_inf are decimal ratios (*100); irp & rrp are already in percent!
    real_pct = real_10.values * 100.0
    inf_pct = exp_inf.values * 100.0
    lines = [
        SeriesLine(name="NY Fed ACM Term Premium 10Y", points=calc.downsample_points(calc.slice_period(acm.values, period)), color="#ff5c5c", currency="USD", unit="%", indicator_id="nyfed_acm_tp_10y")
        for acm in [load_series("NYFED_ACM_TP_10Y", currency_hint="USD")]
        if acm is not None
    ] + [
        SeriesLine(name="Taux Réel 10Y (Cleveland)", points=calc.downsample_points(calc.slice_period(real_pct, period)), color="#4da3ff", currency="USD", unit="%"),
        SeriesLine(name="Inflation Attendue 10Y", points=calc.downsample_points(calc.slice_period(inf_pct, period)), color="#ffd54f", currency="USD", unit="%"),
        SeriesLine(name="Prime de Terme Réelle (Cleveland)", points=calc.downsample_points(calc.slice_period(rrp.values, period)), color="#ff9800", dashed=True, currency="USD", unit="%", indicator_id="clevfed_real_risk_prem_10y"),
        SeriesLine(name="Prime Risque Inflation 10Y", points=calc.downsample_points(calc.slice_period(irp.values, period)), color="#b388ff", dashed=True, currency="USD", unit="%"),
    ]
    lines = [ln for ln in lines if ln.points]
    if not lines:
        return None
    return TerminalPanel(
        id="fi_cleveland_decomp",
        title="Décomposition du US 10Y — NY Fed ACM Term Premium & Cleveland Fed",
        subtitle="Prime de terme ACM (quotidienne depuis 1961), taux réel 10Y, inflation attendue et prime d'inflation (%)",
        kind="timeseries",
        span=6,
        default_period="20Y",
        effective_period=period,
        currency="USD",
        unit="%",
        y_suffix="%",
        reference_line=0.0,
        indicator_id="nyfed_acm_tp_10y",
        series=lines,
    )


def build_euro_sovereign_spreads_panel(period: Period) -> TerminalPanel | None:
    """Euro sovereign spreads vs German Bund 10Y: OAT-Bund (FR), BTP-Bund (IT), Bono-Bund (ES)."""
    de = load_series("FRED_PUBLIC_IRLTLT01DEM156N", currency_hint="EUR")
    if de is None:
        return None
    lines: list[SeriesLine] = []
    for label, sid, color, ind_id in (
        ("BTP − Bund (Italie)", "FRED_PUBLIC_IRLTLT01ITM156N", "#ff5c5c", "spread_btp_bund_10y"),
        ("OAT − Bund (France)", "FRED_PUBLIC_IRLTLT01FRM156N", "#ff9800", "spread_oat_bund_10y"),
        ("Bono − Bund (Espagne)", "FRED_PUBLIC_IRLTLT01ESM156N", "#ffd54f", None),
    ):
        src = load_series(sid, currency_hint="EUR")
        if src is None:
            continue
        df = pd.concat({"c": src.values, "de": de.values}, axis=1, sort=True).dropna()
        sp = (df["c"] - df["de"]) * 100.0
        win = calc.slice_period(sp, period)
        if not win.empty:
            lines.append(SeriesLine(name=label, points=calc.downsample_points(win), color=color, currency="EUR", unit="pb", indicator_id=ind_id))
    if not lines:
        return None
    return TerminalPanel(
        id="fi_euro_sovereign_spreads",
        title="Fragmentation Souveraine Zone Euro — Spreads 10Y vs Bund",
        subtitle="Écarts France (OAT), Italie (BTP) et Espagne (Bono) contre Allemagne (pb, mensuel OCDE/FRED)",
        kind="timeseries",
        span=6,
        default_period="10Y",
        effective_period=period,
        currency="EUR",
        unit="pb",
        y_suffix=" pb",
        custom=True,
        reference_line=100.0,
        series=lines,
    )


def build_butterfly_panel(
    *,
    focus_region: str,
    is_compare: bool,
    period: Period,
    recession_spans: list[tuple[str, str]],
) -> TerminalPanel | None:
    """Curve curvature / butterfly 2s5s10s & 2s10s30s with bicolor baseline & percentile band."""
    from portfolio_engine.terminal.indicators import resolve_indicator

    if focus_region == "EA" and not is_compare:
        res = resolve_indicator("ea_butterfly_2s5s10s")
        if res is None:
            return None
        win = calc.slice_period(res.values, period)
        band = am.percentile_band(res.values)
        return TerminalPanel(
            id="fi_butterfly_chart",
            title="Courbure de la Courbe Euro AAA — Butterfly 2s5s10s",
            subtitle="2 × 5Y − (2Y + 10Y) en pb — un passage négatif signale une anticipation de détente monétaire sur le ventre de la courbe",
            kind="timeseries",
            span=6,
            default_period="5Y",
            effective_period=period,
            currency="EUR",
            unit="pb",
            y_suffix=" pb",
            custom=True,
            indicator_id="ea_butterfly_2s5s10s",
            reference_line=0.0,
            reference_bands=[ReferenceBand(low=band[0], high=band[2], label="Zone 25e–75e pct")] if band else [],
            series=[
                SeriesLine(
                    name="Euro AAA 2s5s10s",
                    points=calc.downsample_points(win),
                    color="#4da3ff",
                    kind="baseline",
                    baseline_value=0.0,
                    currency="EUR",
                    unit="pb",
                    indicator_id="ea_butterfly_2s5s10s",
                )
            ],
        )

    b2510 = resolve_indicator("us_butterfly_2s5s10s")
    b21030 = resolve_indicator("us_butterfly_2s10s30s")
    if b2510 is None:
        return None
    band = am.percentile_band(b2510.values)
    lines = [
        SeriesLine(
            name="US 2s5s10s (pb)",
            points=calc.downsample_points(calc.slice_period(b2510.values, period)),
            color="#ff9800",
            kind="baseline",
            baseline_value=0.0,
            currency="USD",
            unit="pb",
            indicator_id="us_butterfly_2s5s10s",
        )
    ]
    if b21030 is not None:
        lines.append(
            SeriesLine(
                name="US 2s10s30s (pb)",
                points=calc.downsample_points(calc.slice_period(b21030.values, period)),
                color="#26c6da",
                dashed=True,
                currency="USD",
                unit="pb",
                indicator_id="us_butterfly_2s10s30s",
            )
        )
    return TerminalPanel(
        id="fi_butterfly_chart",
        title="Courbure de la Courbe US — Butterflies 2s5s10s & 2s10s30s",
        subtitle="Mesure la tension du « ventre » (5Y/10Y) face aux ailes — pivote souvent avant la pente 10Y–2Y",
        kind="timeseries",
        span=6,
        default_period="5Y",
        effective_period=period,
        currency="USD",
        unit="pb",
        y_suffix=" pb",
        custom=True,
        indicator_id="us_butterfly_2s5s10s",
        reference_line=0.0,
        reference_bands=[ReferenceBand(low=band[0], high=band[2], label="25e–75e pct (2s5s10s)")] if band else [],
        recession_spans=recession_spans,
        series=lines,
    )
