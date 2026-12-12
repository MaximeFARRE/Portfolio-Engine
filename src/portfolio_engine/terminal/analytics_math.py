"""Pure quantitative financial and macro analytics for the Terminal module.

All functions are deterministic, strictly causal where time-series signals are computed,
and free of side effects or data-access coupling so they can be independently unit tested.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.sparse.linalg import spsolve
from scipy.special import ndtr


# ---------------------------------------------------------------------------
# Fixed Income: Bond Pricing, Duration, Convexity, Bootstrapping & Roll-Down
# ---------------------------------------------------------------------------


def par_bond_price(
    coupon_pct: float,
    yield_pct: float,
    maturity_years: float,
    *,
    freq: int = 2,
) -> float:
    """Clean price (per 100 face) of a fixed-rate bond with coupon_pct at yield_pct."""
    if maturity_years <= 0:
        return 100.0
    n_periods = max(1, int(round(maturity_years * freq)))
    c = (coupon_pct / 100.0) / freq * 100.0
    r = (yield_pct / 100.0) / freq
    if abs(r) < 1e-12:
        return c * n_periods + 100.0
    times = np.arange(1, n_periods + 1, dtype=float)
    disc = (1.0 + r) ** (-times)
    return float(np.sum(c * disc) + 100.0 * disc[-1])


def par_bond_price_change(
    yield_pct: float,
    maturity_years: float,
    delta_y_bps: float,
    *,
    freq: int = 2,
) -> float:
    """Exact percentage price change of a par bond (coupon = yield) under a yield shock (bps)."""
    new_y = yield_pct + delta_y_bps / 100.0
    p_new = par_bond_price(yield_pct, new_y, maturity_years, freq=freq)
    return (p_new / 100.0 - 1.0) * 100.0


def par_bond_metrics(
    yield_pct: float,
    maturity_years: float,
    *,
    freq: int = 2,
) -> dict[str, float]:
    """Analytical Macaulay duration, modified duration, convexity (yr^2), DV01 & breakeven cushion.

    Computed exactly from discounted cash flows of a par bond (coupon = yield, face = 100).
    """
    n_periods = max(1, int(round(maturity_years * freq)))
    c = (yield_pct / 100.0) / freq * 100.0
    r = (yield_pct / 100.0) / freq
    k = np.arange(1, n_periods + 1, dtype=float)
    cf = np.full(n_periods, c, dtype=float)
    cf[-1] += 100.0

    disc = (1.0 + r) ** (-k)
    pv = cf * disc
    price = float(np.sum(pv))
    if price <= 0:
        return {
            "macaulay_duration": 0.0,
            "modified_duration": 0.0,
            "convexity": 0.0,
            "dv01": 0.0,
            "breakeven_bps": 0.0,
            "gain_down_100": 0.0,
            "loss_up_100": 0.0,
            "convexity_asymmetry_100": 0.0,
        }

    mac_dur = float(np.sum((k / freq) * pv) / price)
    mod_dur = mac_dur / (1.0 + r)
    # Standard bond convexity in years^2: (1 / (P * (1+r)^2 * freq^2)) * sum(k*(k+1)*PV_k)
    convexity = float(np.sum(k * (k + 1.0) * pv) / (price * ((1.0 + r) ** 2) * (freq**2)))
    # DV01 per 100 face = price change for 1 bp = mod_dur * P * 1e-4
    dv01 = mod_dur * price * 1e-4
    # Breakeven yield cushion (bps) over 12M = annual yield (bps) / modified duration
    breakeven_bps = (yield_pct * 100.0) / mod_dur if mod_dur > 1e-9 else 0.0

    gain_down = par_bond_price_change(yield_pct, maturity_years, -100.0, freq=freq)
    loss_up = par_bond_price_change(yield_pct, maturity_years, 100.0, freq=freq)
    # Positive asymmetry = gain on -100 bps + loss on +100 bps (> 0 because of positive convexity)
    asymmetry = gain_down + loss_up

    return {
        "macaulay_duration": mac_dur,
        "modified_duration": mod_dur,
        "convexity": convexity,
        "dv01": dv01,
        "breakeven_bps": breakeven_bps,
        "gain_down_100": gain_down,
        "loss_up_100": loss_up,
        "convexity_asymmetry_100": asymmetry,
    }


def bond_convexity_profile(
    yield_pct: float,
    maturity_years: float,
    *,
    shocks_bps: tuple[int, ...] = (-200, -150, -100, -50, 0, 50, 100, 150, 200),
    freq: int = 2,
) -> tuple[list[tuple[str, float]], list[tuple[str, float]]]:
    """Return (exact_price_change_points, linear_duration_points) across parallel yield shocks."""
    m = par_bond_metrics(yield_pct, maturity_years, freq=freq)
    mod_dur = m["modified_duration"]
    exact_pts: list[tuple[str, float]] = []
    linear_pts: list[tuple[str, float]] = []
    for bps in shocks_bps:
        label = f"{bps:+d} pb" if bps != 0 else "0 pb"
        exact = par_bond_price_change(yield_pct, maturity_years, float(bps), freq=freq)
        linear = -mod_dur * (bps / 100.0)
        exact_pts.append((label, round(exact, 2)))
        linear_pts.append((label, round(linear, 2)))
    return exact_pts, linear_pts


def bootstrap_spot_from_par(
    tenors_years: list[float],
    par_yields_pct: list[float],
    *,
    freq: int = 2,
) -> list[float]:
    """Bootstrap continuous/annualized zero-coupon spot yields (%) from par yield points.

    Uses linear interpolation of par yields onto a semi-annual grid, then exact sequential
    bootstrapping, returning the spot rates at the original `tenors_years`.
    """
    if len(tenors_years) < 2 or len(tenors_years) != len(par_yields_pct):
        return list(par_yields_pct)

    order = np.argsort(tenors_years)
    t_sorted = np.array([tenors_years[i] for i in order], dtype=float)
    y_sorted = np.array([par_yields_pct[i] for i in order], dtype=float)

    max_t = float(t_sorted[-1])
    step = 1.0 / freq
    n_steps = max(1, int(math.ceil(max_t * freq)))
    grid_t = np.arange(1, n_steps + 1, dtype=float) * step
    grid_par = np.interp(grid_t, t_sorted, y_sorted) / 100.0

    df_grid = np.zeros(n_steps, dtype=float)
    spot_grid = np.zeros(n_steps, dtype=float)
    for idx in range(n_steps):
        t = grid_t[idx]
        c = grid_par[idx] / freq
        if idx == 0:
            df = 1.0 / (1.0 + c)
        else:
            coupon_pv = c * float(np.sum(df_grid[:idx]))
            denom = 1.0 + c
            df = max(1e-6, (1.0 - coupon_pv) / denom)
        df_grid[idx] = df
        # Annualized bond-equivalent (compounded at `freq`) zero rate
        spot_grid[idx] = freq * (df ** (-1.0 / (freq * t)) - 1.0) * 100.0

    # Interpolate back to requested tenors (short tenors < 1/freq equal par yield)
    out = []
    for t in tenors_years:
        if t <= step:
            out.append(float(np.interp(t, t_sorted, y_sorted)))
        else:
            out.append(float(np.interp(t, grid_t, spot_grid)))
    return out


def implied_forward_1y_curve(
    tenors_years: list[float],
    spot_yields_pct: list[float],
) -> list[tuple[float, float]]:
    """Compute implied 1-year forward rates f(T-1, T) (%) from a spot zero curve."""
    if len(tenors_years) < 2:
        return []
    order = np.argsort(tenors_years)
    t_arr = np.array([tenors_years[i] for i in order], dtype=float)
    s_arr = np.array([spot_yields_pct[i] for i in order], dtype=float)

    results: list[tuple[float, float]] = []
    for t in t_arr:
        if t < 1.0:
            continue
        if abs(t - 1.0) < 1e-6:
            results.append((float(t), float(np.interp(1.0, t_arr, s_arr))))
            continue
        s_t = float(np.interp(t, t_arr, s_arr)) / 100.0
        s_prev = float(np.interp(t - 1.0, t_arr, s_arr)) / 100.0
        # Discrete annual compounding: (1 + f) = (1 + s_t)^t / (1 + s_{t-1})^(t-1)
        fwd = (((1.0 + s_t) ** t) / ((1.0 + s_prev) ** (t - 1.0)) - 1.0) * 100.0
        if math.isfinite(fwd):
            results.append((float(t), fwd))
    return results


def carry_and_rolldown_12m(
    tenors_years: list[float],
    par_yields_pct: list[float],
    *,
    funding_rate_pct: float | None = None,
    freq: int = 2,
) -> list[dict[str, float]]:
    """Compute 12-month Carry, Roll-Down and Total Carry+Roll (%) for each tenor >= 2Y.

    - Gross Carry (%) = par yield at T (or excess over `funding_rate_pct` if supplied)
    - Roll-Down (%) = (y(T) - y(T-1)) * ModDur(T-1)
    - Total 12M (%) = Carry + Roll-Down
    """
    if len(tenors_years) < 2:
        return []
    order = np.argsort(tenors_years)
    t_arr = np.array([tenors_years[i] for i in order], dtype=float)
    y_arr = np.array([par_yields_pct[i] for i in order], dtype=float)

    rows: list[dict[str, float]] = []
    for t, y in zip(t_arr, y_arr):
        if t < 1.0:
            continue
        y_prev = float(np.interp(max(t_arr[0], t - 1.0), t_arr, y_arr))
        dur_rolled = par_bond_metrics(y_prev, max(0.25, t - 1.0), freq=freq)["modified_duration"]
        carry = float(y - funding_rate_pct) if funding_rate_pct is not None else float(y)
        rolldown = float((y - y_prev) * dur_rolled) if t >= 2.0 else 0.0
        rows.append(
            {
                "tenor_years": float(t),
                "yield_pct": float(y),
                "carry_pct": carry,
                "rolldown_pct": rolldown,
                "total_pct": carry + rolldown,
            }
        )
    return rows


def butterfly_spread(
    short: pd.Series,
    belly: pd.Series,
    long: pd.Series,
) -> pd.Series:
    """Curve curvature / butterfly spread in bps: (2 * belly - short - long) * 100."""
    df = pd.concat({"s": short.dropna(), "b": belly.dropna(), "l": long.dropna()}, axis=1, sort=True).dropna()
    if df.empty:
        return pd.Series(dtype=float)
    return ((2.0 * df["b"] - df["s"] - df["l"]) * 100.0).dropna()


def classify_curve_shift(d_short_bps: float, d_slope_bps: float) -> tuple[str, str, str]:
    """Classify yield curve shift from (Delta 2Y bps, Delta 10Y-2Y bps)."""
    if d_short_bps <= 0 and d_slope_bps >= 0:
        return (
            "bull_steepener",
            "Bull Steepener",
            "Baisse des taux courts plus rapide que les taux longs — régime typique de pivot accommodant / fin de cycle.",
        )
    if d_short_bps > 0 and d_slope_bps >= 0:
        return (
            "bear_steepener",
            "Bear Steepener",
            "Tension portée par les taux longs — reflète reflation, croissance ou hausse de la prime de terme budgétaire.",
        )
    if d_short_bps > 0 and d_slope_bps < 0:
        return (
            "bear_flattener",
            "Bear Flattener",
            "Hausse rapide des taux courts — traduit un durcissement monétaire actif des banques centrales.",
        )
    return (
        "bull_flattener",
        "Bull Flattener",
        "Détente portée par les taux longs — environnement désinflationniste ou recherche de refuge sur la duration.",
    )


# ---------------------------------------------------------------------------
# Markets: RRG, Breadth, Dispersion, Rolling Correlations, Factor Rate Beta, VRP, COT
# ---------------------------------------------------------------------------


def compute_rrg(
    assets_map: dict[str, pd.Series],
    benchmark: pd.Series,
    *,
    rs_window: int = 10,
    mom_window: int = 10,
    trail: int = 8,
) -> list[dict]:
    """Compute JdK-style weekly Relative Rotation Graph coordinates (RS-Ratio, RS-Momentum).

    Both axes are centered around 100:
    - Leading:   RS-Ratio >= 100 and RS-Momentum >= 100
    - Weakening: RS-Ratio >= 100 and RS-Momentum <  100
    - Lagging:   RS-Ratio <  100 and RS-Momentum <  100
    - Improving: RS-Ratio <  100 and RS-Momentum >= 100
    """
    bench_w = benchmark.dropna().resample("W-FRI").last().dropna()
    if len(bench_w) < rs_window + mom_window + trail + 5:
        return []

    out: list[dict] = []
    for key, ser in assets_map.items():
        s_w = ser.dropna().resample("W-FRI").last().dropna()
        df = pd.concat({"a": s_w, "b": bench_w}, axis=1, sort=True).dropna()
        df = df[(df["a"] > 0) & (df["b"] > 0)]
        if len(df) < rs_window + mom_window + trail + 5:
            continue

        rs = (df["a"] / df["b"]) * 100.0
        # Smoothed relative strength ratio standardized around 100
        rs_ma = rs.rolling(rs_window).mean()
        rs_std = rs.rolling(rs_window).std(ddof=0).replace(0.0, np.nan)
        rs_ratio_raw = 100.0 + ((rs - rs_ma) / rs_std)
        rs_ratio = rs_ratio_raw.rolling(rs_window).mean().dropna()

        # Rate of change of RS-Ratio standardized around 100
        roc = (rs_ratio / rs_ratio.shift(1) - 1.0) * 100.0
        roc_ma = roc.rolling(mom_window).mean()
        roc_std = roc.rolling(mom_window).std(ddof=0).replace(0.0, np.nan)
        rs_mom = (100.0 + ((roc - roc_ma) / roc_std)).rolling(4).mean().dropna()

        joined = pd.concat({"x": rs_ratio, "y": rs_mom}, axis=1, sort=True).dropna().tail(trail)
        if len(joined) < 2:
            continue

        cx = float(joined["x"].iloc[-1])
        cy = float(joined["y"].iloc[-1])
        if cx >= 100.0 and cy >= 100.0:
            quad = "leading"
        elif cx >= 100.0 and cy < 100.0:
            quad = "weakening"
        elif cx < 100.0 and cy < 100.0:
            quad = "lagging"
        else:
            quad = "improving"

        out.append(
            {
                "id": key,
                "current_x": round(cx, 2),
                "current_y": round(cy, 2),
                "quadrant": quad,
                "points": [
                    {"date": ts.date().isoformat(), "x": round(float(r["x"]), 2), "y": round(float(r["y"]), 2)}
                    for ts, r in joined.iterrows()
                ],
            }
        )
    return out


def rolling_correlation(a: pd.Series, b: pd.Series, *, window: int = 63) -> pd.Series:
    """Rolling Pearson correlation of daily percentage returns between two price series."""
    df = pd.concat({"a": a.dropna(), "b": b.dropna()}, axis=1, sort=True).dropna()
    rets = df.pct_change().dropna()
    if len(rets) < window:
        return pd.Series(dtype=float)
    return rets["a"].rolling(window).corr(rets["b"]).dropna()


def rolling_average_pairwise_correlation(series_map: dict[str, pd.Series], *, window: int = 63) -> pd.Series:
    """Average off-diagonal pairwise correlation across a basket of price series."""
    cleaned = {k: v.dropna() for k, v in series_map.items() if len(v.dropna()) > window + 5}
    if len(cleaned) < 3:
        return pd.Series(dtype=float)
    df = pd.concat(cleaned, axis=1, sort=True).ffill().dropna()
    rets = df.pct_change().dropna()
    if len(rets) < window:
        return pd.Series(dtype=float)
    # Sample weekly (every 5 trading days) for speed while preserving endpoints
    n_cols = rets.shape[1]
    triu_idx = np.triu_indices(n_cols, k=1)
    vals: list[tuple[pd.Timestamp, float]] = []
    positions = list(range(window - 1, len(rets), 5))
    if positions and positions[-1] != len(rets) - 1:
        positions.append(len(rets) - 1)
    arr = rets.to_numpy(dtype=float)
    idx = rets.index
    for pos in positions:
        sub = arr[pos - window + 1 : pos + 1]
        corr = np.corrcoef(sub, rowvar=False)
        off = corr[triu_idx]
        finite = off[np.isfinite(off)]
        if len(finite) > 0:
            vals.append((idx[pos], float(np.mean(finite))))
    if not vals:
        return pd.Series(dtype=float)
    return pd.Series([v for _, v in vals], index=pd.DatetimeIndex([d for d, _ in vals]))


def cross_sectional_dispersion(series_map: dict[str, pd.Series], *, window: int = 21) -> pd.Series:
    """Cross-sectional standard deviation (%) of `window`-day returns across assets."""
    cleaned = {k: v.dropna() for k, v in series_map.items() if len(v.dropna()) > window + 5}
    if len(cleaned) < 3:
        return pd.Series(dtype=float)
    df = pd.concat(cleaned, axis=1, sort=True).ffill().dropna()
    rolling_ret = ((df / df.shift(window)) - 1.0) * 100.0
    return rolling_ret.std(axis=1, ddof=1).dropna()


def rate_sensitivity_beta(
    asset: pd.Series,
    benchmark: pd.Series,
    yield_pct: pd.Series,
    *,
    window: int = 252,
) -> float | None:
    """Beta of daily excess return (asset - benchmark) to a +100 bps (+1.0 pp) rise in yield (%).

    Positive value means the style/sector outperforms when bond yields rise;
    negative value means rate-sensitive / long-duration behavior.
    """
    df = pd.concat(
        {"a": asset.dropna(), "b": benchmark.dropna(), "y": yield_pct.dropna()},
        axis=1,
        sort=True,
    ).dropna()
    if len(df) < 60:
        return None
    ex_ret = (df["a"].pct_change() - df["b"].pct_change()) * 100.0
    dy = df["y"].diff()  # in percentage points (1.0 = +100 bps)
    joined = pd.concat({"ex": ex_ret, "dy": dy}, axis=1).dropna().tail(window)
    if len(joined) < 40:
        return None
    var_dy = float(joined["dy"].var(ddof=1))
    if var_dy <= 1e-12:
        return None
    beta = float(joined["ex"].cov(joined["dy"]) / var_dy)
    return beta if math.isfinite(beta) else None


def variance_risk_premium(
    vix: pd.Series,
    equity_prices: pd.Series,
    *,
    window: int = 21,
) -> pd.Series:
    """Implied volatility (VIX) minus annualized `window`-day realized volatility (%)."""
    eq = equity_prices.dropna()
    rvol = eq.pct_change().rolling(window).std(ddof=1) * math.sqrt(252.0) * 100.0
    df = pd.concat({"vix": vix.dropna(), "rvol": rvol.dropna()}, axis=1, sort=True).dropna()
    if df.empty:
        return pd.Series(dtype=float)
    return (df["vix"] - df["rvol"]).dropna()


def cot_index(series: pd.Series, *, window: int = 156) -> pd.Series:
    """Normalized 0-100 COT Index over a rolling `window`-week min-max range (default 3 years)."""
    clean = series.dropna()
    if len(clean) < 20:
        return pd.Series(dtype=float)
    eff_win = min(window, len(clean))
    roll_min = clean.rolling(eff_win, min_periods=max(12, eff_win // 4)).min()
    roll_max = clean.rolling(eff_win, min_periods=max(12, eff_win // 4)).max()
    span = (roll_max - roll_min).replace(0.0, np.nan)
    return (((clean - roll_min) / span) * 100.0).clip(0.0, 100.0).dropna()


def breadth_above_sma(series_map: dict[str, pd.Series], *, window: int = 200) -> pd.Series:
    """Percentage (0-100%) of series trading above their `window`-day simple moving average."""
    flags: dict[str, pd.Series] = {}
    for key, ser in series_map.items():
        clean = ser.dropna()
        if len(clean) < window + 5:
            continue
        sma = clean.rolling(window).mean()
        flags[key] = (clean > sma).astype(float).where(sma.notna())
    if not flags:
        return pd.Series(dtype=float)
    df = pd.concat(flags, axis=1, sort=True).ffill()
    valid_count = df.notna().sum(axis=1)
    min_markets = max(3, len(flags) // 2)
    pct = (df.mean(axis=1) * 100.0).where(valid_count >= min_markets)
    return pct.dropna()


def drawdown_series(series: pd.Series) -> pd.Series:
    """Full historical underwater drawdown series (<= 0, in %)."""
    clean = series.dropna()
    if clean.empty:
        return pd.Series(dtype=float)
    peak = clean.expanding().max()
    valid = peak.where(peak > 0)
    return ((clean / valid - 1.0) * 100.0).dropna()


def percentile_band(
    series: pd.Series,
    *,
    low_q: float = 0.25,
    high_q: float = 0.75,
) -> tuple[float, float, float] | None:
    """Return (q_low, median, q_high) of a series for visual context bands."""
    clean = series.dropna()
    if len(clean) < 10:
        return None
    return (
        round(float(clean.quantile(low_q)), 3),
        round(float(clean.median()), 3),
        round(float(clean.quantile(high_q)), 3),
    )


# ---------------------------------------------------------------------------
# Macro, Liquidity & Cycles: Net Fed Liq, G3 Liq, One-Sided HP Gap, NY Fed Probit
# ---------------------------------------------------------------------------


def net_fed_liquidity_tn(
    walcl_millions: pd.Series,
    tga_millions: pd.Series,
    rrp_billions: pd.Series,
) -> pd.DataFrame:
    """Weekly Net Fed Liquidity in Trillions USD: WALCL/1e6 - TGA/1e6 - ON_RRP/1e3."""
    w = walcl_millions.dropna().resample("W-WED").last().ffill() / 1e6
    tga = tga_millions.dropna().resample("W-WED").last().ffill() / 1e6
    rrp = rrp_billions.dropna().resample("W-WED").last().ffill() / 1e3
    df = pd.concat({"walcl": w, "tga": tga, "rrp": rrp}, axis=1, sort=True).ffill().dropna()
    if df.empty:
        return pd.DataFrame()
    df["net"] = df["walcl"] - df["tga"] - df["rrp"]
    return df


def g3_liquidity_tn_usd(
    fed_millions_usd: pd.Series,
    ecb_millions_eur: pd.Series,
    boj_100m_jpy: pd.Series,
    eurusd: pd.Series,
    usdjpy: pd.Series,
) -> pd.DataFrame:
    """Monthly G3 Central Bank Balance Sheets converted to Trillions USD (Fed + ECB + BoJ)."""
    fed = fed_millions_usd.dropna().resample("ME").last() / 1e6
    ecb_eur = ecb_millions_eur.dropna().resample("ME").last() / 1e6
    boj_100m = boj_100m_jpy.dropna().resample("ME").last()
    fx_eur = eurusd.dropna().resample("ME").last()
    fx_jpy = usdjpy.dropna().resample("ME").last()

    df = pd.concat(
        {"fed": fed, "ecb_eur": ecb_eur, "boj_100m": boj_100m, "eurusd": fx_eur, "usdjpy": fx_jpy},
        axis=1,
        sort=True,
    ).ffill().dropna()
    df = df[df["usdjpy"] > 0]
    if df.empty:
        return pd.DataFrame()

    out = pd.DataFrame(index=df.index)
    out["fed_usd"] = df["fed"]
    out["ecb_usd"] = df["ecb_eur"] * df["eurusd"]
    # 100M JPY = 1e8 JPY -> / usdjpy / 1e12 = / (usdjpy * 1e4) Trillions USD
    out["boj_usd"] = df["boj_100m"] / (df["usdjpy"] * 1e4)
    out["total_usd"] = out["fed_usd"] + out["ecb_usd"] + out["boj_usd"]
    return out


def _hp_trend(values: np.ndarray, lamb: float) -> np.ndarray:
    """Two-sided Hodrick-Prescott filter solved cleanly via sparse linear system."""
    n = len(values)
    if n < 4:
        return values.copy()
    diags = np.array([np.ones(n - 2), -2.0 * np.ones(n - 2), np.ones(n - 2)])
    d2 = sparse.spdiags(diags, [0, 1, 2], n - 2, n, format="csc")
    eye = sparse.eye(n, format="csc")
    a = eye + lamb * (d2.T @ d2)
    return np.asarray(spsolve(a, values), dtype=float)


def hp_filter_one_sided_gap(
    series: pd.Series,
    *,
    lamb: float = 400_000.0,
    min_periods: int = 20,
) -> pd.Series:
    """Strictly causal one-sided HP filter gap (BIS Credit-to-GDP Gap standard, lambda=400,000)."""
    clean = series.dropna()
    n = len(clean)
    if n < min_periods:
        return pd.Series(dtype=float)
    arr = clean.to_numpy(dtype=float)
    gaps = np.full(n, np.nan, dtype=float)
    for t in range(min_periods, n + 1):
        trend = _hp_trend(arr[:t], lamb)
        gaps[t - 1] = arr[t - 1] - trend[-1]
    return pd.Series(gaps, index=clean.index).dropna()


def ny_fed_probit_recession_prob(spread_10y_3m_pct: pd.Series) -> pd.Series:
    """NY Fed / Estrella-Mishkin 12-month recession probability (%) from 10Y-3M spread (in % pts).

    Formula: P(recession in 12M) = Phi(-0.6045 - 0.7597 * spread_10y_3m_pct) * 100.
    """
    clean = spread_10y_3m_pct.dropna()
    if clean.empty:
        return pd.Series(dtype=float)
    z = -0.6045 - 0.7597 * clean.to_numpy(dtype=float)
    prob = ndtr(z) * 100.0
    return pd.Series(prob, index=clean.index)


def extract_recession_spans(usrec: pd.Series) -> list[tuple[str, str]]:
    """Extract contiguous (start_date, end_date) ISO spans where a binary recession series == 1."""
    clean = usrec.dropna()
    if clean.empty:
        return []
    in_rec = False
    start_dt: str | None = None
    last_dt: str | None = None
    spans: list[tuple[str, str]] = []
    for ts, val in clean.items():
        iso = ts.date().isoformat()
        if val >= 0.5 and not in_rec:
            in_rec = True
            start_dt = iso
        elif val < 0.5 and in_rec and start_dt and last_dt:
            spans.append((start_dt, last_dt))
            in_rec = False
            start_dt = None
        last_dt = iso
    if in_rec and start_dt and last_dt:
        spans.append((start_dt, last_dt))
    return spans


def taylor_rule_rate(
    core_inflation_yoy: pd.Series,
    unemployment_rate: pd.Series,
    nairu: pd.Series,
    *,
    r_star: float = 0.5,
    pi_star: float = 2.0,
) -> pd.Series:
    """Balanced-approach Taylor (1999) / Fed policy rule using CBO NAIRU (monthly aligned).

    Formula: i* = r* + pi + 0.5 * (pi - pi*) - 2.0 * (u - u*)
    """
    pi_m = core_inflation_yoy.dropna().resample("ME").last()
    u_m = unemployment_rate.dropna().resample("ME").last()
    n_m = nairu.dropna().resample("ME").ffill()
    df = pd.concat({"pi": pi_m, "u": u_m, "n": n_m}, axis=1, sort=True).ffill().dropna()
    if df.empty:
        return pd.Series(dtype=float)
    rate = r_star + df["pi"] + 0.5 * (df["pi"] - pi_star) - 2.0 * (df["u"] - df["n"])
    return rate.dropna()


def output_gap_pct(real_gdp: pd.Series, potential_gdp: pd.Series) -> pd.Series:
    """Percentage output gap: (Real GDP / Potential GDP - 1) * 100."""
    df = pd.concat(
        {"y": real_gdp.dropna().resample("QE").last(), "yp": potential_gdp.dropna().resample("QE").last()},
        axis=1,
        sort=True,
    ).dropna()
    df = df[df["yp"] > 0]
    if df.empty:
        return pd.Series(dtype=float)
    return ((df["y"] / df["yp"] - 1.0) * 100.0).dropna()


def reer_deviation_pct(reer: pd.Series, *, months: int = 240) -> float | None:
    """Percentage deviation of latest BIS REER from its trailing `months`-month mean."""
    clean = reer.dropna()
    if len(clean) < 24:
        return None
    ref = clean.tail(months)
    avg = float(ref.mean())
    if avg <= 0:
        return None
    return (float(clean.iloc[-1]) / avg - 1.0) * 100.0

