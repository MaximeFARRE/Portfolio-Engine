"""Institutional analytics indicator specs: Fixed Income convexity/curvature, Markets breadth/VRP, Macro liquidity/cycles."""

from __future__ import annotations

import pandas as pd

from portfolio_engine.terminal import analytics_math as am
from portfolio_engine.terminal import calc
from portfolio_engine.terminal.contracts import IndicatorComponent
from portfolio_engine.terminal.indicators import IndicatorSpec, ResolvedIndicator, _loaded


def _build_butterfly(
    spec: IndicatorSpec,
    short_id: str,
    belly_id: str,
    long_id: str,
) -> ResolvedIndicator | None:
    s = _loaded(short_id, spec.currency)
    b = _loaded(belly_id, spec.currency)
    l = _loaded(long_id, spec.currency)
    if not (s and b and l):
        return None
    fly = am.butterfly_spread(s.values, b.values, l.values)
    if fly.empty:
        return None
    warnings = tuple(dict.fromkeys((*s.health_warnings, *b.health_warnings, *l.health_warnings)))
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=True,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=fly,
        currency=spec.currency or s.currency,
        unit="pb",
        format_kind="signed_bps",
        y_suffix=" pb",
        frequency=s.frequency,
        provider="Portfolio Engine (FDE)",
        source_series=(s.series_id, b.series_id, l.series_id),
        health_warnings=warnings,
    )


def _build_spread_custom(
    spec: IndicatorSpec,
    a_id: str,
    b_id: str,
    *,
    scale: float = 100.0,
    resample_m: bool = False,
) -> ResolvedIndicator | None:
    a = _loaded(a_id, spec.currency)
    b = _loaded(b_id, spec.currency)
    if not (a and b):
        return None
    sa = a.values.resample("ME").last().dropna() if resample_m else a.values
    sb = b.values.resample("ME").last().dropna() if resample_m else b.values
    df = pd.concat({"a": sa, "b": sb}, axis=1, sort=True).dropna()
    if df.empty:
        return None
    val = (df["a"] - df["b"]) * scale
    warnings = tuple(dict.fromkeys((*a.health_warnings, *b.health_warnings)))
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=spec.custom,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=val,
        currency=spec.currency or a.currency,
        unit=spec.unit,
        format_kind=spec.format_kind,
        y_suffix=spec.y_suffix,
        frequency="M" if resample_m else a.frequency,
        provider="Portfolio Engine (FDE)",
        source_series=(a.series_id, b.series_id),
        health_warnings=warnings,
    )


def _build_ratio_ind(
    spec: IndicatorSpec,
    num_id: str,
    den_id: str,
    *,
    rebase: bool = True,
) -> ResolvedIndicator | None:
    a = _loaded(num_id, spec.currency)
    b = _loaded(den_id, spec.currency)
    if not (a and b):
        return None
    df = pd.concat({"a": a.values, "b": b.values}, axis=1, sort=True).dropna()
    df = df[df["b"] > 0]
    if len(df) < 10:
        return None
    ratio = (df["a"] / df["b"]).dropna()
    if rebase:
        ratio = calc.base_100(ratio)
    warnings = tuple(dict.fromkeys((*a.health_warnings, *b.health_warnings)))
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=True,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=ratio,
        currency=spec.currency,
        unit=spec.unit,
        format_kind=spec.format_kind,
        y_suffix=spec.y_suffix,
        frequency=a.frequency,
        provider="Portfolio Engine (FDE)",
        source_series=(a.series_id, b.series_id),
        health_warnings=warnings,
    )


def _build_cyclicals_defensives(spec: IndicatorSpec) -> ResolvedIndicator | None:
    cyc_ids = (
        "MSCI_WORLD_TECHNOLOGY_NET_USD",
        "MSCI_WORLD_CONSUMER_DISCRETIONARY_NET_USD",
        "MSCI_WORLD_INDUSTRIALS_NET_USD",
        "MSCI_WORLD_FINANCIALS_NET_USD",
        "MSCI_WORLD_MATERIALS_NET_USD",
    )
    def_ids = (
        "MSCI_WORLD_HEALTH_CARE_NET_USD",
        "MSCI_WORLD_CONSUMER_STAPLES_NET_USD",
        "MSCI_WORLD_UTILITIES_NET_USD",
    )
    cyc = [s.values for sid in cyc_ids if (s := _loaded(sid, "USD")) is not None]
    defn = [s.values for sid in def_ids if (s := _loaded(sid, "USD")) is not None]
    if len(cyc) < 3 or len(defn) < 2:
        return None
    cyc_df = pd.concat([calc.base_100(s) for s in cyc], axis=1, sort=True).dropna()
    def_df = pd.concat([calc.base_100(s) for s in defn], axis=1, sort=True).dropna()
    joined = pd.concat({"c": cyc_df.mean(axis=1), "d": def_df.mean(axis=1)}, axis=1, sort=True).dropna()
    joined = joined[joined["d"] > 0]
    if joined.empty:
        return None
    ratio = calc.base_100(joined["c"] / joined["d"])
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=True,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=ratio,
        currency="USD",
        unit="Base 100",
        format_kind="number",
        y_suffix="",
        frequency="J",
        provider="Portfolio Engine (FDE)",
        source_series=(*cyc_ids, *def_ids),
    )


def _build_eq_bond_corr(spec: IndicatorSpec) -> ResolvedIndicator | None:
    eq = _loaded("MSCI_USA_NET_USD", "USD")
    bd = _loaded("SAFE_RATE_0710", "USD")
    if not (eq and bd):
        return None
    corr = am.rolling_correlation(eq.values, bd.values, window=63)
    if corr.empty:
        return None
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=True,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=corr,
        currency="USD",
        unit="corr",
        format_kind="number",
        y_suffix="",
        frequency="J",
        provider="Portfolio Engine (FDE)",
        source_series=(eq.series_id, bd.series_id),
    )


def _build_vrp(spec: IndicatorSpec) -> ResolvedIndicator | None:
    vix = _loaded("CBOE_VIX")
    eq = _loaded("MSCI_USA_NET_USD", "USD")
    if not (vix and eq):
        return None
    vrp = am.variance_risk_premium(vix.values, eq.values, window=21)
    if vrp.empty:
        return None
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=True,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=vrp,
        currency="USD",
        unit="pts",
        format_kind="number",
        y_suffix=" pts",
        frequency="J",
        provider="Portfolio Engine (FDE)",
        source_series=(vix.series_id, eq.series_id),
    )


def _build_net_fed_liq(spec: IndicatorSpec) -> ResolvedIndicator | None:
    w = _loaded("FRED_PUBLIC_WALCL", "USD")
    tga = _loaded("FRED_PUBLIC_WTREGEN", "USD")
    rrp = _loaded("FRED_PUBLIC_RRPONTSYD", "USD")
    if not (w and tga and rrp):
        return None
    df = am.net_fed_liquidity_tn(w.values, tga.values, rrp.values)
    if df.empty:
        return None
    last = df.iloc[-1]
    dt = df.index[-1].date().isoformat()
    components = (
        IndicatorComponent(
            id="walcl", label="Bilan Fed (WALCL)", series_id=w.series_id,
            value=round(float(last["walcl"]), 2), formatted=f"{float(last['walcl']):.2f} T$",
            date=dt, currency="USD",
        ),
        IndicatorComponent(
            id="tga", label="Compte Trésor (TGA, déduit)", series_id=tga.series_id,
            value=round(float(last["tga"]), 2), formatted=f"−{float(last['tga']):.2f} T$",
            date=dt, currency="USD",
        ),
        IndicatorComponent(
            id="rrp", label="Reverse Repo (ON RRP, déduit)", series_id=rrp.series_id,
            value=round(float(last["rrp"]), 2), formatted=f"−{float(last['rrp']):.2f} T$",
            date=dt, currency="USD",
        ),
    )
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=True,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=df["net"],
        currency="USD",
        unit="T$",
        format_kind="number",
        y_suffix=" T$",
        frequency="H",
        provider="Portfolio Engine (FDE)",
        source_series=(w.series_id, tga.series_id, rrp.series_id),
        components=components,
    )


