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
)