def _build_g3_liq(spec: IndicatorSpec) -> ResolvedIndicator | None:
    fed = _loaded("FRED_PUBLIC_WALCL", "USD")
    ecb = _loaded("FRED_PUBLIC_ECBASSETSW", "EUR")
    boj = _loaded("FRED_PUBLIC_JPNASSETS", "JPY")
    eurusd = _loaded("FRANKFURTER_ECB_EURUSD_D", "USD")
    usdjpy = _loaded("FRED_PUBLIC_DEXJPUS", "JPY")
    if not (fed and ecb and boj and eurusd and usdjpy):
        return None
    df = am.g3_liquidity_tn_usd(fed.values, ecb.values, boj.values, eurusd.values, usdjpy.values)
    if df.empty:
        return None
    last = df.iloc[-1]
    dt = df.index[-1].date().isoformat()
    components = (
        IndicatorComponent(
            id="fed_usd", label="Fed (USD)", series_id=fed.series_id,
            value=round(float(last["fed_usd"]), 2), formatted=f"{float(last['fed_usd']):.2f} T$",
            date=dt, currency="USD",
        ),
        IndicatorComponent(
            id="ecb_usd", label="BCE (converti USD)", series_id=ecb.series_id,
            value=round(float(last["ecb_usd"]), 2), formatted=f"{float(last['ecb_usd']):.2f} T$",
            date=dt, currency="USD",
        ),
        IndicatorComponent(
            id="boj_usd", label="BoJ (converti USD)", series_id=boj.series_id,
            value=round(float(last["boj_usd"]), 2), formatted=f"{float(last['boj_usd']):.2f} T$",
            date=dt, currency="USD",
        ),
    )
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=True,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=df["total_usd"],
        currency="USD",
        unit="T$",
        format_kind="number",
        y_suffix=" T$",
        frequency="M",
        provider="Portfolio Engine (FDE)",
        source_series=(fed.series_id, ecb.series_id, boj.series_id),
        components=components,
    )


def _build_real_wages(spec: IndicatorSpec) -> ResolvedIndicator | None:
    w = _loaded("FRED_PUBLIC_CES0500000003", "USD")
    cpi = _loaded("FRED_PUBLIC_CPIAUCSL", "USD")
    if not (w and cpi):
        return None
    w_yoy = calc.yoy_change(w.values.resample("ME").last().dropna(), 12).dropna()
    c_yoy = calc.yoy_change(cpi.values.resample("ME").last().dropna(), 12).dropna()
    df = pd.concat({"w": w_yoy, "c": c_yoy}, axis=1, sort=True).dropna()
    if df.empty:
        return None
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=True,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=(df["w"] - df["c"]).dropna(),
        currency="USD",
        unit="pp",
        format_kind="signed_pp",
        y_suffix=" pp",
        frequency="M",
        provider="Portfolio Engine (FDE)",
        source_series=(w.series_id, cpi.series_id),
    )


def _build_ea_sahm(spec: IndicatorSpec) -> ResolvedIndicator | None:
    u = _loaded("EUROSTAT_EA21_UNEMPLOYMENT_M", "EUR")
    if u is None:
        return None
    sahm = calc.compute_sahm_indicator(u.values)
    if sahm.empty:
        return None
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=True,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=sahm,
        currency="EUR",
        unit="pp",
        format_kind="signed_pp",
        y_suffix=" pp",
        frequency="M",
        provider="Portfolio Engine (FDE)",
        source_series=(u.series_id,),
    )


def _build_shareholder_yield(spec: IndicatorSpec) -> ResolvedIndicator | None:
    db = _loaded("DAMODARAN_SP500_DIVIDENDS_BUYBACKS", "USD")
    earn = _loaded("DAMODARAN_SP500_EARNINGS", "USD")
    ey = _loaded("DAMODARAN_EARNINGS_YIELD", "USD")
    if not (db and earn and ey):
        return None
    df = pd.concat({"db": db.values, "e": earn.values, "ey": ey.values}, axis=1, sort=True).dropna()
    df = df[df["e"] > 0]
    if df.empty:
        return None
    # (Div + Buybacks) / Price = ((Div + Buybacks) / Earnings) * (Earnings / Price)
    sy = (df["db"] / df["e"]) * df["ey"] * 100.0
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=True,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=sy.dropna(),
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        frequency="A",
        provider="Damodaran (FDE)",
        source_series=(db.series_id, earn.series_id, ey.series_id),
    )


def _build_fed_model(spec: IndicatorSpec) -> ResolvedIndicator | None:
    ey = _loaded("DAMODARAN_EARNINGS_YIELD", "USD")
    y10 = _loaded("UST_NOMINAL_10Y", "USD")
    if not (ey and y10):
        return None
    # Annual year-end alignment with Damodaran annual dates
    ey_pct = ey.values * 100.0
    y10_a = y10.values.resample("YS").first().dropna()
    df = pd.concat({"ey": ey_pct, "y10": y10_a}, axis=1, sort=True).dropna()
    if df.empty:
        return None
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=True,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=(df["ey"] - df["y10"]).dropna(),
        currency="USD",
        unit="pp",
        format_kind="signed_pp",
        y_suffix=" pp",
        frequency="A",
        provider="Portfolio Engine (FDE)",
        source_series=(ey.series_id, y10.series_id),
    )


def _build_r_minus_g(spec: IndicatorSpec) -> ResolvedIndicator | None:
    y10 = _loaded("UST_NOMINAL_10Y", "USD")
    nom_gdp = _loaded("FRED_PUBLIC_GDP", "USD")
    if y10 and nom_gdp:
        y10_q = y10.values.resample("QE").mean().dropna()
        nom_g = calc.yoy_change(nom_gdp.values.resample("QE").last().dropna(), 4).dropna()
        df = pd.concat({"r": y10_q, "g": nom_g}, axis=1, sort=True).dropna()
        if not df.empty:
            return ResolvedIndicator(
                id=spec.id,
                name=spec.name,
                tab=spec.tab,
                subtab=spec.subtab,
                category=spec.category,
                custom=True,
                definition=spec.definition,
                interpretation=spec.interpretation,
                values=(df["r"] - df["g"]).dropna(),
                currency="USD",
                unit="pp",
                format_kind="signed_pp",
                y_suffix=" pp",
                frequency="T",
                provider="Portfolio Engine (FDE)",
                source_series=(y10.series_id, nom_gdp.series_id),
            )
    gdp = _loaded("FRED_PUBLIC_GDPC1", "USD")
    cpi = _loaded("FRED_PUBLIC_CPIAUCSL", "USD")
    if not (y10 and gdp and cpi):
        return None
    y10_q = y10.values.resample("QE").mean().dropna()
    real_g = calc.yoy_change(gdp.values.resample("QE").last().dropna(), 4).dropna()
    inf_q = calc.yoy_change(cpi.values.resample("ME").last().dropna(), 12).resample("QE").mean().dropna()
    df = pd.concat({"r": y10_q, "rg": real_g, "inf": inf_q}, axis=1, sort=True).dropna()
    if df.empty:
        return None
    nom_g = df["rg"] + df["inf"]
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=True,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=(df["r"] - nom_g).dropna(),
        currency="USD",
        unit="pp",
        format_kind="signed_pp",
        y_suffix=" pp",
        frequency="T",
        provider="Portfolio Engine (FDE)",
        source_series=(y10.series_id, gdp.series_id, cpi.series_id),
    )


def _build_output_gap(spec: IndicatorSpec) -> ResolvedIndicator | None:
    gdp = _loaded("FRED_PUBLIC_GDPC1", "USD")
    pot = _loaded("FRED_PUBLIC_GDPPOT", "USD")
    if not (gdp and pot):
        return None
    gap = am.output_gap_pct(gdp.values, pot.values)
    if gap.empty:
        return None
    return ResolvedIndicator(
        id=spec.id, name=spec.name, tab=spec.tab, subtab=spec.subtab, category=spec.category,
        custom=True, definition=spec.definition, interpretation=spec.interpretation,
        values=gap, currency="USD", unit="%", format_kind="signed_percent", y_suffix="%",
        frequency="T", provider="CBO / Portfolio Engine", source_series=(gdp.series_id, pot.series_id),
    )


def _build_taylor_rule(spec: IndicatorSpec) -> ResolvedIndicator | None:
    pce = _loaded("FRED_PUBLIC_PCEPILFE", "USD")
    u = _loaded("FRED_PUBLIC_UNRATE", "USD")
    nairu = _loaded("FRED_PUBLIC_NROU", "USD")
    if not (pce and u and nairu):
        return None
    core_pce = calc.yoy_change(pce.values.resample("ME").last().dropna(), 12).dropna()
    tr = am.taylor_rule_rate(core_pce, u.values, nairu.values)
    if tr.empty:
        return None
    return ResolvedIndicator(
        id=spec.id, name=spec.name, tab=spec.tab, subtab=spec.subtab, category=spec.category,
        custom=True, definition=spec.definition, interpretation=spec.interpretation,
        values=tr, currency="USD", unit="%", format_kind="percent", y_suffix="%",
        frequency="M", provider="Taylor (1999) / CBO", source_series=(pce.series_id, u.series_id, nairu.series_id),
    )


def _build_interest_to_receipts(spec: IndicatorSpec) -> ResolvedIndicator | None:
    intr = _loaded("FRED_PUBLIC_A091RC1Q027SBEA", "USD")
    rec = _loaded("FRED_PUBLIC_W006RC1Q027SBEA", "USD")
    if not (intr and rec):
        return None
    df = pd.concat({"i": intr.values, "r": rec.values}, axis=1, sort=True).dropna()
    df = df[df["r"] > 0]
    if df.empty:
        return None
    ratio = (df["i"] / df["r"]) * 100.0
    return ResolvedIndicator(
        id=spec.id, name=spec.name, tab=spec.tab, subtab=spec.subtab, category=spec.category,
        custom=True, definition=spec.definition, interpretation=spec.interpretation,
        values=ratio.dropna(), currency="USD", unit="%", format_kind="percent", y_suffix="%",
        frequency="T", provider="BEA / Portfolio Engine", source_series=(intr.series_id, rec.series_id),
    )


def _build_aqr_cum(spec: IndicatorSpec, series_id: str) -> ResolvedIndicator | None:
    src = _loaded(series_id, "USD")
    if src is None:
        return None
    # AQR returns are monthly decimal returns
    wealth = (1.0 + src.values.dropna()).cumprod() * 100.0
    if wealth.empty:
        return None
    return ResolvedIndicator(
        id=spec.id, name=spec.name, tab=spec.tab, subtab=spec.subtab, category=spec.category,
        custom=False, definition=spec.definition, interpretation=spec.interpretation,
        values=wealth, currency="USD", unit="Base 100", format_kind="number", y_suffix="",
        frequency="M", provider="AQR (FDE)", source_series=(src.series_id,),
    )


def _build_bis_credit_gap(spec: IndicatorSpec, series_id: str, currency: str) -> ResolvedIndicator | None:
    src = _loaded(series_id, currency)
    if src is None:
        return None
    gap = am.hp_filter_one_sided_gap(src.values, lamb=400_000.0, min_periods=20)
    if gap.empty:
        return None
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=True,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=gap,
        currency=currency,
        unit="pp",
        format_kind="signed_pp",
        y_suffix=" pp",
        frequency="T",
        provider="BIS / Portfolio Engine",
        source_series=(src.series_id,),
    )


def _build_nyfed_probit(spec: IndicatorSpec) -> ResolvedIndicator | None:
    sp = _loaded("FRED_PUBLIC_T10Y3M", "USD")
    if sp is None:
        return None
    m = sp.values.resample("ME").mean().dropna()
    prob = am.ny_fed_probit_recession_prob(m)
    if prob.empty:
        return None
    return ResolvedIndicator(
        id=spec.id,
        name=spec.name,
        tab=spec.tab,
        subtab=spec.subtab,
        category=spec.category,
        custom=True,
        definition=spec.definition,
        interpretation=spec.interpretation,
        values=prob,
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        frequency="M",
        provider="NY Fed Probit (FDE)",
        source_series=(sp.series_id,),
    )


ANALYTICS_SPECS: tuple[IndicatorSpec, ...] = (
    # --- Fixed Income: Volatility, Curvature, Forward Inflation, Long Credit, Euro Sovereign, Repo ---
    IndicatorSpec(
        id="move_index",
        name="ICE BofA MOVE Index (Vol. Obligataire)",
        tab="markets",
        subtab="fixed_income",
        category="Volatilité Taux",
        series_id="YAHOO_MOVE",
        currency="USD",
        unit="pts",
        format_kind="number",
        default_period="5Y",
        definition="Indice de volatilité implicite à 1 mois des options sur les Treasuries américains (2Y, 5Y, 10Y, 30Y) — le « VIX du marché obligataire ».",
        interpretation="Sous 75 : taux calmes ; 75–110 : nervosité modérée ; > 120 : fort stress de taux et de liquidité obligataire.",
        keywords=("move", "volatilite", "obligations", "taux", "stress", "bond"),
    ),
    IndicatorSpec(
        id="us_butterfly_2s5s10s",
        name="Courbure US Butterfly 2s5s10s",
        tab="markets",
        subtab="fixed_income",
        category="Courbure & Convexité",
        currency="USD",
        unit="pb",
        format_kind="signed_bps",
        y_suffix=" pb",
        custom=True,
        default_period="5Y",
        definition="Mesure de courbure (« convexité de la courbe ») : 2 × US 5Y − (US 2Y + US 10Y), exprimée en points de base.",
        interpretation="Hausse : le ventre (5Y) sous-performe (anticipation de durcissement) ; chute en zone négative : le 5Y anticipe un pivot accommodant avant la pente 10Y–2Y.",
        keywords=("butterfly", "courbure", "convexite", "2s5s10s", "courbe", "obligations"),
        builder=lambda s: _build_butterfly(s, "UST_NOMINAL_2Y", "UST_NOMINAL_5Y", "UST_NOMINAL_10Y"),
    ),
    IndicatorSpec(
        id="us_butterfly_2s10s30s",
        name="Courbure US Butterfly 2s10s30s",
        tab="markets",
        subtab="fixed_income",
        category="Courbure & Convexité",
        currency="USD",
        unit="pb",
        format_kind="signed_bps",
        y_suffix=" pb",
        custom=True,
        default_period="5Y",
        definition="Mesure de courbure longue : 2 × US 10Y − (US 2Y + US 30Y), en points de base.",
        interpretation="Évalue la cherté relative du 10 ans face à un barbell 2Y/30Y et reflète les tensions de prime de terme sur le 30 ans.",
        keywords=("butterfly", "courbure", "convexite", "2s10s30s", "30y", "obligations"),
        builder=lambda s: _build_butterfly(s, "UST_NOMINAL_2Y", "UST_NOMINAL_10Y", "UST_NOMINAL_30Y"),
    ),
    IndicatorSpec(
        id="ea_butterfly_2s5s10s",
        name="Courbure Zone Euro AAA Butterfly 2s5s10s",
        tab="markets",
        subtab="fixed_income",
        category="Courbure & Convexité",
        currency="EUR",
        unit="pb",
        format_kind="signed_bps",
        y_suffix=" pb",
        custom=True,
        default_period="5Y",
        definition="Courbure de la courbe souveraine BCE AAA : 2 × 5Y − (2Y + 10Y), en points de base.",
        interpretation="Indique la tension ou la détente relative du segment intermédiaire 5 ans en zone euro.",
        keywords=("butterfly", "courbure", "euro", "2s5s10s", "bce"),
        builder=lambda s: _build_butterfly(
            s,
            "ECB_YC_B_U2_EUR_4F_G_N_A_SV_C_YM_PY_2Y",
            "ECB_YC_B_U2_EUR_4F_G_N_A_SV_C_YM_PY_5Y",
            "ECB_YC_B_U2_EUR_4F_G_N_A_SV_C_YM_PY_10Y",
        ),
    ),
    IndicatorSpec(
        id="us_5y5y_forward_inf",
        name="US 5Y5Y Forward Inflation",
        tab="markets",
        subtab="fixed_income",
        category="Anticipations d'Inflation",
        series_id="FRED_PUBLIC_T5YIFR",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="10Y",
        definition="Inflation moyenne anticipée par le marché obligataire sur 5 ans, dans 5 ans (T5YIFR, Fed).",
        interpretation="Référence privilégiée de la Fed pour juger si les anticipations d'inflation long terme restent ancrées autour de 2,0–2,5 %.",
        keywords=("5y5y", "forward", "inflation", "breakeven", "fed"),
    ),
    IndicatorSpec(
        id="us_baa10y_spread",
        name="Spread Moody's BAA − US 10Y (Long Terme)",
        tab="markets",
        subtab="fixed_income",
        category="Crédit Corporate (Long Terme)",
        series_id="FRED_PUBLIC_BAA10Y",
        currency="USD",
        unit="pb",
        format_kind="bps",
        y_suffix=" pb",
        scale=100.0,
        default_period="20Y",
        definition="Spread historique (depuis 1986) des obligations corporate américaines notées Moody's BAA contre le Treasury 10 ans (pb).",
        interpretation="Offre 40 ans d'historique (incluant 2001, 2008, 2020) pour situer le niveau actuel du risque crédit corporate.",
        keywords=("baa", "credit", "spread", "moodys", "long terme"),
    ),
    IndicatorSpec(
        id="clevfed_real_risk_prem_10y",
        name="Prime de Risque Réelle US 10Y (Cleveland Fed)",
        tab="markets",
        subtab="fixed_income",
        category="Décomposition Taux",
        series_id="CLEVFED_REAL_RISK_PREMIUM_10Y",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="20Y",
        definition="Prime de terme réelle à 10 ans estimée par le modèle de la Fed de Cleveland (mensuel depuis 1982, %).",
        interpretation="Rémunération exigée par les investisseurs pour détenir de la duration longue au-delà de la trajectoire anticipée des taux courts réels.",
        keywords=("term premium", "prime de terme", "cleveland", "10y", "taux"),
    ),
    IndicatorSpec(
        id="spread_oat_bund_10y",
        name="Spread OAT − Bund 10Y (France vs Allemagne)",
        tab="markets",
        subtab="fixed_income",
        category="Spreads Souverains Europe",
        currency="EUR",
        unit="pb",
        format_kind="bps",
        y_suffix=" pb",
        custom=True,
        default_period="10Y",
        definition="Écart de rendement souverain 10 ans entre la France (OAT) et l'Allemagne (Bund), en points de base (données OCDE/FRED mensuelles).",
        interpretation="Baromètre central de la prime de risque fiscale et politique française en zone euro.",
        keywords=("oat", "bund", "france", "allemagne", "spread", "souverain"),
        builder=lambda s: _build_spread_custom(s, "FRED_PUBLIC_IRLTLT01FRM156N", "FRED_PUBLIC_IRLTLT01DEM156N"),
    ),
    IndicatorSpec(
        id="spread_btp_bund_10y",
        name="Spread BTP − Bund 10Y (Italie vs Allemagne)",
        tab="markets",
        subtab="fixed_income",
        category="Spreads Souverains Europe",
        currency="EUR",
        unit="pb",
        format_kind="bps",
        y_suffix=" pb",
        custom=True,
        default_period="10Y",
        definition="Écart de rendement souverain 10 ans entre l'Italie (BTP) et l'Allemagne (Bund), en points de base.",
        interpretation="Indicateur majeur de stress périphérique et de fragmentation financière en zone euro (> 200 pb = tension notable).",
        keywords=("btp", "bund", "italie", "spread", "fragmentation", "euro"),
        builder=lambda s: _build_spread_custom(s, "FRED_PUBLIC_IRLTLT01ITM156N", "FRED_PUBLIC_IRLTLT01DEM156N"),
    ),
    IndicatorSpec(
        id="sofr_effr_spread",
        name="Spread Repo SOFR − EFFR (Stress Plomberie USD)",
        tab="economics",
        subtab="monetary",
        category="Plomberie Monétaire",
        currency="USD",
        unit="pb",
        format_kind="signed_bps",
        y_suffix=" pb",
        custom=True,
        default_period="3Y",
        definition="Écart quotidien entre le taux repo garanti (SOFR) et le taux interbancaire Fed Funds (EFFR), en points de base.",
        interpretation="Des pics positifs marqués (> +10–20 pb) signalent des tensions sur le financement repo ou une raréfaction des réserves bancaires.",
        keywords=("sofr", "effr", "repo", "plomberie", "liquidite", "stress"),
        builder=lambda s: _build_spread_custom(s, "NYFED_SOFR", "NYFED_EFFR"),
    ),
    # --- Markets: Breadth, Cyclicals/Defensives, Equity-Bond Corr, VRP, NFCI, Commodities ---
    IndicatorSpec(
        id="equity_breadth_ew_world",
        name="Breadth / Concentration : MSCI World Equal-Weight / Cap-Weight",
        tab="markets",
        subtab="equities",
        category="Breadth & Concentration",
        currency="USD",
        unit="Base 100",
        format_kind="number",
        custom=True,
        default_period="5Y",
        definition="Ratio MSCI World Equal Weighted / MSCI World pondéré par capitalisation (Net TR, USD, rebasé à 100).",
        interpretation="Baisse prolongée : concentration extrême sur les méga-capitalisations ; hausse : élargissement sain de la participation du marché.",
        keywords=("breadth", "equal weight", "concentration", "mag7", "world", "actions"),
        builder=lambda s: _build_ratio_ind(s, "MSCI_WORLD_EQUAL_WEIGHTED_NET_USD", "MSCI_WORLD_NET_USD", rebase=True),
    ),
    IndicatorSpec(
        id="equity_us_vs_world_ex_us",
        name="Cycle Géographique : USA / Monde hors USA",
        tab="markets",
        subtab="equities",
        category="Cycles Géographiques",
        currency="USD",
        unit="Base 100",
        format_kind="number",
        custom=True,
        default_period="10Y",
        definition="Force relative du MSCI USA face au MSCI World ex-USA Net Total Return (USD, Base 100).",
        interpretation="Mesure les grands cycles pluriannuels de leadership entre actions américaines et marchés développés internationaux.",
        keywords=("usa", "ex-usa", "international", "rotation", "cycle", "equities"),
        builder=lambda s: _build_ratio_ind(s, "MSCI_USA_NET_USD", "MSCI_WORLD_EX_USA_NET_USD", rebase=True),
    ),
    IndicatorSpec(
        id="sp500_shareholder_yield",
        name="S&P 500 Total Shareholder Yield (Dividendes + Buybacks)",
        tab="markets",
        subtab="equities",
        category="Valorisation Actions",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        custom=True,
        default_period="20Y",
        definition="Rendement total retourné aux actionnaires du S&P 500 combinant dividendes et rachats d'actions nets (Damodaran, %).",
        interpretation="Reflète mieux la rémunération effective des actions américaines que le seul Dividend Yield.",
        keywords=("buybacks", "shareholder yield", "dividendes", "damodaran", "sp500"),
        builder=_build_shareholder_yield,
    ),
    IndicatorSpec(
        id="sp500_fed_model_spread",
        name="Fed Model : S&P 500 Earnings Yield − US 10Y",
        tab="markets",
        subtab="equities",
        category="Valorisation Actions",
        currency="USD",
        unit="pp",
        format_kind="signed_pp",
        y_suffix=" pp",
        custom=True,
        default_period="20Y",
        definition="Écart entre l'Earnings Yield (E/P) annuel du S&P 500 et le rendement souverain US 10 ans (points de pourcentage).",
        interpretation="Positif élevé : actions attractives face aux obligations ; proche de 0 ou négatif : les obligations concurrencent fortement la valorisation actions.",
        keywords=("fed model", "earnings yield", "10y", "valorisation", "erp"),
        builder=_build_fed_model,
    ),
    IndicatorSpec(
        id="buffett_indicator_us",
        name="Buffett Indicator US (Market Cap / PIB)",
        tab="markets",
        subtab="equities",
        category="Valorisation Structurelle",
        series_id="WB_USA_CM_MKT_LCAP_GD_ZS",
        currency="USD",
        unit="% PIB",
        format_kind="percent",
        y_suffix="%",
        default_period="MAX",
        definition="Capitalisation boursière des sociétés domestiques américaines rapportée au PIB (Banque Mondiale, %).",
        interpretation="Repère macro-valorisation de très long terme (attention à la hausse structurelle des marges et revenus internationaux).",
        keywords=("buffett", "market cap", "pib", "valorisation", "us"),
    ),
    IndicatorSpec(
        id="equity_cyclicals_defensives",
        name="Ratio Secteurs Cycliques / Défensifs (MSCI World)",
        tab="markets",
        subtab="sectors",
        category="Rotation Sectorielle",
        currency="USD",
        unit="Base 100",
        format_kind="number",
        custom=True,
        default_period="3Y",
        definition="Ratio équipondéré des secteurs cycliques (Tech, Cons. Disc., Industrials, Financials, Materials) sur les défensifs (Health Care, Staples, Utilities).",
        interpretation="Hausse : le marché actions anticipe une expansion économique ; baisse : positionnement défensif / crainte de ralentissement.",
        keywords=("cycliques", "defensifs", "secteurs", "rotation", "croissance"),
        builder=_build_cyclicals_defensives,
    ),
    IndicatorSpec(
        id="equity_bond_corr_63d",
        name="Corrélation Actions / Obligations US (63J)",
        tab="markets",
        subtab="risk",
        category="Régime de Diversification",
        currency="USD",
        unit="corr",
        format_kind="number",
        custom=True,
        default_period="10Y",
        definition="Corrélation glissante sur 63 séances entre les rendements quotidiens du MSCI USA et des US Treasuries 7–10 ans.",
        interpretation="Négative (< 0) : les obligations protègent les actions en cas de choc (régime 60/40 classique) ; positive (> 0) : régime inflationniste où la diversification s'érode.",
        keywords=("correlation", "actions", "obligations", "60/40", "diversification", "risque"),
        builder=_build_eq_bond_corr,
    ),
    IndicatorSpec(
        id="variance_risk_premium",
        name="Variance Risk Premium (VIX − Vol. Réalisée 21J)",
        tab="markets",
        subtab="risk",
        category="Volatilité Implicite",
        currency="USD",
        unit="pts",
        format_kind="number",
        y_suffix=" pts",
        custom=True,
        default_period="5Y",
        definition="Écart entre la volatilité implicite VIX (30J) et la volatilité réalisée 21 séances du MSCI USA (% annualisé).",
        interpretation="Positif (2–6 pts) : prime d'assurance normale ; négatif : choc réalisé dépassant le VIX ; > 8 pts : peur chèrement payée après stress.",
        keywords=("vrp", "variance risk premium", "vix", "volatilite", "options"),
        builder=_build_vrp,
    ),
    IndicatorSpec(
        id="nfci_chicago",
        name="Chicago Fed NFCI (Conditions Financières US)",
        tab="markets",
        subtab="risk",
        category="Conditions Financières",
        series_id="FRED_PUBLIC_NFCI",
        currency="USD",
        unit="idx",
        format_kind="number",
        default_period="10Y",
        definition="National Financial Conditions Index hebdomadaire de la Fed de Chicago agrégeant > 100 indicateurs monétaires, dette et actions (moyenne = 0).",
        interpretation="< 0 : conditions financières accommodantes/détendues ; > 0 : durcissement financier pesant sur la croissance future.",
        keywords=("nfci", "chicago", "conditions financieres", "stress", "risque"),
    ),
    IndicatorSpec(
        id="gvz_gold_vol",
        name="Cboe GVZ (Volatilité Implicite Or)",
        tab="markets",
        subtab="commodities",
        category="Volatilité Matières Premières",
        series_id="FRED_PUBLIC_GVZCLS",
        currency="USD",
        unit="pts",
        format_kind="number",
        default_period="5Y",
        definition="Volatilité implicite à 30 jours des options sur l'or (ETF GLD, Cboe).",
        interpretation="Mesure la nervosité du marché des métaux précieux lors des chocs de taux réels ou géopolitiques.",
        keywords=("gvz", "or", "gold", "volatilite", "commodities"),
    ),
    IndicatorSpec(
        id="ovx_oil_vol",
        name="Cboe OVX (Volatilité Implicite Pétrole)",
        tab="markets",
        subtab="commodities",
        category="Volatilité Matières Premières",
        series_id="FRED_PUBLIC_OVXCLS",
        currency="USD",
        unit="pts",
        format_kind="number",
        default_period="5Y",
        definition="Volatilité implicite à 30 jours des options sur le pétrole brut (USO, Cboe).",
        interpretation="Reflète les primes de risque géopolitiques et les chocs offre/demande sur l'énergie.",
        keywords=("ovx", "oil", "petrole", "volatilite", "commodities"),
    ),
    IndicatorSpec(
        id="ratio_copper_gold_daily",
        name="Ratio Cuivre / Or Quotidien (×1000)",
        tab="markets",
        subtab="commodities",
        category="Ratios Intermarchés",
        currency="USD",
        unit="ratio",
        format_kind="number",
        custom=True,
        default_period="5Y",
        definition="Ratio quotidien futures Cuivre (COMEX USD/lb) sur Or Spot (USD/oz), rebasé à 100.",
        interpretation="Suivi quotidiennement face au rendement US 10Y (signal Gundlach) : reflète la croissance industrielle face au refuge.",
        keywords=("cuivre", "or", "copper", "gold", "quotidien", "gundlach"),
        builder=lambda s: _build_ratio_ind(s, "YAHOO_HG_F", "GOLDPRICE_GOLD_USD", rebase=True),
    ),
    IndicatorSpec(
        id="ratio_gold_oil",
        name="Ratio Or / Pétrole Brent (Barils par Once)",
        tab="markets",
        subtab="commodities",
        category="Ratios Intermarchés",
        currency="USD",
        unit="bbl/oz",
        format_kind="number",
        custom=True,
        default_period="10Y",
        definition="Nombre de barils de pétrole Brent nécessaires pour acheter une once d'or.",
        interpretation="Un ratio très élevé (> 30–35) reflète souvent un pétrole bon marché par rapport aux actifs refuges ou une crainte de ralentissement.",
        keywords=("or", "petrole", "brent", "gold", "oil", "ratio"),
        builder=lambda s: _build_ratio_ind(s, "GOLDPRICE_GOLD_USD", "FRED_PUBLIC_DCOILBRENTEU", rebase=False),
    ),
    # --- Macro: Growth, Inflation, Employment, Monetary, Debt, Cycles ---
    IndicatorSpec(
        id="us_cfnai",
        name="Chicago Fed National Activity Index (CFNAI)",
        tab="economics",
        subtab="growth",
        category="Croissance · Composite",
        series_id="FRED_PUBLIC_CFNAI",
        currency="USD",
        unit="idx",
        format_kind="number",
        default_period="10Y",
        definition="Indice mensuel synthétisant 85 indicateurs d'activité américaine (production, emploi, consommation, logement). Moyenne = 0.",
        interpretation="> 0 : croissance supérieure à la tendance ; moyenne 3M < −0,70 : signal historique fort de récession US.",
        keywords=("cfnai", "chicago", "activite", "croissance", "recession"),
    ),
    IndicatorSpec(
        id="us_initial_claims",
        name="Demandes Hebdo. Chômage US (Initial Claims, k)",
        tab="economics",
        subtab="employment",
        category="Emploi · Haute Fréquence",
        series_id="FRED_PUBLIC_ICSA",
        currency="USD",
        unit="k",
        format_kind="number",
        y_suffix="k",
        scale=1e-3,
        default_period="5Y",
        definition="Nouvelles inscriptions hebdomadaires à l'assurance chômage américaine (en milliers, DOL/FRED).",
        interpretation="Indicateur le plus réactif du marché du travail : une hausse durable au-dessus de 260–300k signale un retournement.",
        keywords=("claims", "icsa", "chomage", "hebdomadaire", "emploi"),
    ),
    IndicatorSpec(
        id="us_jolts_openings",
        name="JOLTS Postes Vacants US (Millions)",
        tab="economics",
        subtab="employment",
        category="Emploi · Tension",
        series_id="FRED_PUBLIC_JTSJOL",
        currency="USD",
        unit="M",
        format_kind="number",
        y_suffix=" M",
        scale=1e-3,
        default_period="10Y",
        definition="Nombre mensuel d'offres d'emploi ouvertes aux États-Unis (BLS JOLTS, millions).",
        interpretation="Croisé avec le taux de chômage (Courbe de Beveridge), permet de distinguer un atterrissage en douceur d'une destruction d'emplois.",
        keywords=("jolts", "beveridge", "postes", "emploi", "openings"),
    ),
    IndicatorSpec(
        id="us_jolts_quits",
        name="JOLTS Taux de Démissions US (Quits Rate)",
        tab="economics",
        subtab="employment",
        category="Emploi · Salaires",
        series_id="FRED_PUBLIC_JTSQUR",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="10Y",
        definition="Pourcentage mensuel de salariés quittant volontairement leur emploi aux États-Unis (BLS JOLTS).",
        interpretation="Meilleur indicateur avancé (6–9 mois) de la pression salariale et de la confiance des travailleurs.",
        keywords=("quits", "demissions", "jolts", "salaires", "emploi"),
    ),
    IndicatorSpec(
        id="us_real_wages_yoy",
        name="Salaires Réels Horaires US (YoY − CPI)",
        tab="economics",
        subtab="employment",
        category="Emploi · Pouvoir d'Achat",
        currency="USD",
        unit="pp",
        format_kind="signed_pp",
        y_suffix=" pp",
        custom=True,
        default_period="10Y",
        definition="Croissance annuelle du salaire horaire moyen privé US (CES0500000003) moins l'inflation US CPI YoY.",
        interpretation="Positif : gains de pouvoir d'achat soutenant la consommation ; négatif : érosion du revenu réel des ménages.",
        keywords=("salaires", "wages", "pouvoir d'achat", "reel", "emploi"),
        builder=_build_real_wages,
    ),
    IndicatorSpec(
        id="ea_sahm",
        name="Indicateur de Sahm Zone Euro",
        tab="economics",
        subtab="employment",
        category="Indicateur Maison · Emploi",
        currency="EUR",
        unit="pp",
        format_kind="signed_pp",
        y_suffix=" pp",
        custom=True,
        default_period="10Y",
        definition="Application de la règle de Sahm au taux de chômage mensuel Zone Euro (moy. 3M moins plus bas 12M, en pp).",
        interpretation="Détecte précocement un retournement haussier du chômage européen (zone de vigilance dès +0,35/+0,50 pp).",
        keywords=("sahm", "euro", "chomage", "recession", "emploi"),
        builder=_build_ea_sahm,
    ),
    IndicatorSpec(
        id="ea_hicp_services_yoy",
        name="Inflation Services Zone Euro (HICP YoY)",
        tab="economics",
        subtab="inflation",
        category="Inflation · Sticky vs Flexible",
        series_id="EUROSTAT_HICP_SERVICES_YOY_EA",
        currency="EUR",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="10Y",
        definition="Variation annuelle (%) des prix des services en zone euro (Eurostat HICP).",
        interpretation="Composante la plus inerte (« sticky ») et la plus liée aux salaires, surveillée en priorité par la BCE.",
        keywords=("services", "sticky", "hicp", "inflation", "euro"),
    ),
    IndicatorSpec(
        id="us_ppi_yoy",
        name="US Prix à la Production PPI (YoY)",
        tab="economics",
        subtab="inflation",
        category="Inflation · Pipeline",
        series_id="FRED_PUBLIC_PPIACO",
        currency="USD",
        unit="%",
        format_kind="signed_percent",
        y_suffix="%",
        transform="yoy_monthly",
        default_period="10Y",
        definition="Variation annuelle (%) de l'indice des prix à la production américain (toutes marchandises, BLS).",
        interpretation="Indicateur amont des pressions sur les coûts des entreprises qui se transmettent avec décalage au CPI.",
        keywords=("ppi", "producteurs", "pipeline", "inflation", "us"),
    ),
    IndicatorSpec(
        id="us_net_fed_liquidity",
        name="Liquidité Nette Fed (WALCL − TGA − ON RRP)",
        tab="economics",
        subtab="monetary",
        category="Indicateur Maison · Liquidité",
        currency="USD",
        unit="T$",
        format_kind="number",
        y_suffix=" T$",
        custom=True,
        default_period="5Y",
        definition="Liquidité dollar nette disponible pour le système financier : Actifs Fed (WALCL) moins Compte Trésor (TGA) moins Reverse Repo (ON RRP), en trillions USD.",
        interpretation="Mesure les injections/retraits effectifs de réserves dans le marché, bien plus fidèlement que la seule taille brute du bilan Fed.",
        keywords=("net liquidity", "fed", "walcl", "tga", "rrp", "liquidite"),
        builder=_build_net_fed_liq,
    ),
    IndicatorSpec(
        id="g3_central_bank_liquidity",
        name="Liquidité Globale G3 (Fed + BCE + BoJ, T$)",
        tab="economics",
        subtab="monetary",
        category="Indicateur Maison · Liquidité",
        currency="USD",
        unit="T$",
        format_kind="number",
        y_suffix=" T$",
        custom=True,
        default_period="10Y",
        definition="Somme des bilans des 3 grandes banques centrales (Fed, BCE et Banque du Japon) convertie en trillions de dollars américains.",
        interpretation="Capte l'impulsion globale de liquidité mondiale, incluant les effets de change EUR/USD et USD/JPY.",
        keywords=("g3", "liquidite", "fed", "bce", "boj", "bilan"),
        builder=_build_g3_liq,
    ),
    IndicatorSpec(
        id="us_sloos_tightening",
        name="Fed SLOOS — Durcissement Crédit Entreprises (%)",
        tab="economics",
        subtab="monetary",
        category="Cycle du Crédit",
        series_id="FRED_PUBLIC_DRTSCILM",
        currency="USD",
        unit="%",
        format_kind="signed_percent",
        y_suffix="%",
        default_period="20Y",
        definition="Pourcentage net de banques américaines durcissant leurs critères d'octroi de prêts C&I aux grandes et moyennes entreprises (enquête trimestrielle Fed SLOOS).",
        interpretation="> +20 % : resserrement bancaire marqué qui précède typiquement de 2 à 3 trimestres la hausse des défauts et spreads High Yield.",
        keywords=("sloos", "credit", "banques", "durcissement", "tightening"),
    ),
    IndicatorSpec(
        id="us_cc_delinquency",
        name="Taux d'Impayés Cartes de Crédit US (%)",
        tab="economics",
        subtab="monetary",
        category="Cycle du Crédit",
        series_id="FRED_PUBLIC_DRCCLACBS",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="20Y",
        definition="Pourcentage d'encours de cartes de crédit en retard de paiement dans les banques commerciales américaines (Fed).",
        interpretation="Baromètre direct de la fragilité financière des ménages américains.",
        keywords=("delinquency", "cartes", "credit", "menages", "defauts"),
    ),
    IndicatorSpec(
        id="us_r_minus_g",
        name="Dynamique de Dette US (r − g : US 10Y − PIB Nominal YoY)",
        tab="economics",
        subtab="debt",
        category="Soutenabilité Fiscale",
        currency="USD",
        unit="pp",
        format_kind="signed_pp",
        y_suffix=" pp",
        custom=True,
        default_period="20Y",
        definition="Écart entre le taux souverain US 10 ans (r) et la croissance nominale du PIB estimée (PIB réel YoY + CPI YoY, g).",
        interpretation="r > g (> 0) : effet boule de neige où la charge d'intérêts fait croître le ratio dette/PIB ; r < g : la croissance nominale dilue mécaniquement la dette.",
        keywords=("r-g", "soutenabilite", "dette", "fiscal", "pib", "taux"),
        builder=_build_r_minus_g,
    ),
    IndicatorSpec(
        id="bis_credit_gap_us",
        name="BIS Credit-to-GDP Gap US (Écart à la Tendance)",
        tab="economics",
        subtab="debt",
        category="Cycle Financier (BRI)",
        currency="USD",
        unit="pp",
        format_kind="signed_pp",
        y_suffix=" pp",
        custom=True,
        default_period="MAX",
        definition="Écart (en points de PIB) du crédit privé non-financier américain à sa tendance de long terme via filtre HP unilatéral causal (méthodologie BRI, λ = 400 000).",
        interpretation="Seuil d'alerte officiel BRI : > +10 pp signale un excès de levier privé et un risque élevé de tension bancaire.",
        keywords=("bis", "credit gap", "levier", "dette", "privee", "cycle"),
        builder=lambda s: _build_bis_credit_gap(s, "BIS_CREDIT_PRIVATE_GDP_US", "USD"),
    ),
    IndicatorSpec(
        id="nyfed_recession_prob",
        name="Probabilité de Récession US 12M (Modèle Probit NY Fed)",
        tab="economics",
        subtab="cycles",
        category="Indicateur Maison · Cycles",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        custom=True,
        default_period="MAX",
        definition="Probabilité de récession à horizon 12 mois estimée par la formule Probit Estrella–Mishkin / Fed de New York à partir de la pente mensuelle US 10Y–3M.",
        interpretation="Au-delà de 30–40 %, l'inversion de courbe a historiquement précédé la majorité des récessions américaines depuis 1960.",
        keywords=("probit", "nyfed", "recession", "probabilite", "10y-3m", "cycle"),
        builder=_build_nyfed_probit,
    ),
    # --- Lot 4 Institutional Specs ---
    IndicatorSpec(
        id="nyfed_acm_tp_10y",
        name="NY Fed ACM Term Premium 10Y",
        tab="markets",
        subtab="fixed_income",
        category="Décomposition Taux",
        series_id="NYFED_ACM_TP_10Y",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="20Y",
        definition="Prime de terme à 10 ans estimée quotidiennement par le modèle Adrian–Crump–Moench de la Fed de New York (depuis 1961, %).",
        interpretation="Référence mondiale : distingue une hausse de taux due à la croissance/Fed d'une hausse due à la prime de risque budgétaire ou d'offre obligataire.",
        keywords=("acm", "term premium", "prime de terme", "nyfed", "10y", "obligations"),
    ),
    IndicatorSpec(
        id="us_ccc_oas",
        name="US High Yield CCC & Below OAS",
        tab="markets",
        subtab="fixed_income",
        category="Crédit High Yield",
        series_id="FRED_PUBLIC_BAMLH0A3HYC",
        currency="USD",
        unit="pb",
        format_kind="bps",
        y_suffix=" pb",
        scale=100.0,
        default_period="5Y",
        definition="Option-Adjusted Spread du segment le plus risqué du High Yield américain (noté CCC et inférieur, pb).",
        interpretation="Canari du cycle de défaut : s'écarte brutalement dès que le refinancement des entreprises fragiles se tend.",
        keywords=("ccc", "hy", "high yield", "credit", "defaut", "oas"),
    ),
    IndicatorSpec(
        id="ea_hy_oas",
        name="Euro High Yield OAS (ICE BofA)",
        tab="markets",
        subtab="fixed_income",
        category="Crédit Zone Euro",
        series_id="FRED_PUBLIC_BAMLHE00EHYIOAS",
        currency="EUR",
        unit="pb",
        format_kind="bps",
        y_suffix=" pb",
        scale=100.0,
        default_period="5Y",
        definition="Option-Adjusted Spread des obligations High Yield libellées en euros (ICE BofA, pb).",
        interpretation="Baromètre du risque de crédit corporate en zone euro.",
        keywords=("euro", "hy", "high yield", "credit", "oas"),
    ),
    IndicatorSpec(
        id="shiller_cape",
        name="Shiller CAPE (P/E Cyclique 10 Ans S&P 500)",
        tab="markets",
        subtab="equities",
        category="Valorisation Actions",
        series_id="SHILLER_CAPE",
        currency="USD",
        unit="x",
        format_kind="multiple",
        y_suffix="x",
        default_period="MAX",
        definition="Ratio cours / moyenne des bénéfices réels sur 10 ans du S&P 500 (Robert Shiller, mensuel depuis 1881).",
        interpretation="Lisse le cycle des profits ; historiquement corrélé aux rendements réels attendus sur les 10 années suivantes (médiane historique ~16x).",
        keywords=("shiller", "cape", "pe", "valorisation", "sp500", "cycle"),
    ),
    IndicatorSpec(
        id="shiller_ecy",
        name="Shiller Excess CAPE Yield (ECY)",
        tab="markets",
        subtab="equities",
        category="Prime de Risque",
        series_id="SHILLER_ECY",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        scale=100.0,
        default_period="MAX",
        definition="Inverse du Shiller CAPE (1/CAPE) moins le taux réel US 10 ans (Robert Shiller, depuis 1881, %).",
        interpretation="Mesure la prime de rendement réelle cycliquement ajustée des actions US face aux obligations souveraines.",
        keywords=("shiller", "ecy", "excess cape yield", "prime de risque", "valorisation"),
    ),
    IndicatorSpec(
        id="cboe_skew",
        name="Cboe SKEW Index (Tail Risk Options)",
        tab="markets",
        subtab="risk",
        category="Volatilité Implicite",
        series_id="CBOE_SKEW",
        unit="pts",
        format_kind="number",
        default_period="5Y",
        definition="Indice Cboe mesurant le prix relatif des options Put très en dehors de la monnaie (OTM) sur le S&P 500 (depuis 1990).",
        interpretation="Base 100 = distribution normale ; > 140–150 traduit une forte demande de couverture contre un krach extrême (cygne noir).",
        keywords=("skew", "tail risk", "options", "cboe", "krach", "risque"),
    ),
    IndicatorSpec(
        id="vstoxx",
        name="EURO STOXX 50 Volatility (VSTOXX)",
        tab="markets",
        subtab="risk",
        category="Volatilité Implicite",
        series_id="STOXX_VSTOXX",
        currency="EUR",
        unit="pts",
        format_kind="number",
        default_period="5Y",
        definition="Volatilité implicite à 30 jours des options sur l'indice EURO STOXX 50 (équivalent européen du VIX, depuis 1999).",
        interpretation="Permet de comparer la nervosité européenne face au VIX américain (spread VSTOXX − VIX).",
        keywords=("vstoxx", "volatilite", "europe", "vix", "risque"),
    ),
    IndicatorSpec(
        id="gpr_index",
        name="Geopolitical Risk Index (Caldara–Iacoviello, Moy. 30J)",
        tab="markets",
        subtab="risk",
        category="Risque Géopolitique",
        series_id="GPR_DAILY_MA30",
        unit="idx",
        format_kind="number",
        default_period="10Y",
        definition="Indice de risque géopolitique basé sur l'analyse de presse internationale (moyenne 30 jours, base 1985–2019 = 100).",
        interpretation="Pics > 150–200 associés aux conflits majeurs, chocs énergétiques et primes de risque sur l'or et le pétrole.",
        keywords=("gpr", "geopolitique", "risque", "conflit", "stress"),
    ),
    IndicatorSpec(
        id="nyfed_gscpi",
        name="NY Fed Global Supply Chain Pressure (GSCPI)",
        tab="economics",
        subtab="inflation",
        category="Inflation · Offre & Logistique",
        series_id="NYFED_GSCPI",
        unit="σ",
        format_kind="number",
        y_suffix="σ",
        default_period="10Y",
        definition="Indice mensuel de pression sur les chaînes d'approvisionnement mondiales (Fed de New York, en écarts-types vs moyenne = 0).",
        interpretation="> +1σ : goulets d'étranglement logistiques alimentant l'inflation des biens ; < 0 : détente de l'offre.",
        keywords=("gscpi", "supply chain", "logistique", "inflation", "nyfed"),
    ),
    IndicatorSpec(
        id="us_output_gap",
        name="Output Gap US (PIB Réel vs Potentiel CBO)",
        tab="economics",
        subtab="growth",
        category="Croissance · Cycle",
        currency="USD",
        unit="%",
        format_kind="signed_percent",
        y_suffix="%",
        custom=True,
        default_period="20Y",
        definition="Écart en % entre le PIB réel américain (GDPC1) et le PIB potentiel estimé par le Congressional Budget Office (GDPPOT).",
        interpretation="Positif : économie en surchauffe au-dessus de sa capacité ; négatif : sous-utilisation des capacités / récession.",
        keywords=("output gap", "pib", "potentiel", "cbo", "croissance"),
        builder=_build_output_gap,
    ),
    IndicatorSpec(
        id="us_gdpnow",
        name="Atlanta Fed GDPNow (Estimation Temps Réel)",
        tab="economics",
        subtab="growth",
        category="Croissance · Nowcast",
        series_id="FRED_PUBLIC_GDPNOW",
        currency="USD",
        unit="%",
        format_kind="signed_percent",
        y_suffix="%",
        default_period="5Y",
        definition="Estimation en temps réel de la croissance annualisée du PIB réel US pour le trimestre en cours (Fed d'Atlanta).",
        interpretation="Reflète immédiatement l'impact des dernières publications mensuelles avant la sortie officielle du PIB.",
        keywords=("gdpnow", "atlanta", "nowcast", "pib", "croissance"),
    ),
    IndicatorSpec(
        id="ea_esi",
        name="Zone Euro Economic Sentiment (ESI · Eurostat)",
        tab="economics",
        subtab="growth",
        category="Croissance · Sentiment Europe",
        series_id="EUROSTAT_ESI_EA21",
        currency="EUR",
        unit="idx",
        format_kind="number",
        default_period="10Y",
        definition="Indicateur composite mensuel de sentiment économique en zone euro (industrie, services, conso, retail, construction · moyenne = 100).",
        interpretation="> 100 : expansion au-dessus de la moyenne ; < 95 : ralentissement prononcé en zone euro.",
        keywords=("esi", "sentiment", "euro", "eurostat", "pmi", "croissance"),
    ),
    IndicatorSpec(
        id="us_sticky_cpi",
        name="Atlanta Fed Sticky Core CPI (YoY)",
        tab="economics",
        subtab="inflation",
        category="Inflation · Sticky vs Flexible",
        series_id="FRED_PUBLIC_CORESTICKM159SFRBATL",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="10Y",
        definition="Inflation annuelle des prix cœur à ajustement lent (« sticky ») calculée par la Fed d'Atlanta (depuis 1968, %).",
        interpretation="Meilleur reflet des anticipations d'inflation incorporées par les entreprises dans leurs grilles tarifaires.",
        keywords=("sticky", "cpi", "atlanta", "inflation", "core"),
    ),
    IndicatorSpec(
        id="us_median_cpi",
        name="Cleveland Fed Median CPI (% ann.)",
        tab="economics",
        subtab="inflation",
        category="Inflation · Tendances",
        series_id="FRED_PUBLIC_MEDCPIM158SFRBCLE",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="10Y",
        definition="Variation médiane pondérée des composantes du panier CPI américain (Fed de Cleveland, % annualisé).",
        interpretation="Élimine le bruit des chocs extrêmes isolés pour capter la tendance centrale de l'inflation.",
        keywords=("median", "cpi", "cleveland", "inflation"),
    ),
    IndicatorSpec(
        id="us_u6_rate",
        name="Taux de Sous-Emploi Large US (U-6)",
        tab="economics",
        subtab="employment",
        category="Emploi · US",
        series_id="FRED_PUBLIC_U6RATE",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="10Y",
        definition="Taux de chômage élargi incluant travailleurs découragés et temps partiel subi (BLS U-6, %).",
        interpretation="Capte la fragilité réelle du marché du travail souvent avant le taux officiel U-3.",
        keywords=("u6", "sous-emploi", "chomage", "emploi", "us"),
    ),
    IndicatorSpec(
        id="us_prime_epop",
        name="Taux d'Emploi Prime-Age 25–54 Ans US",
        tab="economics",
        subtab="employment",
        category="Emploi · US",
        series_id="FRED_PUBLIC_LNS12300060",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="20Y",
        definition="Pourcentage de la population américaine âgée de 25 à 54 ans effectivement en emploi (BLS).",
        interpretation="Indicateur favori des économistes car purgé du vieillissement démographique et des départs à la retraite.",
        keywords=("prime age", "epop", "emploi", "population", "us"),
    ),
    IndicatorSpec(
        id="us_taylor_rule",
        name="Règle de Taylor US (CBO NAIRU · Taux Théorique)",
        tab="economics",
        subtab="monetary",
        category="Indicateur Maison · Monétaire",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        custom=True,
        default_period="20Y",
        definition="Taux directeur théorique selon la règle de Taylor équilibrée (1999) : r* (0,5 %) + Core PCE + 0,5(Core PCE − 2 %) − 2(Chômage − NAIRU CBO).",
        interpretation="Si Fed Funds < Règle de Taylor : politique en retard / accommodante ; si Fed Funds > Taylor : politique restrictive.",
        keywords=("taylor", "rule", "fed", "taux", "monetaire", "nairu"),
        builder=_build_taylor_rule,
    ),
    IndicatorSpec(
        id="sofr_iorb_spread",
        name="Spread Repo SOFR − IORB (Plancher Réserves Fed)",
        tab="economics",
        subtab="monetary",
        category="Plomberie Monétaire",
        currency="USD",
        unit="pb",
        format_kind="signed_bps",
        y_suffix=" pb",
        custom=True,
        default_period="3Y",
        definition="Écart quotidien entre le taux repo SOFR et le taux de rémunération des réserves bancaires à la Fed (IORB), en pb.",
        interpretation="Passage durable au-dessus de 0 pb : signal de raréfaction des réserves bancaires (fin potentielle du QT).",
        keywords=("sofr", "iorb", "reserves", "repo", "qt", "liquidite"),
        builder=lambda s: _build_spread_custom(s, "NYFED_SOFR", "FRED_PUBLIC_IORB"),
    ),
    IndicatorSpec(
        id="us_fiscal_deficit_gdp",
        name="Déficit Budgétaire Fédéral US (% PIB)",
        tab="economics",
        subtab="debt",
        category="Dette & Finances Publiques",
        series_id="FRED_PUBLIC_FYFSGDA188S",
        currency="USD",
        unit="% PIB",
        format_kind="signed_percent",
        y_suffix="%",
        default_period="MAX",
        definition="Solde budgétaire fédéral américain en pourcentage du PIB (OMB/FRED, depuis 1929).",
        interpretation="Un déficit structurel > 5–6 % du PIB en plein emploi exerce une pression durable sur les émissions de Treasuries.",
        keywords=("deficit", "fiscal", "budget", "us", "dette"),
    ),
    IndicatorSpec(
        id="us_interest_to_receipts",
        name="Charge d'Intérêts Fédérale US / Recettes Fiscales (%)",
        tab="economics",
        subtab="debt",
        category="Soutenabilité Fiscale",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        custom=True,
        default_period="MAX",
        definition="Part des recettes fiscales fédérales américaines absorbée par le seul paiement des intérêts de la dette (BEA/FRED, depuis 1947).",
        interpretation="Au-delà de 15–20 %, la contrainte budgétaire devient critique et réduit les marges de manœuvre fiscales.",
        keywords=("interets", "recettes", "fiscal", "dette", "soutenabilite", "us"),
        builder=_build_interest_to_receipts,
    ),
    IndicatorSpec(
        id="ea_gov_debt_gdp",
        name="Dette Publique Zone Euro (% PIB · Eurostat)",
        tab="economics",
        subtab="debt",
        category="Dette & Finances Publiques",
        series_id="EUROSTAT_GOV_DEBT_GDP_EA21",
        currency="EUR",
        unit="% PIB",
        format_kind="percent",
        y_suffix="%",
        default_period="MAX",
        definition="Dette publique consolidée des administrations publiques de la zone euro en % du PIB (Eurostat trimestriel).",
        interpretation="Référence de Maastricht (seuil théorique 60 % du PIB).",
        keywords=("dette", "publique", "euro", "eurostat", "maastricht"),
    ),
    IndicatorSpec(
        id="fr_gov_debt_gdp",
        name="Dette Publique France (% PIB · Eurostat)",
        tab="economics",
        subtab="debt",
        category="Dette & Finances Publiques",
        series_id="EUROSTAT_GOV_DEBT_GDP_FR",
        currency="EUR",
        unit="% PIB",
        format_kind="percent",
        y_suffix="%",
        default_period="MAX",
        definition="Dette publique française au sens de Maastricht en % du PIB (Eurostat trimestriel).",
        interpretation="Moteur structurel du spread souverain OAT − Bund 10 ans.",
        keywords=("dette", "france", "oat", "eurostat", "fiscal"),
    ),
    IndicatorSpec(
        id="rec_prob_chauvet",
        name="Probabilité Lissée de Récession US (Chauvet–Piger)",
        tab="economics",
        subtab="cycles",
        category="Cycles · Récession",
        series_id="FRED_PUBLIC_RECPROUSM156N",
        currency="USD",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="MAX",
        definition="Probabilité mensuelle de récession estimée par modèle Markov-Switching sur 4 indicateurs coïncidents (Chauvet–Piger / FRED, depuis 1967).",
        interpretation="> 20 % = alerte coïncidente forte ; complément idéal au Probit NY Fed (avancé sur courbe des taux).",
        keywords=("chauvet", "piger", "recession", "probabilite", "cycle"),
    ),
    IndicatorSpec(
        id="aqr_bab_usa",
        name="AQR Betting Against Beta (BAB · USA)",
        tab="markets",
        subtab="factors",
        category="Primes Factorielles (AQR)",
        currency="USD",
        unit="Base 100",
        format_kind="number",
        default_period="20Y",
        definition="Richesse cumulée (Base 100) du facteur long/short Betting Against Beta d'AQR (actions faible bêta vs fort bêta, mensuel depuis 1930).",
        interpretation="Capte la prime d'aversion au levier (Low-Beta / Low-Vol) indépendamment du marché.",
        keywords=("aqr", "bab", "beta", "low vol", "factor"),
        builder=lambda s: _build_aqr_cum(s, "AQR_BAB_USA"),
    ),
    IndicatorSpec(
        id="aqr_qmj_usa",
        name="AQR Quality Minus Junk (QMJ · USA)",
        tab="markets",
        subtab="factors",
        category="Primes Factorielles (AQR)",
        currency="USD",
        unit="Base 100",
        format_kind="number",
        default_period="20Y",
        definition="Richesse cumulée (Base 100) du facteur long/short Quality Minus Junk d'AQR (profitabilité, croissance, sécurité · mensuel depuis 1957).",
        interpretation="Isole la prime pure des entreprises de haute qualité face aux titres spéculatifs.",
        keywords=("aqr", "qmj", "quality", "junk", "factor"),
        builder=lambda s: _build_aqr_cum(s, "AQR_QMJ_USA"),
    ),
    IndicatorSpec(
        id="bund_10y",
        name="Allemagne Bund 10Y (Bundesbank · Quotidien)",
        tab="markets",
        subtab="fixed_income",
        category="Taux Souverains",
        series_id="BBK_BUND_10Y",
        currency="EUR",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="5Y",
        definition="Rendement quotidien souverain allemand à 10 ans publié par la Bundesbank (depuis 1997, %).",
        interpretation="Taux sans risque de référence quotidien de la zone euro.",
        keywords=("bund", "allemagne", "10y", "taux", "euro", "obligations"),
    ),
    IndicatorSpec(
        id="gilt_10y",
        name="Royaume-Uni Gilt 10Y (BoE · Quotidien)",
        tab="markets",
        subtab="fixed_income",
        category="Taux Souverains",
        series_id="BOE_GILT_10Y_PAR",
        currency="GBP",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="5Y",
        definition="Rendement par yield quotidien des obligations souveraines britanniques à 10 ans (Bank of England, %).",
        interpretation="Reflète la politique de la BoE et la prime fiscale britannique.",
        keywords=("gilt", "uk", "royaume-uni", "10y", "taux", "gbp"),
    ),
    IndicatorSpec(
        id="jgb_10y",
        name="Japon JGB 10Y (MoF · Quotidien)",
        tab="markets",
        subtab="fixed_income",
        category="Taux Souverains",
        series_id="JGB_10Y",
        currency="JPY",
        unit="%",
        format_kind="percent",
        y_suffix="%",
        default_period="5Y",
        definition="Rendement quotidien des obligations souveraines japonaises à 10 ans (Ministère des Finances du Japon, %).",
        interpretation="Ancre historique du carry trade mondial et baromètre de la normalisation de la BoJ.",
        keywords=("jgb", "japon", "10y", "taux", "yen", "boj"),
    ),
    IndicatorSpec(
        id="us_jgb_10y_diff",
        name="Différentiel US 10Y − Japon JGB 10Y (Quotidien)",
        tab="markets",
        subtab="currencies",
        category="Spreads Internationaux",
        currency="USD/JPY",
        unit="pb",
        format_kind="signed_bps",
        y_suffix=" pb",
        custom=True,
        default_period="5Y",
        definition="Écart quotidien de rendement souverain 10 ans entre États-Unis et Japon (pb).",
        interpretation="Moteur principal du taux de change USD/JPY et des flux de carry trade en yen.",
        keywords=("us", "jgb", "japon", "usdjpy", "yen", "spread", "carry"),
        builder=lambda s: _build_spread_custom(s, "UST_NOMINAL_10Y", "JGB_10Y"),
    ),
    IndicatorSpec(
        id="us_epu_ma30",
        name="US Economic Policy Uncertainty (EPU · Moy. 30J)",
        tab="markets",
        subtab="risk",
        category="Risque Politique & Macro",
        series_id="FRED_PUBLIC_USEPUINDXD",
        currency="USD",
        unit="idx",
        format_kind="number",
        default_period="10Y",
        definition="Indice quotidien d'incertitude de politique économique américaine (Baker, Bloom & Davis, depuis 1985).",
        interpretation="Des pics prolongés pèsent sur l'investissement des entreprises et les valorisations actions.",
        keywords=("epu", "incertitude", "politique", "risque", "macro"),
    ),
    IndicatorSpec(
        id="bis_real_housing_us",
        name="Prix Immobiliers Réels US (BRI · depuis 1970)",
        tab="economics",
        subtab="debt",
        category="Cycle Immobilier (BRI)",
        series_id="BIS_RPP_REAL_US",
        currency="USD",
        unit="idx",
        format_kind="number",
        default_period="MAX",
        definition="Indice trimestriel des prix immobiliers résidentiels américains corrigés de l'inflation (BRI, base 2010 = 100).",
        interpretation="Mesure les cycles immobiliers réels de très long terme (bulles, désendettement, accessibilité).",
        keywords=("immobilier", "housing", "rpp", "bis", "reel", "cycle"),
    ),
)
